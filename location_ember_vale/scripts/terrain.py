"""Этап 2: карта высот долины + маски зон -> data/terrain.npz
Запуск: python terrain.py   (нужен только numpy)
"""
import os, sys, numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import layout as L
from layout import smoothstep, fbm, ellipse_e, polyline_nearest, resample

OUT = os.path.join(os.path.dirname(__file__), '..', 'data')


def grid():
    n = int(2 * L.TERRAIN_HALF / L.TERRAIN_STEP) + 1
    xs = np.linspace(-L.TERRAIN_HALF, L.TERRAIN_HALF, n)
    X, Y = np.meshgrid(xs, xs)  # [j, i] = (y, x)
    return xs, X, Y


def bilinear(H, xs, x, y):
    step = xs[1] - xs[0]
    fx = np.clip((np.asarray(x) - xs[0]) / step, 0, len(xs) - 1.001)
    fy = np.clip((np.asarray(y) - xs[0]) / step, 0, len(xs) - 1.001)
    i, j = np.floor(fx).astype(int), np.floor(fy).astype(int)
    tx, ty = fx - i, fy - j
    return (H[j, i] * (1 - tx) * (1 - ty) + H[j, i + 1] * tx * (1 - ty)
            + H[j + 1, i] * (1 - tx) * ty + H[j + 1, i + 1] * tx * ty)


def slope_limit(h, ds, m, passes=6, fixed=None):
    """Ограничение уклона |dh/ds| <= m; точки fixed не меняются (закреплены)."""
    h = h.copy(); fixed = np.zeros(len(h), bool) if fixed is None else fixed
    for _ in range(passes):
        for i in range(1, len(h)):
            if not fixed[i]: h[i] = np.clip(h[i], h[i - 1] - m * ds, h[i - 1] + m * ds)
        for i in range(len(h) - 2, -1, -1):
            if not fixed[i]: h[i] = np.clip(h[i], h[i + 1] - m * ds, h[i + 1] + m * ds)
    return h


def gauss_smooth(h, sigma):
    k = np.arange(-3 * sigma, 3 * sigma + 1)
    w = np.exp(-0.5 * (k / sigma) ** 2); w /= w.sum()
    p = np.pad(h, len(k) // 2, mode='edge')
    return np.convolve(p, w, mode='valid')


def build():
    xs, X, Y = grid()
    S = L.SEED
    masks = {}
    # --- базовый холмистый рельеф
    H = 11 + 10 * fbm(X, Y, scale=140, octaves=3, seed=S) + 4.0 * fbm(X, Y, scale=45, octaves=3, seed=S + 9)
    # искажение координат, чтобы края зон не были ровными эллипсами
    WX = X + 28 * fbm(X, Y, scale=90, octaves=3, seed=S + 31)
    WY = Y + 28 * fbm(X, Y, scale=90, octaves=3, seed=S + 32)

    def blend(target, w, name=None):
        nonlocal H
        H = H * (1 - w) + target * w
        if name: masks[name] = np.maximum(masks.get(name, 0), w)

    z = L.ZONES
    # луга: мягкие длинные холмы
    e = ellipse_e(WX, WY, z['meadows'])
    blend(15 + 9 * fbm(X, Y, scale=60, octaves=3, seed=S + 1), smoothstep(1.25, 0.8, e), 'meadows')
    # роща: холмистее и выше
    e = ellipse_e(WX, WY, z['grove'])
    blend(24 + 12 * fbm(X, Y, scale=48, octaves=3, seed=S + 2), smoothstep(1.3, 0.8, e), 'grove')
    e = ellipse_e(WX, WY, z['wildwood'])
    blend(30 + 11 * fbm(X, Y, scale=55, octaves=3, seed=S + 3), smoothstep(1.4, 0.8, e), 'wildwood')
    # высокогорье: плато с гребнями
    e = ellipse_e(WX, WY, z['highlands'])
    blend(60 + 16 * fbm(X, Y, scale=40, octaves=4, seed=S + 4, ridged=True), smoothstep(1.15, 0.8, e), 'highlands')
    # меса обсерватории: плоская вершина, крутые стены
    e = ellipse_e(WX, WY, z['mesa'])
    blend(L.MESA_H + 0.4 * fbm(X, Y, scale=12, seed=S + 5), smoothstep(1.09, 0.97, e), 'mesa')
    masks['mesa_skirt'] = smoothstep(1.35, 1.05, e) * (1 - smoothstep(1.09, 0.97, e))

    # массив над пещерой (в локальных координатах пещеры)
    u, v = L.world_to_cave(X, Y)
    nu = 6 * fbm(X, Y, scale=25, octaves=3, seed=S + 33)
    # к выходу массив сужается в отрог (с севера), чтобы уступ стал мысом с обзором долины
    lim = np.where(v < 0, np.interp(u, [-40, 110, 175, 230], [80, 75, 28, 24]), 80.0)
    lat = np.abs(v) + 18 * fbm(X, Y, scale=60, seed=S + 34)
    m = smoothstep(lim + 40, lim, lat) * smoothstep(224, 213, u + nu) * smoothstep(-120, -40, u)
    blend(76 + 9 * fbm(X, Y, scale=30, octaves=3, seed=S + 6), m, 'massif')
    # смотровой уступ перед Аркой Рассвета
    tx, ty = L.cave_to_world(L.CAVE_LEN + 9, 0)
    d = np.hypot(X - tx, Y - ty)
    blend(np.full_like(H, L.EXIT_FLOOR), smoothstep(20, 13, d), 'terrace')

    # кольцо гор за краем игровой зоны (скруглённый квадрат)
    dq = (np.abs(X) ** 6 + np.abs(Y) ** 6) ** (1 / 6)
    notch = np.exp(-((X - L.GATE[0]) / 28) ** 2) * smoothstep(255, 300, Y)
    dq = dq + 30 * fbm(X, Y, scale=110, octaves=3, seed=S + 35)
    rise = smoothstep(305, 480, dq) ** 1.25 * 220 + smoothstep(300, 420, dq) * 110 * fbm(WX, WY, scale=120, octaves=5, seed=S + 7, ridged=True)
    rise *= (1 - 0.85 * notch)
    H = np.maximum(H, H + rise)
    masks['ring'] = smoothstep(310, 380, dq)
    # перевал: дорога за воротами
    blend(np.full_like(H, 52.0) + 0.02 * (Y - 300), np.exp(-((X - L.GATE[0] - 0.02 * (Y - 300)) / 10) ** 2) * smoothstep(290, 310, Y), 'pass')

    # хутор: ровная терраса
    e = ellipse_e(WX, WY, z['hamlet'])
    blend(L.HAMLET_H + 0.6 * fbm(X, Y, scale=25, seed=S + 8), smoothstep(1.35, 0.85, e), 'hamlet')

    # озеро
    e = ellipse_e(WX, WY, z['lake'])
    blend(np.full_like(H, -4.5) + 1.0 * fbm(X, Y, scale=30, seed=S + 10), smoothstep(1.15, 0.6, e), 'lake')
    # затопленное святилище — отмель
    sx, sy, _ = L.SECRETS[1]
    d = np.hypot(X - sx, Y - sy)
    H = np.where(d < 14, H * (1 - smoothstep(14, 8, d)) + (-1.4) * smoothstep(14, 8, d), H)

    # ---- река: каньон / берега (до троп), затем русло (после троп)
    rv = L.RIVER
    rs, _ = resample(rv, 1.0)
    dr, sr = polyline_nearest(X, Y, rv)
    s_arc = L.polyline_arclen(rv)
    surf = np.interp(sr, s_arc, rv[:, 2]); hw = np.interp(sr, s_arc, rv[:, 3])
    hi_mask = masks['highlands']
    k = 0.35 + 1.15 * np.maximum(hi_mask, masks['ring'])
    hi = surf + 1.0 + k * np.maximum(0, dr - (hw + 6)) + 4.0 * np.maximum(0, dr - 55)
    near = dr < 160
    H = np.where(near, np.minimum(H, hi), H)
    lo = surf + 0.7
    H = np.where((dr > hw) & (dr < hw + 14) & (H < lo) & (masks['lake'] < 0.15), lo, H)
    masks['riverbank'] = smoothstep(hw + 10, hw + 2, dr)

    # ---- ровные площадки для боя
    arena_h = []
    for (ax, ay, r, nm) in L.ARENAS:
        d = np.hypot(X - ax, Y - ay)
        tgt = H[d < r * 1.6].mean()
        if nm == 'Fight4_ObservatoryArena':
            tgt = L.MESA_H
        w = smoothstep(r + 16, r, d)
        H = H * (1 - w) + tgt * w
        arena_h.append(tgt)

    # ---- тропы с ограничением уклона
    path_info = {}
    path_mask = np.zeros_like(H)
    for name, pts, width in L.PATHS:
        P, ss = resample(pts, 1.0)
        h = bilinear(H, xs, P[:, 0], P[:, 1])
        h = gauss_smooth(h, 6)
        # закреплённые высоты: начало у Арки Рассвета и площадки боя, через которые идёт тропа
        pin = np.full(len(h), np.nan)
        if name == 'main':
            pin[:6] = L.EXIT_FLOOR
        for (ax, ay, r, nm), ah in zip(L.ARENAS, arena_h):
            pin[np.hypot(P[:, 0] - ax, P[:, 1] - ay) < r] = ah
        fixed = ~np.isnan(pin)
        h = np.where(fixed, pin, h)
        h = slope_limit(h, 1.0, L.MAX_WALK_SLOPE, passes=8, fixed=fixed)
        bad = np.abs(np.diff(h)) > L.MAX_WALK_SLOPE + 1e-3
        if bad.any(): print(f'  !! {name}: закрепления конфликтуют по уклону у', P[np.nonzero(bad)[0][:3], :2].round())
        dp, sp = polyline_nearest(X, Y, P)
        hp = np.interp(sp, ss, h)
        w = smoothstep(width / 2 + 9, width / 2 + 0.8, dp)
        for (ax, ay, r, nm) in L.ARENAS:
            w = w * (1 - smoothstep(r - 1, r - 4, np.hypot(X - ax, Y - ay)))
        H = H * (1 - w) + hp * w
        path_mask = np.maximum(path_mask, smoothstep(width / 2 + 0.6, width / 2 - 0.6, dp))
        path_info[name] = np.column_stack([P, h])
    masks['path'] = path_mask

    # ---- русло реки (поверх троп — так у моста появляется пролёт, а у брода — мелководье)
    df = np.hypot(X - L.FORD[0], Y - L.FORD[1])
    depth = 1.7 - 1.3 * smoothstep(10, 4, df)
    bed = surf - depth * (1 - np.clip(dr / hw, 0, 1) ** 2)
    H = np.where(dr < hw, np.minimum(H, bed), H)
    H = np.where((dr >= hw) & (dr < hw + 1.5), np.minimum(H, surf + 0.25), H)
    # чаша под водопадом
    px, py, pr = L.FALLS_POOL
    d = np.hypot(X - px, Y - py)
    H = np.where(d < pr, np.minimum(H, 12 - 2.5 * (1 - (d / pr) ** 2)), H)
    H = np.where((d >= pr) & (d < pr + 3), np.maximum(np.minimum(H, 12.6), 12.3), H)

    # ---- родник из массива в луга (уровень — по рельефу, монотонно вниз)
    P, ss = resample(L.SPRING, 1.0)
    h = gauss_smooth(bilinear(H, xs, P[:, 0], P[:, 1]), 5) - 0.6
    h = np.minimum.accumulate(h)
    sx_, sy_, sr_ = L.SPRING_POND
    pond_level = h[-1]
    dp, sp = polyline_nearest(X, Y, P)
    hp = np.interp(sp, ss, h)
    H = np.where(dp < 1.6, np.minimum(H, hp - 0.5 * (1 - (dp / 1.6) ** 2)), H)
    H = np.where((dp >= 1.6) & (dp < 4), np.maximum(H, hp + 0.25), H)
    d = np.hypot(X - sx_, Y - sy_)
    H = np.where(d < sr_, np.minimum(H, pond_level - 1.2 * (1 - (d / sr_) ** 2)), H)
    stream = np.column_stack([P, h])
    masks['stream'] = smoothstep(3.0, 1.0, dp)

    # ---- сглаживание «пил» на очень крутых склонах (артефакт сетки 2 м); тропы и русло не трогаем
    from scipy import ndimage
    gy, gx = np.gradient(H, L.TERRAIN_STEP)
    steep = smoothstep(1.3, 2.6, np.hypot(gx, gy)) * (1 - masks['path']) * (1 - masks['riverbank'])
    steep = ndimage.gaussian_filter(steep, 1.0)
    H = H * (1 - steep) + ndimage.gaussian_filter(H, 1.6) * steep

    # ---- уклон для раскраски
    gy, gx = np.gradient(H, L.TERRAIN_STEP)
    slope = np.hypot(gx, gy)
    masks['slope'] = slope
    masks['shore'] = ((H < L.LAKE_LEVEL + 1.2) & (masks['lake'] > 0.1)).astype(float)

    return xs, H, masks, path_info, stream, pond_level


if __name__ == '__main__':
    xs, H, masks, paths, stream, pond = build()
    os.makedirs(OUT, exist_ok=True)
    np.savez_compressed(os.path.join(OUT, 'terrain_stage2.npz'), xs=xs, H=H.astype(np.float32),
                        **{'m_' + k: v.astype(np.float32) for k, v in masks.items()},
                        **{'path_' + k: v for k, v in paths.items()}, stream=stream, pond=pond)
    print('H range', H.min(), H.max(), 'grid', H.shape)
    for k, v in paths.items():
        sl = np.abs(np.diff(v[:, 2]))
        print(f'path {k}: len {len(v)} m, max slope {sl.max():.3f}, start h {v[0, 2]:.1f}, end h {v[-1, 2]:.1f}')
