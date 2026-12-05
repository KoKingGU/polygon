"""Этап 2: Пещера Тихой Реки — объёмное поле (SDF) -> поверхность (marching cubes),
стыковка с рельефом (дыры над ущельем и колодцем, подъём массива), ступени, вода, фонари.
Вход: data/terrain_stage2.npz   Выход: data/cave_stage2.npz (+ обновлённый рельеф terrain_stage2b.npz)
"""
import os, sys, numpy as np
from scipy import ndimage
from skimage import measure
sys.path.insert(0, os.path.dirname(__file__))
import layout as L
from layout import smoothstep, fbm
from terrain import bilinear

DATA = os.path.join(os.path.dirname(__file__), '..', 'data')
VOX = 0.5
U0, U1 = -24.0, 240.0
V0, V1 = -58.0, 64.0
Z0, Z1 = -2.0, 150.0
ZCAP = 140.0  # «открытое небо» для колодца и ущелья


def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)


def ellipse_tube(lat, dz, w, c):
    return (np.sqrt((lat / w) ** 2 + (dz / c) ** 2) - 1.0) * np.minimum(w, c) * 0.8


def build_sdf():
    u = np.arange(U0, U1 + 1e-6, VOX)[:, None, None]
    v = np.arange(V0, V1 + 1e-6, VOX)[None, :, None]
    z = np.arange(Z0, Z1 + 1e-6, VOX)[None, None, :]
    shape = (u.shape[0], v.shape[1], z.shape[2])
    print('grid', shape, f'{np.prod(shape) / 1e6:.1f}M voxels')

    # шум на сетке 1.5 м -> растягиваем до 0.5 м (дёшево и гладко)
    cu = np.arange(U0, U1 + 3, 1.5); cv = np.arange(V0, V1 + 3, 1.5); cz = np.arange(Z0, Z1 + 3, 1.5)
    CU, CV, CZ = np.meshgrid(cu, cv, cz, indexing='ij')
    big = fbm(CU, CV, CZ * 1.6, scale=9.0, octaves=3, seed=L.SEED + 50)     # крупные выступы, слоистость
    small = fbm(CU, CV, CZ, scale=3.0, octaves=2, seed=L.SEED + 51)
    nz = (2.0 * big + 0.45 * small).astype(np.float32)
    zoom = [shape[i] / nz.shape[i] for i in range(3)]
    noise = ndimage.zoom(nz, zoom, order=1)[:shape[0], :shape[1], :shape[2]]
    del CU, CV, CZ, big, small, nz

    uu = u[:, 0, 0]
    # --- зал
    f = np.interp(uu, L.HALL_FLOOR[:, 0], L.HALL_FLOOR[:, 1])[:, None, None]
    vc = np.interp(uu, L.HALL[:, 0], L.HALL[:, 1])[:, None, None]
    w = np.interp(uu, L.HALL[:, 0], L.HALL[:, 2])[:, None, None]
    c = np.interp(uu, L.HALL[:, 0], L.HALL[:, 3])[:, None, None]
    hall = ellipse_tube(v - vc, z - f, w, c)
    hall = np.maximum(hall, f - z)
    hall = np.maximum(hall, np.maximum(-(u - L.HALL[0, 0] + 2), u - 130))
    # --- подземная река
    vr = np.interp(uu, L.CAVE_RIVER[:, 0], L.CAVE_RIVER[:, 1])[:, None, None]
    river = ellipse_tube(v - vr, z - (L.CAVE_WATER - 0.2), 5.0, 2.6)
    river = np.maximum(river, np.maximum(-(u - L.CAVE_RIVER[0, 0]), u - L.CAVE_RIVER[-1, 0]))
    # --- грот (вдоль v)
    vv = v[0, :, 0]
    g = L.GROTTO
    ugc = np.interp(vv, g[:, 0], g[:, 1])[None, :, None]
    gw = np.interp(vv, g[:, 0], g[:, 2])[None, :, None]
    gc = np.interp(vv, g[:, 0], g[:, 3])[None, :, None]
    gf = (np.interp(60, L.HALL_FLOOR[:, 0], L.HALL_FLOOR[:, 1]) + np.interp(vv, g[:, 0], g[:, 4]))[None, :, None]
    grotto = ellipse_tube(u - ugc, z - gf, gw, gc)
    grotto = np.maximum(grotto, gf - z)
    grotto = np.maximum(grotto, np.maximum(-(v - g[0, 0]), v - g[-1, 0]))
    # --- световой колодец
    wu, wv, wr = L.LIGHT_WELL
    well = np.sqrt((u - wu) ** 2 + (v - wv) ** 2) - wr
    well = np.maximum(well, (f + 12) - z)
    # --- ущелье лестниц (открыто сверху)
    gfz = L.gorge_floor(uu)[:, None, None]
    gvc = np.interp(uu, L.GORGE[:, 0], L.GORGE[:, 1])[:, None, None]
    gww = np.interp(uu, L.GORGE[:, 0], L.GORGE[:, 2])[:, None, None]
    gorge = np.abs(v - gvc) - (gww + 0.07 * np.maximum(z - gfz, 0))
    gorge = np.maximum(gorge, (gfz - 0.08) - z)
    gorge = np.maximum(gorge, np.maximum(-(u - 114), u - (L.GORGE[-1, 0])))

    void = smin(hall, river, 2.0)
    void = smin(void, grotto, 2.0)
    void = smin(void, well, 2.5)
    void = smin(void, gorge, 1.5)
    # каменные мосты-арки
    for (bu, bh, bz) in L.GORGE_BRIDGES:
        zb = float(L.gorge_floor(bu)) + bz
        solid = np.maximum(np.abs(u - bu) - bh, zb - z)
        # своды арки чуть скруглены
        solid = np.maximum(solid, -(z - zb) + 0 * u)
        void = np.maximum(void, -solid)
    # потолок для «открытых» частей
    void = np.maximum(void, z - ZCAP)

    # пол оставляем ровным: шум действует только выше 0.4 м над полом
    floor_here = np.where(u < 116, f, gfz)
    wgt = smoothstep(0.4, 2.5, z - floor_here)
    # под водой и в русле — мягкий шум
    void = void + noise * wgt
    # сталактиты: острые выступы под сводом (усиление шума сверху)
    return void.astype(np.float32), (U0, V0, Z0)


def main():
    T = np.load(os.path.join(DATA, 'terrain_stage2.npz'))
    xs, H = T['xs'], T['H'].astype(np.float64)
    sdf, (u0, v0, z0) = build_sdf()
    nu, nv, nz = sdf.shape
    us = u0 + np.arange(nu) * VOX; vs = v0 + np.arange(nv) * VOX; zs = z0 + np.arange(nz) * VOX
    inside = sdf < 0
    any_void = inside.any(axis=2)
    ztop = np.where(any_void, zs[np.clip(nz - 1 - np.argmax(inside[:, :, ::-1], axis=2), 0, nz - 1)], -1e9)
    zbot = np.where(any_void, zs[np.argmax(inside, axis=2)], 1e9)
    open_col = ztop >= 80.0   # закрытые своды не выше ~60 м; всё выше — открыто в небо

    # --- рельеф: массив должен накрывать закрытые своды с запасом 6 м
    X, Y = np.meshgrid(xs, xs)
    TU, TV = L.world_to_cave(X, Y)
    iu = np.clip(np.round((TU - u0) / VOX).astype(int), 0, nu - 1)
    iv = np.clip(np.round((TV - v0) / VOX).astype(int), 0, nv - 1)
    inb = (TU >= u0) & (TU <= us[-1]) & (TV >= v0) & (TV <= vs[-1])
    need = np.where(inb & any_void[iu, iv] & ~open_col[iu, iv], ztop[iu, iv] + 6.0, -1e9)
    need = ndimage.maximum_filter(need, size=5)
    need_s = ndimage.gaussian_filter(np.where(need > -1e8, need, 0), 2)
    raise_to = np.where(need > -1e8, np.maximum(need, need_s), -1e9)
    raised = (H < raise_to).sum()
    H = np.maximum(H, raise_to)
    # провал-воронка над световым колодцем: шахта ~14 м вместо ~100 м
    wx_, wy_ = L.cave_to_world(L.LIGHT_WELL[0], L.LIGHT_WELL[1])
    dw = np.hypot(X - wx_, Y - wy_)
    crater = 42.0 + 0.9 * np.maximum(dw - 6, 0) ** 1.15
    H = np.where(dw < 120, np.minimum(H, crater), H)
    print('terrain cells raised over cave:', int(raised))

    # --- marching cubes
    pad = np.pad(sdf, 1, mode='constant', constant_values=5.0)
    verts, faces, normals, _ = measure.marching_cubes(pad, level=0.0, spacing=(VOX, VOX, VOX))
    verts = verts - VOX + np.array([u0, v0, z0])
    # нормали — внутрь пустоты (к игроку): проверяем по полю
    tri = verts[faces]
    cen = tri.mean(1)
    fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    fn /= np.linalg.norm(fn, axis=1, keepdims=True) + 1e-12

    def sample(p):
        idx = [(p[:, 0] - u0) / VOX, (p[:, 1] - v0) / VOX, (p[:, 2] - z0) / VOX]
        return ndimage.map_coordinates(sdf, idx, order=1, mode='nearest')
    probe = sample(cen[::97] + fn[::97] * 0.4)
    if np.median(probe) > 0:
        faces = faces[:, ::-1]; fn = -fn
    print('MC tris', len(faces))

    # мировые координаты
    wx, wy = L.cave_to_world(verts[:, 0], verts[:, 1])
    W = np.column_stack([wx, wy, verts[:, 2]])
    cw = W[faces].mean(1)
    Hc = bilinear(H, xs, cw[:, 0], cw[:, 1])
    cu_, cv_ = cen[:, 0], cen[:, 1]
    ciu = np.clip(np.round((cu_ - u0) / VOX).astype(int), 0, nu - 1)
    civ = np.clip(np.round((cv_ - v0) / VOX).astype(int), 0, nv - 1)
    floor_col = zbot[ciu, civ]
    covered = Hc > floor_col + 5.0
    keep = np.where(covered, cen[:, 2] < Hc + 1.5, cen[:, 2] < Hc - 0.1)
    # пол, совпадающий с рельефом (уступ у выхода) — убираем, там лежит рельеф
    keep &= ~((~covered) & (fn[:, 2] > 0.6) & (cen[:, 2] > Hc - 1.0))
    faces = faces[keep]
    used = np.unique(faces)
    remap = -np.ones(len(W), int); remap[used] = np.arange(len(used))
    W = W[used]; faces = remap[faces]
    print('cave tris after trim', len(faces))

    # --- дыры в рельефе (квады, центр которых внутри пустоты выше пола)
    cxq = 0.5 * (X[:-1, :-1] + X[1:, 1:]); cyq = 0.5 * (Y[:-1, :-1] + Y[1:, 1:])
    hq = 0.25 * (H[:-1, :-1] + H[1:, :-1] + H[:-1, 1:] + H[1:, 1:])
    qu, qv = L.world_to_cave(cxq, cyq)
    qin = (qu > u0) & (qu < us[-1]) & (qv > v0) & (qv < vs[-1])
    hole = np.zeros(hq.shape, bool)
    idx = np.nonzero(qin)
    pts = np.column_stack([qu[idx], qv[idx], hq[idx]])
    s = sample(pts)
    qiu = np.clip(np.round((pts[:, 0] - u0) / VOX).astype(int), 0, nu - 1)
    qiv = np.clip(np.round((pts[:, 1] - v0) / VOX).astype(int), 0, nv - 1)
    fl = zbot[qiu, qiv]
    hole[idx] = (s < 0) & (pts[:, 2] > fl + 1.0)
    print('terrain quads removed (openings):', int(hole.sum()))

    # --- ступени (отдельные плиты, иногда расколотые на 2–3 части)
    rng = np.random.default_rng(L.SEED)
    box_v, box_f = [], []

    def add_box(cx, cy, cz, sx, sy, sz, yaw):
        ca, sa = np.cos(yaw), np.sin(yaw)
        corners = np.array([[a, b, cc] for a in (-sx / 2, sx / 2) for b in (-sy / 2, sy / 2) for cc in (0, sz)])
        wx_ = cx + corners[:, 0] * ca - corners[:, 1] * sa
        wy_ = cy + corners[:, 0] * sa + corners[:, 1] * ca
        base = sum(len(b) for b in box_v)
        box_v.append(np.column_stack([wx_, wy_, cz - sz + corners[:, 2]]))
        q = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]
        box_f.append(np.array(q) + base)

    b = 5.5
    for (fu0, n) in L.FLIGHTS:
        for i in range(n):
            ua = fu0 + (i + 0.5) * L.STEP_RUN
            top = b + (i + 1) * L.STEP_RISE + rng.uniform(-0.015, 0.015)
            vcen = np.interp(ua, L.GORGE[:, 0], L.GORGE[:, 1])
            half = np.interp(ua, L.GORGE[:, 0], L.GORGE[:, 2]) - 0.25
            du = 0.5
            p0 = np.array(L.cave_to_world(ua - du, np.interp(ua - du, L.GORGE[:, 0], L.GORGE[:, 1])))
            p1 = np.array(L.cave_to_world(ua + du, np.interp(ua + du, L.GORGE[:, 0], L.GORGE[:, 1])))
            yaw = np.arctan2(*(p1 - p0)[::-1])
            # раскол на части по ширине
            parts = rng.choice([1, 2, 3], p=[0.45, 0.4, 0.15])
            edges = np.sort(np.concatenate([[-half, half], rng.uniform(-half * 0.6, half * 0.6, parts - 1)]))
            for k in range(parts):
                va, vb = edges[k] + 0.03, edges[k + 1] - 0.03
                vm = vcen + 0.5 * (va + vb)
                cx, cy = L.cave_to_world(ua + rng.uniform(-0.02, 0.02), vm)
                add_box(cx, cy, top + rng.uniform(-0.02, 0.01), L.STEP_RUN + 0.06, vb - va, 0.55,
                        yaw + rng.uniform(-0.03, 0.03))
        b += n * L.STEP_RISE
    stairs_v = np.concatenate(box_v); stairs_f = np.concatenate(box_f)

    # --- вода в пещере (лента вдоль подземной реки)
    rp = L.CAVE_RIVER
    rr, _ = L.resample(rp, 1.0)
    left, right = [], []
    for i in range(len(rr)):
        a = rr[max(i - 1, 0)]; c_ = rr[min(i + 1, len(rr) - 1)]
        t = (c_ - a) / np.linalg.norm(c_ - a); nrm = np.array([-t[1], t[0]])
        left.append(rr[i] + nrm * 6.5); right.append(rr[i] - nrm * 6.5)
    strip = np.array(left + right)
    sx_, sy_ = L.cave_to_world(strip[:, 0], strip[:, 1])
    water_v = np.column_stack([sx_, sy_, np.full(len(strip), L.CAVE_WATER)])
    n = len(rr)
    water_f = np.array([[i, i + 1, n + i + 1, n + i] for i in range(n - 1)])

    # --- фонари вдоль тропы зала и лампадки в нишах ущелья
    walk = np.array([[2, 6], [20, 12], [42, 10], [60, 4], [80, -3], [100, -4], [116, -5]], float)
    lanterns = []
    for k, (a, bb) in enumerate(walk[1:]):
        side = 3.2 if k % 2 == 0 else -3.2
        lx, ly = L.cave_to_world(a, bb + side)
        lz = float(np.interp(a, L.HALL_FLOOR[:, 0], L.HALL_FLOOR[:, 1]))
        lanterns.append([lx, ly, lz])
    lamps = []
    for ua in np.arange(126, 214, 7.5):
        side = 1 if int(ua) % 2 else -1
        vcen = np.interp(ua, L.GORGE[:, 0], L.GORGE[:, 1]); half = np.interp(ua, L.GORGE[:, 0], L.GORGE[:, 2])
        lx, ly = L.cave_to_world(ua, vcen + side * (half - 0.35))
        lamps.append([lx, ly, float(L.gorge_floor(ua)) + 0.1])

    # --- тропа игрока в пещере (для проверок и камеры)
    route = []
    for a in np.arange(0, 225, 1.0):
        if a <= 116:
            vb = np.interp(a, walk[:, 0], walk[:, 1]); zf = np.interp(a, L.HALL_FLOOR[:, 0], L.HALL_FLOOR[:, 1])
        else:
            vb = np.interp(a, L.GORGE[:, 0], L.GORGE[:, 1]); zf = float(L.gorge_floor(a))
        x_, y_ = L.cave_to_world(a, vb)
        route.append([x_, y_, zf, a, vb])
    route = np.array(route)
    # просвет над тропой
    clear = []
    for (x_, y_, zf, a, vb) in route:
        i_ = int(np.clip(round((a - u0) / VOX), 0, nu - 1)); j_ = int(np.clip(round((vb - v0) / VOX), 0, nv - 1))
        col = inside[i_, j_]
        k0 = int(np.clip(round((zf + 0.3 - z0) / VOX), 0, nz - 1))
        k = k0
        while k < nz and col[k]:
            k += 1
        # ширина на высоте 1 м
        kk = int(np.clip(round((zf + 1.0 - z0) / VOX), 0, nz - 1))
        row = inside[i_, :, kk]
        jl = j_; jr = j_
        while jl > 0 and row[jl - 1]: jl -= 1
        while jr < nv - 1 and row[jr + 1]: jr += 1
        clear.append([zs[min(k, nz - 1)] - zf, (jr - jl + 1) * VOX])
    clear = np.array(clear)

    np.savez_compressed(os.path.join(DATA, 'cave_stage2.npz'), verts=W.astype(np.float32), faces=faces.astype(np.int32),
                        stairs_v=stairs_v.astype(np.float32), stairs_f=stairs_f.astype(np.int32),
                        water_v=water_v.astype(np.float32), water_f=water_f.astype(np.int32),
                        lanterns=np.array(lanterns), lamps=np.array(lamps), route=route, clearance=clear,
                        well=np.array(L.cave_to_world(L.LIGHT_WELL[0], L.LIGHT_WELL[1])))
    np.savez_compressed(os.path.join(DATA, 'terrain_stage2b.npz'), xs=xs, H=H.astype(np.float32), hole=hole,
                        **{k: T[k] for k in T.files if k not in ('xs', 'H')})
    print('min headroom on route %.1f m, min width %.1f m' % (clear[:, 0].min(), clear[:, 1].min()))


if __name__ == '__main__':
    main()
