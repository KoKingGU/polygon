"""Этап 4: детали — хутор (изгороди, грядки, колодец, стога, бочки, телега, указатели), брод, причал и кувшинки,
тайники с сундуками и их обстановка, оформление боевых площадок, светящиеся грибы и кристаллы в пещере."""
import math, numpy as np
import bpy, bmesh
from mathutils import Vector, Matrix, Euler
from mathutils.bvhtree import BVHTree
from s3_common import *
from s4_vegetation import flat_mat, leaf_mat, bark_mat, blob, trunk, scatter, make_obj
import s4_vegetation as V
import layout as L
import s3_architecture as A

PM = {}


def pm():
    if PM: return PM
    PM.update(
        wood=flat_mat('M_Prop_Wood', '#7a5233', 0.85), wood_dark=flat_mat('M_Prop_WoodDark', '#4b3221', 0.85),
        iron=flat_mat('M_Prop_Iron', '#3c3f45', 0.45), bronze=bpy.data.materials['M_Bronze_Verdigris'],
        stone=flat_mat('M_Prop_Stone', '#9b9287', 0.85), hay=flat_mat('M_Prop_Hay', '#e2b84f', 0.9),
        cloth=flat_mat('M_Prop_ClothRed', '#b5402e', 0.9), cloth2=flat_mat('M_Prop_ClothTeal', '#24857f', 0.9),
        soil=flat_mat('M_Prop_Soil', '#5a3d2a', 0.95), cabbage=leaf_mat('M_Prop_Cabbage', '#4d8f2e', '#a5d65a'),
        pumpkin=flat_mat('M_Prop_Pumpkin', '#f0862a', 0.6), glow=flat_mat('M_Prop_Ember', '#ffcf7a', 0.5, '#ff9a3c', 12.0, 0.0),
        crystal=flat_mat('M_Crystal_Teal', '#9ff8ec', 0.15, '#3fe8d0', 5.0, 0.0), gold=flat_mat('M_Prop_Gold', '#f2c14e', 0.3),
        bone=flat_mat('M_Prop_Bone', '#e9e1cf', 0.7), temple=bpy.data.materials['M_Stone_Temple'], rune=bpy.data.materials['M_Rune_Glow'],
    )
    return PM


def obj(bm, name, cname, mats):
    return bm_to_obj(bm, name, cname, mats)


def gz(x, y):
    return h1(x, y)


# ------------------------------------------------------------------ мелкие сборки (в bmesh, мировые координаты)
def barrel(bm, x, y, z, s=1.0, mat_w=0, mat_i=1):
    add_cyl(bm, (x, y, z), 0.38 * s, 0.38 * s, 0.1 * s, 10, mat_w)
    add_cyl(bm, (x, y, z + 0.1 * s), 0.38 * s, 0.45 * s, 0.4 * s, 10, mat_w)
    add_cyl(bm, (x, y, z + 0.5 * s), 0.45 * s, 0.38 * s, 0.4 * s, 10, mat_w)
    add_cyl(bm, (x, y, z + 0.9 * s), 0.38 * s, 0.36 * s, 0.05 * s, 10, mat_w)
    for zz in (0.2, 0.75):
        add_cyl(bm, (x, y, z + zz * s), 0.43 * s, 0.43 * s, 0.06 * s, 10, mat_i, cap=False)


def crate(bm, x, y, z, s=1.0, rot=0.0, mat=0, mat_d=1):
    add_box(bm, (x, y, z + 0.4 * s), (0.8 * s, 0.8 * s, 0.8 * s), rot, mat)
    R = Matrix.Rotation(rot, 3, 'Z')
    for sx in (-1, 1):
        for sy in (-1, 1):
            c = Vector((x, y, z + 0.4 * s)) + R @ Vector((sx * 0.38 * s, sy * 0.38 * s, 0))
            add_box(bm, c, (0.1 * s, 0.1 * s, 0.82 * s), rot, mat_d)


def chest(name, x, y, z, yaw, cname='50_Props'):
    m = pm(); bm = bmesh.new()
    R = Matrix.Rotation(yaw, 3, 'Z'); P = lambda a, b, c: Vector((x, y, z)) + R @ Vector((a, b, c))
    add_box(bm, P(0, 0, 0.3), (1.1, 0.7, 0.6), yaw, 0)
    # крышка-полуцилиндр
    seg = 6; rows = []
    for k in range(seg + 1):
        a = math.pi * k / seg
        rows.append([bm.verts.new(P(sx * 0.56, -0.36 * math.cos(a), 0.6 + 0.3 * math.sin(a))) for sx in (-1, 1)])
    for k in range(seg):
        f = bm.faces.new([rows[k][0], rows[k][1], rows[k + 1][1], rows[k + 1][0]]); f.material_index = 0
    for sx, idx in ((-1, 0), (1, 1)):
        f = bm.faces.new([rows[k][idx] for k in range(seg + 1)][::(1 if sx > 0 else -1)]); f.material_index = 0
    for bx in (-0.35, 0.35):
        add_box(bm, P(bx, 0, 0.62), (0.1, 0.78, 0.66), yaw, 1)
    add_box(bm, P(0, -0.37, 0.55), (0.18, 0.05, 0.22), yaw, 2)
    ob = obj(bm, name, cname, [m['wood'], m['bronze'], m['gold']])
    ob['interact'] = 'chest'
    collision_box(name, center=(x, y, z + 0.45), size=(1.15, 0.75, 0.9), rot_z=yaw)
    return ob


def campfire(name, x, y):
    m = pm(); bm = bmesh.new(); z = gz(x, y)
    for k in range(9):
        a = 2 * math.pi * k / 9
        add_box(bm, (x + 0.75 * math.cos(a), y + 0.75 * math.sin(a), z + 0.1), (0.35, 0.28, 0.3), a, 0)
    for k in range(4):
        a = math.pi * k / 4
        add_box(bm, (x, y, z + 0.22), (1.2, 0.16, 0.16), a, 1, rot=Euler((0, 0.25 if k % 2 else -0.25, a), 'XYZ'))
    res = bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=0.35, radius2=0.0, depth=0.7)
    bmesh.ops.translate(bm, vec=(x, y, z + 0.5), verts=res['verts'])
    for f in {f for v in res['verts'] for f in v.link_faces}: f.material_index = 2
    obj(bm, name, '50_Props', [m['stone'], m['wood_dark'], m['glow']])
    ld = bpy.data.lights.new('Light_' + name, 'POINT'); ld.energy = 400; ld.color = (1.0, 0.6, 0.3); ld.shadow_soft_size = 0.4
    lo = bpy.data.objects.new('Light_' + name, ld); lo.location = (x, y, z + 0.8); coll('90_Lighting').objects.link(lo)


# ------------------------------------------------------------------ хутор
def hamlet():
    m = pm(); rng = np.random.default_rng(L.SEED + 420)
    mats = [m['wood'], m['wood_dark'], m['iron'], m['hay'], m['soil'], m['cabbage'], m['pumpkin'], m['stone'], m['cloth']]
    bm = bmesh.new()
    houses = [(x, y, r, w, d) for (x, y, r, w, d, h, roof) in A.HOMES]
    # грядки + изгородь вокруг огорода у части домов (огород на стороне, дальней от тропы)
    for k, (x, y, r, w, d) in enumerate(houses):
        if k % 2: continue
        R = Matrix.Rotation(r, 3, 'Z')
        best = None
        for side in (Vector((1, 0, 0)), Vector((-1, 0, 0)), Vector((0, 1, 0)), Vector((0, -1, 0))):
            off = R @ side; c = Vector((x, y, 0)) + off * ((w if abs(side.x) else d) / 2 + 5.0)
            dp = min(L.polyline_nearest(np.array([c.x]), np.array([c.y]), p)[0][0] - wd / 2 for _, p, wd in L.PATHS)
            dr = L.polyline_nearest(np.array([c.x]), np.array([c.y]), L.RIVER)[0][0]
            if dr < 14: continue
            if best is None or dp > best[0]: best = (dp, c, off)
        if best is None or best[0] < 5: continue
        _, c, off = best
        gw, gd = 6.0, 5.0; yaw = math.atan2(off.y, off.x)
        Rg = Matrix.Rotation(yaw, 3, 'Z')
        for j in range(4):                          # грядки
            p = c + Rg @ Vector((-2.2 + j * 1.45, 0, 0)); g = gz(p.x, p.y)
            add_box(bm, (p.x, p.y, g + 0.05), (1.0, gd - 1.0, 0.35), yaw + math.pi / 2 * 0, 4, rot=Euler((0, 0, yaw), 'XYZ'))
            for q in range(4):
                pp = p + Rg @ Vector((0, -1.6 + q * 1.05, 0))
                if (j + q) % 3 == 0:
                    res = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.28)
                    bmesh.ops.scale(bm, vec=(1, 1, 0.75), verts=res['verts']); bmesh.ops.translate(bm, vec=(pp.x, pp.y, g + 0.38), verts=res['verts'])
                    for f in {f for v in res['verts'] for f in v.link_faces}: f.material_index = 6
                else:
                    res = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.25)
                    bmesh.ops.translate(bm, vec=(pp.x, pp.y, g + 0.35), verts=res['verts'])
                    for f in {f for v in res['verts'] for f in v.link_faces}: f.material_index = 5
        # изгородь по периметру огорода, калитка — к дому
        corners = [c + Rg @ Vector((sx * gw / 2, sy * gd / 2, 0)) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        for e in range(4):
            a, b = corners[e], corners[(e + 1) % 4]
            mid = (a + b) / 2
            if (mid - c).normalized().dot(-off.normalized()) > 0.7: continue        # калитка со стороны дома
            ln = (b - a).length; nseg = max(2, int(ln / 2.0))
            for s in range(nseg + 1):
                p = a + (b - a) * (s / nseg); g = gz(p.x, p.y)
                add_box(bm, (p.x, p.y, g + 0.45), (0.14, 0.14, 1.2), 0, 1)
            ang = math.atan2((b - a).y, (b - a).x)
            for hh in (0.45, 0.85):
                g = gz(mid.x, mid.y)
                add_box(bm, (mid.x, mid.y, g + hh), (ln, 0.07, 0.1), ang, 0)
        collision_box(f'Hamlet_Garden_{k + 1:02d}', center=(c.x, c.y, gz(c.x, c.y) + 0.6), size=(gw, gd, 1.2), rot_z=yaw)
    # колодец в центре хутора (между домами, в стороне от троп)
    wx, wy = -37.0, -24.0
    g = ground_min(wx, wy, 1.5)
    add_cyl(bm, (wx, wy, g - 0.3), 1.2, 1.2, 1.2, 12, 7)
    for sx in (-1, 1): add_box(bm, (wx + sx * 1.1, wy, g + 1.6), (0.18, 0.18, 2.6), 0, 1)
    for sx in (-1, 1):
        add_box(bm, (wx + sx * 0.75, wy, g + 3.15), (1.7, 2.6, 0.12), 0, 1, rot=Euler((0, sx * 0.6, 0), 'XYZ'))
    add_cyl(bm, (wx - 1.0, wy, g + 2.1), 0.12, 0.12, 2.0, 6, 1, rot=Euler((0, math.pi / 2, 0), 'XYZ'))
    collision_box('Hamlet_Well', center=(wx, wy, g + 1.2), size=(2.6, 2.6, 2.5))
    # стога, бочки, ящики, телега — у мельницы и между домами
    spots = [(-55, -18), (-33, -58), (-8, -40), (-5, -24), (-50, -44)]
    for k, (x, y) in enumerate(spots):
        dp = min(L.polyline_nearest(np.array([x]), np.array([y]), p)[0][0] - wd / 2 for _, p, wd in L.PATHS)
        dh = min(math.hypot(x - hx, y - hy) - max(hw, hd) * 0.75 for hx, hy, _, hw, hd in houses)
        if dp < 3 or dh < 1.5: continue
        g = gz(x, y)
        if k % 2 == 0:
            add_cyl(bm, (x, y, g - 0.2), 1.6, 1.5, 1.6, 10, 3)
            res = bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=1.6, radius2=0.1, depth=1.6)
            bmesh.ops.translate(bm, vec=(x, y, g + 2.2), verts=res['verts'])
            for f in {f for v in res['verts'] for f in v.link_faces}: f.material_index = 3
            collision_box(f'Hamlet_Haystack_{k}', center=(x, y, g + 1.4), size=(3.0, 3.0, 3.0))
        else:
            for j in range(rng.integers(2, 4)):
                barrel(bm, x + j * 0.95, y + rng.uniform(-0.3, 0.3), gz(x + j * 0.95, y) - 0.05, 1.0, 0, 2)
            crate(bm, x + 0.4, y + 1.2, gz(x + 0.4, y + 1.2) - 0.05, 1.0, 0.3, 0, 1)
            collision_box(f'Hamlet_Barrels_{k}', center=(x + 1.0, y + 0.5, gz(x, y) + 0.5), size=(3.2, 2.6, 1.1))
    # телега у мельницы
    cx, cy, cyaw = -58.0, -33.0, 0.4
    if L.polyline_nearest(np.array([cx]), np.array([cy]), L.RIVER)[0][0] > 9:
        Rc = Matrix.Rotation(cyaw, 3, 'Z'); g = gz(cx, cy)
        Pc = lambda a, b, c: Vector((cx, cy, g)) + Rc @ Vector((a, b, c))
        add_box(bm, Pc(0, 0, 0.95), (3.0, 1.6, 0.15), cyaw, 0)
        for sy in (-1, 1): add_box(bm, Pc(0, sy * 0.78, 1.25), (3.0, 0.08, 0.5), cyaw, 0)
        for sx in (-1, 1): add_box(bm, Pc(sx * 1.48, 0, 1.25), (0.08, 1.6, 0.5), cyaw, 0)
        for sy in (-1, 1):
            add_cyl(bm, Pc(0.3, sy * 0.92, 0.6), 0.6, 0.6, 0.1, 10, 1, rot=Rc @ Matrix.Rotation(math.pi / 2, 3, 'X'))
        add_box(bm, Pc(2.6, 0, 0.7), (2.4, 0.1, 0.1), cyaw, 1, rot=Euler((0, 0.25, cyaw), 'XYZ'))
        add_cyl(bm, Pc(-0.5, 0, 1.0), 0.6, 0.4, 0.8, 8, 3)
        collision_box('Hamlet_Cart', center=(cx, cy, g + 0.9), size=(3.2, 1.9, 1.8), rot_z=cyaw)
    obj(bm, 'Hamlet_Details', '50_Props', mats)


def signposts():
    m = pm(); bm = bmesh.new()
    for (x, y, yaws) in ((-14, 34, (0.3, 2.9, -1.6)), (-34, -56, (1.2, -2.3, 3.0)), (172, -238, (2.2,))):
        g = gz(x, y)
        add_box(bm, (x, y, g + 1.2), (0.18, 0.18, 3.0), 0, 0)
        for k, a in enumerate(yaws):
            R = Matrix.Rotation(a, 3, 'Z'); c = Vector((x, y, g + 2.2 - k * 0.38)) + R @ Vector((0.55, 0, 0))
            add_box(bm, c, (1.1, 0.06, 0.28), a, 1)
        collision_box(f'Prop_Signpost_{x}_{y}'.replace('-', 'm'), center=(x, y, g + 1.2), size=(0.3, 0.3, 2.6))
    obj(bm, 'Prop_Signposts', '50_Props', [m['wood_dark'], m['wood']])


def path_lanterns():
    """Фонари-столбики вдоль главной тропы у хутора и у моста (тёплые огни вечером)."""
    m = pm(); bm = bmesh.new()
    P = L.resample(L.PATH_MAIN, 1.0)[0]
    picks = [(-28, -62), (-30, -20), (-24, 20), (-50, 47), (-120, 64)]
    k = 0
    for (px, py) in picks:
        i = int(np.argmin(np.hypot(P[:, 0] - px, P[:, 1] - py)))
        allp = np.vstack([L.resample(p, 1.0)[0] for _, p, _ in L.PATHS])
        j = int(np.argmin(np.hypot(allp[:, 0] - px, allp[:, 1] - py))); q = allp[j]
        t = allp[min(j + 1, len(allp) - 1)] - allp[max(j - 1, 0)]; t = t / (np.linalg.norm(t) + 1e-9)
        x, y = q + np.array([-t[1], t[0]]) * 3.6
        g = gz(x, y)
        add_box(bm, (x, y, g + 1.0), (0.16, 0.16, 2.6), 0, 0)
        add_box(bm, (x, y, g + 2.35), (0.7, 0.12, 0.12), 0, 0)
        add_box(bm, (x + 0.3, y, g + 2.05), (0.26, 0.26, 0.36), 0, 1)
        ld = bpy.data.lights.new(f'Light_PathLantern_{k + 1:02d}', 'POINT'); ld.energy = 120; ld.color = (1.0, 0.72, 0.4); ld.shadow_soft_size = 0.2
        lo = bpy.data.objects.new(ld.name, ld); lo.location = (x + 0.3, y, g + 2.0); coll('90_Lighting').objects.link(lo)
        collision_box(f'Prop_PathLantern_{k + 1:02d}', center=(x, y, g + 1.2), size=(0.3, 0.3, 2.4))
        k += 1
    obj(bm, 'Prop_PathLanterns', '50_Props', [m['wood_dark'], m['glow']])


# ------------------------------------------------------------------ вода: брод, причал, кувшинки
def river_level(x, y):
    d, s = L.polyline_nearest(np.array([x]), np.array([y]), L.RIVER)
    return float(np.interp(s[0], L.polyline_arclen(L.RIVER), L.RIVER[:, 2]))


def ford():
    m = pm(); rng = np.random.default_rng(L.SEED + 421); bm = bmesh.new()
    # брод — там, где тропа к озеру пересекает реку
    P = L.resample(L.PATH_LAKE, 0.5)[0]
    dr, _ = L.polyline_nearest(P[:, 0], P[:, 1], L.RIVER)
    i = int(np.argmin(dr)); c = P[i]; t = P[min(i + 4, len(P) - 1)] - P[max(i - 4, 0)]; t /= np.linalg.norm(t)
    wl = river_level(*c)
    for k in range(-5, 6):
        p = c + t * k * 1.35 + np.array([-t[1], t[0]]) * rng.uniform(-0.3, 0.3)
        g = gz(*p)
        if g > wl + 0.3: continue
        r = rng.uniform(0.55, 0.75)
        add_cyl(bm, (p[0], p[1], g - 0.3), r, r * 0.85, wl + 0.22 - g + 0.3, 7, 0)
    ob = obj(bm, 'Prop_FordStones', '50_Props', [m['stone']]); ob['walkable'] = True
    return ob


def pier_and_lilies():
    m = pm(); rng = np.random.default_rng(L.SEED + 422); bm = bmesh.new()
    # причал от северного берега озера на юг, у конца тропы
    x0, y0 = L.PATH_LAKE[-1]
    y = y0
    while gz(x0, y) > L.LAKE_LEVEL + 0.2 and y > y0 - 40: y -= 0.5
    ys = y + 3.0; ye = ys - 14.0
    for k in range(int((ys - ye) / 0.45)):
        yy = ys - k * 0.45
        add_box(bm, (x0 + rng.uniform(-0.05, 0.05), yy, 0.75), (2.6, 0.4, 0.12), rng.uniform(-0.03, 0.03), 0)
    for yy in np.arange(ys, ye - 0.1, -3.5):
        for sx in (-1, 1):
            g = gz(x0 + sx * 1.2, yy)
            add_cyl(bm, (x0 + sx * 1.2, yy, g - 0.5), 0.16, 0.16, 0.75 + 0.5 - g + 0.5, 6, 1)
    add_box(bm, (x0 + 0.9, ye + 0.8, 0.98), (0.6, 0.6, 0.35), 0, 0)
    obj(bm, 'Prop_LakePier', '50_Props', [m['wood'], m['wood_dark']])['walkable'] = True
    # каменные ступени с высокого берега (конец тропы) к причалу
    bm = bmesh.new(); y_top = y0; z_top = gz(x0, y_top) + 0.05
    rise = 0.36; n = max(1, int(math.ceil((z_top - 0.75) / rise))); run = (y_top - ys) / n
    for k in range(n):
        yy = y_top - (k + 0.5) * run; zt = z_top - (k + 1) * rise if k < n - 1 else 0.75
        g = min(gz(x0 - 1.4, yy), gz(x0 + 1.4, yy), gz(x0, yy))
        add_box(bm, (x0, yy, (zt + g - 0.4) / 2), (3.0, run + 0.04, zt - g + 0.4), 0, 0)
    obj(bm, 'Prop_LakePier_Steps', '50_Props', [m['stone']])['walkable'] = True
    bm = bmesh.new()
    v = [bm.verts.new(c) for c in ((x0 - 1.4, y_top, z_top), (x0 + 1.4, y_top, z_top), (x0 + 1.4, ys, 0.75), (x0 - 1.4, ys, 0.75))]
    bm.faces.new(v); c = bm_to_obj(bm, 'Prop_LakePier_Steps_Walk_COL', '70_Collision'); c.hide_render = True; c.display_type = 'WIRE'
    print(f'pier steps: {n} x rise {rise} m, run {run:.2f} m')
    bm = bmesh.new(); add_box(bm, (x0, (ys + ye) / 2, 0.75), (2.6, ys - ye, 0.2))
    c = bm_to_obj(bm, 'Prop_LakePier_Walk_COL', '70_Collision'); c.hide_render = True; c.display_type = 'WIRE'
    # лодка у причала
    bm = bmesh.new()
    bx, by = x0 + 2.6, ye + 4
    rows = []
    for k in range(7):
        t = k / 6; w = math.sin(math.pi * t) * 0.75 + 0.05; zz = 0.15 + 0.25 * (abs(t - 0.5) * 2) ** 2
        rows.append([bm.verts.new((bx + sx * w, by - 2 + 4 * t, zz + (0 if sx == 0 else 0.45))) for sx in (-1, 0, 1)])
    for k in range(6):
        for j in range(2):
            bm.faces.new([rows[k][j], rows[k][j + 1], rows[k + 1][j + 1], rows[k + 1][j]])
    obj(bm, 'Prop_Rowboat', '50_Props', [m['wood']])
    # кувшинки: набор + раскладка инстансами по мелководью
    kc = 'Kit_Veg_LilyPad'; out = []
    mat_l = leaf_mat('M_LilyPad', '#2f7a3a', '#79b84a'); mat_f = flat_mat('M_Lily_Flower', '#ffc6e0')
    for i in range(3):
        b2 = bmesh.new(); seg = 12; ctr = b2.verts.new((0, 0, 0.02)); rim = []
        for k in range(seg + 1):
            a = 0.35 + (2 * math.pi - 0.5) * k / seg
            rim.append(b2.verts.new((0.55 * math.cos(a), 0.55 * math.sin(a), 0.0)))
        for k in range(seg): b2.faces.new([ctr, rim[k], rim[k + 1]])
        if i == 0:
            res = bmesh.ops.create_cone(b2, cap_ends=True, segments=6, radius1=0.16, radius2=0.04, depth=0.16)
            bmesh.ops.translate(b2, vec=(0.1, 0.1, 0.1), verts=res['verts'])
            for f in {f for v in res['verts'] for f in v.link_faces}: f.material_index = 1
        out.append(make_obj(b2, f'LilyPad_{i:02d}', kc, [mat_l, mat_f]))
    N = 4000; x = rng.uniform(-280, -90, N); y = rng.uniform(-290, -140, N)
    hh = H(x, y)
    ok = (hh < -0.4) & (hh > -2.6) & (np.hypot(x - x0, y - (ys + ye) / 2) > 6)
    ok &= np.hypot(x - L.SECRETS[1][0], y - L.SECRETS[1][1]) > 9
    clump = L.fbm(x, y, scale=12, seed=423) > 0.1
    ok &= clump
    x, y = x[ok][:420], y[ok][:420]
    s = rng.uniform(0.7, 1.4, len(x))
    scatter('Veg_LilyPad', 'LilyPad', np.column_stack([x, y, np.full(len(x), L.LAKE_LEVEL + 0.03)]), rng.integers(0, 3, len(x)),
            np.column_stack([np.zeros(len(x)), np.zeros(len(x)), rng.uniform(0, 6.28, len(x))]), np.column_stack([s, s, s]))
    return len(x)


# ------------------------------------------------------------------ тайники
def secrets():
    m = pm(); rng = np.random.default_rng(L.SEED + 424)
    # 1. За водопадом: ниша, сундук, кристаллы
    sx, sy, _ = L.SECRETS[0]
    chest('Secret_BehindWaterfall_Chest', sx, sy, ground_min(sx, sy, 0.8), math.atan2(L.FALLS_POOL[1] - sy, L.FALLS_POOL[0] - sx) + math.pi / 2)
    crystals('Secret_BehindWaterfall_Crystals', [(sx + 1.6, sy + 1.2), (sx - 1.5, sy + 1.4)], rng)
    # 2. Затопленное святилище: круг колонн на отмели, алтарь, сундук на алтаре
    sx, sy, _ = L.SECRETS[1]
    bm = bmesh.new()
    add_cyl(bm, (sx, sy, -2.0), 6.5, 6.3, 2.05 - 0.2, 16, 0)          # платформа чуть под водой
    for k in range(8):
        a = 2 * math.pi * k / 8; px, py = sx + 5.6 * math.cos(a), sy + 5.6 * math.sin(a)
        hgt = [3.6, 1.2, 2.4, 0.8, 3.0, 1.6, 2.8, 0.6][k]
        add_cyl(bm, (px, py, -0.2), 0.45, 0.4, hgt, 8, 0)
        if hgt > 3: add_box(bm, (px, py, -0.2 + hgt + 0.15), (1.1, 1.1, 0.3), a, 0)
    add_box(bm, (sx, sy, 0.35), (2.2, 1.4, 1.1), 0.3, 0)
    add_box(bm, (sx, sy, 0.95), (2.5, 1.7, 0.18), 0.3, 1)
    obj(bm, 'Secret_SunkenShrine', '20_Architecture', [bpy.data.materials['M_Stone_TempleDark'], m['rune']])
    collision_box('Secret_SunkenShrine_Floor', center=(sx, sy, -0.6), size=(12.6, 12.6, 0.8))
    chest('Secret_SunkenShrine_Chest', sx, sy, 1.04, 0.3)
    # 3. Хижина отшельника: навес, костёр, сундук, лежанка
    sx, sy, _ = L.SECRETS[2]
    bm = bmesh.new(); g = ground_min(sx, sy, 3.0)
    for (dx, dy, hh) in ((-1.8, -1.4, 2.4), (1.8, -1.4, 2.4), (-1.8, 1.4, 1.2), (1.8, 1.4, 1.2)):
        add_box(bm, (sx + dx, sy + dy, g + hh / 2 - 0.3), (0.18, 0.18, hh + 0.6), 0, 0)
    add_box(bm, (sx, sy, g + 1.9), (4.4, 3.6, 0.15), 0, 1, rot=Euler((0.33, 0, 0), 'XYZ'))
    add_box(bm, (sx - 0.6, sy + 0.4, g + 0.1), (1.0, 2.0, 0.2), 0.1, 2)
    obj(bm, 'Secret_HermitHollow_Shelter', '50_Props', [m['wood_dark'], m['hay'], m['cloth2']])
    collision_box('Secret_HermitHollow_Shelter', center=(sx, sy, g + 1.2), size=(4.0, 3.2, 2.4))
    campfire('Secret_HermitHollow_Campfire', sx + 1.0, sy - 3.4)
    chest('Secret_HermitHollow_Chest', sx + 1.2, sy + 0.4, ground_min(sx + 1.2, sy + 0.4, 0.7), math.pi)
    # 4. Тайник на уступе: сундук, лежанка, сломанный ящик, верёвка
    sx, sy, _ = L.SECRETS[3]
    g = ground_min(sx, sy, 0.8)
    chest('Secret_CliffLedgeCache_Chest', sx, sy, g, rng.uniform(0, 6.28))
    bm = bmesh.new()
    add_box(bm, (sx + 1.5, sy + 0.6, gz(sx + 1.5, sy + 0.6) + 0.06), (0.9, 2.0, 0.16), 0.4, 1)
    crate(bm, sx - 1.4, sy + 0.8, gz(sx - 1.4, sy + 0.8) - 0.1, 0.8, 0.7, 0, 0)
    obj(bm, 'Secret_CliffLedgeCache_Camp', '50_Props', [m['wood'], m['cloth']])


def crystals(name, spots, rng, cname='50_Props', light=True):
    m = pm(); bm = bmesh.new()
    for (x, y, *z) in spots:
        g = z[0] if z else ground_min(x, y, 0.6)
        for k in range(rng.integers(4, 8)):
            hgt = rng.uniform(0.5, 1.6); r = hgt * 0.18
            tilt = Euler((rng.uniform(-0.5, 0.5), rng.uniform(-0.5, 0.5), rng.uniform(0, 6.28)), 'XYZ')
            res = bmesh.ops.create_cone(bm, cap_ends=True, segments=5, radius1=r, radius2=0.0, depth=hgt)
            bmesh.ops.translate(bm, vec=(0, 0, hgt / 2), verts=res['verts'])
            bmesh.ops.rotate(bm, verts=res['verts'], cent=(0, 0, 0), matrix=tilt.to_matrix())
            bmesh.ops.translate(bm, vec=(x + rng.uniform(-0.4, 0.4), y + rng.uniform(-0.4, 0.4), g - 0.1), verts=res['verts'])
        if light:
            ld = bpy.data.lights.new(f'Light_{name}_{len(spots)}_{x:.0f}', 'POINT'); ld.energy = 80; ld.color = (0.4, 1.0, 0.9); ld.shadow_soft_size = 0.3
            lo = bpy.data.objects.new(ld.name, ld); lo.location = (x, y, g + 1.2); coll('90_Lighting').objects.link(lo)
    return obj(bm, name, cname, [m['crystal']])


# ------------------------------------------------------------------ боевые площадки
def arenas():
    m = pm(); rng = np.random.default_rng(L.SEED + 425)
    # 1. Волчий луг: логово — кости, поваленное бревно у края, вытоптанная проплешина (материал рельефа)
    ax, ay, r, _ = L.ARENAS[0]
    bm = bmesh.new()
    for k in range(14):
        a = rng.uniform(0, 6.28); d = rng.uniform(r * 0.6, r * 0.95); x, y = ax + d * math.cos(a), ay + d * math.sin(a)
        add_cyl(bm, (x, y, gz(x, y) + 0.06), 0.05, 0.04, rng.uniform(0.4, 0.8), 5, 0, rot=Euler((math.pi / 2, 0, rng.uniform(0, 6.28)), 'XYZ'))
    for k in range(3):
        a = rng.uniform(0, 6.28); x, y = ax + 0.9 * r * math.cos(a), ay + 0.9 * r * math.sin(a)
        res = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.16); bmesh.ops.scale(bm, vec=(1.2, 0.9, 0.8), verts=res['verts'])
        bmesh.ops.translate(bm, vec=(x, y, gz(x, y) + 0.1), verts=res['verts'])
    obj(bm, 'Arena_WolfMeadow_Bones', '50_Props', [m['bone']])
    # 2. Засада у моста: баррикада из ящиков и бочек по краю площадки (не на тропе), опрокинутая телега
    ax, ay, r, _ = L.ARENAS[1]
    bm = bmesh.new(); k = 0
    for a in np.linspace(0, 2 * math.pi, 10, endpoint=False):
        x, y = ax + (r + 1.5) * math.cos(a), ay + (r + 1.5) * math.sin(a)
        dp = min(L.polyline_nearest(np.array([x]), np.array([y]), p)[0][0] - w / 2 for _, p, w in L.PATHS)
        dr = L.polyline_nearest(np.array([x]), np.array([y]), L.RIVER)[0][0]
        if dp < 3.0 or dr < 9: continue
        g = gz(x, y)
        if k % 2: barrel(bm, x, y, g - 0.05, 1.0, 0, 1)
        else: crate(bm, x, y, g - 0.05, 1.0, a, 0, 1)
        collision_box(f'Arena_BridgeAmbush_Barricade_{k}', center=(x, y, g + 0.45), size=(1.0, 1.0, 0.9)); k += 1
    obj(bm, 'Arena_BridgeAmbush_Barricade', '50_Props', [m['wood'], m['wood_dark']])
    # 3. Поляна рощи: круг малых стоячих камней с рунами (каждый — отдельный объект)
    obs = V.obstacles()
    ax, ay, r, _ = L.ARENAS[2]
    for k in range(7):
        a = 2 * math.pi * k / 7 + 0.2; x, y = ax + (r + 2.0) * math.cos(a), ay + (r + 2.0) * math.sin(a)
        dp = min(L.polyline_nearest(np.array([x]), np.array([y]), p)[0][0] - w / 2 for _, p, w in L.PATHS)
        if dp < 2.5 or (len(obs) and (np.hypot(obs[:, 0] - x, obs[:, 1] - y) < obs[:, 2] + 1.0).any()): continue
        g = ground_min(x, y, 0.6); hh = rng.uniform(1.6, 2.6)
        bm = bmesh.new()
        add_box(bm, (x, y, g + hh / 2 - 0.4), (0.8, 0.5, hh + 0.8), a, 0, taper=0.7)
        add_box(bm, (x + 0.26 * math.cos(a), y + 0.26 * math.sin(a), g + hh * 0.5), (0.12, 0.04, hh * 0.5), a + math.pi / 2, 1)
        obj(bm, f'Arena_GroveClearing_Stone_{k + 1:02d}', '20_Architecture', [m['temple'], m['rune']])
        collision_box(f'Arena_GroveClearing_Stone_{k + 1:02d}', center=(x, y, g + hh / 2), size=(0.8, 0.5, hh), rot_z=a)


# ------------------------------------------------------------------ пещера
def cave():
    m = pm(); rng = np.random.default_rng(L.SEED + 426)
    shell = bpy.data.objects['Cave_Shell']
    bvh = BVHTree.FromObject(shell, bpy.context.evaluated_depsgraph_get())
    C = np.load(os.path.join(ROOT, 'data', 'cave_stage2.npz')); route = C['route']

    def floor(x, y, z0):
        h = bvh.ray_cast(Vector((x, y, z0)), Vector((0, 0, -1)), 30)
        return None if h[0] is None or h[1].z < 0.5 else h[0].z

    # светящиеся грибы: грот (тайник) + вдоль стен зала
    pts = []
    def floor_auto(x, y):
        for zs in (6.0, 9.0, 13.0, 18.0):                    # старт внутри полости: нормаль пола смотрит вверх
            hu = bvh.ray_cast(Vector((x, y, zs)), Vector((0, 0, 1)), 40)
            z = floor(x, y, zs)
            if hu[0] is not None and hu[1].z < -0.2 and z is not None: return z
        return None
    for (u, v, *_r) in L.GROTTO:
        for k in range(10):
            uu, vv = u + rng.uniform(-4, 4), v + rng.uniform(-4, 4); x, y = L.cave_to_world(uu, vv)
            z = floor_auto(float(x), float(y))
            if z is not None and z > L.CAVE_WATER + 0.3: pts.append((float(x), float(y), z))
    for i in rng.choice(len(route), 40, replace=False):
        x, y, zf, a, vb = route[i]
        for side in (-1, 1):
            nx, ny = -math.sin(a), math.cos(a)
            d = rng.uniform(4.0, 7.5); px, py = x + side * nx * d, y + side * ny * d
            z = floor(px, py, zf + 4)
            if z is None or z < L.CAVE_WATER + 0.3 or abs(z - zf) > 3: continue
            dr = np.hypot(route[:, 0] - px, route[:, 1] - py).min()
            if dr < 3.6: continue
            pts.append((px, py, z))
    P = np.array(pts); s = rng.uniform(0.9, 2.2, len(P))
    scatter('Cave_Veg_Mushroom_Glow', 'Mushroom_Glow', P - np.array([0, 0, 0.05]), rng.integers(0, 3, len(P)),
            np.column_stack([np.zeros(len(P)), np.zeros(len(P)), rng.uniform(0, 6.28, len(P))]), np.column_stack([s, s, s]))
    for o in bpy.data.objects:
        if o.name == 'Cave_Veg_Mushroom_Glow': link(o, '01_Cave')
    # кристаллы у стен (8 гнёзд), подсветка
    spots = []
    for i in rng.choice(len(route), 30, replace=False):
        x, y, zf, a, vb = route[i]
        if L.world_to_cave(np.array([x]), np.array([y]))[0][0] > 110: continue
        side = rng.choice([-1, 1]); nx, ny = -math.sin(a), math.cos(a)
        for d in np.arange(4, 20, 0.5):
            px, py = x + side * nx * d, y + side * ny * d
            h = bvh.ray_cast(Vector((x, y, zf + 1.0)), Vector((side * nx, side * ny, 0)), 25)
            if h[0] is None: break
            px, py = h[0].x - side * nx * 0.8, h[0].y - side * ny * 0.8
            z = floor(px, py, zf + 3)
            if z is not None and z > L.CAVE_WATER + 0.3 and np.hypot(route[:, 0] - px, route[:, 1] - py).min() > 3.5:
                spots.append((px, py, z))
            break
        if len(spots) >= 8: break
    crystals('Cave_Crystals', spots, rng, '01_Cave')
    return len(P), len(spots)


def build(mats):
    hamlet(); signposts(); path_lanterns(); ford(); nl = pier_and_lilies(); secrets(); arenas(); cm = cave()
    print(f'props: lily pads {nl}, cave mushrooms/crystals {cm}')
