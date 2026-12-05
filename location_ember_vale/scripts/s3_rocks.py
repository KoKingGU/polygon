"""Этап 3: скальный набор (гранёные стилизованные камни) + расстановка по обрывам, валуны, скальные «клыки»."""
import math, numpy as np
import bpy, bmesh
from mathutils import Vector, noise
from s3_common import *
import layout as L

KIT = {}


def make_kit(mats):
    rng = np.random.default_rng(L.SEED + 301)
    specs = [('Cliff', 6, (1.0, 0.45, 1.5), 34), ('Boulder', 6, (1.0, 0.85, 0.7), 26), ('Ledge', 3, (1.2, 0.9, 0.35), 24),
             ('Spire', 3, (0.5, 0.45, 1.6), 22)]
    kc = coll('Kit_Rocks_Source'); kc.hide_render = True
    for kind, n, size, pts in specs:
        for i in range(n):
            bm = bmesh.new()
            rock_hull(bm, pts, size, rng)
            col_me = bpy.data.meshes.new(f'KIT_Rock_{kind}_{i:02d}_COL'); bm.to_mesh(col_me)
            bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=1, use_grid_fill=True)
            seed = rng.uniform(0, 100, 3)
            for v in bm.verts:
                p = v.co * 1.7 + Vector(seed)
                d = noise.noise_vector(p) * 0.045 + noise.noise_vector(p * 3.1) * 0.015
                v.co += d
            # слоистость для скал: лёгкие горизонтальные уступы
            if kind in ('Cliff', 'Spire'):
                for v in bm.verts:
                    band = math.sin(v.co.z * 9.0 + seed[0]) * 0.02
                    v.co.x += band * (1 if v.co.x > 0 else -1)
            for f in bm.faces: f.smooth = False
            me = bpy.data.meshes.new(f'KIT_Rock_{kind}_{i:02d}'); bm.to_mesh(me); bm.free()
            me.materials.append(mats['rock'])
            src = bpy.data.objects.new(me.name, me); kc.objects.link(src)
            KIT.setdefault(kind, []).append((me, col_me))
    return KIT


def exclusion(x, y):
    """True — здесь камень ставить нельзя."""
    x = np.asarray(x, float); y = np.asarray(y, float)
    bad = np.zeros(x.shape, bool)
    for name, pts, w in L.PATHS:
        d, _ = L.polyline_nearest(x, y, pts); bad |= d < w / 2 + 3.5
    dr, s = L.polyline_nearest(x, y, L.RIVER)
    hw = np.interp(s, L.polyline_arclen(L.RIVER), L.RIVER[:, 3]); bad |= dr < hw + 2.5
    d, _ = L.polyline_nearest(x, y, L.SPRING); bad |= d < 4
    (x0, y0, _), (x1, y1, _) = L.WATERFALL
    bad |= np.hypot(x - x1, y - y1) < 16; bad |= np.hypot(x - L.FALLS_POOL[0], y - L.FALLS_POOL[1]) < 13
    for (ax, ay, r, nm) in L.ARENAS: bad |= np.hypot(x - ax, y - ay) < r + 3
    bad |= L.ellipse_e(x, y, L.ZONES['hamlet']) < 1.15
    bad |= L.ellipse_e(x, y, L.ZONES['lake']) < 0.95
    u, v = L.world_to_cave(x, y)
    gv = np.interp(u, L.GORGE[:, 0], L.GORGE[:, 1]); gw = np.interp(u, L.GORGE[:, 0], L.GORGE[:, 2])
    bad |= (u > 108) & (u < 245) & (np.abs(v - gv) < gw + 9)                  # край ущелья лестниц
    bad |= np.hypot(u - L.LIGHT_WELL[0], v - L.LIGHT_WELL[1]) < 16              # воронка колодца
    tx, ty = L.cave_to_world(L.CAVE_LEN + 9, 0); bad |= np.hypot(x - tx, y - ty) < 22  # смотровой уступ
    bad |= np.hypot(x - L.GATE_STRUCT[0], y - L.GATE_STRUCT[1]) < 45
    bad |= np.hypot(x - L.LANDMARK_ARCH[0], y - L.LANDMARK_ARCH[1]) < 34
    bad |= np.hypot(x - L.SPRING_POND[0], y - L.SPRING_POND[1]) < L.SPRING_POND[2] + 4
    d, _ = L.polyline_nearest(x, y, np.array(L.BRIDGE, float)); bad |= d < 10          # мост и его устои
    from s3_architecture import STELE_PTS
    for sx, sy in STELE_PTS: bad |= np.hypot(x - sx, y - sy) < 10                       # стелы у тропы
    return bad


def poisson(cands, prio, radii):
    order = np.argsort(-prio); kept = []
    cell = max(radii.max(), 1); grid = {}
    for i in order:
        p = cands[i]; r = radii[i]; gx, gy = int(p[0] // cell), int(p[1] // cell); ok = True
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for j in grid.get((gx + dx, gy + dy), ()):
                    if np.hypot(*(cands[j] - p)) < 0.5 * (r + radii[j]): ok = False; break
                if not ok: break
            if not ok: break
        if ok:
            kept.append(i); grid.setdefault((gx, gy), []).append(i)
    return np.array(kept, int)


def place_cliffs(mats):
    rng = np.random.default_rng(L.SEED + 302)
    g = np.arange(-430, 431, 4.0)
    X, Y = np.meshgrid(g, g); X = X.ravel() + rng.uniform(-1.5, 1.5, X.size); Y = Y.ravel() + rng.uniform(-1.5, 1.5, Y.size)
    gx, gy = grad(X, Y, 2.0); sl = np.hypot(gx, gy)
    dq = (np.abs(X) ** 6 + np.abs(Y) ** 6) ** (1 / 6)
    # выходы скал группами (полосы по шуму) + всегда на самых крутых стенах; между ними — чистый склон
    band = L.fbm(X, Y, scale=70.0, octaves=3, seed=77)
    keep = (sl > 0.9) & (dq < 410) & ((band > 0.0) | (sl > 1.7)) & ~exclusion(X, Y)
    X, Y, sl, gx, gy, dq = X[keep], Y[keep], sl[keep], gx[keep], gy[keep], dq[keep]
    far = np.clip((dq - 250) / 120, 0, 1)                      # к внешним горам — крупнее и реже
    width = np.clip(5 + 3.0 * sl, 6, 13) * (1 + 1.8 * far) * rng.uniform(0.8, 1.25, X.size)
    idx = poisson(np.column_stack([X, Y]), sl + rng.random(X.size) * 0.3, width * 0.95)
    hi = mats['rock']; red = mats['rock_red']
    grove = L.ellipse_e(X, Y, L.ZONES['grove']) < 1.2
    n = 0
    for i in idx:
        kind = 'Spire' if (sl[i] > 2.0 and rng.random() < 0.25) else 'Cliff'
        me, col = KIT[kind][rng.integers(len(KIT[kind]))]
        w = width[i]; hgt = w * rng.uniform(1.0, 1.5) * (1.2 if kind == 'Spire' else 1.0)
        yaw = math.atan2(gy[i], gx[i]) - math.pi / 2 + rng.uniform(-0.25, 0.25)
        z = h1(X[i], Y[i]) - 0.22 * hgt * 1.5
        ob = instance(me, f'Rock_{kind}_{n:04d}', '30_Rocks', (X[i], Y[i], z),
                      (rng.uniform(-0.12, 0.12), rng.uniform(-0.08, 0.08), yaw), (w, w * 0.9, hgt), col)
        if grove[i]: ob.material_slots[0].link = 'OBJECT'; ob.material_slots[0].material = red
        n += 1
    return n


def place_boulders(mats):
    rng = np.random.default_rng(L.SEED + 303)
    N = 9000
    X = rng.uniform(-330, 330, N); Y = rng.uniform(-330, 330, N)
    gx, gy = grad(X, Y); sl = np.hypot(gx, gy)
    ok = (sl < 0.7) & ~exclusion(X, Y)
    # плотность по зонам
    dens = np.full(N, 0.10)
    for z, d in (('highlands', 0.9), ('meadows', 0.35), ('grove', 0.45), ('wildwood', 0.6), ('mesa', 0.2)):
        dens = np.where(L.ellipse_e(X, Y, L.ZONES[z]) < 1.0, d, dens)
    dr, _ = L.polyline_nearest(X, Y, L.RIVER); dens = np.where(dr < 25, 0.9, dens)   # россыпь у реки
    ok &= rng.random(N) < dens
    X, Y = X[ok], Y[ok]
    size = rng.lognormal(0.3, 0.55, X.size).clip(0.6, 5.5)
    idx = poisson(np.column_stack([X, Y]), size, size * 2.5)[:260]
    red = mats['rock_red']; n = 0
    for i in idx:
        kind = 'Ledge' if rng.random() < 0.15 else 'Boulder'
        me, col = KIT[kind][rng.integers(len(KIT[kind]))]
        s = size[i]
        z = ground_min(X[i], Y[i], s * 0.45) - 0.18 * s
        ob = instance(me, f'Rock_{kind}_{n:04d}', '30_Rocks', (X[i], Y[i], z),
                      (rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2), rng.uniform(0, 6.28)), (s * 1.6, s * 1.4, s * 1.1),
                      col if s > 1.2 else None)
        if L.ellipse_e(X[i], Y[i], L.ZONES['grove']) < 1.1 or L.ellipse_e(X[i], Y[i], L.ZONES['meadows']) < 1.0:
            ob.material_slots[0].link = 'OBJECT'; ob.material_slots[0].material = red
        n += 1
    return n


def place_fangs(mats):
    """Скальные «клыки» — средние ориентиры на холмах лугов и рощи (группы шпилей 8–16 м)."""
    rng = np.random.default_rng(L.SEED + 304)
    spots = [(118, -262), (238, -105), (205, 40), (-140, -40)]
    n = 0
    for k, (cx, cy) in enumerate(spots):
        if exclusion(np.array([cx]), np.array([cy]))[0]: continue
        for j in range(rng.integers(3, 6)):
            a = rng.uniform(0, 6.28); r = rng.uniform(0, 6)
            x, y = cx + r * math.cos(a), cy + r * math.sin(a)
            me, col = KIT['Spire'][rng.integers(len(KIT['Spire']))]
            h = rng.uniform(8, 16) * (1.0 if j else 1.25); w = h * rng.uniform(0.3, 0.45)
            z = ground_min(x, y, w * 0.5) - 1.5
            ob = instance(me, f'Rock_Fang_{k}_{j}', '30_Rocks', (x, y, z),
                          (rng.uniform(-0.18, 0.18), rng.uniform(-0.18, 0.18), rng.uniform(0, 6.28)), (w, w, h), col)
            ob.material_slots[0].link = 'OBJECT'; ob.material_slots[0].material = mats['rock_red']
            n += 1
    return n


def build(mats):
    make_kit(mats)
    c = place_cliffs(mats); b = place_boulders(mats); f = place_fangs(mats)
    print(f'rocks: cliffs {c}, boulders {b}, fangs {f}')
