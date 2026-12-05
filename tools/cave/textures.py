"""Текстуры пещеры (бесшовные): камень стен, пол из потрескавшегося осадка, рябь воды.
Пишет в assets/textures/cave/. Запуск: python3 tools/cave/textures.py   (нужны numpy, scipy, Pillow)"""
import os
import numpy as np
from PIL import Image
from scipy.spatial import cKDTree
from scipy import ndimage

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'assets', 'textures', 'cave')
os.makedirs(OUT, exist_ok=True)


def fbm(S, beta, seed, lo=1, hi=None):
    """Бесшовный фрактальный шум через спектр: beta — чем больше, тем глаже."""
    r = np.random.default_rng(seed)
    f = np.fft.fftfreq(S) * S
    fx, fy = np.meshgrid(f, f, indexing='ij')
    k = np.hypot(fx, fy); k[0, 0] = 1
    amp = k ** (-beta / 2)
    amp[k < lo] = 0
    if hi: amp[k > hi] = 0
    ph = np.exp(2j * np.pi * r.random((S, S)))
    n = np.real(np.fft.ifft2(amp * ph))
    return (n - n.mean()) / (n.std() + 1e-9)


def ridged(S, seed, lo, hi):
    n = fbm(S, 1.2, seed, lo, hi)
    return (1 - np.abs(n) / 2.2).clip(0, 1) ** 6


def normal_map(h, strength):
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 0.5
    n = np.stack([-dx * strength, dy * strength, np.ones_like(h)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return ((n * 0.5 + 0.5) * 255).astype(np.uint8)


def save(name, arr, q=92):
    Image.fromarray(arr).save(os.path.join(OUT, name), quality=q)
    print(name, os.path.getsize(os.path.join(OUT, name)) // 1024, 'КБ')


def palette(t, stops):
    t = np.clip(t, 0, 1)
    xs = [s[0] for s in stops]
    return np.stack([np.interp(t, xs, [s[1][c] for s in stops]) for c in range(3)], -1)


S = 1024
y = np.arange(S)[:, None] / S
# ---------- камень стен: слоистые блоки с трещинами по швам ----------
gy, gx = np.mgrid[0:S, 0:S] / S
rb = np.random.default_rng(31)
bp = rb.random((46, 2))
tiled_b = np.concatenate([bp + [dx, dy] for dx in (-1, 0, 1) for dy in (-1, 0, 1)])
jb = np.stack([fbm(S, 2.8, 32, 1, 20), fbm(S, 2.8, 33, 1, 20)], -1) * 0.02
qb = np.stack([gx, gy], -1) + jb
qb_s = qb * [1.0, 2.2]                                         # блоки шире, чем выше (слои)
tree = cKDTree(tiled_b * [1.0, 2.2])
db, ib = tree.query(qb_s.reshape(-1, 2), k=2)
bedge = (db[:, 1] - db[:, 0]).reshape(S, S)
bid = (ib[:, 0] % len(bp)).reshape(S, S)
btone = rb.normal(0, 1, len(bp))[bid]                          # у каждого блока свой оттенок
seam = np.exp(-(bedge / 0.006) ** 2)
chip = np.clip(1 - bedge / 0.03, 0, 1) ** 2                   # скол у края блока
big = fbm(S, 2.6, 3, 1, 48)
mid = fbm(S, 2.0, 4, 6, 160)
fine = fbm(S, 1.3, 5, 60, 512)
crack = ridged(S, 6, 1, 9) ** 1.6
layers = np.abs(((gy + fbm(S, 3.2, 1, 1, 10) * 0.03) * 9) % 1.0 - 0.5) * 2
h = 0.35 * big + 0.25 * mid + 0.07 * fine + 0.25 * btone * 0.5 - 0.9 * seam - 0.35 * chip - 0.6 * crack - 0.15 * (layers > 0.92)
col_t = 0.5 + 0.12 * big + 0.1 * mid + 0.04 * fine + 0.07 * btone + 0.04 * (layers - 0.5)
col = palette(col_t, [(0.0, (30, 28, 26)), (0.3, (54, 50, 46)), (0.55, (80, 74, 67)), (0.8, (110, 103, 93)), (1.0, (135, 127, 116))])
col *= (1 - 0.55 * seam - 0.18 * chip - 0.45 * crack)[..., None]
speck = (fbm(S, 0.6, 8, 120, 512) > 2.7)                       # блёстки минералов
col[speck] = col[speck] * 0.6 + np.array([165, 163, 156]) * 0.4
save('rock_color.jpg', col.clip(0, 255).astype(np.uint8))
save('rock_normal.jpg', normal_map(h, 10.0), 95)

# ---------- пол: потрескавшийся осадок с мелкими камешками ----------
r = np.random.default_rng(11)
pts = r.random((90, 2))
tiled = np.concatenate([pts + [dx, dy] for dx in (-1, 0, 1) for dy in (-1, 0, 1)])
gy, gx = np.mgrid[0:S, 0:S] / S
jit = np.stack([fbm(S, 2.8, 12, 1, 24), fbm(S, 2.8, 13, 1, 24)], -1) * 0.012
q = np.stack([gx, gy], -1) + jit
d, _ = cKDTree(tiled).query(q.reshape(-1, 2), k=2)
edge = (d[:, 1] - d[:, 0]).reshape(S, S)
crack = np.exp(-(edge / 0.0045) ** 2)                                                     # трещины между «плитками»
crack2 = np.exp(-(edge / 0.0018) ** 2)
cell = fbm(S, 2.2, 14, 2, 64)
grain = fbm(S, 1.0, 15, 60, 512)
pebble = np.clip((fbm(S, 1.2, 16, 60, 300) - 2.2) * 3, 0, 1)
hf = 0.25 * cell + 0.05 * grain - 0.8 * crack + 0.35 * pebble
cf = palette(0.55 + 0.12 * cell + 0.04 * grain, [(0, (70, 64, 57)), (0.5, (118, 110, 100)), (0.75, (146, 138, 126)), (1, (168, 160, 147))])
cf *= (1 - 0.38 * crack - 0.15 * crack2)[..., None]
cf = cf * (1 - pebble[..., None] * 0.3) + pebble[..., None] * np.array([95, 90, 84]) * 0.3
save('floor_color.jpg', cf.clip(0, 255).astype(np.uint8))
save('floor_normal.jpg', normal_map(hf, 7.0), 95)

# ---------- вода: мелкая рябь ----------
W = 512
wv = fbm(W, 3.4, 21, 2, 40) + 0.35 * fbm(W, 2.4, 22, 8, 90)
save('water_normal.jpg', normal_map(wv, 2.2), 95)
