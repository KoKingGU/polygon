"""Этап 3: общие утилиты — рельеф, bmesh-примитивы, материалы, инстансы, коллизии."""
import os, sys, math, numpy as np
import bpy, bmesh
from mathutils import Vector, Matrix, Euler
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import layout as L
from terrain import bilinear

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
T = np.load(os.path.join(ROOT, 'data', 'terrain_stage2b.npz'))
HT, XS = T['H'].astype(np.float64), T['xs']
RNG = np.random.default_rng(L.SEED + 300)


def H(x, y):
    return bilinear(HT, XS, np.asarray(x, float), np.asarray(y, float))


def h1(x, y):
    return float(H(np.array([x]), np.array([y]))[0])


def ground_min(x, y, r, n=12):
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return float(min(h1(x, y), H(x + r * np.cos(a), y + r * np.sin(a)).min()))


def grad(x, y, e=1.5):
    gx = (H(x + e, y) - H(x - e, y)) / (2 * e); gy = (H(x, y + e) - H(x, y - e)) / (2 * e)
    return gx, gy


def coll(name, parent=None):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        (bpy.data.collections[parent].children if parent else bpy.context.scene.collection.children).link(c)
    return c


def link(ob, cname):
    for c in list(ob.users_collection): c.objects.unlink(ob)
    coll(cname).objects.link(ob)
    return ob


def hexc(h, a=1.0):
    h = h.lstrip('#'); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c] + [a]


# ------------------------------------------------------------------ материалы (стилизованные, процедурные)
_MATS = {}


def material(name, color, rough=0.8, metal=0.0, emit=None, emit_str=0.0, noise=0.12, top=None, top_amt=0.0, scale=0.6):
    """Цвет + шумовая вариация; top — цвет «мха/травы» сверху (по нормали)."""
    if name in _MATS: return _MATS[name]
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial'); b = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(b.outputs[0], out.inputs[0])
    b.inputs['Roughness'].default_value = rough; b.inputs['Metallic'].default_value = metal
    if emit:
        b.inputs['Emission Color'].default_value = hexc(emit); b.inputs['Emission Strength'].default_value = emit_str
    # шум в мировых координатах: не растягивается на неравномерно масштабированных инстансах
    tc = nt.nodes.new('ShaderNodeNewGeometry')
    n = nt.nodes.new('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = scale; n.inputs['Detail'].default_value = 5
    nt.links.new(tc.outputs['Position'], n.inputs['Vector'])
    mr = nt.nodes.new('ShaderNodeMapRange'); mr.inputs['To Min'].default_value = 1 - noise; mr.inputs['To Max'].default_value = 1 + noise
    nt.links.new(n.outputs['Fac'], mr.inputs['Value'])
    mul = nt.nodes.new('ShaderNodeMix'); mul.data_type = 'RGBA'; mul.blend_type = 'MULTIPLY'; mul.inputs['Factor'].default_value = 1
    mul.inputs['A'].default_value = hexc(color); nt.links.new(mr.outputs['Result'], mul.inputs['B'])
    src = mul.outputs['Result']
    if top:
        g = nt.nodes.new('ShaderNodeNewGeometry'); sep = nt.nodes.new('ShaderNodeSeparateXYZ')
        nt.links.new(g.outputs['Normal'], sep.inputs['Vector'])
        n2 = nt.nodes.new('ShaderNodeTexNoise'); n2.inputs['Scale'].default_value = 0.35
        nt.links.new(tc.outputs['Position'], n2.inputs['Vector'])
        add = nt.nodes.new('ShaderNodeMath'); add.operation = 'ADD'
        nt.links.new(sep.outputs['Z'], add.inputs[0]); nt.links.new(n2.outputs['Fac'], add.inputs[1])
        mr2 = nt.nodes.new('ShaderNodeMapRange')
        mr2.inputs['From Min'].default_value = 1.05 + (1 - top_amt) * 0.4; mr2.inputs['From Max'].default_value = 1.25 + (1 - top_amt) * 0.4
        nt.links.new(add.outputs[0], mr2.inputs['Value'])
        mx = nt.nodes.new('ShaderNodeMix'); mx.data_type = 'RGBA'
        nt.links.new(mr2.outputs['Result'], mx.inputs['Factor']); nt.links.new(src, mx.inputs['A'])
        mx.inputs['B'].default_value = hexc(top); src = mx.outputs['Result']
    nt.links.new(src, b.inputs['Base Color'])
    _MATS[name] = m
    return m


def M():
    return dict(
        rock=material('M_Rock_Stylized', '#9a8c7c', 0.85, noise=0.18, top='#7d8f3a', top_amt=0.6, scale=0.12),
        rock_red=material('M_Rock_Rust', '#9c6a52', 0.85, noise=0.18, top='#c46a2a', top_amt=0.5, scale=0.12),
        rock_cave=material('M_Rock_Cave', '#7a8390', 0.4, noise=0.22, scale=0.5),
        temple=material('M_Stone_Temple', '#ddd3bd', 0.75, noise=0.08, top='#9aa64a', top_amt=0.25, scale=0.8),
        temple_dark=material('M_Stone_TempleDark', '#b9ae98', 0.8, noise=0.1),
        rune=material('M_Rune_Glow', '#9ff7e2', 0.4, emit='#4df0c8', emit_str=6.0, noise=0.0),
        bronze=material('M_Bronze_Verdigris', '#5f9c86', 0.35, metal=0.8, noise=0.2, scale=2.0),
        plaster=material('M_Plaster', '#efe2c4', 0.9, noise=0.06),
        timber=material('M_Timber', '#5e3d24', 0.8, noise=0.15, scale=3.0),
        roof=material('M_Roof_Terracotta', '#b8502e', 0.75, noise=0.12, scale=1.5),
        roof2=material('M_Roof_Slate', '#4f6b86', 0.7, noise=0.1, scale=1.5),
        plinth=material('M_Stone_Plinth', '#8f877b', 0.85, noise=0.15),
        wood_door=material('M_Wood_Door', '#7a4a26', 0.8, noise=0.1),
        tree_bark=material('M_GiantTree_Bark', '#5b4a3c', 0.9, noise=0.15),
        tree_leaf=material('M_GiantTree_Leaves', '#4fc99d', 0.8, emit='#7af2c4', emit_str=0.6, noise=0.2, scale=0.02),
        banner=material('M_Banner_Teal', '#1f8f87', 0.8, noise=0.05),
    )


# ------------------------------------------------------------------ сетки
def bm_to_obj(bm, name, cname, mats=(), loc=(0, 0, 0), rot=(0, 0, 0)):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for m in mats: me.materials.append(m)
    ob = bpy.data.objects.new(name, me); ob.location = loc; ob.rotation_euler = rot
    coll(cname).objects.link(ob)
    return ob


def add_box(bm, center, size, rot_z=0.0, mat=0, taper=1.0, rot=None):
    """Коробка (опционально сужается кверху) в bmesh."""
    sx, sy, sz = size
    pts = []
    for z in (-0.5, 0.5):
        k = taper if z > 0 else 1.0
        for x, y in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)):
            pts.append(Vector((x * sx * k, y * sy * k, z * sz)))
    R = (rot if isinstance(rot, Matrix) else rot.to_matrix()) if rot is not None else Matrix.Rotation(rot_z, 3, 'Z')
    vs = [bm.verts.new(R @ p + Vector(center)) for p in pts]
    faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    out = []
    for f in faces:
        fc = bm.faces.new([vs[i] for i in f]); fc.material_index = mat; out.append(fc)
    return out


def add_cyl(bm, center, r_bot, r_top, h, seg=8, mat=0, cap=True, rot=None):
    c = Vector(center); R = (rot if isinstance(rot, Matrix) else rot.to_matrix()) if rot is not None else Matrix.Identity(3)
    bot, top = [], []
    for k in range(seg):
        a = 2 * math.pi * k / seg
        bot.append(bm.verts.new(c + R @ Vector((r_bot * math.cos(a), r_bot * math.sin(a), 0))))
        top.append(bm.verts.new(c + R @ Vector((r_top * math.cos(a), r_top * math.sin(a), h))))
    for k in range(seg):
        f = bm.faces.new([bot[k], bot[(k + 1) % seg], top[(k + 1) % seg], top[k]]); f.material_index = mat
    if cap:
        f = bm.faces.new(list(reversed(bot))); f.material_index = mat
        if r_top > 1e-3:
            f = bm.faces.new(top); f.material_index = mat
    return bot, top


def rock_hull(bm, n_pts, size, rng, jitter=0.25, flat_bottom=True):
    """Гранёный камень: выпуклая оболочка случайных точек в эллипсоиде (стилизованно, low-poly)."""
    sx, sy, sz = size
    u = rng.normal(size=(n_pts, 3)); u /= np.linalg.norm(u, axis=1, keepdims=True)
    r = rng.uniform(0.7, 1.0, (n_pts, 1)) ** 0.3
    p = u * r * np.array([sx, sy, sz]) / 2
    p += rng.normal(scale=jitter, size=p.shape) * np.array([sx, sy, sz]) * 0.08
    if flat_bottom:
        p[:, 2] = np.maximum(p[:, 2], -sz * 0.35)
    vs = [bm.verts.new(Vector(q)) for q in p]
    res = bmesh.ops.convex_hull(bm, input=vs)
    drop = {v for v in res.get('geom_interior', []) + res.get('geom_unused', []) if isinstance(v, bmesh.types.BMVert) and v.is_valid}
    if drop: bmesh.ops.delete(bm, geom=list(drop), context='VERTS')
    return bm


def collision_box(name, ob=None, center=None, size=None, rot_z=0.0):
    """Простая коллизия-коробка (скрыта в рендере)."""
    bm = bmesh.new()
    if ob is not None:
        bb = [ob.matrix_world @ Vector(c) for c in ob.bound_box]
        mn = Vector((min(v.x for v in bb), min(v.y for v in bb), min(v.z for v in bb)))
        mx = Vector((max(v.x for v in bb), max(v.y for v in bb), max(v.z for v in bb)))
        add_box(bm, (mn + mx) / 2, mx - mn)
    else:
        add_box(bm, center, size, rot_z)
    c = bm_to_obj(bm, name + '_COL', '70_Collision')
    c.display_type = 'WIRE'; c.hide_render = True
    return c


def hull_collision(src_mesh, name):
    """Выпуклая оболочка меша, упрощённая — для камней (одна на тип, инстансы её разделяют)."""
    bm = bmesh.new(); bm.from_mesh(src_mesh)
    res = bmesh.ops.convex_hull(bm, input=bm.verts[:])
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    dm_ob = bpy.data.objects.new('_tmp', me); bpy.context.scene.collection.objects.link(dm_ob)
    mod = dm_ob.modifiers.new('d', 'DECIMATE'); mod.ratio = 0.25
    bpy.context.view_layer.objects.active = dm_ob
    dg = bpy.context.evaluated_depsgraph_get(); ev = dm_ob.evaluated_get(dg)
    me2 = bpy.data.meshes.new_from_object(ev); me2.name = name
    bpy.data.objects.remove(dm_ob); bpy.data.meshes.remove(me)
    return me2


def instance(mesh, name, cname, loc, rot, scale, col_mesh=None):
    ob = bpy.data.objects.new(name, mesh); ob.location = loc; ob.rotation_euler = rot; ob.scale = scale
    coll(cname).objects.link(ob)
    if col_mesh is not None:
        c = bpy.data.objects.new(name + '_COL', col_mesh); c.location = loc; c.rotation_euler = rot; c.scale = scale
        c.display_type = 'WIRE'; c.hide_render = True; coll('70_Collision').objects.link(c)
    return ob


def remove_objects(prefixes):
    for ob in list(bpy.data.objects):
        if ob.name.startswith(tuple(prefixes)):
            bpy.data.objects.remove(ob, do_unlink=True)


def poly_tris(ob):
    return sum(len(p.vertices) - 2 for p in ob.data.polygons) if ob.type == 'MESH' else 0
