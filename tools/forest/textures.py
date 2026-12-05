"""Текстуры леса в «рисованном» стиле: пучки листьев (зелёные и красные), кора, лесная подстилка,
травинки, лист папоротника. Пишет в assets/textures/forest/.
Запуск: python3 tools/forest/textures.py   (нужны numpy, Pillow)"""
import math, os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'assets', 'textures', 'forest')
os.makedirs(OUT, exist_ok=True)


def fbm(S, beta, seed, lo=1, hi=None, aniso=(1.0, 1.0), shape=None):
    """Бесшовный шум через спектр. aniso — растяжение по осям (вытянутые волокна коры)."""
    r = np.random.default_rng(seed)
    H, W = shape or (S, S)
    fy = np.fft.fftfreq(H) * H; fx = np.fft.fftfreq(W) * W
    FY, FX = np.meshgrid(fy, fx, indexing='ij')
    k = np.hypot(FX * aniso[0], FY * aniso[1]); k[0, 0] = 1
    amp = k ** (-beta / 2); amp[k < lo] = 0
    if hi: amp[k > hi] = 0
    n = np.real(np.fft.ifft2(amp * np.exp(2j * np.pi * r.random((H, W)))))
    return (n - n.mean()) / (n.std() + 1e-9)


def normal_map(h, s):
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * 0.5
    n = np.stack([-dx * s, dy * s, np.ones_like(h)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return ((n * 0.5 + 0.5) * 255).astype(np.uint8)


def palette(t, stops):
    t = np.clip(t, 0, 1)
    return np.stack([np.interp(t, [s[0] for s in stops], [s[1][c] for s in stops]) for c in range(3)], -1)


def save(name, img, **kw):
    path = os.path.join(OUT, name)
    img.save(path, **kw)
    print(name, os.path.getsize(path) // 1024, 'КБ')


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ---------- пучок листьев (карточка): листья веером от веточки, светлые кончики ----------
def leaf_card(name, pal, seed):
    S = 1024
    r = np.random.default_rng(seed)
    img = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    leaves = []
    for k in range(70):
        a = r.uniform(0, 2 * math.pi)
        dist = r.uniform(0.05, 0.36) * S
        cx, cy = S / 2 + math.cos(a) * dist, S / 2 + math.sin(a) * dist
        ang = a + r.uniform(-0.6, 0.6)                    # лист смотрит наружу
        L = r.uniform(0.12, 0.2) * S; W = L * r.uniform(0.32, 0.45)
        leaves.append((dist, cx, cy, ang, L, W, r.random()))
    leaves.sort(key=lambda t: -t[0])                      # дальние снизу, ближние к центру — сверху
    for (dist, cx, cy, ang, L, W, tone) in leaves:
        ca, sa = math.cos(ang), math.sin(ang)

        def P(u, v):  # u — вдоль листа (−0.5…0.5), v — поперёк
            return (cx + ca * u * L - sa * v * W, cy + sa * u * L + ca * v * W)
        outline = [P(-0.5 + t, 0.5 * math.sin(math.pi * t) ** 0.8) for t in np.linspace(0, 1, 14)]
        outline += [P(0.5 - t, -0.5 * math.sin(math.pi * (1 - t)) ** 0.8) for t in np.linspace(0, 1, 14)]
        base = mix(pal[0], pal[1], tone * 0.7)
        d.polygon(outline, fill=base + (255,))
        # мазки: светлее к кончику и к одной стороне (рисованный свет)
        for s_, t_ in [(0.75, 0.45), (0.5, 0.75)]:
            sub = [P(-0.5 + 0.4 + t * s_ * 0.9 * 0.6, 0.5 * s_ * math.sin(math.pi * t) ** 0.8 - 0.08) for t in np.linspace(0, 1, 10)]
            sub += [P(-0.5 + 0.4 + (1 - t) * s_ * 0.9 * 0.6, -0.15 * s_ * math.sin(math.pi * (1 - t))) for t in np.linspace(0, 1, 10)]
            d.polygon(sub, fill=mix(base, pal[2], t_ * (0.5 + 0.5 * tone)) + (255,))
        d.line([P(-0.5, 0), P(0.42, 0)], fill=mix(base, pal[3], 0.35) + (255,), width=3)   # жилка
    img = img.filter(ImageFilter.GaussianBlur(0.6)).resize((512, 512), Image.LANCZOS)
    save(name, img, optimize=True)


leaf_card('leaves_green.png', [(38, 74, 30), (70, 122, 42), (150, 196, 72), (205, 228, 120)], 1)
leaf_card('leaves_red.png', [(98, 20, 16), (160, 36, 22), (232, 92, 40), (250, 170, 90)], 2)

# ---------- кора: вертикальные борозды и гребни ----------
H, W = 1024, 512
g = fbm(0, 2.2, 11, 2, 200, aniso=(1.0, 6.0), shape=(H, W))          # волокна вдоль ствола
ridge = 1 - np.abs(fbm(0, 1.9, 12, 3, 120, aniso=(1.0, 5.0), shape=(H, W))) / 2.5
blot = fbm(0, 3.0, 13, 1, 20, shape=(H, W))
h = 0.6 * g + 0.8 * np.clip(ridge, 0, 1) ** 3 + 0.15 * blot
col = palette(0.5 + 0.22 * g + 0.18 * blot + 0.25 * (np.clip(ridge, 0, 1) ** 3 - 0.3),
              [(0, (38, 28, 22)), (0.35, (70, 55, 42)), (0.6, (104, 86, 66)), (0.85, (138, 118, 92)), (1, (168, 150, 120))])
lichen = np.clip((fbm(0, 2.4, 14, 2, 60, shape=(H, W)) - 1.3) * 2, 0, 1)      # пятна лишайника
col = col * (1 - lichen[..., None] * 0.5) + lichen[..., None] * np.array([120, 140, 96]) * 0.5
save('bark_color.jpg', Image.fromarray(col.clip(0, 255).astype(np.uint8)), quality=92)
save('bark_normal.jpg', Image.fromarray(normal_map(h, 5.0)), quality=95)

# ---------- лесная подстилка: земля, мох, опавшие листья, веточки ----------
S = 1024
r = np.random.default_rng(21)
soil = fbm(S, 2.4, 22, 1, 80)
moss = np.clip(fbm(S, 2.8, 23, 1, 30) * 0.9 + 0.2, 0, 1)
col = palette(0.5 + 0.18 * soil + 0.06 * fbm(S, 1.2, 24, 60, 512), [(0, (40, 32, 24)), (0.5, (72, 58, 40)), (1, (110, 92, 66))])
mossc = palette(0.5 + 0.25 * fbm(S, 1.6, 25, 20, 300), [(0, (46, 72, 28)), (0.6, (78, 112, 40)), (1, (124, 156, 64))])
mw = np.clip((moss - 0.45) * 2.5, 0, 1)[..., None]
col = col * (1 - mw) + mossc * mw
hgt = 0.3 * soil + 0.4 * mw[..., 0]
img = Image.fromarray(col.clip(0, 255).astype(np.uint8)).convert('RGBA')
d = ImageDraw.Draw(img)
leafc = [(140, 92, 40), (168, 112, 44), (120, 64, 30), (150, 70, 36), (110, 120, 50), (180, 140, 60)]
for k in range(700):                                         # опавшие листья
    x, y = r.uniform(0, S), r.uniform(0, S); a = r.uniform(0, 2 * math.pi); L = r.uniform(10, 22); Wd = L * 0.45
    c = leafc[r.integers(len(leafc))]; c = tuple(int(v * r.uniform(0.7, 1.05)) for v in c)
    pts = []
    for t in np.linspace(0, 2 * math.pi, 12):
        u, v = math.cos(t) * L / 2, math.sin(t) * Wd / 2 * (1 - 0.3 * math.cos(t))
        pts.append((x + u * math.cos(a) - v * math.sin(a), y + u * math.sin(a) + v * math.cos(a)))
    for ox in (-S, 0, S):
        for oy in (-S, 0, S):
            d.polygon([(px + ox, py + oy) for px, py in pts], fill=c + (int(r.uniform(170, 240)),))
for k in range(90):                                          # веточки
    x, y = r.uniform(0, S), r.uniform(0, S); a = r.uniform(0, 2 * math.pi); L = r.uniform(20, 60)
    for ox in (-S, 0, S):
        for oy in (-S, 0, S):
            d.line([(x + ox, y + oy), (x + ox + math.cos(a) * L, y + oy + math.sin(a) * L)], fill=(58, 44, 32, 230), width=3)
save('floor_color.jpg', img.convert('RGB'), quality=92)
save('floor_normal.jpg', Image.fromarray(normal_map(hgt + 0.15 * fbm(S, 1.0, 26, 80, 512), 4.0)), quality=95)

# ---------- травинки (карточка): зелёные, к кончикам светлее ----------
S = 512
img = Image.new('RGBA', (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
r = np.random.default_rng(31)
for k in range(46):
    x0 = r.uniform(0.08, 0.92) * S; hgt = r.uniform(0.45, 0.98) * S; bend = r.uniform(-0.25, 0.25) * S; w0 = r.uniform(6, 13)
    base_c = (int(r.uniform(40, 70)), int(r.uniform(90, 120)), int(r.uniform(30, 45)))
    tip_c = (int(r.uniform(150, 190)), int(r.uniform(200, 225)), int(r.uniform(80, 110)))
    n = 16
    for i in range(n):
        t0, t1 = i / n, (i + 1) / n
        p0 = (x0 + bend * t0 ** 2, S - hgt * t0); p1 = (x0 + bend * t1 ** 2, S - hgt * t1)
        w_ = w0 * (1 - t0) + 1
        d.polygon([(p0[0] - w_ / 2, p0[1]), (p0[0] + w_ / 2, p0[1]), (p1[0] + w_ * 0.45, p1[1]), (p1[0] - w_ * 0.45, p1[1])],
                  fill=mix(base_c, tip_c, t0 ** 0.8) + (255,))
save('grass_blades.png', img.filter(ImageFilter.GaussianBlur(0.5)), optimize=True)

# ---------- лист папоротника: стебель и листочки, к кончику мельче ----------
SW, SH = 256, 768
img = Image.new('RGBA', (SW * 2, SH * 2), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
r = np.random.default_rng(41)
cx = SW
for i in range(34):
    t = i / 34
    y = SH * 2 * (1 - t * 0.96) - 20
    L = (1 - t) ** 0.7 * SW * 0.95 + 14
    for s_ in (-1, 1):
        a = -0.35 * s_
        pts = []
        for u in np.linspace(0, 1, 10):
            pts.append((cx + s_ * u * L, y - u * L * 0.45 - math.sin(math.pi * u) * 10))
        for u in np.linspace(1, 0, 10):
            pts.append((cx + s_ * u * L, y - u * L * 0.45 + math.sin(math.pi * u) * 12 + 10))
        c = mix((40, 90, 30), (130, 190, 70), 0.3 + 0.6 * t + r.uniform(-0.1, 0.1))
        d.polygon(pts, fill=c + (255,))
d.line([(cx, SH * 2 - 10), (cx, 30)], fill=(70, 100, 40, 255), width=8)
save('fern.png', img.filter(ImageFilter.GaussianBlur(0.8)).resize((SW, SH), Image.LANCZOS), optimize=True)
