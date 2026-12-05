"""Строит пещеру начала игры: зал с водопадом и щелью в потолке (через неё падает солнце),
ход вдоль ручья, высеченная лестница вверх по ущелью и скала над всем этим.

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
X0, X1, Y0, Y1, Z0, Z1 = -14.0, 30.0, -14.0, 18.0, 22.0, 88.0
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
          (3.0, 65.0, -9.35, 3.8, 6.0), (6.5, 69.0, -9.15, 3.8, 6.2), (8.5, 71.0, -9.05, 3.8, 6.4)]
HALL = dict(c=(11.5, 72.5), r=(7.6, 7.2), floor=-9.0, h=8.2)
C0 = np.array([10.0, -1.6, 74.5])            # нижний край щели в потолке
SPOT_T = (C0[1] - HALL['floor']) / SUN[1]
SPOT = C0 - SUN * SPOT_T                     # куда солнце светит через щель
POOL = dict(c=(SPOT[0] - 0.2, SPOT[2] + 0.3), r=3.4, depth=0.45, level=HALL['floor'] - 0.12)
STREAM = [(POOL['c'][0] - 1.5, POOL['c'][1] + 0.9), (11.0, 71.0), (8.6, 70.2), (6.4, 68.4), (4.3, 65.4),
          (2.4, 61.4), (1.7, 57.4), (1.7, 53.6)]
SINK = (1.7, 53.2)
FALL_TOP = np.array([17.3, -5.7, 68.0])      # откуда течёт водопад (выемка в стене)
FALL_DIR = np.array([-0.72, 0, 0.69]); FALL_DIR /= np.linalg.norm(FALL_DIR)   # в зал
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
    fl = fl - 0.35 * (1 - smoothstep(0.35, 0.85, ds))
    # чаша озерца
    dp = np.hypot(px - POOL['c'][0], pz - POOL['c'][1])
    fl = fl - POOL['depth'] * (1 - smoothstep(POOL['r'] * 0.55, POOL['r'], dp))
    return fl


# ---------------- поле ----------------
log('сетка', NX, NY, NZ, f'{NX * NY * NZ / 1e6:.1f} млн точек')
x2, z2 = np.meshgrid(xs, zs, indexing='ij')
# скала над пещерой: обрыв у z≈27, сверху бугристая, к краям участка опускается к земле
cliff_z = 26.6 + 1.0 * noise2(x2, z2 * 0 + 30, 4.0, 1)
H = 11.0 + 3.0 * noise2(x2, z2, 9.0, 2) + 1.5 * np.abs(noise2(x2, z2, 3.5, 3))
taper = smoothstep(X0, X0 + 9, x2) * smoothstep(X1, X1 - 9, x2) * smoothstep(Z1, Z1 - 9, z2)
M2 = H * smoothstep(cliff_z, cliff_z + 3.2, z2) * taper - 0.03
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
air_h = (1 - np.sqrt(((X - hx) / rx) ** 2 + ((Z - hz) / rz) ** 2 + ((Y - HALL['floor']) / HALL['h']) ** 2)) * 6.5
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
air_s = np.minimum(np.minimum(2.5 + 0.4 * n_mid - np.abs(pu), 0.8 + 0.25 * n_mid - np.abs(pv)), np.minimum(pa + 1.5, 22 - pa))
del pa, pu, pv
# выемка, из которой течёт водопад, и воронка, куда уходит ручей
air_o = 0.75 - np.sqrt((X - (FALL_TOP[0] + 0.9)) ** 2 + ((Y - FALL_TOP[1] - 0.35) * 1.4) ** 2 + (Z - (FALL_TOP[2] - 0.8)) ** 2)
air_k = np.minimum(0.55 - np.hypot(X - SINK[0], Z - SINK[1]), Y + 12.5)
log('формы')

cave = smax(smax(smax(air_t, air_h, 1.2), smax(air_c, air_s, 0.8), 0.8), air_o, 0.3)
cave = np.minimum(cave, Y - FL)                       # ровный пол (обрезает низ хода и зала)
cave = np.maximum(cave, air_c)                        # ущелье — своим полом (ступени)
cave = smax(cave, air_k, 0.3)                         # воронка уходит ниже пола
del air_t, air_h, air_o, air_k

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
    rocks.append((px_, float(cave_floor(np.array([px_]), np.array([pz_]))[0]) + rr * 0.15, pz_, rr))
for i in range(14):  # в зале у стен
    a = r2.uniform(0, 2 * np.pi); px_ = hx + np.cos(a) * rx * r2.uniform(0.72, 0.92); pz_ = hz + np.sin(a) * rz * r2.uniform(0.72, 0.92)
    if math.hypot(px_ - POOL['c'][0], pz_ - POOL['c'][1]) < POOL['r'] + 0.8: continue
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
    pool=dict(c=list(POOL['c']), r=POOL['r'], level=POOL['level']),
    stream=stream, sink=list(SINK),
    fall=dict(top=FALL_TOP.round(3).tolist(), dir=FALL_DIR.round(4).tolist(), bottom=POOL['level'], width=1.1),
    stairs=stairs, stairWidth=6.4, stalactites=stal, mushrooms=mush,
    bounce=[float(SPOT[0]), HALL['floor'] + 1.2, float(SPOT[2])],
    spawn=[round(float(SPOT[0]) - 0.3, 2), HALL['floor'] - 0.35, round(float(SPOT[2]) + 0.4, 2)],
)
with open(os.path.join(OUT, 'cave.json'), 'w', encoding='utf-8') as f:
    json.dump(layout, f, ensure_ascii=False, separators=(',', ':'))
log('готово:', len(stal), 'сталактитов,', len(mush), 'групп грибов; пятно света', SPOT.round(2))
