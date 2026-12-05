"""Этап 2: сборка сцены Blender из data/*.npz -> blender/ember_vale_stage2.blend
Запуск: python build_blend.py   (модуль bpy 5.x)  или  blender -b -P build_blend.py
"""
import os, sys, math, numpy as np
import bpy, bmesh
from mathutils import Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import layout as L
from layout import smoothstep, fbm
from terrain import bilinear

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
DATA = os.path.join(ROOT, 'data')
OUT = os.path.join(ROOT, 'blender', 'ember_vale_stage2.blend')

COLL = ['00_Terrain', '01_Cave', '10_Landmarks', '20_Architecture', '30_Rocks', '40_Vegetation',
        '50_Props', '60_Water', '70_Collision', '80_Gameplay_Markers', '90_Lighting', '99_Scale_Reference']


# ------------------------------------------------------------------ утилиты
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    for n in COLL:
        c = bpy.data.collections.new(n); sc.collection.children.link(c)
    return sc


def coll(name):
    return bpy.data.collections[name]


def mesh_obj(name, verts, faces, collection, mat=None, smooth=False):
    verts = np.asarray(verts, np.float32); faces = np.asarray(faces, np.int32)
    me = bpy.data.meshes.new(name)
    k = faces.shape[1]
    me.vertices.add(len(verts)); me.vertices.foreach_set('co', verts.ravel())
    me.loops.add(faces.size); me.loops.foreach_set('vertex_index', faces.ravel())
    me.polygons.add(len(faces)); me.polygons.foreach_set('loop_start', np.arange(0, faces.size, k, dtype=np.int32))
    me.update(calc_edges=True); me.validate()
    if smooth:
        me.polygons.foreach_set('use_smooth', np.ones(len(faces), bool))
    ob = bpy.data.objects.new(name, me)
    coll(collection).objects.link(ob)
    if mat: me.materials.append(mat)
    return ob


def set_vcol(ob, rgb_srgb):
    me = ob.data
    a = me.color_attributes.new('Col', 'BYTE_COLOR', 'POINT')
    rgba = np.concatenate([rgb_srgb, np.ones((len(rgb_srgb), 1))], 1).astype(np.float32)
    try:
        a.data.foreach_set('color_srgb', rgba.ravel())
    except Exception:
        a.data.foreach_set('color', (rgba ** 2.2).ravel())


def hexc(h, a=1.0):
    h = h.lstrip('#'); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c] + [a]


def mat(name, color='#888888', rough=0.8, metal=0.0, emit=None, emit_str=0.0, vcol=False, noise_var=0.0, normal_mix=None):
    m = bpy.data.materials.new(name)
    if not m.node_tree: m.use_nodes = True
    nt = m.node_tree; b = nt.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = hexc(color)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    if emit:
        b.inputs['Emission Color'].default_value = hexc(emit); b.inputs['Emission Strength'].default_value = emit_str
    src = None
    if vcol:
        a = nt.nodes.new('ShaderNodeVertexColor'); a.layer_name = 'Col'; src = a.outputs['Color']
    if noise_var > 0:
        tc = nt.nodes.new('ShaderNodeTexCoord')
        n = nt.nodes.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = 0.25; n.inputs['Detail'].default_value = 6
        nt.links.new(tc.outputs['Object'], n.inputs['Vector'])
        mr = nt.nodes.new('ShaderNodeMapRange')
        mr.inputs['To Min'].default_value = 1 - noise_var; mr.inputs['To Max'].default_value = 1 + noise_var
        nt.links.new(n.outputs['Fac'], mr.inputs['Value'])
        mul = nt.nodes.new('ShaderNodeMix'); mul.data_type = 'RGBA'; mul.blend_type = 'MULTIPLY'
        mul.inputs['Factor'].default_value = 1.0
        if src is None:
            mul.inputs['A'].default_value = hexc(color)
        else:
            nt.links.new(src, mul.inputs['A'])
        nt.links.new(mr.outputs['Result'], mul.inputs['B'])
        src = mul.outputs['Result']
    if normal_mix:  # (цвет «пола», порог) — плоские участки другим цветом
        fcol, lo, hi = normal_mix
        g = nt.nodes.new('ShaderNodeNewGeometry'); sep = nt.nodes.new('ShaderNodeSeparateXYZ')
        nt.links.new(g.outputs['Normal'], sep.inputs['Vector'])
        mr = nt.nodes.new('ShaderNodeMapRange'); mr.inputs['From Min'].default_value = lo; mr.inputs['From Max'].default_value = hi
        nt.links.new(sep.outputs['Z'], mr.inputs['Value'])
        mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'
        nt.links.new(mr.outputs['Result'], mx.inputs['Factor'])
        if src is None: mx.inputs['A'].default_value = hexc(color)
        else: nt.links.new(src, mx.inputs['A'])
        mx.inputs['B'].default_value = hexc(fcol)
        src = mx.outputs['Result']
    if src is not None:
        nt.links.new(src, b.inputs['Base Color'])
    return m


# ------------------------------------------------------------------ рельеф
def terrain_colors(T, H):
    m = {k[2:]: T[k] for k in T.files if k.startswith('m_')}
    c = np.zeros(H.shape + (3,)); c[:] = (0.47, 0.55, 0.22)       # тёплая трава
    def lay(col, w):
        nonlocal c; w = np.clip(w, 0, 1)[..., None]; c = c * (1 - w) + np.array(col) * w
    lay((0.86, 0.50, 0.16), m['meadows'])
    lay((0.66, 0.27, 0.15), m['grove'])
    lay((0.24, 0.36, 0.16), m['wildwood'])
    lay((0.50, 0.50, 0.36), m['highlands'] * 0.8)
    lay((0.82, 0.70, 0.44), m['mesa'])
    lay((0.62, 0.58, 0.30), m['hamlet'] * 0.7)
    lay((0.46, 0.43, 0.40), np.maximum(m['massif'], m['ring']) * 0.9)
    lay((0.56, 0.50, 0.44), smoothstep(0.75, 1.3, m['slope']))     # скалы
    lay((0.80, 0.72, 0.52), m['riverbank'] * 0.85)
    lay((0.80, 0.72, 0.52), m['shore'])
    lay((0.36, 0.40, 0.30), (H < -0.5).astype(float))
    lay((0.74, 0.60, 0.40), m['path'])
    lay((0.94, 0.95, 0.98), smoothstep(215, 250, H) * smoothstep(1.6, 0.9, m['slope']))
    return c


def build_terrain(T):
    xs, H = T['xs'], T['H'].astype(np.float64); hole = T['hole']
    n = len(xs)
    X, Y = np.meshgrid(xs, xs)
    verts = np.column_stack([X.ravel(), Y.ravel(), H.ravel()])
    j, i = np.meshgrid(np.arange(n - 1), np.arange(n - 1), indexing='ij')
    a = j * n + i
    quads = np.stack([a, a + 1, a + n + 1, a + n], -1)[~hole]
    ob = mesh_obj('Terrain_Main', verts, quads, '00_Terrain', MAT['terrain'])
    set_vcol(ob, terrain_colors(T, H).reshape(-1, 3))
    return ob


def build_far_ring():
    na, nr = 240, 16
    ang = np.linspace(0, 2 * np.pi, na, endpoint=False)
    rad = np.linspace(560, 1900, nr)
    A, R = np.meshgrid(ang, rad)
    X, Y = R * np.cos(A), R * np.sin(A)
    prof = np.sin(np.clip((R - 560) / 1340, 0, 1) * np.pi) ** 0.7
    ridge = fbm(np.cos(A) * 6, np.sin(A) * 6, R / 400.0, scale=1.2, octaves=5, seed=91, ridged=True)
    Z = 120 + prof * (180 + 260 * ridge)
    # северный сектор (за ним Древо-Исполин) ниже
    north = np.exp(-((A - np.pi / 2 - 0.06) / 0.22) ** 2)
    Z = Z * (1 - 0.55 * north)
    verts = np.column_stack([X.ravel(), Y.ravel(), Z.ravel()])
    faces = []
    for r in range(nr - 1):
        for k in range(na):
            a = r * na + k; b = r * na + (k + 1) % na
            faces.append([a, b, b + na, a + na])
    ob = mesh_obj('Terrain_FarRing_Backdrop', verts, faces, '00_Terrain', MAT['far'])
    col = np.where((Z.ravel() > 330)[:, None], [0.93, 0.95, 1.0], [0.42, 0.40, 0.46])
    set_vcol(ob, col)
    return ob


# ------------------------------------------------------------------ пещера, вода
def build_cave(C):
    ob = mesh_obj('Cave_Shell', C['verts'], C['faces'], '01_Cave', MAT['cave'], smooth=True)
    dm = ob.modifiers.new('Decimate', 'DECIMATE'); dm.ratio = 0.3
    bpy.context.view_layer.objects.active = ob; ob.select_set(True)
    bpy.ops.object.modifier_apply(modifier='Decimate')
    ob.select_set(False)
    mesh_obj('Cave_Stairs', C['stairs_v'], C['stairs_f'], '01_Cave', MAT['stairs'])
    mesh_obj('Water_CaveRiver', C['water_v'], C['water_f'], '60_Water', MAT['water'])
    # фонари: столбик + светящийся плафон + свет
    for k, (x, y, z) in enumerate(C['lanterns']):
        bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=0.07, depth=2.2, location=(x, y, z + 1.1))
        p = bpy.context.object; p.name = f'Prop_CaveLantern_{k + 1:02d}'; p.data.materials.append(MAT['wood'])
        move(p, '50_Props')
        bpy.ops.mesh.primitive_uv_sphere_add(segments=10, ring_count=6, radius=0.18, location=(x, y, z + 2.25))
        g = bpy.context.object; g.name = f'Prop_CaveLantern_{k + 1:02d}_Glow'; g.data.materials.append(MAT['glow'])
        move(g, '50_Props')
        light('Light_CaveLantern_%02d' % (k + 1), (x, y, z + 2.25), 'POINT', 300, '#ffb25a', 0.15)
    # рассеянный холодный свет от колодца и сводов (черновой; на этапе 5 — запекание)
    wx, wy = C['well']
    a = light('Light_LightWell_Beam', (float(wx), float(wy), 26.0), 'AREA', 20000, '#dfeeff')
    a.data.shape = 'DISK'; a.data.size = 8.0
    for k, (cu, cv) in enumerate([(10, 2), (35, 4), (65, -6), (95, -9)]):
        x, y = L.cave_to_world(cu, cv)
        light('Light_CaveFill_%02d' % (k + 1), (float(x), float(y), 16.0), 'POINT', 1500, '#8fb4d6', 4.0)
    for k, (x, y, z) in enumerate(C['lamps']):
        bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=0.09, depth=0.12, location=(x, y, z + 0.06))
        g = bpy.context.object; g.name = f'Prop_StairLamp_{k + 1:02d}'; g.data.materials.append(MAT['glow'])
        move(g, '50_Props')
        light('Light_StairLamp_%02d' % (k + 1), (x, y, z + 0.25), 'POINT', 60, '#ffbf6b', 0.05)


def ribbon(pts, halfw, z):
    pts = np.asarray(pts, float)
    left, right = [], []
    for i in range(len(pts)):
        a = pts[max(i - 1, 0)]; c = pts[min(i + 1, len(pts) - 1)]
        t = (c - a)[:2]; t /= np.linalg.norm(t); nrm = np.array([-t[1], t[0]])
        hw = halfw[i] if np.ndim(halfw) else halfw
        left.append([*(pts[i, :2] + nrm * hw), z[i]]); right.append([*(pts[i, :2] - nrm * hw), z[i]])
    n = len(pts)
    v = np.array(left + right)
    f = np.array([[i, n + i, n + i + 1, i + 1] for i in range(n - 1)])
    return v, f


def disc(cx, cy, z, rx, ry, seg=64):
    a = np.linspace(0, 2 * np.pi, seg, endpoint=False)
    v = np.column_stack([cx + rx * np.cos(a), cy + ry * np.sin(a), np.full(seg, z)])
    v = np.vstack([[cx, cy, z], v])
    f = np.array([[0, 1 + k, 1 + (k + 1) % seg] for k in range(seg)])
    return v, f


def build_water(T):
    rv = L.RIVER
    P, ss = L.resample(rv, 2.0)
    s_arc = L.polyline_arclen(rv)
    # водопад — отдельный объект
    sf0, sf1 = s_arc[2], s_arc[3]
    river_part = (ss <= sf0 + 0.01) | (ss >= sf1 - 0.01)
    up = P[ss <= sf0 + 0.01]; down = P[ss >= sf1 - 0.01]
    for nm, part in (('Water_River_Upper', up), ('Water_River', down)):
        hw = part[:, 3] + 2.5
        v, f = ribbon(part, hw, part[:, 2])
        mesh_obj(nm, v, f, '60_Water', MAT['water'])
    (x0, y0, z0), (x1, y1, z1) = L.WATERFALL
    fall = np.array([[x0, y0], [x1, y1]], float)
    t = (fall[1] - fall[0]) / np.linalg.norm(fall[1] - fall[0]); nrm = np.array([-t[1], t[0]]) * 7.0
    nz = 12
    vs = []
    for k in range(nz + 1):
        s = k / nz
        p = fall[0] + (fall[1] - fall[0]) * (s ** 1.8) + t * (1.0 + 2.5 * s)  # дуга падения, вынесена перед скалой
        zz = z0 + (z1 - z0) * s
        vs += [[*(p + nrm), zz], [*(p - nrm), zz]]
    f = [[2 * k, 2 * k + 1, 2 * k + 3, 2 * k + 2] for k in range(nz)]
    mesh_obj('Water_Waterfall', vs, f, '60_Water', MAT['fall'])
    v, f = disc(*L.FALLS_POOL[:2], 12.0, L.FALLS_POOL[2] + 2.5, L.FALLS_POOL[2] + 2.5)
    mesh_obj('Water_FallsPool', v, f, '60_Water', MAT['water'])
    lz = L.ZONES['lake']
    v, f = disc(*lz['c'], L.LAKE_LEVEL, lz['r'][0] * 1.3, lz['r'][1] * 1.35, 96)
    mesh_obj('Water_Lake', v, f, '60_Water', MAT['water'])
    st = T['stream']
    v, f = ribbon(st[:, :2], 2.2, st[:, 2])
    mesh_obj('Water_SpringStream', v, f, '60_Water', MAT['water'])
    v, f = disc(L.SPRING_POND[0], L.SPRING_POND[1], float(T['pond']), L.SPRING_POND[2] + 1.5, L.SPRING_POND[2] + 1.5)
    mesh_obj('Water_SpringPond', v, f, '60_Water', MAT['water'])


# ------------------------------------------------------------------ черновые объекты (блок-аут)
def move(ob, cname):
    for c in ob.users_collection: c.objects.unlink(ob)
    coll(cname).objects.link(ob)


def box(name, cname, center, size, rot=0.0, material=None, base_z=None, sink=1.2):
    x, y, z = center; sx, sy, sz = size
    if base_z is not None:
        z = base_z - sink + (sz + sink) / 2; sz = sz + sink
    bpy.ops.mesh.primitive_cube_add(size=1, location=(x, y, z), rotation=(0, 0, rot))
    ob = bpy.context.object; ob.name = name; ob.scale = (sx, sy, sz)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if material: ob.data.materials.append(material)
    move(ob, cname); return ob


def ground(x, y, r=0.0):
    if r <= 0: return float(bilinear(HT, XS, np.array([x]), np.array([y]))[0])
    a = np.linspace(0, 2 * np.pi, 12)
    xx = np.concatenate([[x], x + r * np.cos(a)]); yy = np.concatenate([[y], y + r * np.sin(a)])
    return bilinear(HT, XS, xx, yy)


def house(name, x, y, rot, w=7, d=9, h=4.5):
    g = ground(x, y, max(w, d) * 0.6)
    base = float(np.median(g))
    b = box(name, '20_Architecture', (x, y, 0), (w, d, h), rot, MAT['plaster'], base_z=base, sink=float(base - g.min()) + 0.6)
    # двускатная крыша
    bm = bmesh.new()
    hw, hd, rh = w / 2 + 0.6, d / 2 + 0.6, 3.2
    v = [bm.verts.new(p) for p in [(-hw, -hd, 0), (hw, -hd, 0), (hw, hd, 0), (-hw, hd, 0), (0, -hd, rh), (0, hd, rh)]]
    for f in [(0, 1, 4), (2, 3, 5), (0, 4, 5, 3), (1, 2, 5, 4), (0, 3, 2, 1)]:
        bm.faces.new([v[i] for i in f])
    me = bpy.data.meshes.new(name + '_Roof'); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name + '_Roof', me); coll('20_Architecture').objects.link(ob)
    ob.location = (x, y, base + h); ob.rotation_euler = (0, 0, rot); me.materials.append(MAT['roof'])
    return b


def build_blockout():
    # Арка Звёздной Чаши на месе (ориентир)
    ax, ay, ah = L.LANDMARK_ARCH
    base = L.MESA_H
    span, pillar_h, r = 13.0, 25.0, 13.0
    for side, nm in ((-1, 'L'), (1, 'R')):
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=3.6, radius2=2.6, depth=pillar_h + 2)
        me = bpy.data.meshes.new(f'LM_StarBowlArch_Pillar_{nm}'); bm.to_mesh(me); bm.free()
        ob = bpy.data.objects.new(me.name, me); coll('10_Landmarks').objects.link(ob)
        ob.location = (ax + side * span, ay, base + pillar_h / 2 - 1); me.materials.append(MAT['landmark'])
    bm = bmesh.new()
    segs = 14
    for k in range(segs):
        a0 = math.pi * k / segs; a1 = math.pi * (k + 1) / segs
        am = 0.5 * (a0 + a1)
        cx, cz = -r * math.cos(am), r * math.sin(am)
        res = bmesh.ops.create_cube(bm, size=1)
        vv = res['verts']
        bmesh.ops.scale(bm, vec=(r * (a1 - a0) * 1.05, 4.2, 4.6), verts=vv)
        bmesh.ops.rotate(bm, verts=vv, cent=(0, 0, 0), matrix=__import__('mathutils').Matrix.Rotation(-(am - math.pi / 2), 3, 'Y'))
        bmesh.ops.translate(bm, vec=(cx, 0, cz), verts=vv)
    me = bpy.data.meshes.new('LM_StarBowlArch_Span'); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(me.name, me); coll('10_Landmarks').objects.link(ob)
    ob.location = (ax, ay, base + pillar_h); me.materials.append(MAT['landmark'])
    # Древо-Исполин — на этапе 3 (ориентир вдали с дымкой)

    # Хутор Медовый Брод
    homes = [(-17, -31, 0.25), (-13, -47, -0.3), (-36, -36, 0.5), (-42, -14, 0.1), (-14, -14, 1.25),
             (-44, -66, 0.2), (0, -56, 0.9)]
    for k, (x, y, r_) in enumerate(homes):
        house(f'Hamlet_House_{k + 1:02d}', x, y, r_)
    house('Hamlet_Mill', -48, -29, 1.45, w=8, d=10, h=6.5)
    g = ground(-53.5, -29.5)
    bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=3.4, depth=0.8, location=(-53.8, -29.5, g + 2.0), rotation=(0, math.pi / 2, 0.1))
    w_ = bpy.context.object; w_.name = 'Hamlet_Mill_Wheel'; w_.data.materials.append(MAT['wood']); move(w_, '20_Architecture')

    # Мост (дуга)
    (x0, y0), (x1, y1) = L.BRIDGE
    z0, z1 = ground(x0, y0), ground(x1, y1)
    n = 18; vs = []; fs = []
    d = np.array([x1 - x0, y1 - y0], float); d /= np.linalg.norm(d); nrm = np.array([-d[1], d[0]]) * 2.2
    for k in range(n + 1):
        s = k / n
        p = np.array([x0, y0]) + (np.array([x1, y1]) - np.array([x0, y0])) * s
        z = z0 + (z1 - z0) * s + 1.8 * math.sin(math.pi * s) + 0.05
        for sgn in (1, -1):
            vs += [[*(p + sgn * nrm), z], [*(p + sgn * nrm), z - 0.7]]
    for k in range(n):
        a = 4 * k; b = a + 4
        fs += [[a, a + 2, b + 2, b], [a + 1, b + 1, b + 3, a + 3], [a, b, b + 1, a + 1], [a + 2, a + 3, b + 3, b + 2]]
    fs += [[0, 1, 3, 2], [4 * n, 4 * n + 2, 4 * n + 3, 4 * n + 1]]
    mesh_obj('Bridge_Deck', vs, fs, '20_Architecture', MAT['wood'])

    # Перевальные ворота
    gx, gy = L.GATE
    for side, nm in ((-1, 'L'), (1, 'R')):
        x = gx + side * 9.0
        gz = float(ground(x, gy, 4).min())
        box(f'Gate_Tower_{nm}', '20_Architecture', (x, gy, 0), (7, 7, 17), 0, MAT['stone'], base_z=gz, sink=1.5)
        for k in range(3):
            xx = gx + side * (16 + k * 9)
            gz = float(ground(xx, gy, 3).min())
            box(f'Gate_Wall_{nm}_{k + 1}', '20_Architecture', (xx, gy, 0), (9.5, 3, 9), 0, MAT['stone'], base_z=gz, sink=2.0)
    box('Gate_Lintel', '20_Architecture', (gx, gy, ground(gx, gy) + 12.5), (12, 3.2, 2.5), 0, MAT['stone'])


def markers(C):
    def empty(name, loc, size=2.0, kind='PLAIN_AXES'):
        e = bpy.data.objects.new(name, None); e.empty_display_type = kind; e.empty_display_size = size
        e.location = loc; coll('80_Gameplay_Markers').objects.link(e); return e
    sx, sy = L.cave_to_world(*L.CAVE_START_SPOT)
    e = empty('Spawn_Player', (sx, sy, L.CAVE_FLOOR0), 1.0, 'SINGLE_ARROW')
    cu, cv, cr = L.CAVE_FIGHT0
    x, y = L.cave_to_world(cu, cv)
    e = empty('Arena_Fight0_CaveCritters', (x, y, np.interp(cu, L.HALL_FLOOR[:, 0], L.HALL_FLOOR[:, 1])), cr, 'CIRCLE')
    e['radius'] = cr
    for (x, y, r, nm) in L.ARENAS:
        e = empty('Arena_' + nm, (x, y, ground(x, y)), r, 'CIRCLE'); e['radius'] = r
    for (x, y, nm) in L.SECRETS:
        empty(nm, (x, y, ground(x, y)), 2.0, 'CUBE')
    x, y = L.cave_to_world(56, 50)
    empty('Secret_MushroomGrotto', (x, y, 7.5), 2.0, 'CUBE')
    empty('POI_Overlook', (*L.OVERLOOK, ground(*L.OVERLOOK)), 3.0, 'CONE')
    empty('Exit_PassGate', (*L.GATE, ground(*L.GATE)), 3.0, 'SINGLE_ARROW')


def light(name, loc, kind, energy, color, size=0.1):
    ld = bpy.data.lights.new(name, kind); ld.energy = energy; ld.color = hexc(color)[:3]
    if kind == 'POINT': ld.shadow_soft_size = size
    ob = bpy.data.objects.new(name, ld); ob.location = loc; coll('90_Lighting').objects.link(ob); return ob


def lighting(sc):
    sv = Vector((-0.45, -0.5, 0.75)).normalized()
    s = light('Light_Sun', (0, 0, 300), 'SUN', 4.2, '#ffe3b8')
    s.data.angle = math.radians(1.2)
    s.rotation_euler = sv.to_track_quat('Z', 'Y').to_euler()
    w = bpy.data.worlds.new('World_EmberVale'); sc.world = w; w.use_nodes = True
    nt = w.node_tree; bg = nt.nodes['Background']
    sky = nt.nodes.new('ShaderNodeTexSky')
    try:
        sky.sky_type = 'MULTIPLE_SCATTERING'
    except Exception:
        sky.sky_type = 'HOSEK_WILKIE'
    for attr, val in (('sun_elevation', math.asin(sv.z)), ('sun_rotation', math.atan2(sv.x, sv.y) % (2 * math.pi)),
                      ('sun_disc', False), ('air_density', 1.0), ('aerosol_density', 1.4)):
        if hasattr(sky, attr):
            try: setattr(sky, attr, val)
            except Exception: pass
    nt.links.new(sky.outputs['Color'], bg.inputs['Color'])
    bg.inputs['Strength'].default_value = 0.35


def scale_refs():
    # «манекен» 1.8 м — ставится скриптом рендера в кадр; здесь один эталон у спавна
    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.28, depth=1.25, location=(0, 0, 0.9))
    b = bpy.context.object; b.name = 'Ref_Human_1p8m'
    bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=0.16, location=(0, 0, 1.68))
    hd = bpy.context.object
    for o in (b, hd): o.data.materials.append(MAT['human'])
    bpy.ops.object.select_all(action='DESELECT'); hd.select_set(True); b.select_set(True)
    bpy.context.view_layer.objects.active = b; bpy.ops.object.join()
    b.location = (0, 0, 0)
    me = b.data
    for v in me.vertices: v.co.z += 0.0
    move(b, '99_Scale_Reference'); return b


def main():
    global HT, XS, MAT
    sc = reset()
    T = np.load(os.path.join(DATA, 'terrain_stage2b.npz'))
    C = np.load(os.path.join(DATA, 'cave_stage2.npz'))
    HT, XS = T['H'].astype(np.float64), T['xs']
    MAT = dict(
        terrain=mat('M_Terrain_Blockout', vcol=True, rough=0.92, noise_var=0.12),
        far=mat('M_Backdrop_Mountains', vcol=True, rough=0.95),
        cave=mat('M_CaveRock_Blockout', '#4b5059', rough=0.5, noise_var=0.25, normal_mix=('#7d7468', 0.55, 0.85)),
        stairs=mat('M_CaveStairs_Blockout', '#a39580', rough=0.8, noise_var=0.15),
        water=mat('M_Water_Blockout', '#123f47', rough=0.03),
        fall=mat('M_Waterfall_Blockout', '#d8f2ff', rough=0.3, emit='#bfe8ff', emit_str=0.3),
        glow=mat('M_LanternGlow', '#ffcf8a', emit='#ffb35c', emit_str=25),
        wood=mat('M_Wood_Blockout', '#6b4a2e', rough=0.85),
        plaster=mat('M_Plaster_Blockout', '#e3d6bd', rough=0.9),
        roof=mat('M_Roof_Blockout', '#a8452c', rough=0.8),
        stone=mat('M_Stone_Blockout', '#b8b0a2', rough=0.85),
        landmark=mat('M_Landmark_Blockout', '#e8e0cc', rough=0.75, emit='#7ff0d0', emit_str=0.0),
        tree_trunk=mat('M_GiantTree_Trunk_Proxy', '#5a4636', rough=0.9),
        tree_crown=mat('M_GiantTree_Crown_Proxy', '#4fc9a4', rough=0.9, emit='#79f2c8', emit_str=0.35),
        human=mat('M_Ref_Human', '#e8a33b', rough=0.5),
    )
    build_terrain(T); build_far_ring()
    build_cave(C); build_water(T)
    build_blockout(); markers(C); lighting(sc); scale_refs()
    # рендер по умолчанию
    sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'
    sc.view_settings.view_transform = 'AgX'
    try: sc.view_settings.look = 'AgX - Punchy'
    except Exception: pass
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=OUT, compress=True)
    tot = sum(len(o.data.polygons) for o in bpy.data.objects if o.type == 'MESH')
    print('saved', OUT, 'objects', len(bpy.data.objects), 'polys', tot)


if __name__ == '__main__':
    main()
