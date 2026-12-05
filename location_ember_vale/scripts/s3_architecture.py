"""Этап 3: хутор (дома с фахверком, мельница), каменный мост, перевальные ворота, стелы лугов."""
import math, numpy as np
import bpy, bmesh
from mathutils import Vector, Matrix, Euler
from s3_common import *
import layout as L

HOMES = [(-17, -31, 0.25, 7, 9, 4.2, 'roof'), (-13, -47, -0.3, 6.5, 8, 3.8, 'roof2'), (-39, -41, 0.1, 7.5, 10, 4.6, 'roof'),
         (-42, -14, 0.1, 6, 8, 4.0, 'roof'), (-14, -14, 1.25, 8, 11, 5.0, 'roof2'), (-44, -66, 0.2, 6, 7.5, 3.6, 'roof'),
         (0, -56, 0.9, 7, 9, 4.2, 'roof')]
MILL = (-48, -29, 1.45)
STELE_PTS = [(150, -222), (112, -208), (80, -168), (36, -128), (8, -95)]


def house(name, x, y, rot, w, d, h, roofkey, mats, rng):
    g = ground_min(x, y, max(w, d) * 0.6); top_g = h1(x, y)
    base = max(top_g, g) + 0.05
    plinth_h = 0.9 + (base - g)
    bm = bmesh.new()
    R = Matrix.Rotation(rot, 3, 'Z'); C = Vector((x, y, 0))
    P = lambda lx, ly, lz: C + R @ Vector((lx, ly, lz))
    # цоколь (заглублён до самой низкой точки + 0.5 м)
    add_box(bm, P(0, 0, base + 0.9 - plinth_h / 2 - 0.25), (w + 0.5, d + 0.5, plinth_h + 0.5), rot, 0)
    # стены
    add_box(bm, P(0, 0, base + 0.9 + h / 2), (w, d, h), rot, 1)
    # фахверк: угловые стойки, пояс, раскосы
    bh = 0.28
    for sx in (-1, 1):
        for sy in (-1, 1):
            add_box(bm, P(sx * (w / 2 + 0.02), sy * (d / 2 + 0.02), base + 0.9 + h / 2), (bh, bh, h), rot, 2)
    for zz in (base + 0.9 + 0.12, base + 0.9 + h * 0.55, base + 0.9 + h - 0.12):
        for sy in (-1, 1): add_box(bm, P(0, sy * (d / 2 + 0.03), zz), (w + 0.1, bh * 0.8, bh * 0.8), rot, 2)
        for sx in (-1, 1): add_box(bm, P(sx * (w / 2 + 0.03), 0, zz), (bh * 0.8, d + 0.1, bh * 0.8), rot, 2)
    for sy in (-1, 1):
        for k in (-1, 1):
            a = math.atan2(h * 0.45, w * 0.3) * k
            rr = Euler((0, a, rot), 'XYZ')
            add_box(bm, P(k * w * 0.22, sy * (d / 2 + 0.04), base + 0.9 + h * 0.27), (math.hypot(w * 0.3, h * 0.45), bh * 0.7, bh * 0.7), mat=2, rot=rr)
    # дверь и окна (тёмные вставки)
    add_box(bm, P(0, -(d / 2 + 0.06), base + 0.9 + 1.1), (1.3, 0.12, 2.2), rot, 4)
    for sx in (-1, 1):
        add_box(bm, P(sx * w * 0.3, -(d / 2 + 0.06), base + 0.9 + h * 0.62), (0.9, 0.12, 1.0), rot, 4)
        add_box(bm, P(sx * (w / 2 + 0.06), d * 0.15, base + 0.9 + h * 0.62), (0.12, 0.9, 1.0), rot, 4)
    # крыша: два ската со свесом, конёк
    rh = w * 0.62; ov = 0.7; zr = base + 0.9 + h
    slope = math.atan2(rh, w / 2)
    L_ = math.hypot(w / 2 + ov, rh + ov * math.tan(slope)) + 0.1
    for sx in (-1, 1):
        rr = Euler((0, sx * slope, rot), 'XYZ')
        cx = sx * (w / 2 + ov) / 2 - sx * 0.05
        add_box(bm, P(cx, 0, zr + rh / 2 - ov * math.tan(slope) / 2 + 0.15), (L_, d + 2 * ov, 0.35), mat=3, rot=rr)
    add_box(bm, P(0, 0, zr + rh + 0.15), (0.4, d + 2 * ov + 0.1, 0.4), rot, 2)
    # фронтоны
    for sy in (-1, 1):
        v = [bm.verts.new(P(-w / 2, sy * d / 2, zr)), bm.verts.new(P(w / 2, sy * d / 2, zr)), bm.verts.new(P(0, sy * d / 2, zr + rh))]
        f = bm.faces.new(v if sy > 0 else v[::-1]); f.material_index = 1
    # труба
    add_box(bm, P(w * 0.22, d * 0.25, zr + rh * 0.75), (0.8, 0.8, rh * 1.1), rot, 0)
    ob = bm_to_obj(bm, name, '20_Architecture', [mats['plinth'], mats['plaster'], mats['timber'], mats[roofkey], mats['wood_door']])
    collision_box(name, center=P(0, 0, base + 0.9 + h / 2 - 0.5), size=(w + 0.5, d + 0.5, h + 1.0 + plinth_h), rot_z=rot)
    return ob


def mill(mats):
    x, y, rot = MILL
    ob = house('Hamlet_Mill', x, y, rot, 8, 10, 6.5, 'roof', mats, None)
    # колесо — на стене, обращённой к реке
    R = Matrix.Rotation(rot, 3, 'Z')
    to_river = Vector((-1.0, 0.0, 0.0))
    axes = [(R @ Vector((1, 0, 0)), 8 / 2), (R @ Vector((-1, 0, 0)), 8 / 2), (R @ Vector((0, 1, 0)), 10 / 2), (R @ Vector((0, -1, 0)), 10 / 2)]
    A, half = max(axes, key=lambda t: t[0].dot(to_river))
    Up = Vector((0, 0, 1)); U = Up.cross(A).normalized()
    water = 3.2
    C = Vector((x, y, 0)) + A * (half + 0.9); C.z = water + 2.6
    bm = bmesh.new()
    def basis(tan, rad, ax):
        return Matrix((tan, rad, ax)).transposed()
    for off in (-0.55, 0.55):
        for k in range(16):
            am = 2 * math.pi * (k + 0.5) / 16
            rad = U * math.cos(am) + Up * math.sin(am); tan = -U * math.sin(am) + Up * math.cos(am)
            add_box(bm, C + rad * 3.3 + A * off, (1.35, 0.25, 0.25), mat=0, rot=basis(tan, rad, A))
    for k in range(8):
        a_ = 2 * math.pi * k / 8
        rad = U * math.cos(a_) + Up * math.sin(a_); tan = -U * math.sin(a_) + Up * math.cos(a_)
        add_box(bm, C, (0.25, 6.4, 0.25), mat=0, rot=basis(tan, rad, A))
        add_box(bm, C + rad * 3.6, (0.15, 0.9, 1.4), mat=0, rot=basis(tan, rad, A))
    add_cyl(bm, C - A * 1.2, 0.35, 0.35, 2.4, 8, 0, rot=Matrix((U, Up, A)).transposed())
    bm_to_obj(bm, 'Hamlet_Mill_Wheel', '20_Architecture', [mats['timber']])


def bridge(mats):
    (x0, y0), (x1, y1) = L.BRIDGE
    a = np.array([x0, y0], float); b = np.array([x1, y1], float)
    d = (b - a) / np.linalg.norm(b - a); nrm = np.array([-d[1], d[0]])
    a2 = a - d * 4; b2 = b + d * 4                      # устои уходят в берега
    span = np.linalg.norm(b2 - a2)
    za, zb = h1(*a2), h1(*b2)
    water = 5.5
    n = 28; W = 2.4
    deck = []; under = []; pts = []
    for k in range(n + 1):
        s = k / n; p = a2 + (b2 - a2) * s
        zt = za + (zb - za) * s + 1.9 * math.sin(math.pi * s) ** 0.8 + 0.05
        # свод арки над водой
        ss = np.clip((s - 0.16) / 0.68, 0, 1)
        zbot = min(zt - 0.9, water + 0.6 + (zt - 1.3 - water - 0.6) * math.sin(math.pi * ss)) if 0 < ss < 1 else h1(*p) - 1.2
        pts.append((p, zt, zbot))
    bm = bmesh.new()
    rows = []
    for (p, zt, zb_) in pts:
        l = p + nrm * W; r = p - nrm * W
        rows.append([bm.verts.new((*l, zt)), bm.verts.new((*r, zt)), bm.verts.new((*r, zb_)), bm.verts.new((*l, zb_))])
    for k in range(n):
        A, B = rows[k], rows[k + 1]
        for i in range(4):
            f = bm.faces.new([A[i], A[(i + 1) % 4], B[(i + 1) % 4], B[i]]); f.material_index = 0
    bm.faces.new(rows[0][::-1]); bm.faces.new(rows[-1])
    # парапеты
    for side in (1, -1):
        for k in range(n):
            p0, zt0, _ = pts[k]; p1, zt1, _ = pts[k + 1]
            c = (p0 + p1) / 2 + nrm * side * (W - 0.25)
            ang = math.atan2(d[1], d[0]); pitch = -math.atan2(zt1 - zt0, np.linalg.norm(p1 - p0))
            add_box(bm, (*c, (zt0 + zt1) / 2 + 0.45), (np.linalg.norm(p1 - p0) + 0.04, 0.5, 0.9), mat=0, rot=Euler((0, pitch, ang), 'XYZ'))
    ob = bm_to_obj(bm, 'Bridge_StoneArch', '20_Architecture', [mats['temple_dark']])
    # коллизия: пандус-полоса настила + парапеты
    bm = bmesh.new(); vs = []
    for (p, zt, _) in pts:
        vs.append((bm.verts.new((*(p + nrm * (W - 0.5)), zt)), bm.verts.new((*(p - nrm * (W - 0.5)), zt))))
    for k in range(n): bm.faces.new([vs[k][0], vs[k][1], vs[k + 1][1], vs[k + 1][0]])
    c = bm_to_obj(bm, 'Bridge_StoneArch_Walk_COL', '70_Collision'); c.hide_render = True; c.display_type = 'WIRE'
    return ob


def gate(mats):
    gx, gy = L.GATE_STRUCT
    bm = bmesh.new(); rng = np.random.default_rng(5)
    road = h1(gx, gy)
    # башни — восьмигранные, с зубцами и конической крышей
    for side, nm in ((-1, 'L'), (1, 'R')):
        tx = gx + side * 9.5
        g = ground_min(tx, gy, 5); top = road + 19
        add_cyl(bm, (tx, gy, g - 1.5), 5.0, 4.4, top - g + 1.5, 8, 0)
        for k in range(8):
            a = 2 * math.pi * (k + 0.5) / 8
            add_box(bm, (tx + 4.6 * math.cos(a), gy + 4.6 * math.sin(a), top + 0.8), (1.6, 1.0, 1.6), a + math.pi / 2, 0)
        add_cyl(bm, (tx, gy, top + 0.1), 4.2, 0.0, 8.5, 8, 1)
        # бойницы (тёмные)
        for zz in (road + 6, road + 12):
            add_box(bm, (tx, gy - 4.6, zz), (0.5, 0.5, 1.6), 0, 3)
        collision_box(f'Gate_Tower_{nm}', center=(tx, gy, (g + top) / 2), size=(9.6, 9.6, top - g + 2))
    # надвратная арка: два пилона + свод из клиньев + верх
    span = 7.0
    for side in (-1, 1):
        add_box(bm, (gx + side * (span / 2 + 0.9), gy, road + 4.5), (1.8, 6.0, 11), 0, 0)
    r = span / 2 + 0.9
    for k in range(9):
        a = math.pi * (k + 0.5) / 9
        add_box(bm, (gx - r * math.cos(a) * 0.82, gy, road + 8.0 + r * math.sin(a) * 0.82), (1.3, 6.0, 1.0), mat=0, rot=Euler((0, a - math.pi / 2, 0), 'XYZ'))
    add_box(bm, (gx, gy, road + 13.0), (span + 6, 6.0, 4.0), 0, 0)
    for k in range(-3, 4):
        add_box(bm, (gx + k * 2.0, gy, road + 15.6), (1.0, 6.2, 1.2), 0, 0)
    # створки ворот — открыты внутрь
    for side in (-1, 1):
        add_box(bm, (gx + side * (span / 2 - 0.4), gy - 2.6, road + 3.2), (0.3, 3.4, 6.4), side * 0.0, 2)
    # стены к склонам
    for side, nm in ((-1, 'L'), (1, 'R')):
        for k in range(5):
            xx = gx + side * (17 + k * 8.5)
            g = ground_min(xx, gy, 4.5)
            if h1(xx, gy) > road + 6.5: break          # дальше склон сам выше стены
            hh = road + 9 - g + 2
            dep = 3.2 if k % 2 == 0 else 3.6           # чередуем толщину — без совпадающих граней на стыках
            add_box(bm, (xx, gy, g - 2 + hh / 2), (8.6, dep, hh), 0, 0)
            for j in (-1, 1):
                add_box(bm, (xx + j * 2.2, gy, g - 2 + hh + 0.6), (1.6, dep + 0.2, 1.2), 0, 0)
            # контрфорс на стыке (с южной, «долинной» стороны)
            bx_ = xx + side * 4.3; gb = ground_min(bx_, gy - 2.6, 1.5)
            add_box(bm, (bx_, gy - 2.4, gb - 1 + (road + 6 - gb) / 2), (1.6, 2.0, road + 7 - gb), 0, 0, taper=0.6)
            collision_box(f'Gate_Wall_{nm}_{k + 1}', center=(xx, gy, g - 2 + hh / 2), size=(9.0, 3.2, hh))
    collision_box('Gate_Arch_Pier_L', center=(gx - span / 2 - 0.9, gy, road + 4.5), size=(1.8, 6.0, 11))
    collision_box('Gate_Arch_Pier_R', center=(gx + span / 2 + 0.9, gy, road + 4.5), size=(1.8, 6.0, 11))
    ob = bm_to_obj(bm, 'Gate_PassFortress', '20_Architecture', [mats['temple_dark'], mats['roof2'], mats['wood_door'], mats['wood_door']])
    # знамёна
    bm = bmesh.new()
    for side in (-1, 1):
        add_box(bm, (gx + side * 9.5, gy - 5.3, road + 12), (2.2, 0.1, 6.5), 0, 0)
    bm_to_obj(bm, 'Gate_Banners', '50_Props', [mats['banner']])
    return ob


def steles(mats):
    """Стелы-«солнечные камни» вдоль тропы лугов: сужающаяся плита с круглым проёмом и рунной полосой."""
    pts = STELE_PTS
    P = L.PATH_MAIN
    rng = np.random.default_rng(L.SEED + 310)
    for k, (x, y) in enumerate(pts):
        d, s = L.polyline_nearest(np.array([x]), np.array([y]), P)
        # отступ от тропы на 5 м в сторону
        i = int(np.argmin(np.hypot(P[:, 0] - x, P[:, 1] - y)))
        t = P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]; t = t / np.linalg.norm(t); nrm = np.array([-t[1], t[0]])
        p = np.array([x, y]) + nrm * (5.5 if k % 2 else -5.5)
        h = rng.uniform(4.2, 5.6); w = 1.5
        g = ground_min(p[0], p[1], 1.0)
        yaw = math.atan2(t[1], t[0]) + rng.uniform(-0.2, 0.2)
        tilt = Euler((rng.uniform(-0.06, 0.06), rng.uniform(-0.06, 0.06), yaw), 'XYZ')
        bm = bmesh.new()
        add_box(bm, (0, 0, h / 2 - 0.6), (w, 0.55, h + 1.2), 0, 0, taper=0.75)
        ob = bm_to_obj(bm, f'Stele_SunStone_{k + 1:02d}', '20_Architecture', [mats['temple'], mats['rune']],
                       loc=(p[0], p[1], g), rot=tilt)
        # проём
        bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=0.38, depth=2, location=(p[0], p[1], g + h - 1.0), rotation=(math.pi / 2, 0, yaw))
        cut = bpy.context.object
        cut.rotation_euler = (tilt.to_matrix() @ Matrix.Rotation(math.pi / 2, 3, 'X')).to_euler()
        cut.location = Vector((p[0], p[1], g)) + tilt.to_matrix() @ Vector((0, 0, h - 1.0))
        mod = ob.modifiers.new('hole', 'BOOLEAN'); mod.object = cut; mod.operation = 'DIFFERENCE'
        bpy.context.view_layer.objects.active = ob; bpy.ops.object.modifier_apply(modifier='hole')
        bpy.data.objects.remove(cut, do_unlink=True)
        # рунная полоса
        bm = bmesh.new(); bm.from_mesh(ob.data)
        add_box(bm, (0, -0.29, h * 0.45 - 0.3), (0.16, 0.04, h * 0.55), 0, 1)
        add_box(bm, (0, 0.29, h * 0.45 - 0.3), (0.16, 0.04, h * 0.55), 0, 1)
        bm.to_mesh(ob.data); bm.free()
        collision_box(f'Stele_SunStone_{k + 1:02d}', center=(p[0], p[1], g + h / 2), size=(w, 0.7, h), rot_z=yaw)


def build(mats):
    rng = np.random.default_rng(L.SEED + 311)
    for k, (x, y, r, w, d, h, roof) in enumerate(HOMES):
        house(f'Hamlet_House_{k + 1:02d}', x, y, r, w, d, h, roof, mats, rng)
    mill(mats); bridge(mats); gate(mats); steles(mats)
