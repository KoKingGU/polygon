"""Звуки клинка, сделанные синтезом (без записей): свист трёх ударов комбо, удар по манекену,
достать и убрать меч. Пишет WAV (44.1 кГц, моно) в assets/sounds/sword/.
Запуск из корня проекта: python3 tools/sword/sounds.py   (нужны Python и numpy)

Как устроено: свист — шум через полосовой фильтр, частота которого поднимается к середине взмаха
(клинок быстрее — свист выше); звон стали — несколько затухающих «негармоничных» тонов;
скрежет ножен — узкая полоса шума с дрожанием громкости."""
import os, wave
import numpy as np

SR = 44100
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'assets', 'sounds', 'sword')


def svf(x, fc, q):
    """Полосовой фильтр с меняющейся частотой (fc — массив Гц на каждый отсчёт). Возвращает (полоса, низы)."""
    fc = np.broadcast_to(np.asarray(fc, dtype=float), x.shape)
    g = np.tan(np.pi * np.clip(fc, 20, SR * 0.45) / SR)
    k = 1.0 / q
    a1 = 1.0 / (1.0 + g * (g + k)); a2 = g * a1; a3 = g * a2
    bp = np.empty_like(x); lp = np.empty_like(x)
    ic1 = ic2 = 0.0
    for i in range(len(x)):
        v3 = x[i] - ic2
        v1 = a1[i] * ic1 + a2[i] * v3
        v2 = ic2 + a2[i] * ic1 + a3[i] * v3
        ic1 = 2 * v1 - ic1; ic2 = 2 * v2 - ic2
        bp[i] = v1; lp[i] = v2
    return bp, lp


def tones(t, partials, start=0.0):
    """Звон: [(частота, громкость, время затухания), ...]; каждый тон — пара чуть расстроенных (мерцание)."""
    y = np.zeros_like(t)
    tt = np.maximum(t - start, 0)
    on = (t >= start).astype(float)
    for f, a, d in partials:
        env = np.exp(-tt / d) * on * (1 - np.exp(-tt / 0.002))
        y += a * env * (np.sin(2 * np.pi * f * tt) + 0.6 * np.sin(2 * np.pi * f * 1.0037 * tt + 1.3))
    return y


def finish(y, peak, fade_out=0.02):
    n = len(y)
    y = y - np.mean(y)
    fo = int(SR * fade_out)
    y[:int(SR * 0.002)] *= np.linspace(0, 1, int(SR * 0.002))
    y[n - fo:] *= np.linspace(1, 0, fo)
    return y / (np.max(np.abs(y)) + 1e-9) * peak


def swing(dur, tp, f_lo, f_hi, q, body, seed):
    rng = np.random.default_rng(seed)
    n = int(SR * dur); t = np.arange(n) / SR; u = t / dur
    env = np.where(u < tp, (u / tp) ** 2.2, np.exp(-(u - tp) * 9))
    bell = np.exp(-((u - tp) / 0.22) ** 2)
    fc = f_lo + (f_hi - f_lo) * bell
    noise = rng.standard_normal(n)
    bp, lp = svf(noise, fc, q)
    edge, _ = svf(rng.standard_normal(n), fc * 1.7, 9.0)        # тонкий «свистящий» край клинка
    body_lp, _ = svf(rng.standard_normal(n), 260 + 200 * bell, 0.7)
    y = env * (bp + 0.22 * edge + body * 0.6 * body_lp)
    return finish(y, 0.75)


def hit(seed):
    rng = np.random.default_rng(seed)
    dur = 0.5; n = int(SR * dur); t = np.arange(n) / SR
    f = 70 + 70 * np.exp(-t / 0.03)                                # глухой удар: тон падает
    thud = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.07)
    knock, _ = svf(rng.standard_normal(n), 650, 1.4)               # дерево
    crunch, _ = svf(rng.standard_normal(n), 3200, 0.8)             # солома / щепки
    click = rng.standard_normal(n) * np.exp(-t / 0.002)
    ring = tones(t, [(1430, 0.10, 0.22), (2310, 0.08, 0.16), (3780, 0.05, 0.11), (5120, 0.03, 0.07)], 0.004)
    y = 1.0 * thud + 0.9 * knock * np.exp(-t / 0.035) + 0.45 * crunch * np.exp(-t / 0.028) + 0.35 * click + ring
    return finish(y, 0.95)


def draw(seed):
    rng = np.random.default_rng(seed)
    dur = 0.95; n = int(SR * dur); t = np.arange(n) / SR
    T = 0.32                                                       # клинок выходит из ножен
    u = np.clip(t / T, 0, 1)
    fc = 2200 + 3300 * u ** 1.3
    scrape, _ = svf(rng.standard_normal(n), fc, 3.0)
    jitter = 0.7 + 0.3 * np.abs(np.sin(2 * np.pi * 55 * t + rng.standard_normal(n).cumsum() * 0.02))
    env = np.where(t < T, (u ** 1.5), np.exp(-(t - T) / 0.012))
    ring = tones(t, [(1870, 0.30, 0.55), (2730, 0.22, 0.45), (4190, 0.16, 0.35), (6040, 0.10, 0.25), (7650, 0.06, 0.18)], T - 0.01)
    y = 0.9 * scrape * env * jitter + ring
    return finish(y, 0.7, 0.05)


def sheathe(seed):
    rng = np.random.default_rng(seed)
    dur = 0.6; n = int(SR * dur); t = np.arange(n) / SR
    T = 0.36                                                       # клинок дошёл до упора
    u = np.clip(t / T, 0, 1)
    fc = 5000 - 2600 * u
    scrape, _ = svf(rng.standard_normal(n), fc, 3.0)
    jitter = 0.7 + 0.3 * np.abs(np.sin(2 * np.pi * 47 * t))
    env = np.where(t < T, np.minimum(1, u * 6) * (1 - 0.3 * u), np.exp(-(t - T) / 0.01))
    tt = np.maximum(t - T, 0); on = (t >= T).astype(float)
    thunk = np.sin(2 * np.pi * 160 * tt) * np.exp(-tt / 0.05) * on
    click = rng.standard_normal(n) * np.exp(-tt / 0.003) * on
    ring = tones(t, [(2210, 0.08, 0.07), (3460, 0.05, 0.05)], T)
    y = 0.75 * scrape * env * jitter + 0.9 * thunk + 0.4 * click + ring
    return finish(y, 0.65)


def save(name, y):
    os.makedirs(OUT, exist_ok=True)
    data = (np.clip(y, -1, 1) * 32767).astype('<i2').tobytes()
    with wave.open(os.path.join(OUT, name), 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(data)
    print(f'{name:14s} {len(y) / SR:.2f} с  {len(data) // 1024} КБ')


if __name__ == '__main__':
    save('swing1.wav', swing(0.38, 0.42, 450, 2300, 1.4, 0.8, 11))
    save('swing2.wav', swing(0.42, 0.46, 380, 2000, 1.3, 1.0, 12))
    save('swing3.wav', swing(0.55, 0.50, 300, 1700, 1.2, 1.5, 13))
    save('hit.wav', hit(21))
    save('draw.wav', draw(31))
    save('sheathe.wav', sheathe(41))
