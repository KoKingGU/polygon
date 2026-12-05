"""Этап 3: главные ориентиры — Арка Звёздной Чаши с ареной обсерватории, парящие руны, Древо-Исполин вдали."""
import math, numpy as np
import bpy, bmesh
from mathutils import Vector, Matrix, Euler, noise
from s3_common import *
import layout as L

ARCH_H = L.LANDMARK_ARCH[2]        # общая высота арки над землёй (параметр, по плану 38 м)
ARCH_HALF_SPAN = 13.0              # от оси прохода до оси опоры
ARCH_DEPTH = 5.0                   # толщина арки вдоль тропы


def wedge(bm, C, r_in, r_out, a0, a1, depth, mat=0, ax_u=Vector((1, 0, 0)), ax_v=Vector((0, 0, 1)), ax_d=Vector((0, 1, 0))):
    """Клинчатый камень свода: кольцевой сектор r_in..r_out, углы a0..a1, толщина depth."""
    vs = []
    for dd in (-depth / 2, depth / 2):
        for r, a in ((r_in, a0), (r_out, a0), (r_out, a1), (r_in, a1)):
            vs.append(bm.verts.new(C + ax_u * (-r * math.cos(a)) + ax_v * (r * math.sin(a)) + ax_d * dd))
    out = []
    for f in [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]:
        fc = bm.faces.new([vs[i] for i in f]); fc.material_index = mat; out.append(fc)
    return out


def ring_mesh(bm, C, R, r_tube, rot, seg=40, tseg=6, mat=0):
    """Тор (кольцо армиллярной сферы)."""
    rows = []
    for i in range(seg):
        a = 2 * math.pi * i / seg
        ca, sa = math.cos(a), math.sin(a)
        row = []
        for j in range(tseg):
            b = 2 * math.pi * j / tseg
            p = Vector(((R + r_tube * math.cos(b)) * ca, (R + r_tube * math.cos(b)) * sa, r_tube * math.sin(b)))
            row.append(bm.verts.new(C + rot @ p))
        rows.append(row)
    for i in range(seg):
        A, B = rows[i], rows[(i + 1) % seg]
        for j in range(tseg):
            f = bm.faces.new([A[j], B[j], B[(j + 1) % tseg], A[(j + 1) % tseg]]); f.material_index = mat


# ------------------------------------------------------------------ Арка Звёздной Чаши
def arch(mats):
    ax, ay, _ = L.LANDMARK_ARCH
    g0 = min(h1(ax - ARCH_HALF_SPAN, ay), h1(ax + ARCH_HALF_SPAN, ay), h1(ax, ay))
    rng = np.random.default_rng(L.SEED + 320)
    r_mid = ARCH_HALF_SPAN                       # радиус оси свода = полупролёт по осям опор
    thick = 4.4                                  # радиальная толщина свода
    spring = g0 + ARCH_H - r_mid - thick / 2 - 1.2   # высота пят арки
    bm = bmesh.new()
    # опоры: цоколь + 5 барабанов-блоков с уступами + капитель
    for side in (-1, 1):
        px = ax + side * ARCH_HALF_SPAN
        gl = ground_min(px, ay, 5.0)
        add_box(bm, (px, ay, gl - 1.5 + (g0 + 1.4 - gl + 1.5) / 2), (8.2, ARCH_DEPTH + 2.6, g0 + 1.4 - gl + 1.5), 0, 1)  # цоколь
        add_box(bm, (px, ay, g0 + 1.4 + 0.4), (7.4, ARCH_DEPTH + 1.8, 0.8), 0, 1)
        z = g0 + 2.2; n = 5; hseg = (spring - 1.6 - z) / n
        for k in range(n):
            w = 5.6 - 0.25 * k + rng.uniform(-0.15, 0.15)
            yaw = rng.uniform(-0.05, 0.05)
            add_box(bm, (px + rng.uniform(-0.12, 0.12), ay, z + hseg / 2), (w, ARCH_DEPTH + 0.4 - 0.12 * k, hseg - 0.18), yaw, 0, taper=0.96)
            # шовный поясок
            add_box(bm, (px, ay, z + hseg - 0.05), (w - 0.5, ARCH_DEPTH - 0.1 * k, 0.32), 0, 1)
            z += hseg
        add_box(bm, (px, ay, spring - 0.8), (6.6, ARCH_DEPTH + 1.4, 1.6), 0, 1, taper=1.08)   # капитель
    # свод: клинчатые камни с узкими швами + выступающий замковый камень
    C = Vector((ax, ay, spring))
    nv = 15; gap = 0.018
    for k in range(nv):
        a0 = math.pi * k / nv + gap; a1 = math.pi * (k + 1) / nv - gap
        if k == nv // 2:
            continue
        ro = r_mid + thick / 2 + (0.35 if k % 2 else 0.0)
        wedge(bm, C, r_mid - thick / 2, ro, a0, a1, ARCH_DEPTH, 0)
    a0 = math.pi * (nv // 2) / nv; a1 = math.pi * (nv // 2 + 1) / nv
    wedge(bm, C + Vector((0, 0, -0.6)), r_mid - thick / 2, r_mid + thick / 2 + 2.2, a0 - 0.02, a1 + 0.02, ARCH_DEPTH + 1.4, 1)
    # венчающий карниз над замком (опора для Чаши)
    top = spring + r_mid + thick / 2 + 1.6
    add_box(bm, (ax, ay, top + 0.4), (5.0, ARCH_DEPTH + 1.8, 0.8), 0, 1)
    ob = bm_to_obj(bm, 'LM_StarBowlArch', '10_Landmarks', [mats['temple'], mats['temple_dark']])
    # руны: столбцы знаков на гранях опор (обе стороны) + цепочка по лицевой стороне свода + знак на замке
    bm = bmesh.new()
    for side in (-1, 1):
        px = ax + side * ARCH_HALF_SPAN
        for face in (-1, 1):
            yy = ay + face * (ARCH_DEPTH / 2 + 0.2 + 0.03)
            z = g0 + 3.4
            while z < spring - 3.0:
                kind = rng.integers(4)
                if kind == 0: add_box(bm, (px, yy, z), (1.4, 0.08, 0.22), 0, 0)
                elif kind == 1: add_box(bm, (px, yy, z), (0.22, 0.08, 1.1), 0, 0)
                elif kind == 2:
                    add_box(bm, (px - 0.35, yy, z), (0.2, 0.08, 0.9), 0, 0); add_box(bm, (px + 0.35, yy, z), (0.2, 0.08, 0.9), 0, 0)
                else:
                    add_box(bm, (px, yy, z), (0.9, 0.08, 0.2), 0.0, 0, rot=Euler((0, 0.6, 0), 'XYZ'))
                    add_box(bm, (px, yy, z), (0.9, 0.08, 0.2), 0.0, 0, rot=Euler((0, -0.6, 0), 'XYZ'))
                z += rng.uniform(1.3, 1.8)
    for face in (-1, 1):
        yy = ay + face * (ARCH_DEPTH / 2 + 0.03)
        for k in range(1, 30):
            if 13 <= k <= 16: continue
            a = math.pi * k / 30
            p = C + Vector((-(r_mid) * math.cos(a), 0, r_mid * math.sin(a)))
            p.y = yy
            add_box(bm, p, (0.55, 0.08, 0.55), 0, 0, rot=Euler((0, -(a - math.pi / 2) + math.pi / 4, 0), 'XYZ'))
        # сигил на замке: восьмилучевая звезда
        kc = Vector((ax, yy + face * 0.7, spring + r_mid + 0.6))
        for j in range(4):
            add_box(bm, kc, (2.4, 0.1, 0.28), 0, 0, rot=Euler((0, j * math.pi / 4, 0), 'XYZ'))
    bm_to_obj(bm, 'LM_StarBowlArch_Runes', '10_Landmarks', [mats['rune']])
    # коллизии: опоры + свод одним коробом над проходом (высоко, не мешает)
    for side, nm in ((-1, 'L'), (1, 'R')):
        px = ax + side * ARCH_HALF_SPAN
        collision_box(f'LM_StarBowlArch_Pillar_{nm}', center=(px, ay, (g0 - 1 + spring) / 2), size=(8.2, ARCH_DEPTH + 2.6, spring - g0 + 1))
    collision_box('LM_StarBowlArch_Vault', center=(ax, ay, spring + r_mid * 0.8), size=(2 * (r_mid + thick / 2), ARCH_DEPTH, r_mid * 0.9))
    return top


def star_bowl(mats, top):
    """Парящая Звёздная Чаша над аркой: бронзовая чаша, светящееся ядро, два наклонных кольца."""
    ax, ay, _ = L.LANDMARK_ARCH
    C = Vector((ax, ay, top + 9.0))
    bm = bmesh.new()
    # чаша: полусфера-оболочка (открыта вверх), с ободом
    seg, rings, R = 24, 6, 5.0
    outer, inner = [], []
    for i in range(rings + 1):
        th = (math.pi / 2) * i / rings
        ro = [bm.verts.new(C + Vector((R * math.sin(th) * math.cos(2 * math.pi * k / seg), R * math.sin(th) * math.sin(2 * math.pi * k / seg), -R * 0.7 * math.cos(th)))) for k in range(seg)]
        ri = [bm.verts.new(C + Vector(((R - 0.4) * math.sin(th) * math.cos(2 * math.pi * k / seg), (R - 0.4) * math.sin(th) * math.sin(2 * math.pi * k / seg), -(R - 0.4) * 0.7 * math.cos(th) + 0.05))) for k in range(seg)]
        outer.append(ro); inner.append(ri)
    for i in range(rings):
        for k in range(seg):
            k2 = (k + 1) % seg
            bm.faces.new([outer[i][k], outer[i][k2], outer[i + 1][k2], outer[i + 1][k]])
            bm.faces.new([inner[i][k], inner[i + 1][k], inner[i + 1][k2], inner[i][k2]])
    for k in range(seg):
        k2 = (k + 1) % seg
        bm.faces.new([outer[-1][k], outer[-1][k2], inner[-1][k2], inner[-1][k]])
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.01)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    # обод с зубцами-лучами
    for k in range(8):
        a = 2 * math.pi * k / 8
        add_box(bm, C + Vector((math.cos(a) * (R + 0.6), math.sin(a) * (R + 0.6), 0.3)), (1.6, 0.35, 0.35), a, 0)
    # два кольца
    ring_mesh(bm, C + Vector((0, 0, -0.5)), 7.4, 0.28, Matrix.Rotation(0.45, 3, 'X'), 48, 6)
    ring_mesh(bm, C + Vector((0, 0, -0.5)), 8.6, 0.24, Matrix.Rotation(-0.35, 3, 'Y') @ Matrix.Rotation(0.2, 3, 'X'), 56, 6)
    for f in bm.faces: f.smooth = True
    ob = bm_to_obj(bm, 'LM_StarBowl_Float', '10_Landmarks', [mats['bronze']])
    # ядро
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=2.1)
    bmesh.ops.translate(bm, vec=C + Vector((0, 0, 0.6)), verts=bm.verts[:])
    for f in bm.faces: f.smooth = True
    bm_to_obj(bm, 'LM_StarBowl_Core_Float', '10_Landmarks', [mats['rune']])
    ld = bpy.data.lights.new('Light_StarBowl_Core', 'POINT'); ld.energy = 60000; ld.color = hexc('#6ff3d2')[:3]; ld.shadow_soft_size = 2.0
    lo = bpy.data.objects.new('Light_StarBowl_Core', ld); lo.location = C + Vector((0, 0, 0.6)); coll('90_Lighting').objects.link(lo)
    return ob


def arena(mats):
    """Мощёная арена обсерватории: кольца плит, звезда-мозаика в центре, обломки колонн по кругу."""
    cx, cy, r, _ = L.ARENAS[3]
    rng = np.random.default_rng(L.SEED + 321)
    bm = bmesh.new()
    R_OUT = r - 1.0
    rad = 3.2
    while rad < R_OUT:
        ring_w = 2.4; n = max(6, int(2 * math.pi * rad / 2.6))
        off = rng.uniform(0, 1)
        for k in range(n):
            a0 = 2 * math.pi * (k + off) / n; a1 = 2 * math.pi * (k + 1 + off) / n
            am = 0.5 * (a0 + a1)
            # пропуски — «выпавшие» плиты на внешних кольцах
            if rad > R_OUT - 6 and rng.random() < 0.12: continue
            px, py = cx + (rad + ring_w / 2) * math.cos(am), cy + (rad + ring_w / 2) * math.sin(am)
            z = h1(px, py) + 0.1 + rng.uniform(-0.03, 0.04)
            vs = []
            for zz in (z - 0.7, z):
                for rr, aa in ((rad + 0.06, a0 + 0.012), (rad + ring_w - 0.06, a0 + 0.012 * rad / (rad + ring_w)),
                               (rad + ring_w - 0.06, a1 - 0.012 * rad / (rad + ring_w)), (rad + 0.06, a1 - 0.012)):
                    vs.append(bm.verts.new((cx + rr * math.cos(aa), cy + rr * math.sin(aa), zz)))
            for f in [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]:
                fc = bm.faces.new([vs[i] for i in f]); fc.material_index = 0 if (k + int(rad)) % 5 else 1
        rad += ring_w
    # центр: круглый камень + звезда-инкрустация
    zc = h1(cx, cy) + 0.1
    add_cyl(bm, (cx, cy, zc - 0.7), 3.15, 3.15, 0.72, 24, 1)
    ob = bm_to_obj(bm, 'LM_Observatory_ArenaFloor', '10_Landmarks', [mats['temple'], mats['temple_dark']])
    bm = bmesh.new()
    for j in range(4):
        add_box(bm, (cx, cy, zc + 0.03), (5.6, 0.32, 0.06), j * math.pi / 4, 0)
    ring_mesh(bm, Vector((cx, cy, zc + 0.03)), 2.3, 0.08, Matrix.Identity(3), 40, 4)
    bm_to_obj(bm, 'LM_Observatory_StarInlay', '10_Landmarks', [mats['rune']])
    # колонны по кругу (часть сломана), не на тропе
    bm = bmesh.new(); n = 12; k_ok = 0
    for k in range(n):
        a = 2 * math.pi * (k + 0.5) / n
        px, py = cx + (r + 2.5) * math.cos(a), cy + (r + 2.5) * math.sin(a)
        dp = min(L.polyline_nearest(np.array([px]), np.array([py]), P)[0][0] for _, P, _ in L.PATHS)
        if dp < 6.0 or math.hypot(px - L.LANDMARK_ARCH[0], py - L.LANDMARK_ARCH[1]) < 14: continue
        g = ground_min(px, py, 1.4)
        full = rng.random() < 0.35
        hh = rng.uniform(8.5, 10) if full else rng.uniform(1.2, 5.5)
        add_box(bm, (px, py, g - 0.4 + 0.5), (2.6, 2.6, 1.0 + 0.4), a, 1)          # база
        add_cyl(bm, (px, py, g + 0.6), 0.95, 0.85, hh, 10, 0)
        if full:
            add_box(bm, (px, py, g + 0.6 + hh + 0.35), (2.3, 2.3, 0.7), a, 1)
        else:
            # скол наверху: наклонная плита-обломок
            add_box(bm, (px + 0.2, py, g + 0.6 + hh), (1.5, 1.6, 0.5), a, 0, rot=Euler((0.35, 0.2, a), 'XYZ'))
            if rng.random() < 0.6:  # упавший барабан рядом
                b = a + rng.uniform(-0.4, 0.4); fx, fy = px + 2.8 * math.cos(b), py + 2.8 * math.sin(b)
                add_cyl(bm, (fx, fy, ground_min(fx, fy, 1.0) + 0.75), 0.9, 0.9, 2.2, 10, 0,
                        rot=Euler((math.pi / 2, 0, b + math.pi / 2), 'XYZ'))
        collision_box(f'LM_Observatory_Column_{k + 1:02d}', center=(px, py, g + (hh + 1.3) / 2 - 0.2), size=(2.2, 2.2, hh + 1.3))
        k_ok += 1
    bm_to_obj(bm, 'LM_Observatory_Columns', '10_Landmarks', [mats['temple'], mats['temple_dark']])
    return k_ok


def rune_stones(mats):
    """Парящие рунные камни вокруг арены — медленно кружат в игре (анимация в движке)."""
    cx, cy, r, _ = L.ARENAS[3]
    rng = np.random.default_rng(L.SEED + 322)
    out = []
    for k in range(6):
        a = 2 * math.pi * k / 6 + 0.3
        rr = r + rng.uniform(-3, 4)
        px, py = cx + rr * math.cos(a), cy + rr * math.sin(a)
        z = h1(px, py) + rng.uniform(7, 12)
        bm = bmesh.new(); rock_hull(bm, 20, (1.4, 1.1, 2.6), rng, flat_bottom=False)
        for f in bm.faces: f.material_index = 0
        add_box(bm, (0, 0, 0), (0.12, 1.18, 1.8), 0, 1)
        add_box(bm, (0, 0, 0), (1.48, 0.12, 0.3), 0, 1)
        s = rng.uniform(0.9, 1.4)
        bmesh.ops.scale(bm, vec=(s, s, s), verts=bm.verts[:])
        ob = bm_to_obj(bm, f'LM_RuneStone_{k + 1:02d}_Float', '10_Landmarks', [mats['temple_dark'], mats['rune']],
                       loc=(px, py, z), rot=(rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), rng.uniform(0, 6.28)))
        ob['float_anim'] = 'bob_orbit'      # подсказка движку
        out.append(ob)
    return out


# ------------------------------------------------------------------ Древо-Исполин (дальний ориентир)
def giant_tree(mats):
    tx, ty = L.GIANT_TREE
    rng = np.random.default_rng(L.SEED + 330)
    base = 95.0
    Ht = 330.0
    bm = bmesh.new()
    # ствол: скрученный, сужающийся, корни-контрфорсы
    seg, rows = 14, 18
    ring_prev = None; rings = []
    for i in range(rows + 1):
        t = i / rows; z = base + t * Ht * 0.62
        r = 46 * (1 - t) ** 1.4 + 15 + (22 * (1 - t / 0.15) ** 2 if t < 0.15 else 0)
        tw = t * 1.1
        lean = Vector((math.sin(t * 2.2) * 10, -t * 8, 0))
        ring = []
        for k in range(seg):
            a = 2 * math.pi * k / seg + tw
            rr = r * (1 + 0.18 * math.sin(3 * a + t * 5) + (0.35 * max(0, 1 - t / 0.12) * (math.sin(5 * a) > 0.3)))
            ring.append(bm.verts.new((tx + lean.x + rr * math.cos(a), ty + lean.y + rr * math.sin(a), z)))
        rings.append(ring)
    for i in range(rows):
        for k in range(seg):
            k2 = (k + 1) % seg
            bm.faces.new([rings[i][k], rings[i][k2], rings[i + 1][k2], rings[i + 1][k]])
    bm.faces.new(rings[-1])
    top_c = Vector((tx + math.sin(2.2) * 10, ty - 8, base + Ht * 0.62))
    # ветви
    branch_tips = []
    for k in range(7):
        a = 2 * math.pi * k / 7 + rng.uniform(-0.3, 0.3)
        z0 = base + Ht * rng.uniform(0.42, 0.6)
        L_ = rng.uniform(70, 110); up = rng.uniform(0.35, 0.8)
        d = Vector((math.cos(a), math.sin(a), up)).normalized()
        p0 = Vector((tx + math.cos(a) * 12, ty + math.sin(a) * 12, z0))
        p1 = p0 + d * L_
        # ветка как сужающийся цилиндр вдоль d
        zax = d; xax = zax.cross(Vector((0, 0, 1))).normalized(); yax = zax.cross(xax)
        add_cyl(bm, p0, 9, 3, L_, 8, 0, rot=Matrix((xax, yax, zax)).transposed())
        branch_tips.append(p1)
    ob = bm_to_obj(bm, 'LM_GiantTree_Trunk', '10_Landmarks', [mats['tree_bark']])
    # крона: кластеры гранёных «облаков» листвы
    bm = bmesh.new()
    blobs = [(top_c + Vector((0, 0, 70)), 85)] + [(p + Vector((0, 0, 18)), rng.uniform(48, 66)) for p in branch_tips]
    for k in range(8):
        a = rng.uniform(0, 6.28); rr = rng.uniform(40, 95)
        blobs.append((top_c + Vector((math.cos(a) * rr, math.sin(a) * rr, rng.uniform(20, 110))), rng.uniform(40, 60)))
    for (c, r) in blobs:
        res = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
        vs = res['verts']; sd = rng.uniform(0, 100)
        for v in vs:
            n = v.co.copy()
            v.co = c + Vector((n.x * r, n.y * r, n.z * r * 0.72)) * (1 + 0.22 * noise.noise(n * 1.6 + Vector((sd, sd, sd))))
            if n.z < -0.3: v.co.z = c.z - r * 0.72 * 0.45 + (v.co.z - c.z + r * 0.72 * 0.45) * 0.35   # приплюснутый низ
    for f in bm.faces: f.smooth = False
    bm_to_obj(bm, 'LM_GiantTree_Crown', '10_Landmarks', [mats['tree_leaf']])
    # светящиеся «плоды-огни» в кроне
    bm = bmesh.new()
    for k in range(40):
        c, r = blobs[rng.integers(len(blobs))]
        d = Vector(rng.normal(size=3)).normalized(); d.z = -abs(d.z) * 0.6
        p = c + Vector((d.x * r, d.y * r, d.z * r * 0.72)) * 0.95
        res = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=rng.uniform(3, 5.5))
        bmesh.ops.translate(bm, vec=p, verts=res['verts'])
    bm_to_obj(bm, 'LM_GiantTree_Glowfruit', '10_Landmarks', [mats['rune']])
    return ob


def build(mats):
    top = arch(mats)
    star_bowl(mats, top)
    nc = arena(mats)
    rune_stones(mats)
    giant_tree(mats)
    print(f'landmarks: arch top {top:.1f} m, columns {nc}')
