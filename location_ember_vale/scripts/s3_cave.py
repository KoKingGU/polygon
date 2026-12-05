"""Этап 3: убранство пещеры — сталактиты, сталагмиты, натёчные колонны, обвалившиеся глыбы.
Размещение лучами по готовой оболочке Cave_Shell: потолок/пол ищутся raycast'ом, маршрут и река остаются свободны."""
import math, numpy as np
import bpy, bmesh
from mathutils import Vector, Matrix, noise
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
from s3_common import *
import layout as L

ROUTE_HEADROOM = 4.2        # над тропой: рост 1.8 + прыжок + запас


def drip_kit(mats):
    """Натёки: конусы-«сосульки» с гранями и лёгким изгибом (база в z=0, кончик в z=-1)."""
    rng = np.random.default_rng(L.SEED + 340)
    out = []
    kc = coll('Kit_Cave_Source'); kc.hide_render = True
    for i in range(5):
        bm = bmesh.new(); seg = 7; rows = 6
        rr = []
        bend = Vector((rng.uniform(-0.08, 0.08), rng.uniform(-0.08, 0.08), 0))
        for j in range(rows + 1):
            t = j / rows
            # 0–2: сосульки сводов (скруглённый кончик), 3–4: тупые натёчные «свечи» для пола
            r = (0.5 * (1 - t) ** 0.85 + 0.03) if i < 3 else (0.5 * max(0.0, 1 - t ** 2.4) ** 0.55 + 0.04)
            ring = []
            for k in range(seg):
                a = 2 * math.pi * k / seg + j * 0.35
                q = 1 + 0.18 * math.sin(3 * a + i) * (1 - t)
                ring.append(bm.verts.new(Vector((r * q * math.cos(a), r * q * math.sin(a), -t)) + bend * t * t))
            rr.append(ring)
        for j in range(rows):
            for k in range(seg):
                k2 = (k + 1) % seg
                bm.faces.new([rr[j][k], rr[j + 1][k], rr[j + 1][k2], rr[j][k2]])
        bm.faces.new(rr[0])
        tip = bm.verts.new(bend + Vector((0, 0, -1.03 if i < 3 else -1.0)))
        for k in range(seg):
            bm.faces.new([rr[-1][k], tip, rr[-1][(k + 1) % seg]])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        me = bpy.data.meshes.new(f'KIT_Cave_Drip_{i:02d}'); bm.to_mesh(me); bm.free()
        me.materials.append(mats['rock_cave'])
        kc.objects.link(bpy.data.objects.new(me.name, me))
        out.append(me)
    # колонна: две встречные сосульки, сросшиеся перехватом
    bm = bmesh.new(); seg = 9; rows = 10; rr = []
    for j in range(rows + 1):
        t = j / rows
        r = 0.22 + 0.5 * (abs(t - 0.5) * 2) ** 1.6 + 0.05 * math.sin(t * 19)
        rr.append([bm.verts.new((r * math.cos(2 * math.pi * k / seg), r * math.sin(2 * math.pi * k / seg), t)) for k in range(seg)])
    for j in range(rows):
        for k in range(seg):
            k2 = (k + 1) % seg
            bm.faces.new([rr[j][k], rr[j][k2], rr[j + 1][k2], rr[j + 1][k]])
    bm.faces.new(rr[0][::-1]); bm.faces.new(rr[-1])
    me = bpy.data.meshes.new('KIT_Cave_Column'); bm.to_mesh(me); bm.free(); me.materials.append(mats['rock_cave'])
    kc.objects.link(bpy.data.objects.new(me.name, me))
    return out, me


def build(mats, rock_kit):
    shell = bpy.data.objects['Cave_Shell']
    dg = bpy.context.evaluated_depsgraph_get()
    bvh = BVHTree.FromObject(shell, dg)
    stairs = bpy.data.objects.get('Cave_Stairs')
    C = np.load(os.path.join(ROOT, 'data', 'cave_stage2.npz'))
    route = C['route']; lant = C['lanterns']
    kd = KDTree(len(route))
    for i, r in enumerate(route): kd.insert((r[0], r[1], 0), i)
    kd.balance()
    kdl = KDTree(len(lant))
    for i, p in enumerate(lant): kdl.insert((p[0], p[1], 0), i)
    kdl.balance()
    well = C['well']
    drips, colm = drip_kit(mats)
    rng = np.random.default_rng(L.SEED + 341)

    # кандидаты: сетка в координатах пещеры (u — вдоль, v — поперёк), только подземная часть
    U, V = np.meshgrid(np.arange(-34, 113, 1.6), np.arange(-40, 75, 1.6))
    U = U.ravel() + rng.uniform(-0.6, 0.6, U.size); V = V.ravel() + rng.uniform(-0.6, 0.6, V.size)
    X, Y = L.cave_to_world(U, V)
    ceil_pts, floor_pts = [], []
    up, dn = Vector((0, 0, 1)), Vector((0, 0, -1))
    for x, y, u, v in zip(X, Y, U, V):
        _, i, dist = kd.find((x, y, 0))
        z0 = route[i][2]
        hit = None
        for zs in (z0 + 2.5, z0 + 7.0, z0 + 14.0):
            hu = bvh.ray_cast(Vector((x, y, zs)), up, 80)
            hd = bvh.ray_cast(Vector((x, y, zs)), dn, 80)
            if hu[0] is None or hd[0] is None: continue
            # изнутри полости — нормали оболочки смотрят внутрь (к нам)
            if hu[1].z > -0.2 or hd[1].z < 0.2: continue
            hit = (hu, hd); break
        if hit is None: continue
        hu, hd = hit
        cz, fz_, gap = hu[0].z, hd[0].z, hu[0].z - hd[0].z
        if gap < 3.5: continue
        ceil_pts.append((x, y, cz, fz_, gap, dist, -hu[1].z, u, v))
        floor_pts.append((x, y, cz, fz_, gap, dist, hd[1].z, u, v))
    print(f'cave samples: {len(ceil_pts)}')

    def river_d(u, v):
        return float(L.polyline_nearest(np.array([u]), np.array([v]), L.CAVE_RIVER[:, :2])[0][0])

    wu, wv = float(well[0]), float(well[1])
    placed = []          # (x, y, r) для разрежения
    def free(x, y, r):
        for (px, py, pr) in placed:
            if (px - x) ** 2 + (py - y) ** 2 < (0.7 * (r + pr)) ** 2: return False
        return True

    # --- сталактиты
    order = rng.permutation(len(ceil_pts)); n_st = 0
    for i in order:
        x, y, cz, fz_, gap, dr, nz, u, v = ceil_pts[i]
        if nz < 0.75 or math.hypot(x - wu, y - wv) < 8: continue
        cl = noise.noise(Vector((x / 11.0, y / 11.0, 0.5)))          # гроздья натёков, между ними — чистый свод
        if rng.random() > (0.75 if cl > 0.15 else 0.06): continue
        ln = float(np.clip(gap * rng.lognormal(-2.0, 0.55), 0.8, 8.0))
        if dr < 5.5:
            ln = min(ln, cz - (fz_ + ROUTE_HEADROOM))
            if ln < 1.0: continue
        r = ln * rng.uniform(0.17, 0.27)
        if not free(x, y, r + 0.4): continue
        me = drips[rng.integers(3)]
        sink = 0.6 + r
        instance(me, f'Cave_Stalactite_{n_st:04d}', '01_Cave', (x, y, cz + sink),
                 (rng.uniform(-0.08, 0.08), rng.uniform(-0.08, 0.08), rng.uniform(0, 6.28)), (r * 2, r * 2, ln + sink))
        placed.append((x, y, r)); n_st += 1
        if n_st >= 210: break

    # --- сталагмиты (вне тропы, вне реки, не у фонарей)
    order = rng.permutation(len(floor_pts)); n_sg = 0; placed_g = []
    for i in order:
        x, y, cz, fz_, gap, dr, nz, u, v = floor_pts[i]
        if nz < 0.8 or dr < 6.5 or fz_ < L.CAVE_WATER + 0.35: continue
        if river_d(u, v) < 3.0 or kdl.find((x, y, 0))[2] < 2.5: continue
        if rng.random() > 0.35: continue
        ln = float(np.clip(gap * rng.lognormal(-2.3, 0.5), 0.6, 4.0))
        r = ln * rng.uniform(0.28, 0.42)
        if any((px - x) ** 2 + (py - y) ** 2 < (0.8 * (r + pr) + 0.4) ** 2 for px, py, pr in placed_g): continue
        me = drips[3 + rng.integers(2)]
        sink = 0.3 + r
        ob = instance(me, f'Cave_Stalagmite_{n_sg:04d}', '01_Cave', (x, y, fz_ - sink),
                      (math.pi + rng.uniform(-0.08, 0.08), rng.uniform(-0.08, 0.08), rng.uniform(0, 6.28)), (r * 2, r * 2, ln + sink))
        if r > 0.35:
            collision_box(f'Cave_Stalagmite_{n_sg:04d}', center=(x, y, fz_ + ln * 0.35), size=(r * 1.4, r * 1.4, ln * 0.8))
        placed_g.append((x, y, r)); n_sg += 1
        if n_sg >= 70: break

    # --- колонны: там, где свод невысок и далеко от тропы
    n_c = 0
    for i in rng.permutation(len(floor_pts)):
        x, y, cz, fz_, gap, dr, nz, u, v = floor_pts[i]
        if not (5 < gap < 16) or dr < 6 or fz_ < L.CAVE_WATER + 0.35 or river_d(u, v) < 3.5: continue
        if any((px - x) ** 2 + (py - y) ** 2 < 2.0 ** 2 for px, py, pr in placed_g): continue
        w = rng.uniform(1.3, 2.2)
        instance(colm, f'Cave_Column_{n_c:02d}', '01_Cave', (x, y, fz_ - 0.5),
                 (0, 0, rng.uniform(0, 6.28)), (w, w, gap + 1.2))
        collision_box(f'Cave_Column_{n_c:02d}', center=(x, y, fz_ + gap / 2), size=(w * 0.9, w * 0.9, gap))
        placed_g.append((x, y, w)); n_c += 1
        if n_c >= 9: break

    # --- обвалившиеся глыбы (из скального набора, тёмный материал пещеры)
    n_b = 0
    for i in rng.permutation(len(floor_pts)):
        x, y, cz, fz_, gap, dr, nz, u, v = floor_pts[i]
        if nz < 0.85 or dr < 5 or fz_ < L.CAVE_WATER + 0.35 or river_d(u, v) < 3 or gap < 8: continue
        s = rng.uniform(1.2, 3.0)
        if any((px - x) ** 2 + (py - y) ** 2 < (s + pr + 0.5) ** 2 for px, py, pr in placed_g): continue
        me, col = rock_kit['Boulder'][rng.integers(len(rock_kit['Boulder']))]
        ob = instance(me, f'Cave_FallenBlock_{n_b:02d}', '01_Cave', (x, y, fz_ - 0.25 * s),
                      (rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), rng.uniform(0, 6.28)), (s * 1.5, s * 1.3, s), col)
        ob.material_slots[0].link = 'OBJECT'; ob.material_slots[0].material = mats['rock_cave']
        placed_g.append((x, y, s)); n_b += 1
        if n_b >= 18: break
    print(f'cave dressing: stalactites {n_st}, stalagmites {n_sg}, columns {n_c}, fallen blocks {n_b}')
