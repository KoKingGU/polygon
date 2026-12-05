"""Строит пещеру начала игры — заброшенный храм в природной пещере: большой зал под куполом с колоннами,
резными панелями и каменной чашей (водопад льётся в неё из жёлоба, через щель в своде падает солнце),
ход вдоль ручья с порталами, высеченная лестница вверх по ущелью с обломками храма и скала над всем этим.

Пещера, ущелье и скала — одна поверхность: камень там, где «поле» f < 0, воздух — где f > 0.
Поле собирается из простых форм (ход, зал, ущелье, щель) и шума, потом марширующие кубы
превращают его в сетку. Скрипт пишет:
  assets/cave/cave.glb   — сетка камня кусками (для отсечения), в цвете вершин: R — затенение,
                           G — влажность, B — сколько неба видно, A — оттенок камня
  assets/cave/grid.bin   — карта для игры: высота пола, высота потолка, проходимость, «небо» на уровне тела
  assets/cave/cave.json  — раскладка: ступени, сталактиты, грибы, вода, водопад, луч света, точка появления
Запуск из корня проекта: python3 tools/cave/build.py   (нужны numpy, scipy, scikit-image)"""
import json, os, struct, math, time
import numpy as np
from scipy import ndimage
from skimage import measure

T0 = time.time()
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'assets', 'cave')
LEVEL = json.load(open(os.path.join(ROOT, 'data', 'level.json'), encoding='utf-8'))

VOX = 0.3
X0, X1, Y0, Y1, Z0, Z1 = -14.0, 32.0, -14.0, 18.0, 22.0, 96.0
xs = np.arange(X0, X1 + 1e-6, VOX); ys = np.arange(Y0, Y1 + 1e-6, VOX); zs = np.arange(Z0, Z1 + 1e-6, VOX)
NX, NY, NZ = len(xs), len(ys), len(zs)
X, Y, Z = np.meshgrid(xs.astype(np.float32), ys.astype(np.float32), zs.astype(np.float32), indexing='ij')
rng = np.random.default_rng(7)

sd = np.array(LEVEL.get('lighting', {}).get('sunDirection', [-0.45, 0.75, 0.5]), dtype=float)
SUN = sd / np.linalg.norm(sd)  # к солнцу


def log(*a):
    print(f'[{time.time() - T0:5.1f} с]', *a, flush=True)


# ---------------- шум ----------------
def noise3(cell, seed, order=3):
    """Гладкий шум в каждой точке сетки: случайная решётка с шагом cell (м), кубическая интерполяция."""
    r = np.random.default_rng(seed)
    shape = (int((X1 - X0) / cell) + 5, int((Y1 - Y0) / cell) + 5, int((Z1 - Z0) / cell) + 5)
    coarse = r.standard_normal(shape).astype(np.float32)
    coords = [((xs - X0) / cell + 2), ((ys - Y0) / cell + 2), ((zs - Z0) / cell + 2)]
    out = np.empty((NX, NY, NZ), dtype=np.float32)
    gx, gy = np.meshgrid(coords[0], coords[1], indexing='ij')
    for k in range(NZ):  # по слоям — меньше памяти
        out[:, :, k] = ndimage.map_coordinates(coarse, [gx, gy, np.full_like(gx, coords[2][k])], order=order, mode='nearest')
    return out


def noise2(x, z, cell, seed):
    r = np.random.default_rng(seed)
    shape = (int((X1 - X0) / cell) + 5, int((Z1 - Z0) / cell) + 5)
    coarse = r.standard_normal(shape)
    return ndimage.map_coordinates(coarse, [(x - X0) / cell + 2, (z - Z0) / cell + 2], order=3, mode='nearest')


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def smax(a, b, k):
    h = np.maximum(k - np.abs(a - b), 0) / k
    return np.maximum(a, b) + h * h * k * 0.25


# ---------------- раскладка ----------------
# Ход: (x, z, пол, полуширина, высота)
TUNNEL = [(0.0, 50.3, -10.0, 3.3, 5.0), (-0.6, 55.0, -9.85, 3.6, 5.4), (0.4, 60.0, -9.6, 3.8, 5.8),
          (3.0, 65.0, -9.35, 3.8, 6.0), (5.4, 68.8, -9.1, 3.9, 6.4)]
HALL = dict(c=(13.0, 74.5), r=(12.5, 10.0), floor=-9.0, h=14.0)   # большой храмовый зал под куполом


def hall_q(x, z):
    hx, hz = HALL['c']; rx, rz = HALL['r']
    return ((x - hx) / rx) ** 2 + ((z - hz) / rz) ** 2


def hall_ceil(x, z):
    return HALL['floor'] + HALL['h'] * math.sqrt(max(1 - hall_q(x, z), 0))


C0 = np.array([9.5, hall_ceil(9.5, 78.0) - 0.5, 78.0])   # нижний край щели в своде
SPOT_T = (C0[1] - HALL['floor']) / SUN[1]
SPOT = C0 - SUN * SPOT_T                                 # куда солнце светит через щель
# каменная чаша (бассейн храма) вокруг пятна света; край обломан в сторону хода — оттуда вытекает ручей
POOL = dict(c=(float(SPOT[0]) + 0.3, float(SPOT[2]) - 0.3), r=3.0, depth=0.5, level=HALL['floor'] - 0.12, rim=0.45, rimH=0.45)
POOL['gap'] = math.atan2(TUNNEL[-1][1] - POOL['c'][1], TUNNEL[-1][0] - POOL['c'][0]); POOL['gapHalf'] = 0.42
_ga = POOL['gap']
GAP = (POOL['c'][0] + math.cos(_ga) * (POOL['r'] + 0.25), POOL['c'][1] + math.sin(_ga) * (POOL['r'] + 0.25))
STREAM = [(POOL['c'][0] + math.cos(_ga) * 1.6, POOL['c'][1] + math.sin(_ga) * 1.6), GAP,
          (10.6, 69.0), (7.4, 68.2), (4.6, 66.0), (2.6, 62.0), (1.7, 57.4), (1.7, 53.6)]
SINK = (1.7, 53.2)
# жёлоб водопада: в стене зала за чашей, вода падает в чашу
_o = np.array([POOL['c'][0] - HALL['c'][0], 0.0, POOL['c'][1] - HALL['c'][1]]); ODIR = _o / np.linalg.norm(_o)
_s0, _s1 = 0.0, 30.0
for _ in range(40):
    _m = (_s0 + _s1) / 2
    if hall_q(POOL['c'][0] + ODIR[0] * _m, POOL['c'][1] + ODIR[2] * _m) < 1.0: _s0 = _m
    else: _s1 = _m
WALL_S = _s0                                             # от центра чаши до стены зала
LIP_S = 2.95                                             # край жёлоба (вода падает в чашу ~1.8 м от центра)
WALL_PT = np.array([POOL['c'][0] + ODIR[0] * WALL_S, HALL['floor'] + 4.3, POOL['c'][1] + ODIR[2] * WALL_S])
FALL_TOP = np.array([POOL['c'][0] + ODIR[0] * LIP_S, HALL['floor'] + 4.3, POOL['c'][1] + ODIR[2] * LIP_S])
FALL_DIR = -ODIR
STAIRS = dict(z_top=28.4, z_bot=49.8, y_top=0.0, y_bot=-10.0, n=34)


def canyon_cx(z):
    return 0.7 * np.sin(np.clip((z - 27.0) / 24.0, 0, 1) * np.pi)


def stair_top(z):
    """Высота верха ступени на расстоянии z (лестница идёт вверх к северу, z уменьшается)."""
    S = STAIRS
    run = (S['z_bot'] - S['z_top']) / S['n']; rise = (S['y_top'] - S['y_bot']) / S['n']
    k = np.floor((S['z_bot'] - z) / run)              # 0 — нижняя ступень
    k = np.clip(k, 0, S['n'] - 1)
    return S['y_bot'] + (k + 1) * rise


def seg_param(px, pz, P):
    """Ближайшая точка на ломаной P: (расстояние, номер отрезка, доля 0..1)."""
    best = np.full(px.shape, 1e9, dtype=np.float32); seg = np.zeros(px.shape, dtype=np.int32); tt = np.zeros(px.shape, dtype=np.float32)
    for i in range(len(P) - 1):
        ax, az = P[i][0], P[i][1]; bx, bz = P[i + 1][0], P[i + 1][1]
        dx, dz = bx - ax, bz - az; L2 = dx * dx + dz * dz
        t = np.clip(((px - ax) * dx + (pz - az) * dz) / L2, 0, 1)
        d = np.hypot(px - (ax + dx * t), pz - (az + dz * t))
        m = d < best
        best[m] = d[m]; seg[m] = i; tt[m] = t[m]
    return best, seg, tt


def along(P, seg, t, k):
    a = np.array([p[k] for p in P], dtype=np.float32)
    return a[seg] + (a[np.minimum(seg + 1, len(P) - 1)] - a[seg]) * t


def cave_floor(px, pz):
    """Пол пещеры (без камней): ход, зал, русло ручья, чаша озерца."""
    d, seg, t = seg_param(px, pz, TUNNEL)
    fl = along(TUNNEL, seg, t, 2)
    hx, hz = HALL['c']; rx, rz = HALL['r']
    inhall = ((px - hx) / rx) ** 2 + ((pz - hz) / rz) ** 2
    fl = np.where(inhall < 1.0, HALL['floor'], fl)
    # русло: полуширина 0.65, глубина 0.35
    ds, _, _ = seg_param(px, pz, STREAM)
    dp = np.hypot(px - POOL['c'][0], pz - POOL['c'][1])
    fl = fl - 0.35 * (1 - smoothstep(0.35, 0.85, ds)) * smoothstep(POOL['r'] - 0.1, POOL['r'] + 0.4, dp)   # в чаше русла нет
    # чаша
    fl = fl - POOL['depth'] * (1 - smoothstep(POOL['r'] - 0.12, POOL['r'] + 0.05, dp))   # чаша — ровное дно, крутой край
    return fl


# ---------------- поле ----------------
log('сетка', NX, NY, NZ, f'{NX * NY * NZ / 1e6:.1f} млн точек')
x2, z2 = np.meshgrid(xs, zs, indexing='ij')
# скала над пещерой: обрыв у z≈27, сверху бугристая, к краям участка опускается к земле
cliff_z = 26.6 + 1.0 * noise2(x2, z2 * 0 + 30, 4.0, 1)
H = 11.0 + 3.0 * noise2(x2, z2, 9.0, 2) + 1.5 * np.abs(noise2(x2, z2, 3.5, 3))
taper = smoothstep(X0, X0 + 9, x2) * smoothstep(X1, X1 - 9, x2) * smoothstep(Z1, Z1 - 9, z2)
M2 = H * smoothstep(cliff_z, cliff_z + 3.2, z2) * taper - 0.03
# над залом скала толще (купол высокий)
_rr = np.sqrt(((x2 - HALL['c'][0]) / HALL['r'][0]) ** 2 + ((z2 - HALL['c'][1]) / HALL['r'][1]) ** 2)
M2 = np.maximum(M2, (HALL['floor'] + HALL['h'] + 6.0) * (1 - smoothstep(1.0, 1.7, _rr)))
M = np.repeat(M2[:, None, :], NY, axis=1)
FL2 = cave_floor(x2, z2)
FL = np.repeat(FL2[:, None, :], NY, axis=1)
log('рельеф')

n_big = noise3(3.5, 11); n_mid = noise3(1.4, 12); n_fine = noise3(0.6, 13, order=1)
log('шум')

# ход
d, seg, t = seg_param(X[:, 0, :], Z[:, 0, :], TUNNEL)
hw = along(TUNNEL, seg, t, 3)[:, None, :]; hh = along(TUNNEL, seg, t, 4)[:, None, :]
fl_t = along(TUNNEL, seg, t, 2)[:, None, :]
yc = fl_t + hh * 0.25
air_t = (1 - np.sqrt((d[:, None, :] / hw) ** 2 + ((Y - yc) / (hh * 0.8)) ** 2)) * np.minimum(hw, hh * 0.8)
del d, seg, t
# зал — купол
hx, hz = HALL['c']; rx, rz = HALL['r']
air_h = (1 - np.sqrt(((X - hx) / rx) ** 2 + ((Z - hz) / rz) ** 2 + ((Y - HALL['floor']) / HALL['h']) ** 2)) * 9.5
# ущелье с лестницей: открыто сверху, к верху шире
cz = Z[:, 0, :]
canyon_floor = np.where(cz < STAIRS['z_top'], -0.03, np.where(cz > STAIRS['z_bot'], -10.0, stair_top(cz) - 0.45))[:, None, :]
w_c = (2.6 + 0.35 * noise2(X[:, 0, :] * 0 + 1, cz, 3.0, 4))[:, None, :] + 0.2 * np.maximum(Y - canyon_floor, 0)
air_c = np.minimum(np.minimum(w_c - np.abs(X - canyon_cx(Z)), Y - canyon_floor), np.minimum(51.0 - Z, Z - 24.0))
# щель в потолке: вытянутая вдоль направления на солнце
A = SUN; U = np.cross(A, [0, 1, 0]); U /= np.linalg.norm(U); V = np.cross(U, A)
P = np.stack([X - C0[0], Y - C0[1], Z - C0[2]], axis=-1)
pa = P @ A; pu = P @ U; pv = P @ V
del P
air_s = np.minimum(np.minimum(2.5 + 0.4 * n_mid - np.abs(pu), 0.8 + 0.25 * n_mid - np.abs(pv)), np.minimum(pa + 1.5, 24 - pa))
del pa, pu, pv
# выемка, из которой течёт водопад, и воронка, куда уходит ручей
air_o = 0.7 - np.sqrt((X - (WALL_PT[0] + ODIR[0] * 0.9)) ** 2 + ((Y - WALL_PT[1] - 0.2) * 1.3) ** 2 + (Z - (WALL_PT[2] + ODIR[2] * 0.9)) ** 2)
air_k = np.minimum(0.55 - np.hypot(X - SINK[0], Z - SINK[1]), Y + 12.5)
log('формы')

cave = smax(smax(smax(air_t, air_h, 1.2), smax(air_c, air_s, 0.8), 0.8), air_o, 0.3)
cave = np.minimum(cave, Y - FL)                       # ровный пол (обрезает низ хода и зала)
cave = np.maximum(cave, air_c)                        # ущелье — своим полом (ступени)
cave = smax(cave, air_k, 0.3)                         # воронка уходит ниже пола
del air_t, air_h, air_o, air_k

# ---------------- храм: колонны, порталы, обломки (твёрдое попадает в карту) ----------------
TEMPLE, SOLIDS = [], []
rt = np.random.default_rng(41)


def solid(x, z, hw, hd, yaw, y0, y1):
    SOLIDS.append((float(x), float(z), float(hw), float(hd), float(yaw), float(y0), float(y1)))


def seg_dist(px, pz, a, b):
    dx, dz = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((px - a[0]) * dx + (pz - a[1]) * dz) / (dx * dx + dz * dz)))
    return math.hypot(px - a[0] - dx * t, pz - a[1] - dz * t)


def stream_dist(px, pz):
    return min(seg_dist(px, pz, STREAM[k], STREAM[k + 1]) for k in range(len(STREAM) - 1))


hx, hz = HALL['c']; rx, rz = HALL['r']
PILLARS = []
for k in range(12):                                     # колонны по кругу зала
    a = 2 * math.pi * k / 12 + 0.2
    px, pz = hx + math.cos(a) * rx * 0.74, hz + math.sin(a) * rz * 0.74
    if math.hypot(px - POOL['c'][0], pz - POOL['c'][1]) < POOL['r'] + 2.3: continue
    if stream_dist(px, pz) < 1.9 or math.hypot(px - TUNNEL[-1][0], pz - TUNNEL[-1][1]) < 3.6: continue
    if seg_dist(px, pz, (C0[0], C0[2]), (SPOT[0], SPOT[2])) < 1.7: continue
    full = hall_ceil(px, pz) - HALL['floor'] - 0.25
    broken = rt.random() < 0.35
    h = full if not broken else float(rt.uniform(2.4, 0.6 * full))
    yaw = math.atan2(hx - px, hz - pz)
    TEMPLE.append(dict(t='pillar', x=round(px, 3), y=HALL['floor'], z=round(pz, 3), w=1.5, h=round(h, 3), yaw=round(yaw, 4), broken=int(broken), v=k % 3))
    solid(px, pz, 0.95, 0.95, yaw, HALL['floor'], HALL['floor'] + h)
    PILLARS.append((px, pz, broken, yaw, k))
# упавшая колонна: куски лежат рядом со сломанной
for (px, pz, broken, yaw, k) in PILLARS:
    if not broken: continue
    d = math.atan2(hz - pz, hx - px) + float(rt.uniform(-0.9, 0.9))   # падала в зал
    for (off, ln, roll) in [(1.75, 2.4, 0.15), (4.3, 1.9, -0.25)]:
        cx_, cz_ = px + math.cos(d) * off, pz + math.sin(d) * off
        if math.hypot(cx_ - POOL['c'][0], cz_ - POOL['c'][1]) < POOL['r'] + 1.0 or stream_dist(cx_, cz_) < 1.2: continue
        yw = -d                                           # длинная ось куска — по направлению падения
        TEMPLE.append(dict(t='drum', x=round(cx_, 3), y=HALL['floor'] + 0.72, z=round(cz_, 3), w=1.45, len=ln, yaw=round(yw, 4), roll=roll, v=k % 3))
        solid(cx_, cz_, ln / 2 + 0.1, 0.8, yw, HALL['floor'], HALL['floor'] + 1.45)
    break
# порталы в ходе: две колонны и балка сверху; у входа в зал — разрушенный
def portal(i0, f, height, broken_side=None):
    ax, az = TUNNEL[i0][0], TUNNEL[i0][1]; bx, bz = TUNNEL[i0 + 1][0], TUNNEL[i0 + 1][1]
    cx_, cz_ = ax + (bx - ax) * f, az + (bz - az) * f
    fl = TUNNEL[i0][2] + (TUNNEL[i0 + 1][2] - TUNNEL[i0][2]) * f
    L = math.hypot(bx - ax, bz - az); nx_, nz_ = (bz - az) / L, -(bx - ax) / L   # поперёк хода
    yaw = math.atan2(nx_, nz_) - math.pi / 2         # локальная ось x — поперёк хода
    for s_ in (-1, 1):
        x_, z_ = cx_ + nx_ * 2.85 * s_, cz_ + nz_ * 2.85 * s_
        h = height if s_ != broken_side else 2.3
        TEMPLE.append(dict(t='pillar', x=round(x_, 3), y=fl, z=round(z_, 3), w=1.1, h=h, yaw=round(yaw, 4), broken=int(s_ == broken_side), v=1))
        solid(x_, z_, 0.7, 0.7, yaw, fl, fl + h)
    if broken_side is None:
        TEMPLE.append(dict(t='lintel', x=round(cx_, 3), y=fl + height + 0.45, z=round(cz_, 3), len=7.0, h=0.9, d=1.1, yaw=round(yaw, 4)))
        solid(cx_, cz_, 3.5, 0.55, yaw, fl + height, fl + height + 0.9)
    else:   # балка упала и лежит вдоль стены хода
        x_, z_ = cx_ - nx_ * 2.0 * broken_side + (bx - ax) / L * 2.2, cz_ - nz_ * 2.0 * broken_side + (bz - az) / L * 2.2
        yw = math.atan2(-(bz - az), (bx - ax))
        TEMPLE.append(dict(t='lintel', x=round(x_, 3), y=fl + 0.42, z=round(z_, 3), len=4.2, h=0.85, d=1.0, yaw=round(yw, 4), rz=0.12))
        solid(x_, z_, 2.1, 0.55, yw, fl, fl + 0.85)


portal(1, 0.5, 4.8)
portal(3, 0.62, 5.2, broken_side=1)

# камни на полу хода и по берегам ручья (шары камня внутри воздуха)
rocks = []
r2 = np.random.default_rng(21)
for i in range(46):
    s = r2.uniform(0, 1)
    k = min(int(s * (len(TUNNEL) - 1)), len(TUNNEL) - 2); f = s * (len(TUNNEL) - 1) - k
    tx = TUNNEL[k][0] + (TUNNEL[k + 1][0] - TUNNEL[k][0]) * f; tz = TUNNEL[k][1] + (TUNNEL[k + 1][1] - TUNNEL[k][1]) * f
    side = r2.choice([-1, 1]); off = r2.uniform(1.9, 3.0)
    dzz = TUNNEL[k + 1][1] - TUNNEL[k][1]; dxx = TUNNEL[k + 1][0] - TUNNEL[k][0]; L = math.hypot(dxx, dzz)
    px_, pz_ = tx + side * dzz / L * off, tz - side * dxx / L * off
    rr = r2.uniform(0.35, 0.9)
    if any(abs(t_['x'] - px_) < 2 and abs(t_['z'] - pz_) < 2 for t_ in TEMPLE): continue
    rocks.append((px_, float(cave_floor(np.array([px_]), np.array([pz_]))[0]) + rr * 0.15, pz_, rr))
for i in range(22):  # в зале у стен
    a = r2.uniform(0, 2 * np.pi); px_ = hx + np.cos(a) * rx * r2.uniform(0.72, 0.92); pz_ = hz + np.sin(a) * rz * r2.uniform(0.72, 0.92)
    if math.hypot(px_ - POOL['c'][0], pz_ - POOL['c'][1]) < POOL['r'] + 1.2: continue
    if any(math.hypot(px_ - q[0], pz_ - q[1]) < 2.4 for q in PILLARS): continue
    rr = r2.uniform(0.4, 1.1)
    rocks.append((px_, HALL['floor'] + rr * 0.1, pz_, rr))
for (px_, py_, pz_, rr) in rocks:
    m = (np.abs(X - px_) < rr + 1) & (np.abs(Z - pz_) < rr + 1) & (np.abs(Y - py_) < rr + 1)
    dd = np.sqrt((X[m] - px_) ** 2 + ((Y[m] - py_) * 1.45) ** 2 + (Z[m] - pz_) ** 2) - rr + 0.12 * n_mid[m]
    cave[m] = np.minimum(cave[m], dd)

# неровности: стены рваные, со слоями; пол почти ровный
above = Y - np.maximum(FL, np.where(Z < 51.0, canyon_floor, -99.0))   # над настоящим полом (в ущелье — над ступенями)
wall_w = smoothstep(0.55, 1.9, above)
strata = 0.28 * np.abs(((Y * 0.85 + 0.7 * n_big) % 1.0) - 0.5) * 2
D = (0.75 * n_big + 0.32 * n_mid + 0.1 * n_fine + strata) * wall_w + 0.05 * n_fine * (1 - wall_w)
D = np.where(D < 0, D * smoothstep(0.5, 3.4, above), D)   # у пола камень не нависает низко (иначе — «мосты» над ступенями)
cave = cave + D
ext_w = smoothstep(0.4, 3.0, M) * (1.0 - smoothstep(-0.5, 0.5, -Y - 0.2) * 0)  # снаружи — только на скале, не на равнине
surf = Y - M + (0.9 * n_big + 0.35 * n_mid + 0.12 * n_fine + strata) * ext_w
F = smax(surf, cave, 0.5).astype(np.float32)
del cave, surf, D, strata, above, wall_w, ext_w, n_fine
log('поле готово')

# ---------------- сетка (марширующие кубы) ----------------
verts, faces, _, _ = measure.marching_cubes(F, level=0.0, spacing=(VOX, VOX, VOX))
verts = verts + np.array([X0, Y0, Z0])
log('сетка:', len(verts), 'вершин,', len(faces), 'треугольников')


def sample(field, p, order=1, cval=None):
    c = [(p[:, 0] - X0) / VOX, (p[:, 1] - Y0) / VOX, (p[:, 2] - Z0) / VOX]
    return ndimage.map_coordinates(field, c, order=order, mode='nearest')


def sample_air(p):
    """Поле в точках p; вне участка: выше y=0 — воздух, ниже — земля."""
    v = sample(F, p)
    out = (p[:, 0] < X0) | (p[:, 0] > X1) | (p[:, 2] < Z0) | (p[:, 2] > Z1) | (p[:, 1] > Y1)
    v[out] = np.where(p[out, 1] > 0.0, 1.0, -1.0)
    return v


gx, gy, gz = np.gradient(F, VOX)
N = np.stack([sample(gx, verts), sample(gy, verts), sample(gz, verts)], axis=1)
del gx, gy, gz
N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-9
fn = np.cross(verts[faces[:, 1]] - verts[faces[:, 0]], verts[faces[:, 2]] - verts[faces[:, 0]])
if np.mean(np.sum(fn * N[faces[:, 0]], axis=1)) < 0:
    faces = faces[:, [0, 2, 1]]
log('нормали')

# затенение (AO): поле на нескольких расстояниях вдоль нормали
ao = np.ones(len(verts))
for dist, w in [(0.35, 0.3), (0.8, 0.3), (1.6, 0.25), (3.0, 0.15)]:
    s = sample_air(verts + N * dist)
    ao -= w * np.clip((dist - s) / dist, 0, 1)
ao = np.clip(ao, 0, 1)


def hemi_dirs(n=24):
    """Равномерные направления на полусфере вокруг +Y (с учётом косинуса)."""
    k = np.arange(n) + 0.5
    r = np.sqrt(k / n); phi = k * 2.399963
    return np.stack([r * np.cos(phi), np.sqrt(1 - r * r), r * np.sin(phi)], axis=1)


DIRS = hemi_dirs(24)
STEPS = 0.35 * 1.16 ** np.arange(26)
STEPS = np.cumsum(STEPS)
STEPS = STEPS[STEPS < 60]


def sky_vis(p, n=None):
    """Какая доля неба видна из точек p (по нормали n или вверх)."""
    vis = np.zeros(len(p))
    if n is None:
        basis = None
    else:
        t1 = np.where(np.abs(n[:, 1:2]) < 0.9, np.cross(n, [0, 1, 0]), np.cross(n, [1, 0, 0]))
        t1 /= np.linalg.norm(t1, axis=1, keepdims=True); t2 = np.cross(n, t1)
    for d in DIRS:
        dirv = np.tile(d, (len(p), 1)) if n is None else t1 * d[0] + n * d[1] + t2 * d[2]
        free = np.ones(len(p), dtype=bool)
        for s in STEPS:
            q = p + dirv * s
            free &= sample_air(q) > -0.05
            if not free.any(): break
        # луч, ушедший вниз под землю за участком, — тоже закрыт
        vis += free
    return vis / len(DIRS)


sky = sky_vis(verts + N * 0.35, N)
log('небо у вершин')

# влажность: у воды, у водопада и вообще в пещере
ds, _, _ = seg_param(verts[:, 0], verts[:, 2], STREAM)
dp = np.hypot(verts[:, 0] - POOL['c'][0], verts[:, 2] - POOL['c'][1]) - POOL['r']
dw = np.minimum(ds - 0.6, dp)
wet = np.clip(1 - dw / 2.4, 0, 1) * np.clip(1 - (verts[:, 1] - (HALL['floor'] + 0.2)) / 2.5, 0, 1)
dfall = np.hypot(verts[:, 0] - FALL_TOP[0], verts[:, 2] - FALL_TOP[2])
wet = np.maximum(wet, np.clip(1 - dfall / 3.2, 0, 1))
wet = np.maximum(wet, 0.32 * (1 - sky))
tint = np.clip(0.5 + 0.5 * sample(n_big, verts) * 0.6, 0, 1)
COL = np.stack([ao, wet, sky, tint], axis=1)
COL = np.clip(np.round(COL * 255), 0, 255).astype(np.uint8)
log('цвета вершин')

# ---------------- куски и GLB ----------------
CH = 16.0


def chunks():
    cen = verts[faces].mean(axis=1)
    key = np.floor((cen[:, 0] - X0) / CH).astype(int) * 1000 + np.floor((cen[:, 2] - Z0) / CH).astype(int)
    out = []
    for k in np.unique(key):
        f = faces[key == k]
        used, inv = np.unique(f, return_inverse=True)
        out.append(dict(name=f'rock_{k}', pos=verts[used].astype(np.float32), nrm=N[used].astype(np.float32),
                        col=COL[used], idx=inv.reshape(-1, 3).astype(np.uint32)))
    return out


def write_glb(path, meshes):
    bin_ = bytearray(); views = []; acc = []; gm = []; nodes = []

    def add_view(data, target):
        while len(bin_) % 4: bin_.append(0)
        views.append(dict(buffer=0, byteOffset=len(bin_), byteLength=len(data), target=target))
        bin_.extend(data)
        return len(views) - 1

    for m in meshes:
        a = {}
        v = add_view(m['pos'].tobytes(), 34962)
        acc.append(dict(bufferView=v, componentType=5126, count=len(m['pos']), type='VEC3',
                        min=m['pos'].min(0).tolist(), max=m['pos'].max(0).tolist())); a['POSITION'] = len(acc) - 1
        v = add_view(m['nrm'].tobytes(), 34962)
        acc.append(dict(bufferView=v, componentType=5126, count=len(m['nrm']), type='VEC3')); a['NORMAL'] = len(acc) - 1
        v = add_view(m['col'].tobytes(), 34962)
        acc.append(dict(bufferView=v, componentType=5121, normalized=True, count=len(m['col']), type='VEC4')); a['COLOR_0'] = len(acc) - 1
        v = add_view(m['idx'].tobytes(), 34963)
        acc.append(dict(bufferView=v, componentType=5125, count=int(m['idx'].size), type='SCALAR'))
        gm.append(dict(name=m['name'], primitives=[dict(attributes=a, indices=len(acc) - 1)]))
        nodes.append(dict(mesh=len(gm) - 1, name=m['name']))
    while len(bin_) % 4: bin_.append(0)
    doc = dict(asset=dict(version='2.0', generator='polygon tools/cave/build.py'), scene=0,
               scenes=[dict(nodes=list(range(len(nodes))))], nodes=nodes, meshes=gm, accessors=acc,
               bufferViews=views, buffers=[dict(byteLength=len(bin_))])
    js = json.dumps(doc, separators=(',', ':')).encode()
    js += b' ' * ((4 - len(js) % 4) % 4)
    total = 12 + 8 + len(js) + 8 + len(bin_)
    with open(path, 'wb') as f:
        f.write(struct.pack('<III', 0x46546C67, 2, total))
        f.write(struct.pack('<II', len(js), 0x4E4F534A)); f.write(js)
        f.write(struct.pack('<II', len(bin_), 0x004E4942)); f.write(bin_)


os.makedirs(OUT, exist_ok=True)
ms = chunks()
write_glb(os.path.join(OUT, 'cave.glb'), ms)
log('cave.glb:', len(ms), 'кусков,', os.path.getsize(os.path.join(OUT, 'cave.glb')) // 1024, 'КБ')

# ---------------- резные панели и обломки храма у стен (ставим по настоящей скале) ----------------
def march(p0, d, maxd=30.0):
    """Сколько идти от p0 по направлению d до камня (None — не дошли)."""
    ts = np.arange(0.0, maxd, 0.08)
    pts = np.asarray(p0)[None, :] + ts[:, None] * np.asarray(d)[None, :]
    v = sample_air(pts)
    hit = np.nonzero(v < 0)[0]
    return float(ts[hit[0]]) if len(hit) else None


def panel_at(x, z, yaw, base, w, h, v, broken, tilt=0.0):
    TEMPLE.append(dict(t='panel', x=round(x, 3), y=round(base, 3), z=round(z, 3), w=w, h=round(h, 3), d=0.55, yaw=round(yaw, 4),
                       tilt=round(tilt, 3), v=v, broken=round(broken, 3) if broken else 0))
    solid(x, z, w / 2 + 0.1, 0.4, yaw, base, base + (broken or h))


# в зале — между колоннами, у стены
spout_a = math.atan2(ODIR[2], ODIR[0])
for k in range(10):
    a = 2 * math.pi * (k + 0.5) / 10 + 0.2
    if abs(math.atan2(math.sin(a - spout_a), math.cos(a - spout_a))) < 0.45: continue
    dx_, dz_ = math.cos(a), math.sin(a)
    if math.hypot(hx + dx_ * rx * 0.9 - TUNNEL[-1][0], hz + dz_ * rz * 0.9 - TUNNEL[-1][1]) < 5.0: continue
    y_ = HALL['floor'] + 2.4
    t_ = march([hx, y_, hz], [dx_, 0, dz_])
    if t_ is None: continue
    px, pz = hx + dx_ * (t_ - 0.12), hz + dz_ * (t_ - 0.12)
    if any(math.hypot(px - q[0], pz - q[1]) < 2.0 for q in PILLARS): continue
    h = float(rt.uniform(4.4, 5.8))
    br = float(rt.uniform(2.6, h * 0.75)) if rt.random() < 0.3 else 0
    panel_at(px, pz, math.atan2(-dx_, -dz_), HALL['floor'] - 0.25, 2.6, h, k % 3, br, float(rt.uniform(-0.03, 0.03)))
# за жёлобом — большая панель, жёлоб выходит из её низа
t_ = march([POOL['c'][0], WALL_PT[1] + 1.2, POOL['c'][1]], [ODIR[0], 0, ODIR[2]])
if t_:
    px, pz = POOL['c'][0] + ODIR[0] * (t_ - 0.1), POOL['c'][1] + ODIR[2] * (t_ - 0.1)
    panel_at(px, pz, math.atan2(-ODIR[0], -ODIR[2]), HALL['floor'] - 0.2, 3.2, 7.2, 2, 0)
    wall_s = math.hypot(px - POOL['c'][0], pz - POOL['c'][1])
    TEMPLE.append(dict(t='spout', x=round(px, 3), y=round(FALL_TOP[1], 3), z=round(pz, 3), len=round(max(0.6, wall_s - LIP_S), 3),
                       yaw=round(math.atan2(-ODIR[0], -ODIR[2]), 4)))
# выход: в стенах ущелья — панели и блоки храма, у входа в ущелье — обломанные колонны
for k, zc in enumerate([31.0, 34.6, 38.2, 41.6, 44.6, 47.4]):
    sgn = 1 if k % 2 == 0 else -1
    cx_ = float(canyon_cx(zc)); st = float(stair_top(np.array([zc]))[0])
    t_ = march([cx_, st + 1.6, zc], [sgn, 0, 0], 8)
    if t_ is None: continue
    h = float(rt.uniform(3.2, 4.6))
    br = float(rt.uniform(2.0, h * 0.8)) if rt.random() < 0.35 else 0
    panel_at(cx_ + sgn * (t_ - 0.05), zc, math.atan2(-sgn, 0), st - 0.3, float(rt.uniform(2.0, 2.6)), h, k % 3, br, float(rt.uniform(-0.05, 0.05)))
for k, (zc, yy) in enumerate([(33.0, 4.0), (37.0, 6.5), (40.5, 3.6), (43.0, 7.0), (36.0, 8.5), (45.5, 5.2)]):
    sgn = -1 if k % 2 == 0 else 1
    cx_ = float(canyon_cx(zc)); st = float(stair_top(np.array([zc]))[0])
    t_ = march([cx_, st + yy, zc], [sgn, 0, 0], 10)
    if t_ is None: continue
    s_ = float(rt.uniform(0.8, 1.3))
    TEMPLE.append(dict(t='block', x=round(cx_ + sgn * (t_ + 0.25), 3), y=round(st + yy, 3), z=zc, w=round(s_ * 1.3, 3), h=round(s_ * 0.9, 3), d=round(s_, 3),
                       yaw=round(float(rt.uniform(-0.3, 0.3)), 3), rz=round(float(rt.uniform(-0.15, 0.15)), 3)))
for (xo, h, br, v) in [(-3.7, 4.8, 0, 0), (3.9, 2.6, 1, 2)]:
    x_ = float(canyon_cx(25.4)) + xo
    TEMPLE.append(dict(t='pillar', x=round(x_, 3), y=-0.1, z=25.4, w=1.4, h=h, yaw=0.0, broken=br, v=v))
    solid(x_, 25.4, 0.85, 0.85, 0.0, -0.1, h)
TEMPLE.append(dict(t='drum', x=6.3, y=0.62, z=24.4, w=1.3, len=2.2, yaw=0.5, roll=0.2, v=2))
solid(6.3, 24.4, 1.2, 0.75, 0.5, 0, 1.3)
for (xx, yy, s_) in [(-6.4, 1.3, 1.2), (5.6, 3.2, 1.0), (-4.8, 4.6, 0.9), (8.2, 1.6, 1.1)]:
    t_ = march([xx, yy, 23.0], [0, 0, 1], 12)
    if t_ is None: continue
    TEMPLE.append(dict(t='block', x=xx, y=yy, z=round(23.0 + t_ + 0.3, 3), w=round(s_ * 1.4, 3), h=round(s_ * 0.85, 3), d=round(s_, 3),
                       yaw=round(float(rt.uniform(-0.25, 0.25)), 3), rz=round(float(rt.uniform(-0.12, 0.12)), 3)))
log('храм:', len(TEMPLE), 'частей')

# ---------------- карта для игры (2.5D) ----------------
GC = 0.25
gxs = np.arange(X0, X1 + 1e-6, GC); gzs = np.arange(Z0, Z1 + 1e-6, GC)
GNX, GNZ = len(gxs), len(gzs)
cy = np.arange(-12.6, 17.0, 0.1)
floor = np.full((GNX, GNZ), np.nan, dtype=np.float32); ceil = np.full((GNX, GNZ), 99.0, dtype=np.float32)
for i in range(GNX):
    px = np.full((GNZ, len(cy)), gxs[i]); pz = np.repeat(gzs[:, None], len(cy), 1); py = np.repeat(cy[None, :], GNZ, 0)
    v = ndimage.map_coordinates(F, [(px - X0) / VOX, (py - Y0) / VOX, (pz - Z0) / VOX], order=1, mode='nearest')
    air = v >= 0
    for j in range(GNZ):
        a = air[j]
        up = np.nonzero(~a[:-1] & a[1:])[0]          # камень → воздух (снизу вверх)
        if len(up) == 0: continue
        k = up[0]
        f0, f1 = v[j, k], v[j, k + 1]
        floor[i, j] = cy[k] + 0.1 * (-f0 / (f1 - f0))
        dn = np.nonzero(a[k + 1:-1] & ~a[k + 2:])[0]  # воздух → камень выше пола
        if len(dn):
            kk = k + 1 + dn[0]; g0, g1 = v[j, kk], v[j, kk + 1]
            ceil[i, j] = cy[kk] + 0.1 * (g0 / (g0 - g1))
floor = np.nan_to_num(floor, nan=50.0)
# ступени: пол = верх ступени
GX2, GZ2 = np.meshgrid(gxs, gzs, indexing='ij')
on_st = (GZ2 >= STAIRS['z_top'] - 0.05) & (GZ2 <= STAIRS['z_bot'] + 0.3) & (np.abs(GX2 - canyon_cx(GZ2)) < 3.2) & (floor < 0.2)
floor[on_st] = stair_top(GZ2[on_st])
# потолок над ступенями считаем от верха ступени (сами ступени в поле не входят)
for (i, j) in np.argwhere(on_st):
    ys_ = np.arange(floor[i, j] + 0.05, 17.0, 0.1)
    v = ndimage.map_coordinates(F, [np.full_like(ys_, (gxs[i] - X0) / VOX), (ys_ - Y0) / VOX, np.full_like(ys_, (gzs[j] - Z0) / VOX)], order=1, mode='nearest')
    rock = np.nonzero(v < 0)[0]
    ceil[i, j] = ys_[rock[0]] if len(rock) else 99.0
# твёрдые части храма: стоят на полу — поднимают «пол» до своего верха (стена), висят — опускают потолок
for (cx_, cz_, hw, hd, yaw, y0, y1) in SOLIDS:
    rr = math.hypot(hw, hd) + 0.3
    i0, i1 = max(0, int((cx_ - rr - X0) / GC)), min(GNX - 1, int((cx_ + rr - X0) / GC) + 1)
    j0, j1 = max(0, int((cz_ - rr - Z0) / GC)), min(GNZ - 1, int((cz_ + rr - Z0) / GC) + 1)
    c_, s_ = math.cos(yaw), math.sin(yaw)
    for i in range(i0, i1 + 1):
        for j in range(j0, j1 + 1):
            dx_, dz_ = gxs[i] - cx_, gzs[j] - cz_
            lx, lz = dx_ * c_ - dz_ * s_, dx_ * s_ + dz_ * c_
            if abs(lx) > hw or abs(lz) > hd: continue
            if y0 <= floor[i, j] + 0.6: floor[i, j] = max(floor[i, j], y1)
            elif y0 < ceil[i, j]: ceil[i, j] = y0
# край чаши: 20 блоков по кругу, в сторону хода — пролом (эти же блоки строит игра)
pc = POOL['c']
RIM = []
rr_ = np.random.default_rng(61)
for k in range(20):
    a0, a1 = 2 * math.pi * k / 20 + 0.015, 2 * math.pi * (k + 1) / 20 - 0.015
    am = (a0 + a1) / 2
    if abs(math.atan2(math.sin(am - POOL['gap']), math.cos(am - POOL['gap']))) < POOL['gapHalf']: continue
    RIM.append([round(a0, 4), round(a1, 4), round(float(rr_.uniform(0.15, 0.3)) if rr_.random() < 0.2 else 0.0, 3)])
dpc = np.hypot(GX2 - pc[0], GZ2 - pc[1]); apc = np.arctan2(GZ2 - pc[1], GX2 - pc[0]) % (2 * math.pi)
rim = np.zeros_like(dpc, dtype=bool)
for (a0, a1, _) in RIM:
    rim |= (apc >= a0 - 0.02) & (apc <= a1 + 0.02)
rim &= (dpc >= POOL['r'] - 0.05) & (dpc <= POOL['r'] + POOL['rim'] + 0.05)
floor[rim] = np.maximum(floor[rim], HALL['floor'] + POOL['rimH'])
# проходимость: не на скале, есть место для роста, нет высокого уступа рядом
walk = (floor <= 0.35) & (ceil - floor >= 2.0)
lowest = ndimage.minimum_filter(np.where(walk, floor, 50), size=5)
walk &= floor - lowest <= 0.5
log('карта пола')

# «небо» на уровне тела — для света на персонаже
sk = np.zeros((GNX, GNZ), dtype=np.float32)
idx = np.nonzero(walk)
pts = np.stack([GX2[idx], floor[idx] + 1.1, GZ2[idx]], axis=1)
sk[idx] = sky_vis(pts)
sk = ndimage.uniform_filter(sk, 3)
log('небо на уровне тела')

with open(os.path.join(OUT, 'grid.bin'), 'wb') as f:
    f.write(floor.T.astype('<f4').tobytes()); f.write(ceil.T.astype('<f4').tobytes())
    f.write(sk.T.astype('<f4').tobytes()); f.write(walk.T.astype(np.uint8).tobytes())

# ---------------- раскладка для игры ----------------
r3 = np.random.default_rng(31)
# сталактиты: под потолком пещеры
stal = []
cand = np.argwhere(walk & (ceil < 50) & (ceil - floor > 3.0))
r3.shuffle(cand)
for (i, j) in cand[:900]:
    x, z = gxs[i], gzs[j]
    if any((x - s[0]) ** 2 + (z - s[2]) ** 2 < 0.8 for s in stal): continue
    if math.hypot(x - SPOT[0], z - SPOT[2]) < 3.0: continue
    if any(t_['t'] == 'pillar' and math.hypot(x - t_['x'], z - t_['z']) < 1.6 for t_ in TEMPLE): continue
    h = ceil[i, j] - floor[i, j]
    L = float(r3.uniform(0.3, min(1.9, h * 0.28)))
    stal.append([round(float(x), 2), round(float(ceil[i, j]) + 0.25, 2), round(float(z), 2), round(L, 2), round(float(r3.uniform(0.1, 0.3)), 2)])
    if len(stal) >= 170: break

# грибы: у стен вдоль пути и на краях ступеней
edge = walk & ~ndimage.binary_erosion(walk, iterations=3) & (floor < -0.5)
cand = np.argwhere(edge)
r3.shuffle(cand)
mush = []
for (i, j) in cand:
    x, z = float(gxs[i]), float(gzs[j])
    if any((x - m[0]) ** 2 + (z - m[2]) ** 2 < 3.2 ** 2 for m in mush): continue
    if math.hypot(x - POOL['c'][0], z - POOL['c'][1]) < POOL['r'] + 0.3: continue
    ds_, _, _ = seg_param(np.array([x]), np.array([z]), STREAM)
    if ds_[0] < 0.9: continue
    mush.append([round(x, 2), round(float(floor[i, j]), 2), round(z, 2), int(r3.integers(4, 10)), int(r3.integers(0, 1 << 30))])
    if len(mush) >= 48: break
# свет — у каждой второй группы (не больше 14)
for k, m in enumerate(mush):
    m.append(1 if k % 2 == 0 and k < 28 else 0)

stream = []
for (x, z) in STREAM:
    stream.append([round(x, 2), round(float(cave_floor(np.array([x]), np.array([z]))[0]) + 0.25, 3), round(z, 2)])
stairs = []
S = STAIRS; run = (S['z_bot'] - S['z_top']) / S['n']
for k in range(S['n']):
    zc = S['z_bot'] - (k + 0.5) * run
    stairs.append([round(float(canyon_cx(zc)), 3), round(S['y_bot'] + (k + 1) * (S['y_top'] - S['y_bot']) / S['n'], 3), round(zc, 3), round(run, 3)])

layout = dict(
    grid=dict(x0=X0, z0=Z0, cell=GC, nx=GNX, nz=GNZ),
    region=[X0, Z0, X1, Z1],
    sun=SUN.round(4).tolist(),
    shaft=dict(top=(C0 + SUN * 14).round(3).tolist(), bottom=SPOT.round(3).tolist(), u=U.round(4).tolist(), v=V.round(4).tolist(), half=[2.3, 0.7]),
    pool=dict(c=list(POOL['c']), r=POOL['r'], level=POOL['level'], bottom=HALL['floor'] - POOL['depth'], rim=POOL['rim'],
              rimH=POOL['rimH'], gap=POOL['gap'], gapHalf=POOL['gapHalf'], floor=HALL['floor'], blocks=RIM),
    hall=dict(c=list(HALL['c']), r=list(HALL['r']), floor=HALL['floor']),
    temple=TEMPLE,
    stream=stream, sink=list(SINK),
    fall=dict(top=FALL_TOP.round(3).tolist(), dir=FALL_DIR.round(4).tolist(), bottom=POOL['level'], width=0.75),
    stairs=stairs, stairWidth=6.4, stalactites=stal, mushrooms=mush,
    bounce=[float(SPOT[0]), HALL['floor'] + 1.2, float(SPOT[2])],
    spawn=[round(float(SPOT[0]), 2), HALL['floor'] - 0.4, round(float(SPOT[2]), 2)],
)
with open(os.path.join(OUT, 'cave.json'), 'w', encoding='utf-8') as f:
    json.dump(layout, f, ensure_ascii=False, separators=(',', ':'))
log('готово:', len(stal), 'сталактитов,', len(mush), 'групп грибов; пятно света', SPOT.round(2))
