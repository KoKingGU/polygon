"""Долина Тлеющего Света — единый источник данных раскладки.

Система координат (как в Blender): X — восток, Y — север, Z — вверх, метры.
При экспорте в glTF/Three.js: x -> x, z -> y, y -> -z (север = -Z, как «вперёд» в игре).
Все остальные скрипты берут координаты только отсюда.
"""
import numpy as np

# ---------------------------------------------------------------- размеры
PLAY_HALF = 330.0        # игровая зона 660x660 м
TERRAIN_HALF = 500.0     # подложка рельефа 1000x1000 м
TERRAIN_STEP = 2.0       # шаг сетки рельефа, м (LOD0 будет 1 м в игровых тайлах на этапе 5)
SEED = 7

# ---------------------------------------------------------------- персонаж (из src/config.js)
PLAYER_HEIGHT = 1.8
PLAYER_RADIUS = 0.35
STEP_HEIGHT = 0.45       # выше — препятствие
MAX_WALK_SLOPE = 0.22    # ~12.4°, комфортный уклон тропы

# ---------------------------------------------------------------- пещера
# Ось пещеры: от начала зала (S) к Арке Рассвета (E). Локальные координаты u (вдоль), v (влево), z (абс.)
CAVE_EXIT = np.array([195.0, -258.0])
CAVE_ANGLE_DEG = 15.0
CAVE_LEN = 215.0
_a = np.radians(CAVE_ANGLE_DEG)
CAVE_START = CAVE_EXIT + CAVE_LEN * np.array([np.cos(_a), np.sin(_a)])
CAVE_UX = (CAVE_EXIT - CAVE_START) / np.linalg.norm(CAVE_EXIT - CAVE_START)
CAVE_UY = np.array([-CAVE_UX[1], CAVE_UX[0]])
CAVE_FLOOR0 = 4.0        # пол зала у старта
CAVE_WATER = 3.2         # уровень подземной реки
TERRACE_H = 40.0         # смотровой уступ у выхода

def cave_to_world(u, v):
    u = np.asarray(u, float); v = np.asarray(v, float)
    x = CAVE_START[0] + u * CAVE_UX[0] + v * CAVE_UY[0]
    y = CAVE_START[1] + u * CAVE_UX[1] + v * CAVE_UY[1]
    return x, y

def world_to_cave(x, y):
    dx = np.asarray(x, float) - CAVE_START[0]; dy = np.asarray(y, float) - CAVE_START[1]
    return dx * CAVE_UX[0] + dy * CAVE_UX[1], dx * CAVE_UY[0] + dy * CAVE_UY[1]

# Зал Тихой Реки: (u, центр v, полуширина, высота свода)
HALL = np.array([[-16, 0, 13, 14], [0, 0, 17, 16], [20, 4, 21, 22], [45, 2, 23, 24],
                 [70, -6, 15, 18], [95, -10, 9, 12], [112, -7, 6, 10], [128, -6, 5, 10]], float)
HALL_FLOOR = np.array([[-20, CAVE_FLOOR0], [118, 5.5], [130, 5.5]], float)
# подземная река (u, v), полуширина 5, уходит в сифон
CAVE_RIVER = np.array([[-40, -12], [-8, -14], [15, -10], [40, -12], [65, -16], [90, -16],
                       [105, -22], [112, -34], [118, -52]], float)
# боковой грот голубых грибов (v, центр u, полуширина, свод, подъём пола)
GROTTO = np.array([[2, 60, 6, 7, 0.3], [12, 60, 5, 6, 0.3], [30, 62, 4.5, 6, 1.0],
                   [46, 56, 8, 9, 2.0], [58, 52, 6, 7, 2.0]], float)
LIGHT_WELL = (52.0, -2.0, 4.5)   # u, v, радиус
# Ущелье Лестниц: (u, центр v, полуширина у пола)
GORGE = np.array([[116, -6, 4.5], [128, -4, 4.5], [140, 0, 4.0], [165, 6, 3.6],
                  [190, 4, 3.6], [215, 0, 4.2], [235, 0, 5.0]], float)
# пролёты лестницы: (u начала, число ступеней), подъём 0.18, проступь 0.42
STEP_RISE, STEP_RUN = 0.18, 0.42
FLIGHTS = [(124.0, 62), (154.0, 62), (184.0, 68)]
# каменные мосты над ущельем — дают арки: (u центр, полудлина, высота свода над полом)
GORGE_BRIDGES = [(124.0, 6.0, 10.0), (160.5, 3.5, 9.0), (212.0, 5.0, 13.0)]
CAVE_START_SPOT = (4.0, 6.0)     # где герой просыпается
CAVE_FIGHT0 = (82.0, -2.0, 9.0)  # u, v, радиус арены

def gorge_floor(u):
    """Высота пола ущелья по носикам ступеней (= гладкий пандус для коллизии)."""
    u = np.asarray(u, float)
    z = np.interp(u, HALL_FLOOR[:, 0], HALL_FLOOR[:, 1])
    b = 5.5
    for (u0, n) in FLIGHTS:
        k = np.clip((u - u0) / STEP_RUN, 0, n)
        z = np.where(u >= u0, b + k * STEP_RISE, z)
        b += n * STEP_RISE
    return z

EXIT_FLOOR = 5.5 + sum(n for _, n in FLIGHTS) * STEP_RISE   # ≈ 40.06

# ---------------------------------------------------------------- зоны долины (центр, полуоси, поворот°)
ZONES = {
    'meadows':   dict(c=(150, -200), r=(160, 85), rot=15),
    'grove':     dict(c=(140, 120), r=(125, 100), rot=-20),
    'wildwood':  dict(c=(255, 235), r=(85, 90), rot=30),
    'highlands': dict(c=(-225, 145), r=(100, 110), rot=10),
    'mesa':      dict(c=(-10, 190), r=(72, 58), rot=0),
    'lake':      dict(c=(-185, -215), r=(85, 65), rot=0),
    'hamlet':    dict(c=(-28, -40), r=(42, 38), rot=0),
}
MESA_H = 45.0
HAMLET_H = 5.5
GATE = (40.0, 300.0)       # ось седловины перевала (рельеф этапа 2)
GATE_STRUCT = (48.6, 382.0)  # сами ворота (этап 3): в узкой седловине между склонами, обойти нельзя

# река: (x, y, уровень воды, полуширина)
RIVER = np.array([
    [-310, 310, 61, 4], [-276, 262, 57, 4], [-254, 228, 55, 4.5],
    [-252.5, 222, 12, 6.5], [-238, 206, 12, 7],     # водопад 43 м (почти отвесно) и чаша
    [-215, 190, 11, 5], [-160, 120, 8.5, 5.5], [-100, 50, 5.5, 6],
    [-60, -10, 3.6, 6], [-55, -80, 2.2, 6.5], [-110, -150, 1.0, 7],
    [-170, -200, 0.0, 8], [-185, -215, -0.5, 9]], float)
WATERFALL = ((-254, 228, 55), (-252.5, 222, 12))
FALLS_POOL = (-240, 207, 9.0)
LAKE_LEVEL = 0.0
FORD = (-58, -50)
BRIDGE = ((-86, 51), (-108, 56))     # концы настила
# родник из массива пещеры в луга
SPRING = np.array([[270, -140], [240, -148], [205, -158], [170, -160], [140, -155], [125, -150]], float)
SPRING_POND = (122, -150, 11)

# тропы: (x, y); ширина
PATH_MAIN = np.array([
    [183, -262], [176, -242], [158, -220], [125, -203], [92, -182], [60, -152],
    [25, -112], [-5, -78], [-28, -50], [-30, -5], [-20, 40], [15, 66], [55, 86],
    [95, 115], [88, 140], [55, 152], [25, 160], [6, 170], [-8, 188], [-10, 215],
    [-2, 240], [18, 268], [40, 300], [46, 345], [50, 420]], float)
PATH_BRIDGE = np.array([[-20, 40], [-50, 47], [-86, 51], [-108, 56], [-145, 82],
                        [-175, 112], [-200, 150], [-228, 186], [-232, 196]], float)
PATH_LAKE = np.array([[-28, -50], [-58, -50], [-80, -75], [-98, -105], [-135, -150],
                      [-165, -152], [-185, -150]], float)
PATHS = [('main', PATH_MAIN, 4.5), ('bridge', PATH_BRIDGE, 3.0), ('lake', PATH_LAKE, 3.0)]

# боевые площадки и ровные места: (x, y, радиус, имя)
ARENAS = [(60, -152, 14, 'Fight1_WolfMeadow'), (-62, 49, 9, 'Fight2_BridgeAmbush'),
          (118, 126, 13, 'Fight3_GroveClearing'), (-10, 192, 25, 'Fight4_ObservatoryArena')]
SECRETS = [(-246, 220, 'Secret_BehindWaterfall'), (-215, -240, 'Secret_SunkenShrine'),
           (278, 178, 'Secret_HermitHollow'), (292, -92, 'Secret_CliffLedgeCache')]
OVERLOOK = (CAVE_EXIT[0] - 8, CAVE_EXIT[1] + 2)
LANDMARK_ARCH = (-10.0, 214.0, 38.0)  # x, y, высота
GIANT_TREE = (-60.0, 860.0)

# ---------------------------------------------------------------- шум (numpy, векторный)
def _hash(ix, iy, iz, seed):
    h = (ix.astype(np.int64) * 73856093) ^ (iy.astype(np.int64) * 19349663) ^ (iz.astype(np.int64) * 83492791) ^ (seed * 2654435761)
    h = (h ^ (h >> 13)) * 1274126177
    h = h ^ (h >> 16)
    return (h & 0xFFFFFF).astype(np.float32) / float(0xFFFFFF)

def value_noise(x, y, z=None, seed=0):
    x = np.asarray(x, np.float64); y = np.asarray(y, np.float64)
    z = np.zeros_like(x) if z is None else np.asarray(z, np.float64)
    x, y, z = np.broadcast_arrays(x, y, z)
    xi, yi, zi = np.floor(x), np.floor(y), np.floor(z)
    fx, fy, fz = x - xi, y - yi, z - zi
    fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy); fz = fz * fz * (3 - 2 * fz)
    xi, yi, zi = xi.astype(np.int64), yi.astype(np.int64), zi.astype(np.int64)
    r = 0
    for dx in (0, 1):
        wx = fx if dx else 1 - fx
        for dy in (0, 1):
            wy = fy if dy else 1 - fy
            for dz in (0, 1):
                wz = fz if dz else 1 - fz
                r = r + wx * wy * wz * _hash(xi + dx, yi + dy, zi + dz, seed)
    return r * 2 - 1  # [-1, 1]

def fbm(x, y, z=None, scale=50.0, octaves=4, seed=0, ridged=False):
    tot, amp, norm = 0.0, 1.0, 0.0
    f = 1.0 / scale
    for o in range(octaves):
        n = value_noise(x * f, y * f, None if z is None else z * f, seed + o * 101)
        if ridged:
            n = 1 - np.abs(n); n = n * n
        tot = tot + n * amp; norm += amp; amp *= 0.5; f *= 2.0
    return tot / norm

def smoothstep(e0, e1, x):
    t = np.clip((np.asarray(x, float) - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)

def ellipse_e(x, y, zone):
    cx, cy = zone['c']; rx, ry = zone['r']; a = np.radians(zone['rot'])
    dx, dy = x - cx, y - cy
    u = dx * np.cos(a) + dy * np.sin(a); v = -dx * np.sin(a) + dy * np.cos(a)
    return np.sqrt((u / rx) ** 2 + (v / ry) ** 2)

def polyline_nearest(px, py, pts):
    """Расстояние до ломаной и длина дуги ближайшей точки. px, py — массивы."""
    px = np.asarray(px, float); py = np.asarray(py, float)
    best = np.full(px.shape, np.inf); s_best = np.zeros(px.shape); acc = 0.0
    for i in range(len(pts) - 1):
        a, b = pts[i, :2], pts[i + 1, :2]
        ab = b - a; L = np.hypot(*ab)
        t = np.clip(((px - a[0]) * ab[0] + (py - a[1]) * ab[1]) / (L * L), 0, 1)
        d = np.hypot(px - (a[0] + t * ab[0]), py - (a[1] + t * ab[1]))
        m = d < best
        best = np.where(m, d, best); s_best = np.where(m, acc + t * L, s_best)
        acc += L
    return best, s_best

def polyline_arclen(pts):
    return np.concatenate([[0], np.cumsum(np.hypot(*np.diff(pts[:, :2], axis=0).T))])

def resample(pts, step=1.0):
    s = polyline_arclen(pts); n = max(2, int(s[-1] / step) + 1)
    ss = np.linspace(0, s[-1], n)
    return np.stack([np.interp(ss, s, pts[:, k]) for k in range(pts.shape[1])], 1), ss
