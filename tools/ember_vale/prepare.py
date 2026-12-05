"""Готовит данные столкновений Долины Тлеющего Света для игры (запуск из корня проекта):

    python3 tools/ember_vale/prepare.py

Читает выгрузку assets/ember_vale/ и пишет туда же:
  game_collision.json  препятствия: срезы выпуклого тела через 1 м по высоте (контур x, z на каждой высоте
                       h0 + k·dh) + нижняя и верхняя высота (y0, y1). Срезы нужны большим скалам: их контур
                       сверху шире, чем у земли, — без срезов на тропах под нависанием были бы невидимые стены.
                       Коллизии стволов в выгрузке — одна общая сетка; здесь она делится на отдельные
                       стволы (связные куски). Проходимые (extras.walkable: мост, причал) сюда не входят —
                       игра берёт их из ember_vale_collision.glb как поверхности, по которым ходят.
  cave_grid.bin        пол и потолок пещеры (оболочка + ступени, без воды) на сетке 0.5 м:
                       на клетку до LAYERS уровней пола и потолок над каждым, int16 в сантиметрах
                       (NONE — нет; CEIL_OPEN — над полом открыто). Сначала все полы, потом все потолки.
Параметры сетки — в game_collision.json → cave.
"""
import json, os, struct, math
import numpy as np
from scipy.spatial import ConvexHull

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
DIR = os.path.join(ROOT, 'assets', 'ember_vale')
CELL = 0.5
LAYERS = 3
NONE = -32768
CEIL_OPEN = 32767


def read_glb(path):
    d = open(path, 'rb').read()
    jl = struct.unpack('<I', d[12:16])[0]
    j = json.loads(d[20:20 + jl])
    bin_off = 20 + jl + 8
    return j, d[bin_off:]


def accessor(j, b, i):
    a = j['accessors'][i]
    bv = j['bufferViews'][a['bufferView']]
    dt = {5126: np.float32, 5125: np.uint32, 5123: np.uint16, 5121: np.uint8}[a['componentType']]
    n = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}[a['type']]
    off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    stride = bv.get('byteStride', 0)
    item = np.dtype(dt).itemsize * n
    if stride and stride != item:
        raw = np.frombuffer(b, np.uint8, count=stride * a['count'], offset=off).reshape(a['count'], stride)[:, :item]
        return np.frombuffer(raw.tobytes(), dt).reshape(a['count'], n)
    return np.frombuffer(b, dt, count=a['count'] * n, offset=off).reshape(a['count'], n)


def node_matrix(n):
    m = np.eye(4)
    if 'matrix' in n:
        return np.array(n['matrix']).reshape(4, 4).T
    t = n.get('translation', [0, 0, 0]); r = n.get('rotation', [0, 0, 0, 1]); s = n.get('scale', [1, 1, 1])
    x, y, z, w = r
    R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    m[:3, :3] = R * np.array(s)[None, :]
    m[:3, 3] = t
    return m


def meshes(path, skip=lambda node, prim, j: False):
    """[(имя, вершины мира Nx3, треугольники Mx3, узел)] — у узлов выгрузки нет родителей."""
    j, b = read_glb(path)
    out = []
    for n in j['nodes']:
        if 'mesh' not in n:
            continue
        M = node_matrix(n)
        for p in j['meshes'][n['mesh']]['primitives']:
            if skip(n, p, j):
                continue
            v = accessor(j, b, p['attributes']['POSITION']).astype(np.float64)
            v = v @ M[:3, :3].T + M[:3, 3]
            idx = accessor(j, b, p['indices']).reshape(-1, 3).astype(np.int64) if 'indices' in p else np.arange(len(v)).reshape(-1, 3)
            out.append((n.get('name', ''), v, idx, n))
    return out


def components(v, tris):
    """Связные куски сетки (вершины с одинаковой позицией считаются одной)."""
    key = np.round(v, 4)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.reshape(-1)
    parent = np.arange(inv.max() + 1)

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for t in tris:
        a, b_, c = find(inv[t[0]]), find(inv[t[1]]), find(inv[t[2]])
        parent[b_] = a; parent[c] = a
    roots = np.array([find(i) for i in range(len(parent))])
    groups = {}
    for vi, u in enumerate(inv):
        groups.setdefault(roots[u], []).append(vi)
    return [np.array(g) for g in groups.values()]


def hull2(xz):
    if len(xz) < 3:
        return None
    try:
        h = ConvexHull(xz)
    except Exception:
        return None
    return xz[h.vertices]


SLICE = 1.0


def obstacle(name, v, tris):
    """Выпуклое тело → срезы по высоте через SLICE м: на каждой высоте — выпуклый контур (x, z).
    Срез — пересечение рёбер с плоскостью y = h (тело выпуклое, так что контур — оболочка этих точек)."""
    y0, y1 = float(v[:, 1].min()), float(v[:, 1].max())
    edges = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    A, B = v[edges[:, 0]], v[edges[:, 1]]
    hs = np.arange(math.floor(y0 / SLICE) * SLICE, y1 + SLICE, SLICE)
    slices = []
    for h in hs:
        hc = min(max(h, y0 + 1e-3), y1 - 1e-3)
        m = (A[:, 1] - hc) * (B[:, 1] - hc) <= 0
        a, b = A[m], B[m]
        dy = b[:, 1] - a[:, 1]
        t = np.where(np.abs(dy) > 1e-9, (hc - a[:, 1]) / np.where(np.abs(dy) > 1e-9, dy, 1), 0.5)
        p = a + (b - a) * t[:, None]
        hh = hull2(p[:, [0, 2]]) if len(p) else None
        slices.append(np.round(hh, 2).tolist() if hh is not None else [])
    if not any(slices):
        return None
    return {'name': name, 'y0': round(y0, 2), 'y1': round(y1, 2), 'h0': round(float(hs[0]), 2), 'dh': SLICE, 's': slices}


def build_obstacles():
    j, _ = read_glb(os.path.join(DIR, 'ember_vale_collision.glb'))
    out, walk = [], 0
    for name, v, tris, n in meshes(os.path.join(DIR, 'ember_vale_collision.glb')):
        if (n.get('extras') or {}).get('walkable'):
            walk += 1
            continue
        if name.startswith('Veg_TreeTrunks'):
            remap = np.full(len(v), -1)
            for k, g in enumerate(components(v, tris)):
                remap[:] = -1; remap[g] = np.arange(len(g))
                tt = tris[np.all(remap[tris] >= 0, axis=1)]
                o = obstacle(f'Trunk_{k:04d}', v[g], remap[tt])
                if o: out.append(o)
        else:
            o = obstacle(name, v, tris)
            if o: out.append(o)
    return out, walk


def build_cave_grid():
    def skip(n, p, j):
        m = j['materials'][p['material']] if 'material' in p else {}
        return (m.get('extras') or {}).get('engine_hint') in ('water', 'waterfall')
    parts = meshes(os.path.join(DIR, 'ember_vale_cave.glb'), skip)
    V = np.concatenate([p[1] for p in parts])
    T = np.concatenate([p[2] + sum(len(q[1]) for q in parts[:i]) for i, p in enumerate(parts)])
    a, b, c = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    nrm = np.cross(b - a, c - a)
    ln = np.linalg.norm(nrm, axis=1); ln[ln == 0] = 1
    ny = nrm[:, 1] / ln
    x0, z0 = math.floor(V[:, 0].min()) - 1, math.floor(V[:, 2].min()) - 1
    nx = int(math.ceil((V[:, 0].max() + 1 - x0) / CELL)); nz = int(math.ceil((V[:, 2].max() + 1 - z0) / CELL))
    floors = [[] for _ in range(nx * nz)]
    ceils = [[] for _ in range(nx * nz)]
    # какая сторона — «к воздуху»: у точки старта пол должен быть под ногами
    for ti in range(len(T)):
        if abs(ny[ti]) < 0.25:
            continue                                     # почти отвесные — это стены
        A, B, C = a[ti], b[ti], c[ti]
        mnx, mxx = min(A[0], B[0], C[0]), max(A[0], B[0], C[0])
        mnz, mxz = min(A[2], B[2], C[2]), max(A[2], B[2], C[2])
        i0, i1 = int(math.ceil((mnx - x0) / CELL - 0.5)), int(math.floor((mxx - x0) / CELL - 0.5))
        k0, k1 = int(math.ceil((mnz - z0) / CELL - 0.5)), int(math.floor((mxz - z0) / CELL - 0.5))
        if i1 < i0 or k1 < k0:
            continue
        d = (B[2] - C[2]) * (A[0] - C[0]) + (C[0] - B[0]) * (A[2] - C[2])
        if abs(d) < 1e-12:
            continue
        for k in range(k0, k1 + 1):
            pz = z0 + (k + 0.5) * CELL
            for i in range(i0, i1 + 1):
                px = x0 + (i + 0.5) * CELL
                l1 = ((B[2] - C[2]) * (px - C[0]) + (C[0] - B[0]) * (pz - C[2])) / d
                l2 = ((C[2] - A[2]) * (px - C[0]) + (A[0] - C[0]) * (pz - C[2])) / d
                l3 = 1 - l1 - l2
                if l1 < -1e-6 or l2 < -1e-6 or l3 < -1e-6:
                    continue
                y = l1 * A[1] + l2 * B[1] + l3 * C[1]
                (floors if ny[ti] > 0 else ceils)[k * nx + i].append(y)
    return x0, z0, nx, nz, floors, ceils


def pack_grid(nx, nz, floors, ceils, flip):
    if flip:
        floors, ceils = ceils, floors
    F = np.full((nz * nx, LAYERS), NONE, np.int16)
    C = np.full((nz * nx, LAYERS), NONE, np.int16)
    for c in range(nx * nz):
        fl = sorted(floors[c])
        merged = []
        for y in fl:
            if not merged or y - merged[-1] > 0.3:
                merged.append(y)
            else:
                merged[-1] = max(merged[-1], y)
        merged = merged[-LAYERS:]                           # если уровней больше — верхние
        cs = sorted(ceils[c])
        for L, y in enumerate(merged):
            above = [q for q in cs if q > y + 0.05]
            F[c, L] = int(round(y * 100))
            C[c, L] = int(round(min(above) * 100)) if above else CEIL_OPEN
    return F, C


def main():
    obs, walk = build_obstacles()
    print(f'препятствий: {len(obs)} (из них стволов: {sum(o["name"].startswith("Trunk_") for o in obs)}), проходимых: {walk}')
    x0, z0, nx, nz, floors, ceils = build_cave_grid()
    level = json.load(open(os.path.join(DIR, 'ember_vale_level.json')))
    sx, _, sz = next(m['position'] for m in level['markers'] if m['name'] == 'Spawn_Player')
    sy = next(m['position'][1] for m in level['markers'] if m['name'] == 'Spawn_Player')
    c = int((sz - z0) / CELL) * nx + int((sx - x0) / CELL)
    # нормали оболочки могут смотреть в скалу: тогда «пол» и «потолок» меняются местами
    below_up = [y for y in floors[c] if y <= sy + 0.5]
    below_dn = [y for y in ceils[c] if y <= sy + 0.5]
    flip = (max(below_dn) if below_dn else -1e9) > (max(below_up) if below_up else -1e9)
    print(f'сетка пещеры {nx}×{nz} клеток по {CELL} м; нормали {"в скалу (меняю местами)" if flip else "к воздуху"}')
    F, C = pack_grid(nx, nz, floors, ceils, flip)
    has = (F[:, 0] != NONE).sum()
    print(f'клеток с полом: {has}')
    with open(os.path.join(DIR, 'cave_grid.bin'), 'wb') as f:
        f.write(F.tobytes()); f.write(C.tobytes())
    out = {
        'note': 'сделано tools/ember_vale/prepare.py из ember_vale_collision.glb и ember_vale_cave.glb',
        'obstacles': obs,
        'cave': {'file': 'cave_grid.bin', 'x0': x0, 'z0': z0, 'cell': CELL, 'nx': nx, 'nz': nz, 'layers': LAYERS,
                 'none': NONE, 'open': CEIL_OPEN},
    }
    json.dump(out, open(os.path.join(DIR, 'game_collision.json'), 'w'), ensure_ascii=False, separators=(',', ':'))
    print('готово:', os.path.getsize(os.path.join(DIR, 'game_collision.json')) // 1024, 'КБ json,',
          os.path.getsize(os.path.join(DIR, 'cave_grid.bin')) // 1024, 'КБ сетка')


if __name__ == '__main__':
    main()
