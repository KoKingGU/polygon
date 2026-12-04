"""Собирает один лёгкий .glb персонажа из наборов Quaternius (Universal Animation Library):
модель берётся из первого файла, анимации — только нужные, из любого файла с тем же скелетом.

Использование:
  python3 tools/pack_character.py OUT.glb MODEL.glb ANIMS.txt ИСТОЧНИК1.glb [ИСТОЧНИК2.glb ...]

ANIMS.txt — по одному имени анимации на строку (как в просмотрщике Quaternius). Анимация ищется
по очереди в источниках. Взять из конкретного файла и переименовать:
  Roll_RM = UAL1_Standard_RM.glb:Roll
(версия с root motion лежит в отдельном *_RM.glb под тем же именем). Кости сопоставляются по имени, поэтому модель и анимации должны быть
на одном скелете (у Quaternius — общий скелет UAL).

Только стандартная библиотека Python, без установки пакетов.
"""
import json
import os
import struct
import sys

COMP_SIZE = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}
NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}


def read_glb(path):
    b = open(path, "rb").read()
    magic, _, _ = struct.unpack("<III", b[:12])
    assert magic == 0x46546C67, f"{path}: не .glb"
    off, js, binc = 12, None, b""
    while off < len(b):
        ln, typ = struct.unpack("<II", b[off:off + 8])
        chunk = b[off + 8:off + 8 + ln]
        if typ == 0x4E4F534A:
            js = json.loads(chunk)
        elif typ == 0x004E4942:
            binc = chunk
        off += 8 + ln
    return js, binc


class Writer:
    """Новый буфер: каждый нужный accessor копируется в свой плотный bufferView."""

    def __init__(self):
        self.bin = bytearray()
        self.views = []
        self.accessors = []

    def copy_accessor(self, src_json, src_bin, idx, cache):
        key = (id(src_json), idx)
        if key in cache:
            return cache[key]
        a = dict(src_json["accessors"][idx])
        assert "sparse" not in a, "sparse accessors не поддерживаются"
        v = src_json["bufferViews"][a["bufferView"]]
        elem = COMP_SIZE[a["componentType"]] * NCOMP[a["type"]]
        stride = v.get("byteStride", elem)
        start = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        data = bytearray()
        for i in range(a["count"]):
            data += src_bin[start + i * stride:start + i * stride + elem]
        while len(self.bin) % 4:
            self.bin.append(0)
        view = {"buffer": 0, "byteOffset": len(self.bin), "byteLength": len(data)}
        if v.get("target"):
            view["target"] = v["target"]
        self.bin += data
        self.views.append(view)
        a["bufferView"] = len(self.views) - 1
        a.pop("byteOffset", None)
        self.accessors.append(a)
        cache[key] = len(self.accessors) - 1
        return cache[key]


def read_floats(src_json, src_bin, idx):
    """Значения float-accessor'а списком кортежей."""
    a = src_json["accessors"][idx]
    assert a["componentType"] == 5126
    v = src_json["bufferViews"][a["bufferView"]]
    n = NCOMP[a["type"]]
    stride = v.get("byteStride", 4 * n)
    start = v.get("byteOffset", 0) + a.get("byteOffset", 0)
    return [struct.unpack_from("<%df" % n, src_bin, start + i * stride) for i in range(a["count"])]


REST = {"translation": (0, 0, 0), "rotation": (0, 0, 0, 1), "scale": (1, 1, 1)}


def is_constant(vals, eps=1e-5):
    return all(max(abs(x - y) for x, y in zip(v, vals[0])) < eps for v in vals)


def main():
    out, model_path, list_path, *sources = sys.argv[1:]
    want = [l.strip() for l in open(list_path, encoding="utf-8") if l.strip() and not l.startswith("#")]
    base, base_bin = read_glb(model_path)
    srcs = [read_glb(p) for p in sources]
    names = [os.path.basename(p) for p in sources]

    w = Writer()
    cache = {}
    j = json.loads(json.dumps(base))
    j["animations"] = []

    # Меши и скины модели.
    for mesh in j["meshes"]:
        for prim in mesh["primitives"]:
            prim["attributes"] = {k: w.copy_accessor(base, base_bin, i, cache) for k, i in prim["attributes"].items()}
            if "indices" in prim:
                prim["indices"] = w.copy_accessor(base, base_bin, prim["indices"], cache)
            for t in prim.get("targets", []):
                for k in t:
                    t[k] = w.copy_accessor(base, base_bin, t[k], cache)
    # Картинки текстур: копируем байты как есть.
    for img in j.get("images", []):
        if "bufferView" in img:
            v = base["bufferViews"][img["bufferView"]]
            data = base_bin[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]]
            while len(w.bin) % 4:
                w.bin.append(0)
            w.views.append({"buffer": 0, "byteOffset": len(w.bin), "byteLength": len(data)})
            w.bin += data
            img["bufferView"] = len(w.views) - 1
    for skin in j.get("skins", []):
        if "inverseBindMatrices" in skin:
            skin["inverseBindMatrices"] = w.copy_accessor(base, base_bin, skin["inverseBindMatrices"], cache)

    node_by_name = {n.get("name"): i for i, n in enumerate(j["nodes"])}
    dropped = 0
    for line in want:
        # «Новое = файл.glb:Клип» или просто «Клип»
        name, src_file, clip = line, None, line
        if "=" in line:
            name, rhs = (x.strip() for x in line.split("=", 1))
            src_file, clip = (x.strip() for x in rhs.rsplit(":", 1))
        found = None
        for (sj, sb), fname in zip(srcs, names):
            if src_file and fname != src_file:
                continue
            for a in sj.get("animations", []):
                if a["name"] == clip:
                    found = (sj, sb, a)
                    break
            if found:
                break
        if not found:
            sys.exit(f"Нет анимации: {line}")
        sj, sb, a = found
        samplers, channels = [], []
        for ch in a["channels"]:
            tname = sj["nodes"][ch["target"]["node"]].get("name")
            if tname not in node_by_name:
                continue
            s = a["samplers"][ch["sampler"]]
            # Дорожка, где кость не двигается и стоит как в модели, ничего не меняет — выкидываем.
            path = ch["target"]["path"]
            if path in REST and s.get("interpolation", "LINEAR") != "CUBICSPLINE":
                vals = read_floats(sj, sb, s["output"])
                rest = j["nodes"][node_by_name[tname]].get(path, REST[path])
                if is_constant(vals) and max(abs(x - y) for x, y in zip(vals[0], rest)) < 1e-4:
                    dropped += 1
                    continue
            samplers.append({
                "input": w.copy_accessor(sj, sb, s["input"], cache),
                "output": w.copy_accessor(sj, sb, s["output"], cache),
                "interpolation": s.get("interpolation", "LINEAR"),
            })
            channels.append({"sampler": len(samplers) - 1,
                             "target": {"node": node_by_name[tname], "path": ch["target"]["path"]}})
        j["animations"].append({"name": name, "samplers": samplers, "channels": channels})

    j["accessors"] = w.accessors
    j["bufferViews"] = w.views
    while len(w.bin) % 4:
        w.bin.append(0)
    j["buffers"] = [{"byteLength": len(w.bin)}]
    js = json.dumps(j, separators=(",", ":")).encode()
    js += b" " * ((4 - len(js) % 4) % 4)
    total = 12 + 8 + len(js) + 8 + len(w.bin)
    with open(out, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total))
        f.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
        f.write(struct.pack("<II", len(w.bin), 0x004E4942) + w.bin)
    print(f"{out}: {total / 1e6:.2f} МБ, анимаций {len(want)}, выкинуто неподвижных дорожек {dropped}")


if __name__ == "__main__":
    main()
