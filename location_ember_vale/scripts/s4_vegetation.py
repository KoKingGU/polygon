"""Этап 4: растительность. Набор стилизованных гранёных растений (low-poly, сочные цвета) + раскладка
по зонам. Каждый вид — облако точек с атрибутами (inst, rot, scale) и модификатором Geometry Nodes
«Instance on Points» из коллекции-набора: один меш на вариант, тысячи инстансов (в движке — InstancedMesh)."""
import math, numpy as np
import bpy, bmesh
from mathutils import Vector, Matrix, Euler, noise
from scipy.spatial import cKDTree
from s3_common import *
from s4_materials import NT
import layout as L
from layout import smoothstep

TD = np.load(os.path.join(ROOT, 'data', 'terrain_stage2b.npz'))
XS = TD['xs']
MASK = {k[2:]: TD[k].astype(np.float64) for k in TD.files if k.startswith('m_')}
GY, GX = np.gradient(TD['H'].astype(np.float64), XS[1] - XS[0])
SLOPE = np.hypot(GX, GY)


def mask(name, x, y):
    from terrain import bilinear
    arr = SLOPE if name == 'slope' else MASK[name]
    return bilinear(arr, XS, np.asarray(x, float), np.asarray(y, float))


# ------------------------------------------------------------------ материалы растений
_VM = {}


def leaf_mat(name, c_lo, c_hi, emit=None, emit_str=0.0, sheen=0.25, rough=0.7, scale=0.35):
    if name in _VM: return _VM[name]
    n = NT(name)
    nz = n.node('ShaderNodeSeparateXYZ'); n.link(n.pos.outputs['Normal'], nz.inputs[0])
    col = n.mix(n.mrange(n.noise(scale, 3), 0.3, 0.7), n.rgb(c_lo), n.rgb(c_hi))
    shade = n.mrange(nz.outputs['Z'], -0.8, 0.9, 0.55, 1.12, False)              # низ кроны темнее (ложный AO)
    mul = n.node('ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY'); mul.inputs['Factor'].default_value = 1
    n.link(col, mul.inputs['A']); cc = n.node('ShaderNodeCombineColor')
    for i in range(3): n.link(shade, cc.inputs[i])
    n.link(cc.outputs[0], mul.inputs['B'])
    n.link(mul.outputs['Result'], n.bsdf.inputs['Base Color'])
    n.bsdf.inputs['Roughness'].default_value = rough
    n.bsdf.inputs['Sheen Weight'].default_value = sheen
    n.bsdf.inputs['Sheen Tint'].default_value = hexc(c_hi)
    if emit:
        n.bsdf.inputs['Emission Color'].default_value = hexc(emit); n.bsdf.inputs['Emission Strength'].default_value = emit_str
    _VM[name] = n.m
    return n.m


def grad_mat(name, c_root, c_tip, h=0.8, emit=None, emit_str=0.0):
    """Трава/камыш: градиент от корня к кончику по локальной высоте (Object Z)."""
    if name in _VM: return _VM[name]
    n = NT(name)
    tc = n.node('ShaderNodeTexCoord'); z = n.node('ShaderNodeSeparateXYZ'); n.link(tc.outputs['Object'], z.inputs[0])
    f = n.mrange(z.outputs['Z'], 0.0, h, 0, 1, False)
    col = n.mix(f, n.rgb(c_root), n.rgb(c_tip))
    col = n.mix(1.0, col, n.mrange(n.noise(0.08, 2), 0.3, 0.7, 0.85, 1.15), 'MULTIPLY')
    n.link(col, n.bsdf.inputs['Base Color']); n.bsdf.inputs['Roughness'].default_value = 0.75
    n.bsdf.inputs['Sheen Weight'].default_value = 0.4
    if emit:
        n.bsdf.inputs['Emission Color'].default_value = hexc(emit); n.bsdf.inputs['Emission Strength'].default_value = emit_str
    _VM[name] = n.m
    return n.m


def flat_mat(name, c, rough=0.8, emit=None, emit_str=0.0, var=0.12):
    if name in _VM: return _VM[name]
    n = NT(name)
    n.link(n.mix(1.0, n.rgb(c), n.mrange(n.noise(0.6, 3), 0.3, 0.7, 1 - var, 1 + var), 'MULTIPLY'), n.bsdf.inputs['Base Color'])
    n.bsdf.inputs['Roughness'].default_value = rough
    if emit:
        n.bsdf.inputs['Emission Color'].default_value = hexc(emit); n.bsdf.inputs['Emission Strength'].default_value = emit_str
    _VM[name] = n.m
    return n.m


def bark_mat(name, c1, c2):
    if name in _VM: return _VM[name]
    n = NT(name)
    sc = n.node('ShaderNodeVectorMath', operation='MULTIPLY'); sc.inputs[1].default_value = (3.0, 3.0, 0.4)
    n.link(n.pos.outputs['Position'], sc.inputs[0])
    n.link(n.mix(n.mrange(n.noise(2.0, 4, vec=sc.outputs[0]), 0.35, 0.65), n.rgb(c1), n.rgb(c2)), n.bsdf.inputs['Base Color'])
    n.bsdf.inputs['Roughness'].default_value = 0.9
    _VM[name] = n.m
    return n.m


# ------------------------------------------------------------------ геометрия
def trunk(bm, p0, p1, r0, r1, seg=6, mat=0, rings=3, wob=0.0, rng=None):
    d = Vector(p1) - Vector(p0); ln = d.length; z = d.normalized()
    x = z.cross(Vector((0, 0, 1))); x = x.normalized() if x.length > 1e-3 else Vector((1, 0, 0)); y = z.cross(x)
    rows = []
    for j in range(rings + 1):
        t = j / rings; r = r0 + (r1 - r0) * t
        c = Vector(p0) + d * t
        if wob and 0 < j < rings: c += x * rng.uniform(-wob, wob) + y * rng.uniform(-wob, wob)
        rows.append([bm.verts.new(c + (x * math.cos(2 * math.pi * k / seg + j * 0.4) + y * math.sin(2 * math.pi * k / seg + j * 0.4)) * r)
                     for k in range(seg)])
    for j in range(rings):
        for k in range(seg):
            f = bm.faces.new([rows[j][k], rows[j][(k + 1) % seg], rows[j + 1][(k + 1) % seg], rows[j + 1][k]]); f.material_index = mat
    f = bm.faces.new(rows[-1]); f.material_index = mat
    return rows


def blob(bm, c, rad, rng, mat=1, subdiv=1, flat=0.45, jag=0.22):
    res = bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=1.0)
    sd = Vector(rng.uniform(0, 100, 3))
    for v in res['verts']:
        n = v.co.copy()
        k = 1 + jag * noise.noise(n * 1.7 + sd)
        p = Vector((n.x * rad[0], n.y * rad[1], n.z * rad[2])) * k
        if n.z < -0.2: p.z *= flat                                        # приплюснутый низ кроны
        v.co = Vector(c) + p
    faces = {f for v in res['verts'] for f in v.link_faces}
    for f in faces: f.material_index = mat; f.smooth = False
    return res['verts']


def cone(bm, base, r, h, seg, rng, mat=1, jag=0.18, droop=0.35):
    """Ярус ели: зубчатый конус с опущенными краями."""
    rim = []
    for k in range(seg):
        a = 2 * math.pi * k / seg + rng.uniform(-0.12, 0.12)
        rr = r * (1 + rng.uniform(-jag, jag)) * (1.15 if k % 2 == 0 else 0.85)
        rim.append(bm.verts.new(Vector(base) + Vector((rr * math.cos(a), rr * math.sin(a), -droop * rr * (1.0 if k % 2 == 0 else 0.6)))))
    top = bm.verts.new(Vector(base) + Vector((0, 0, h)))
    ctr = bm.verts.new(Vector(base) + Vector((0, 0, h * 0.1)))
    for k in range(seg):
        a, b = rim[k], rim[(k + 1) % seg]
        f = bm.faces.new([a, b, top]); f.material_index = mat
        f = bm.faces.new([b, a, ctr]); f.material_index = mat


def make_obj(bm, name, kitcoll, mats):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for m in mats: me.materials.append(m)
    ob = bpy.data.objects.new(name, me); coll(kitcoll, 'Kit_Vegetation_Source').objects.link(ob)
    return ob


# ------------------------------------------------------------------ виды
def k_oak(name, n, rng, leaves):
    out = []
    bark = bark_mat('M_Bark_Oak', '#4a3426', '#6e4c34')
    for i in range(n):
        bm = bmesh.new(); h = rng.uniform(10, 14)
        trunk(bm, (0, 0, -0.6), (rng.uniform(-0.4, 0.4), rng.uniform(-0.4, 0.4), h * 0.45), 0.8, 0.42, 7, 0, 3, 0.25, rng)
        top = Vector((0, 0, h * 0.45)); tips = []
        for k in range(rng.integers(3, 5)):
            a = 2 * math.pi * k / 4 + rng.uniform(-0.4, 0.4); up = rng.uniform(0.6, 1.1)
            tip = top + Vector((math.cos(a) * rng.uniform(2.2, 3.4), math.sin(a) * rng.uniform(2.2, 3.4), up * 2.6))
            trunk(bm, top - Vector((0, 0, 0.6)), tip, 0.33, 0.12, 5, 0, 1); tips.append(tip)
        blob(bm, top + Vector((0, 0, h * 0.3)), (4.8, 4.6, 3.6), rng, 1)
        for tp in tips:
            r = rng.uniform(3.0, 3.9); blob(bm, tp + Vector((0, 0, 0.9)), (r, r, r * 0.8), rng, 2 if rng.random() < 0.4 else 1)
        out.append(make_obj(bm, f'{name}_{i:02d}', 'Kit_Veg_' + name, [bark, *leaves]))
    return out


def k_birch(name, n, rng, leaves):
    out = []
    bark = bark_mat('M_Bark_Birch', '#e9e3d6', '#c9bfae')
    for i in range(n):
        bm = bmesh.new(); h = rng.uniform(9, 13)
        lean = Vector((rng.uniform(-0.6, 0.6), rng.uniform(-0.6, 0.6), 0))
        trunk(bm, (0, 0, -0.5), Vector((0, 0, h * 0.85)) + lean, 0.3, 0.12, 6, 0, 3, 0.15, rng)
        blob(bm, lean * 0.8 + Vector((0, 0, h * 0.6)), (2.4, 2.3, h * 0.34), rng, 1, subdiv=2, jag=0.18, flat=0.85)
        for k in range(2):
            a = rng.uniform(0, 6.28)
            blob(bm, lean * 0.6 + Vector((math.cos(a) * 1.8, math.sin(a) * 1.8, h * rng.uniform(0.36, 0.5))), (1.6, 1.6, 1.5), rng, 2, flat=0.8)
        out.append(make_obj(bm, f'{name}_{i:02d}', 'Kit_Veg_' + name, [bark, *leaves]))
    return out


def k_pine(name, n, rng, leaves):
    out = []
    bark = bark_mat('M_Bark_Pine', '#3f2c22', '#5a3e2c')
    for i in range(n):
        bm = bmesh.new(); h = rng.uniform(13, 21); tiers = int(rng.integers(4, 6))
        trunk(bm, (0, 0, -0.6), (0, 0, h * 0.35), 0.45, 0.3, 6, 0, 1)
        for t in range(tiers):
            f = t / tiers
            z = h * (0.18 + 0.68 * f); r = (h * 0.24) * (1 - f) + 0.9
            cone(bm, (0, 0, z), r, h * 0.34 * (1 - 0.35 * f), 9, rng, 1 if t % 2 == 0 else 2)
        out.append(make_obj(bm, f'{name}_{i:02d}', 'Kit_Veg_' + name, [bark, *leaves]))
    return out


def k_willow(name, n, rng, leaves):
    out = []
    bark = bark_mat('M_Bark_Willow', '#4f4030', '#6d5a42')
    for i in range(n):
        bm = bmesh.new(); h = rng.uniform(8, 10)
        lean = Vector((rng.uniform(-1.2, 1.2), rng.uniform(-1.2, 1.2), 0))
        trunk(bm, (0, 0, -0.5), Vector((0, 0, h * 0.55)) + lean, 0.6, 0.35, 7, 0, 3, 0.3, rng)
        c = Vector((0, 0, h * 0.68)) + lean
        blob(bm, c, (4.2, 4.2, 2.2), rng, 1)
        # свисающая «завеса»: кольцо из полос, зубчатый низ
        seg = 30; R = 3.9
        for k in range(seg):
            a0 = 2 * math.pi * k / seg; a1 = 2 * math.pi * (k + 0.45) / seg
            drop = rng.uniform(2.6, 5.2)
            v = [bm.verts.new(c + Vector((R * math.cos(a0), R * math.sin(a0), -0.3))),
                 bm.verts.new(c + Vector((R * math.cos(a1), R * math.sin(a1), -0.3))),
                 bm.verts.new(c + Vector(((R + 0.6) * math.cos((a0 + a1) / 2), (R + 0.6) * math.sin((a0 + a1) / 2), -drop)))]
            f = bm.faces.new(v); f.material_index = 2
        out.append(make_obj(bm, f'{name}_{i:02d}', 'Kit_Veg_' + name, [bark, *leaves]))
    return out


def k_lumen(name, n, rng, leaves):
    """Люмен-дерево: тонкий скрученный ствол, фиалковая крона, светящиеся плоды (фэнтезийный акцент)."""
    out = []
    bark = bark_mat('M_Bark_Lumen', '#3a2f45', '#5b4a68')
    glow = flat_mat('M_Lumen_Fruit', '#a8fff0', 0.4, '#5ff2dc', 9.0, 0.0)
    for i in range(n):
        bm = bmesh.new(); h = rng.uniform(8, 11)
        pts = [Vector((0, 0, -0.5))]
        for k in range(4):
            pts.append(pts[-1] + Vector((rng.uniform(-0.6, 0.6), rng.uniform(-0.6, 0.6), h / 4)))
        for k in range(4): trunk(bm, pts[k], pts[k + 1], 0.4 - 0.07 * k, 0.33 - 0.07 * k, 6, 0, 1)
        for k in range(3):
            a = rng.uniform(0, 6.28); c = pts[-1] + Vector((math.cos(a) * 1.6, math.sin(a) * 1.6, rng.uniform(-1.5, 0.8)))
            blob(bm, c, (2.3, 2.3, 1.7), rng, 1)
        for k in range(9):
            a = rng.uniform(0, 6.28); r = rng.uniform(1.5, 3.2)
            res = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.28)
            bmesh.ops.translate(bm, vec=pts[-1] + Vector((math.cos(a) * r, math.sin(a) * r, rng.uniform(-2.6, -1.0))), verts=res['verts'])
            for f in {f for v in res['verts'] for f in v.link_faces}: f.material_index = 2
        out.append(make_obj(bm, f'{name}_{i:02d}', 'Kit_Veg_' + name, [bark, leaves[0], glow]))
    return out


def k_bush(name, n, rng, leaves, extra=None):
    out = []
    for i in range(n):
        bm = bmesh.new()
        for k in range(rng.integers(2, 5)):
            r = rng.uniform(0.6, 1.1); a = rng.uniform(0, 6.28); d = rng.uniform(0, 0.8)
            blob(bm, (math.cos(a) * d, math.sin(a) * d, r * 0.55), (r, r, r * 0.8), rng, 0 if k % 3 else 1, flat=0.3)
        mats = list(leaves)
        if extra:  # ягоды
            for k in range(7):
                a = rng.uniform(0, 6.28); res = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.09)
                bmesh.ops.translate(bm, vec=Vector((math.cos(a) * 0.95, math.sin(a) * 0.95, rng.uniform(0.4, 1.1))), verts=res['verts'])
                for f in {f for v in res['verts'] for f in v.link_faces}: f.material_index = 2
            mats.append(extra)
        out.append(make_obj(bm, f'{name}_{i:02d}', 'Kit_Veg_' + name, mats))
    return out


def k_grass(name, n, rng, mat, h=(0.25, 0.5), blades=9):
    out = []
    for i in range(n):
        bm = bmesh.new()
        for k in range(blades):
            a = rng.uniform(0, 6.28); d = rng.uniform(0, 0.22); hh = rng.uniform(*h); w = rng.uniform(0.05, 0.09)
            base = Vector((math.cos(a) * d, math.sin(a) * d, -0.03)); lean = Vector((math.cos(a), math.sin(a), 0)) * hh * rng.uniform(0.15, 0.45)
            side = Vector((-math.sin(a), math.cos(a), 0)) * w
            mid = base + lean * 0.4 + Vector((0, 0, hh * 0.55))
            v = [bm.verts.new(base - side), bm.verts.new(base + side), bm.verts.new(mid + side * 0.6), bm.verts.new(mid - side * 0.6),
                 bm.verts.new(base + lean + Vector((0, 0, hh)))]
            bm.faces.new([v[0], v[1], v[2], v[3]]); bm.faces.new([v[3], v[2], v[4]])
        out.append(make_obj(bm, f'{name}_{i:02d}', 'Kit_Veg_' + name, [mat]))
    return out


def k_flower(name, n, rng, petal, stem, start=0):
    out = []
    for i in range(n):
        bm = bmesh.new()
        for k in range(rng.integers(3, 6)):
            a = rng.uniform(0, 6.28); d = rng.uniform(0, 0.25); hh = rng.uniform(0.3, 0.55)
            b = Vector((math.cos(a) * d, math.sin(a) * d, 0))
            trunk(bm, b - Vector((0, 0, 0.05)), b + Vector((0, 0, hh)), 0.015, 0.012, 3, 1, 1)
            c = b + Vector((0, 0, hh)); rim = []
            for j in range(5):
                aa = 2 * math.pi * j / 5 + a
                rim.append(bm.verts.new(c + Vector((math.cos(aa) * 0.09, math.sin(aa) * 0.09, 0.02))))
            ctr = bm.verts.new(c + Vector((0, 0, 0.03)))
            for j in range(5):
                f = bm.faces.new([rim[j], rim[(j + 1) % 5], ctr]); f.material_index = 0
        out.append(make_obj(bm, f'{name}_{start + i:02d}', 'Kit_Veg_' + name, [petal, stem]))
    return out


def k_fern(name, n, rng, mat):
    out = []
    for i in range(n):
        bm = bmesh.new()
        for k in range(rng.integers(5, 8)):
            a = 2 * math.pi * k / 6 + rng.uniform(-0.3, 0.3); L_ = rng.uniform(0.7, 1.1)
            d = Vector((math.cos(a), math.sin(a), 0)); s = Vector((-math.sin(a), math.cos(a), 0))
            pts = [Vector((0, 0, 0.0)), d * L_ * 0.4 + Vector((0, 0, 0.55)), d * L_ * 0.8 + Vector((0, 0, 0.6)), d * L_ * 1.1 + Vector((0, 0, 0.35))]
            wid = [0.02, 0.16, 0.12, 0.01]
            rows = [(bm.verts.new(p - s * w), bm.verts.new(p + s * w)) for p, w in zip(pts, wid)]
            for j in range(3):
                bm.faces.new([rows[j][0], rows[j][1], rows[j + 1][1], rows[j + 1][0]])
        out.append(make_obj(bm, f'{name}_{i:02d}', 'Kit_Veg_' + name, [mat]))
    return out


def k_reed(name, n, rng, mat, head):
    out = []
    for i in range(n):
        bm = bmesh.new()
        for k in range(rng.integers(6, 10)):
            a = rng.uniform(0, 6.28); d = rng.uniform(0, 0.35); hh = rng.uniform(1.1, 1.8)
            b = Vector((math.cos(a) * d, math.sin(a) * d, -0.2)); tip = b + Vector((math.cos(a) * 0.2, math.sin(a) * 0.2, hh))
            trunk(bm, b, tip, 0.025, 0.01, 3, 0, 1)
            if k % 3 == 0: trunk(bm, tip - Vector((0, 0, 0.35)), tip - Vector((0, 0, 0.05)), 0.05, 0.05, 5, 1, 1)
        out.append(make_obj(bm, f'{name}_{i:02d}', 'Kit_Veg_' + name, [mat, head]))
    return out


def k_mushroom(name, n, rng, cap, stem):
    out = []
    for i in range(n):
        bm = bmesh.new()
        for k in range(rng.integers(2, 6)):
            a = rng.uniform(0, 6.28); d = rng.uniform(0, 0.4); s = rng.uniform(0.5, 1.3)
            b = Vector((math.cos(a) * d, math.sin(a) * d, -0.05))
            trunk(bm, b, b + Vector((0, 0, 0.35 * s)), 0.05 * s, 0.04 * s, 5, 1, 1)
            blob(bm, b + Vector((0, 0, 0.36 * s)), (0.2 * s, 0.2 * s, 0.11 * s), rng, 0, 1, flat=0.15, jag=0.1)
        out.append(make_obj(bm, f'{name}_{i:02d}', 'Kit_Veg_' + name, [cap, stem]))
    return out


def k_log(name, n, rng):
    out = []
    bark = bark_mat('M_Bark_Oak', '#4a3426', '#6e4c34'); cut = flat_mat('M_Wood_Cut', '#c79a62')
    moss = leaf_mat('M_Moss', '#4d7a2c', '#7aa23a', sheen=0.4)
    for i in range(n):
        bm = bmesh.new()
        if i % 2 == 0:   # бревно
            L_ = rng.uniform(4, 7); r = rng.uniform(0.35, 0.55)
            rows = trunk(bm, (-L_ / 2, 0, r * 0.7), (L_ / 2, 0, r * 0.7), r, r * 0.85, 7, 0, 2, 0.08, rng)
            blob(bm, (rng.uniform(-1, 1), 0, r * 1.5), (1.0, r * 0.9, 0.25), rng, 2, flat=1.0)
        else:            # пень
            r = rng.uniform(0.45, 0.7)
            trunk(bm, (0, 0, -0.3), (0, 0, rng.uniform(0.5, 0.9)), r * 1.25, r, 8, 0, 2, 0.04, rng)
            for k in range(4):
                a = 2 * math.pi * k / 4 + rng.uniform(-0.3, 0.3)
                trunk(bm, (0, 0, 0.2), (math.cos(a) * r * 2, math.sin(a) * r * 2, -0.2), r * 0.35, 0.05, 4, 0, 1)
        out.append(make_obj(bm, f'{name}_{i:02d}', 'Kit_Veg_' + name, [bark, cut, moss]))
    return out


def kits():
    rng = np.random.default_rng(L.SEED + 400)
    K = {}
    red = [leaf_mat('M_Leaf_Ember', '#b8321f', '#ee6a35'), leaf_mat('M_Leaf_EmberGold', '#d9621e', '#f5a13a')]
    green = [leaf_mat('M_Leaf_Oak', '#3f8a2a', '#8cc43c'), leaf_mat('M_Leaf_OakLime', '#5f9e2c', '#b6d24a')]
    gold = [leaf_mat('M_Leaf_Birch', '#d9b52a', '#fbe36a'), leaf_mat('M_Leaf_BirchAmber', '#e08a22', '#f9bd4a')]
    teal = [leaf_mat('M_Leaf_Pine', '#1d5a4a', '#3b8a68', sheen=0.1), leaf_mat('M_Leaf_PineDeep', '#174a42', '#2f7560', sheen=0.1)]
    willow = [leaf_mat('M_Leaf_Willow', '#4f9a3c', '#a6d257'), leaf_mat('M_Leaf_WillowHang', '#6aa944', '#c2e06a')]
    lumen = [leaf_mat('M_Leaf_Lumen', '#6a3fb0', '#b787ff', emit='#9d6cff', emit_str=0.35)]
    K['Tree_EmberOak'] = k_oak('Tree_EmberOak', 4, rng, red)
    K['Tree_GreenOak'] = k_oak('Tree_GreenOak', 3, rng, green)
    K['Tree_GoldBirch'] = k_birch('Tree_GoldBirch', 4, rng, gold)
    K['Tree_TealPine'] = k_pine('Tree_TealPine', 4, rng, teal)
    K['Tree_Willow'] = k_willow('Tree_Willow', 2, rng, willow)
    K['Tree_Lumen'] = k_lumen('Tree_Lumen', 2, rng, lumen)
    K['Bush_Green'] = k_bush('Bush_Green', 3, rng, green)
    K['Bush_Ember'] = k_bush('Bush_Ember', 3, rng, red)
    K['Bush_Gold'] = k_bush('Bush_Gold', 3, rng, gold)
    K['Bush_Berry'] = k_bush('Bush_Berry', 2, rng, teal, flat_mat('M_Berry_Glow', '#8ff7ff', 0.4, '#49e3ff', 4.0, 0.0))
    K['Grass_Green'] = k_grass('Grass_Green', 3, rng, grad_mat('M_Grass_Green', '#2f6b1e', '#a9d64a'))
    K['Grass_Gold'] = k_grass('Grass_Gold', 3, rng, grad_mat('M_Grass_Gold', '#8a5a18', '#ffc94d', 0.6), (0.3, 0.6))
    K['Grass_Rust'] = k_grass('Grass_Rust', 3, rng, grad_mat('M_Grass_Rust', '#6e2a16', '#e2783c'))
    K['Grass_Forest'] = k_grass('Grass_Forest', 2, rng, grad_mat('M_Grass_Forest', '#163d22', '#5f9a45'), (0.25, 0.5))
    stem = flat_mat('M_Flower_Stem', '#4f8a2a')
    K['Flower_Mix'] = sum((k_flower('Flower_Mix', 1, rng, flat_mat('M_Petal_' + nm, c), stem, i)
                           for i, (nm, c) in enumerate((('White', '#f7f3e8'), ('Violet', '#9b6bff'), ('Sun', '#ffd23f'), ('Coral', '#ff6f59')))), [])
    K['Fern'] = k_fern('Fern', 3, rng, leaf_mat('M_Fern', '#2e6e33', '#6fae4b', sheen=0.3))
    K['Reed'] = k_reed('Reed', 2, rng, grad_mat('M_Reed', '#3d6b2a', '#c7cf6a', 1.6), flat_mat('M_Reed_Head', '#5a3a22'))
    K['Mushroom_Glow'] = k_mushroom('Mushroom_Glow', 3, rng, flat_mat('M_Mushroom_GlowCap', '#7ff9e6', 0.35, '#3ff0d4', 6.0, 0.05),
                                    flat_mat('M_Mushroom_Stem', '#e8e0cf'))
    K['Mushroom_Red'] = k_mushroom('Mushroom_Red', 2, rng, flat_mat('M_Mushroom_RedCap', '#d8322a'), flat_mat('M_Mushroom_Stem', '#e8e0cf'))
    K['Log'] = k_log('Log', 4, rng)
    kc = bpy.data.collections['Kit_Vegetation_Source']; kc.hide_render = True
    lc = bpy.context.view_layer.layer_collection.children.get('Kit_Vegetation_Source')
    if lc: lc.exclude = True
    return K


# ------------------------------------------------------------------ инстансер (Geometry Nodes)
def instancer_group(kit_name):
    nm = 'GN_Scatter_' + kit_name
    ng = bpy.data.node_groups.get(nm)
    if ng: return ng
    ng = bpy.data.node_groups.new(nm, 'GeometryNodeTree')
    ng.interface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    ng.interface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    N = ng.nodes; Lk = ng.links.new
    gi = N.new('NodeGroupInput'); go = N.new('NodeGroupOutput')
    ci = N.new('GeometryNodeCollectionInfo'); ci.transform_space = 'ORIGINAL'
    ci.inputs['Collection'].default_value = bpy.data.collections['Kit_Veg_' + kit_name]
    ci.inputs['Separate Children'].default_value = True; ci.inputs['Reset Children'].default_value = True
    iop = N.new('GeometryNodeInstanceOnPoints')
    Lk(gi.outputs['Geometry'], iop.inputs['Points']); Lk(ci.outputs[0], iop.inputs['Instance'])
    iop.inputs['Pick Instance'].default_value = True
    for an, dt, sock in (('inst', 'INT', 'Instance Index'), ('rot', 'FLOAT_VECTOR', 'Rotation'), ('scl', 'FLOAT_VECTOR', 'Scale')):
        a = N.new('GeometryNodeInputNamedAttribute'); a.data_type = dt; a.inputs['Name'].default_value = an
        Lk(a.outputs['Attribute'], iop.inputs[sock])
    Lk(iop.outputs['Instances'], go.inputs['Geometry'])
    return ng


def scatter(name, kit_name, P, inst, rot, scl):
    """Облако точек + GN-модификатор. P: (n,3), inst: (n,), rot: (n,3) эйлер, scl: (n,3)."""
    n = len(P)
    me = bpy.data.meshes.new(name); me.vertices.add(n); me.vertices.foreach_set('co', np.asarray(P, np.float32).ravel())
    for nm, dt, arr in (('inst', 'INT', inst), ('rot', 'FLOAT_VECTOR', rot), ('scl', 'FLOAT_VECTOR', scl)):
        a = me.attributes.new(nm, dt, 'POINT')
        a.data.foreach_set('value' if dt == 'INT' else 'vector', np.asarray(arr, np.int32 if dt == 'INT' else np.float32).ravel())
    ob = bpy.data.objects.new(name, me); coll('40_Vegetation').objects.link(ob)
    mod = ob.modifiers.new('Scatter', 'NODES'); mod.node_group = instancer_group(kit_name)
    ob['kit'] = kit_name; ob['count'] = n
    return ob


# ------------------------------------------------------------------ правила раскладки
def obstacles():
    """Круги (x, y, r) построек, ориентиров и скал — растения туда не ставим."""
    out = []
    for cn in ('20_Architecture', '10_Landmarks', '30_Rocks'):
        for o in bpy.data.collections[cn].objects:
            if o.type != 'MESH' or '_Float' in o.name or 'GiantTree' in o.name: continue
            bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
            xs = [v.x for v in bb]; ys = [v.y for v in bb]
            r = 0.5 * max(max(xs) - min(xs), max(ys) - min(ys))
            if r > 120: continue
            out.append(((max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2, r))
    return np.array(out)


def base_mask(x, y, path_m, water_m):
    """True — можно ставить (тропы, вода, арены, пещерные проёмы исключены)."""
    ok = np.ones(x.shape, bool)
    for nm, pts, w in L.PATHS:
        d, _ = L.polyline_nearest(x, y, pts); ok &= d > w / 2 + path_m
    dr, s = L.polyline_nearest(x, y, L.RIVER)
    hw = np.interp(s, L.polyline_arclen(L.RIVER), L.RIVER[:, 3]); ok &= dr > hw + water_m
    ok &= H(x, y) > L.LAKE_LEVEL + 0.25 + water_m * 0.2
    d, _ = L.polyline_nearest(x, y, L.SPRING); ok &= d > 2.5 + water_m
    ok &= np.hypot(x - L.SPRING_POND[0], y - L.SPRING_POND[1]) > L.SPRING_POND[2] + 1.5 + water_m
    ok &= np.hypot(x - L.FALLS_POOL[0], y - L.FALLS_POOL[1]) > L.FALLS_POOL[2] + 3 + water_m
    u, v = L.world_to_cave(x, y)
    gv = np.interp(u, L.GORGE[:, 0], L.GORGE[:, 1]); gw = np.interp(u, L.GORGE[:, 0], L.GORGE[:, 2])
    ok &= ~((u > 108) & (u < 245) & (np.abs(v - gv) < gw + 4))
    ok &= np.hypot(u - L.LIGHT_WELL[0], v - L.LIGHT_WELL[1]) > 12
    for (sx, sy, _) in L.SECRETS: ok &= np.hypot(x - sx, y - sy) > 7 + path_m * 2     # тайники свободны
    return ok


def obstacle_free(x, y, obs, pad):
    if not len(obs): return np.ones(x.shape, bool)
    t = cKDTree(obs[:, :2]); rmax = obs[:, 2].max()
    ok = np.ones(x.shape, bool)
    for i, nb in enumerate(t.query_ball_point(np.column_stack([x, y]), rmax + pad)):
        for j in nb:
            if math.hypot(x[i] - obs[j, 0], y[i] - obs[j, 1]) < obs[j, 2] * 0.85 + pad: ok[i] = False; break
    return ok


def poisson(P, r, prio):
    order = np.argsort(-prio); keep = []; t_pts = []
    grid = {}; cell = max(r.max(), 0.5)
    for i in order:
        gx, gy = int(P[i, 0] // cell), int(P[i, 1] // cell); good = True
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for j in grid.get((gx + dx, gy + dy), ()):
                    if (P[i, 0] - P[j, 0]) ** 2 + (P[i, 1] - P[j, 1]) ** 2 < (0.5 * (r[i] + r[j])) ** 2: good = False; break
                if not good: break
            if not good: break
        if good: keep.append(i); grid.setdefault((gx, gy), []).append(i)
    return np.array(keep, int)


SIGHTS = None


def sightlines():
    """Отрезки «глаза → ориентир», которые деревья не должны перекрывать."""
    ax, ay, _ = L.LANDMARK_ARCH
    arch_top = np.array([ax, ay, L.MESA_H + L.LANDMARK_ARCH[2] + 10])
    fall = np.array([(L.WATERFALL[0][0] + L.WATERFALL[1][0]) / 2, (L.WATERFALL[0][1] + L.WATERFALL[1][1]) / 2, 33])
    eyes = [L.cave_to_world(229, 0), L.ARENAS[0][:2], (-28, -50), (-20, 40), L.ARENAS[2][:2], (-97, 53), (-185, -150),
            (100, -192), (-12, -80)]
    P = L.resample(L.PATH_MAIN, 30.0)[0]
    eyes += [tuple(p) for p in P if p[1] < 180]
    segs = []
    for (x, y) in eyes:
        e = np.array([x, y, h1(float(x), float(y)) + 1.7]); segs.append((e, arch_top))
    for (x, y) in ((-188, 136), (-226, 190), (-160, 120), (-200, 150)):
        segs.append((np.array([x, y, h1(x, y) + 1.7]), fall))
    return segs


def clear_sight(P, hgt, crown_r):
    """Убираем деревья, чья крона (цилиндр от 35% до 100% высоты) пересекает линию взгляда."""
    keep = np.ones(len(P), bool)
    for a, b in sightlines():
        d = b - a; L2 = (d[:2] ** 2).sum()
        t = np.clip(((P[:, 0] - a[0]) * d[0] + (P[:, 1] - a[1]) * d[1]) / L2, 0, 1)
        cx = a[0] + d[0] * t; cy = a[1] + d[1] * t; cz = a[2] + d[2] * t
        dist = np.hypot(P[:, 0] - cx, P[:, 1] - cy)
        hit = (dist < crown_r + 1.0) & (cz > P[:, 2] + hgt * 0.3) & (cz < P[:, 2] + hgt * 1.05) & (t > 0.02) & (t < 0.98)
        keep &= ~hit
    return keep


def place(K):
    rng = np.random.default_rng(L.SEED + 410)
    obs = obstacles()
    stats = {}
    W = L.TERRAIN_HALF - 60
    # ---------------- деревья
    N = 60000
    x = rng.uniform(-W, W, N); y = rng.uniform(-W, W, N)
    dq = (np.abs(x) ** 6 + np.abs(y) ** 6) ** (1 / 6)
    z = H(x, y); sl = mask('slope', x, y)
    clump = smoothstep(-0.15, 0.35, L.fbm(x, y, scale=45, octaves=3, seed=411))
    zones = {k: mask(k, x, y) for k in ('meadows', 'grove', 'wildwood', 'highlands', 'mesa', 'hamlet', 'massif', 'ring', 'riverbank', 'shore')}
    dr, _ = L.polyline_nearest(x, y, L.RIVER)
    near_water = np.maximum(smoothstep(30, 6, dr), smoothstep(1.35, 1.0, L.ellipse_e(x, y, L.ZONES['lake'])) * (z > 0.6))
    # плотность деревьев на 1 м² по видам
    dens = {
        'Tree_EmberOak': zones['grove'] * 0.016 * (0.3 + 0.7 * clump),
        'Tree_GoldBirch': zones['meadows'] * 0.005 * (0.25 + clump) + zones['mesa'] * 0.0008 * clump,
        'Tree_TealPine': (zones['wildwood'] * 0.012 + zones['highlands'] * 0.0035 * (0.3 + clump)
                          + zones['ring'] * 0.008 * (z < 205) + zones['massif'] * 0.004 * clump) * (0.4 + 0.6 * clump),
        'Tree_GreenOak': np.clip(1 - zones['meadows'] - zones['grove'] - zones['wildwood'] - zones['ring'] - zones['massif'] - zones['highlands'] - zones['mesa'], 0, 1)
                         * 0.005 * clump,
        'Tree_Willow': near_water * 0.004 * (1 - zones['ring']),
        'Tree_Lumen': (zones['wildwood'] * 0.0012 + zones['grove'] * 0.0006),
    }
    crown = {'Tree_EmberOak': 5.5, 'Tree_GreenOak': 5.5, 'Tree_GoldBirch': 3.0, 'Tree_TealPine': 3.6, 'Tree_Willow': 5.0, 'Tree_Lumen': 3.5}
    hgt = {'Tree_EmberOak': 15, 'Tree_GreenOak': 15, 'Tree_GoldBirch': 12, 'Tree_TealPine': 18, 'Tree_Willow': 10, 'Tree_Lumen': 11}
    area = (2 * W) ** 2 / N
    allowed = base_mask(x, y, 2.5, 3.0) & (sl < 1.35) & (dq < 445) & (z < 205)
    dens['Tree_TealPine'] = dens['Tree_TealPine'] * np.where(sl > 1.0, 0.7, 1.0)
    for kk in dens:
        if kk != 'Tree_TealPine': dens[kk] = dens[kk] * (sl < 0.75)
    for (ax, ay, r, nm) in L.ARENAS: allowed &= np.hypot(x - ax, y - ay) > r + 2.0
    allowed &= np.hypot(x - L.LANDMARK_ARCH[0], y - L.LANDMARK_ARCH[1]) > 36
    allowed &= np.hypot(x - L.GATE_STRUCT[0], y - L.GATE_STRUCT[1]) > 30
    tx, ty = L.cave_to_world(L.CAVE_LEN + 9, 0); allowed &= np.hypot(x - tx, y - ty) > 26
    allowed &= L.ellipse_e(x, y, L.ZONES['hamlet']) > 0.75
    kinds = list(dens); D = np.stack([dens[k] for k in kinds], 1) * area
    tot = D.sum(1); pick_p = rng.random(N)
    sel = allowed & (pick_p < tot)
    choice = np.array([rng.choice(len(kinds), p=D[i] / D[i].sum()) if sel[i] else -1 for i in range(N)])
    idx = np.where(sel)[0]
    idx = idx[obstacle_free(x[idx], y[idx], obs, 2.0)]
    rad = np.array([crown[kinds[choice[i]]] * 0.9 for i in idx])
    keep = idx[poisson(np.column_stack([x[idx], y[idx]]), rad, rng.random(len(idx)))]
    tree_pts = []
    for k, kind in enumerate(kinds):
        ii = keep[choice[keep] == k]
        if not len(ii): continue
        s = rng.uniform(0.8, 1.25, len(ii))
        P = np.column_stack([x[ii], y[ii], [ground_min(x[i], y[i], 0.8) - 0.1 for i in ii]])
        ok = clear_sight(P, hgt[kind] * s, crown[kind] * s)
        P, s = P[ok], s[ok]
        nk = len(K[kind])
        rot = np.column_stack([rng.uniform(-0.05, 0.05, len(P)), rng.uniform(-0.05, 0.05, len(P)), rng.uniform(0, 6.28, len(P))])
        scatter(f'Veg_{kind}', kind, P, rng.integers(0, nk, len(P)), rot, np.column_stack([s, s, s * rng.uniform(0.9, 1.1, len(P))]))
        stats[kind] = len(P)
        for p, sc in zip(P, s): tree_pts.append((p[0], p[1], p[2], sc, crown[kind] * sc, kind))
    tree_xy = np.array([(t[0], t[1]) for t in tree_pts])
    tree_r = np.array([t[4] for t in tree_pts])
    # коллизии стволов (в игровой зоне): одна сетка шестигранных призм
    bm = bmesh.new()
    for (tx_, ty_, tz_, sc, cr, kind) in tree_pts:
        if max(abs(tx_), abs(ty_)) > L.PLAY_HALF + 5: continue
        add_cyl(bm, (tx_, ty_, tz_ - 0.3), 0.6 * sc, 0.5 * sc, 4.0, 6, 0)
    c = bm_to_obj(bm, 'Veg_TreeTrunks_COL', '70_Collision'); c.hide_render = True; c.display_type = 'WIRE'

    # ---------------- подлесок: кусты, папоротники, брёвна, грибы
    def under(kind, n_try, dens_fn, pad_path, pad_water, rr, sc_rng, near_trees=0.0, extra_ok=None, zfix=None):
        x = rng.uniform(-L.PLAY_HALF - 40, L.PLAY_HALF + 40, n_try); y = rng.uniform(-L.PLAY_HALF - 40, L.PLAY_HALF + 40, n_try)
        ok = base_mask(x, y, pad_path, pad_water) & (mask('slope', x, y) < 0.8) & (H(x, y) < 180)
        for (ax, ay, r, nm) in L.ARENAS: ok &= np.hypot(x - ax, y - ay) > r + 0.5
        ok &= np.hypot(x - L.LANDMARK_ARCH[0], y - L.LANDMARK_ARCH[1]) > 30
        if extra_ok is not None: ok &= extra_ok(x, y)
        d = dens_fn(x, y)
        if near_trees and len(tree_xy):
            dt, _ = cKDTree(tree_xy).query(np.column_stack([x, y]))
            d = d * (1 + near_trees * smoothstep(9, 3, dt))
        ok &= rng.random(n_try) < d
        x, y = x[ok], y[ok]
        ok = obstacle_free(x, y, obs, 0.6)
        if len(tree_xy):
            dt, _ = cKDTree(tree_xy).query(np.column_stack([x, y])); ok &= dt > 1.2
        x, y = x[ok], y[ok]
        k = poisson(np.column_stack([x, y]), np.full(len(x), rr), rng.random(len(x)))
        x, y = x[k], y[k]
        s = rng.uniform(*sc_rng, len(x))
        z = H(x, y) - 0.05 if zfix is None else zfix(x, y)
        rot = np.column_stack([np.zeros(len(x)), np.zeros(len(x)), rng.uniform(0, 6.28, len(x))])
        if len(x):
            scatter(f'Veg_{kind}', kind, np.column_stack([x, y, z]), rng.integers(0, len(K[kind]), len(x)), rot, np.column_stack([s, s, s]))
        stats[kind] = len(x)

    M_ = lambda nm: (lambda x, y: mask(nm, x, y))
    under('Bush_Ember', 9000, lambda x, y: mask('grove', x, y) * 0.9, 1.2, 1.5, 2.6, (0.8, 1.4), 1.5)
    under('Bush_Gold', 9000, lambda x, y: mask('meadows', x, y) * 0.35 * smoothstep(-0.2, 0.3, L.fbm(x, y, scale=35, seed=412)), 1.2, 1.5, 2.6, (0.8, 1.3), 1.0)
    under('Bush_Green', 12000, lambda x, y: np.clip(0.25 + 0.5 * mask('wildwood', x, y) + 0.3 * mask('highlands', x, y)
                                                    - mask('meadows', x, y) - mask('grove', x, y) - mask('mesa', x, y), 0, 1) * 0.5, 1.2, 1.5, 2.6, (0.8, 1.5), 1.5)
    under('Bush_Berry', 3000, lambda x, y: mask('wildwood', x, y) * 0.5, 1.2, 1.5, 3.0, (0.8, 1.2), 1.0)
    under('Fern', 9000, lambda x, y: mask('wildwood', x, y) * 0.9 + mask('grove', x, y) * 0.2, 0.8, 1.0, 1.6, (0.8, 1.3), 2.0)
    under('Log', 600, lambda x, y: (mask('wildwood', x, y) + mask('grove', x, y)) * 0.5, 2.0, 2.0, 8.0, (0.9, 1.2), 0.5,
          zfix=lambda x, y: np.array([ground_min(a, b, 2.5) - 0.1 for a, b in zip(x, y)]))
    under('Mushroom_Red', 2500, lambda x, y: mask('wildwood', x, y) * 0.5 + mask('grove', x, y) * 0.2, 0.6, 1.0, 2.0, (0.8, 1.4), 3.0)
    under('Mushroom_Glow', 2000, lambda x, y: mask('wildwood', x, y) * 0.35, 0.6, 1.0, 2.5, (0.8, 1.3), 3.0)
    under('Reed', 6000, lambda x, y: np.maximum(smoothstep(L.RIVER[:, 3].max() + 4, 4, L.polyline_nearest(x, y, L.RIVER)[0]),
                                                 smoothstep(1.2, 1.0, L.ellipse_e(x, y, L.ZONES['lake']))) * 0.9,
          0.5, -1.0, 1.4, (0.8, 1.3), zfix=lambda x, y: np.maximum(H(x, y), -0.3) - 0.05,
          extra_ok=lambda x, y: (H(x, y) > -0.6) & (H(x, y) < np.minimum(np.interp(L.polyline_nearest(x, y, L.RIVER)[1], L.polyline_arclen(L.RIVER), L.RIVER[:, 2]),
                                                                         np.where(L.ellipse_e(x, y, L.ZONES['lake']) < 1.25, L.LAKE_LEVEL, 1e9)) + 1.3))   # камыш — только у кромки воды

    # ---------------- трава и цветы (только в игровой зоне, гуще у троп — «читается» маршрут)
    n_try = 260000
    x = rng.uniform(-L.PLAY_HALF, L.PLAY_HALF, n_try); y = rng.uniform(-L.PLAY_HALF, L.PLAY_HALF, n_try)
    ok = base_mask(x, y, 0.15, 0.3) & (mask('slope', x, y) < 0.85) & (H(x, y) < 150)
    ok &= np.hypot(x - L.ARENAS[3][0], y - L.ARENAS[3][1]) > L.ARENAS[3][2] - 0.5        # мощёная арена
    rockm = smoothstep(0.62, 1.05, mask('slope', x, y)); ok &= rockm < 0.3
    dpath = np.min([L.polyline_nearest(x, y, p)[0] - w / 2 for _, p, w in L.PATHS], 0)
    d = 0.32 + 0.45 * smoothstep(12, 1, dpath)
    d *= 0.55 + 0.45 * smoothstep(-0.3, 0.3, L.fbm(x, y, scale=18, octaves=3, seed=413))
    d *= 1 - 0.75 * mask('mesa', x, y) - 0.5 * np.clip(mask('massif', x, y) + mask('ring', x, y), 0, 1)
    ok &= rng.random(n_try) < d
    x, y = x[ok], y[ok]
    ok = obstacle_free(x, y, obs, 0.0); x, y = x[ok], y[ok]
    zw = {'Grass_Gold': mask('meadows', x, y), 'Grass_Rust': mask('grove', x, y), 'Grass_Forest': np.maximum(mask('wildwood', x, y), mask('highlands', x, y) * 0.6)}
    zw['Grass_Green'] = np.clip(1 - zw['Grass_Gold'] - zw['Grass_Rust'] - zw['Grass_Forest'], 0.05, 1)
    kinds = list(zw); Wm = np.stack([zw[k] for k in kinds], 1); Wm /= Wm.sum(1, keepdims=True)
    r = rng.random(len(x)); ch = (r[:, None] > np.cumsum(Wm, 1)).sum(1)
    flower = rng.random(len(x)) < 0.07 * (1 + 2 * mask('meadows', x, y) + mask('hamlet', x, y))
    for k, kind in enumerate(kinds + ['Flower_Mix']):
        m = flower if kind == 'Flower_Mix' else (~flower & (ch == k))
        xx, yy = x[m], y[m]
        if not len(xx): continue
        s = rng.uniform(0.75, 1.2, len(xx))
        rot = np.column_stack([rng.uniform(-0.12, 0.12, len(xx)), rng.uniform(-0.12, 0.12, len(xx)), rng.uniform(0, 6.28, len(xx))])
        scatter(f'Veg_{kind}', kind, np.column_stack([xx, yy, H(xx, yy) - 0.02]), rng.integers(0, len(K[kind]), len(xx)), rot,
                np.column_stack([s, s, s * rng.uniform(0.85, 1.25, len(xx))]))
        stats[kind] = len(xx)
    return stats, tree_pts


def build(mats):
    coll('Kit_Vegetation_Source')
    K = kits()
    stats, trees = place(K)
    print('vegetation:', stats)
    return stats
