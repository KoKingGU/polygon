// Генератор текстур для локации «руины» (запекаются один раз в картинки — tools/ruins/bake.html).
// Всё рисуется кодом: шум, мазки, резьба, карты нормалей (рельеф, который ловит свет).

// ---------- случайные числа и шум ----------

export function rng(seed) {
  let s = seed >>> 0;
  return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
}

/** Плавный шум на сетке; period — размер повтора (для плиток без швов). */
export function makeNoise(seed) {
  const perm = new Uint8Array(512), r = rng(seed);
  for (let i = 0; i < 256; i++) perm[i] = i;
  for (let i = 255; i > 0; i--) { const j = Math.floor(r() * (i + 1)); [perm[i], perm[j]] = [perm[j], perm[i]]; }
  for (let i = 0; i < 256; i++) perm[i + 256] = perm[i];
  const val = new Float32Array(256); for (let i = 0; i < 256; i++) val[i] = r() * 2 - 1;
  const h = (x, y) => val[perm[(perm[x & 255] + y) & 511]];
  const sm = (t) => t * t * (3 - 2 * t);
  const n2 = (x, y, p) => {
    const xi = Math.floor(x), yi = Math.floor(y), xf = x - xi, yf = y - yi;
    const w = (v) => (p ? ((v % p) + p) % p : v);
    const a = h(w(xi), w(yi)), b = h(w(xi + 1), w(yi)), c = h(w(xi), w(yi + 1)), d = h(w(xi + 1), w(yi + 1));
    const u = sm(xf), v = sm(yf);
    return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v;
  };
  /** Многослойный шум −1..1. x, y — 0..1; freq — сколько «пятен» на плитку; tile — бесшовно. */
  const fbm = (x, y, freq, oct = 5, tile = true) => {
    let s = 0, amp = 0.5, f = freq, norm = 0;
    for (let o = 0; o < oct; o++) { s += amp * n2(x * f, y * f, tile ? f : 0); norm += amp; amp *= 0.5; f *= 2; }
    return s / norm;
  };
  /** «Гребни» — для трещин и прожилок: 0 на линиях, 1 вдали. */
  const ridge = (x, y, freq, oct = 4, tile = true) => {
    let s = 0, amp = 0.5, f = freq, norm = 0;
    for (let o = 0; o < oct; o++) { s += amp * Math.abs(n2(x * f, y * f, tile ? f : 0)); norm += amp; amp *= 0.5; f *= 2; }
    return s / norm;
  };
  return { n2, fbm, ridge };
}

// ---------- холсты ----------

export function canvas(w, h = w) { const c = document.createElement('canvas'); c.width = w; c.height = h; return c; }

const clamp01 = (v) => (v < 0 ? 0 : v > 1 ? 1 : v);
const mix = (a, b, t) => a + (b - a) * t;
const hex = (s) => [parseInt(s.slice(1, 3), 16), parseInt(s.slice(3, 5), 16), parseInt(s.slice(5, 7), 16)];
const mixC = (a, b, t) => [mix(a[0], b[0], t), mix(a[1], b[1], t), mix(a[2], b[2], t)];

/** Карта нормалей из карты высот (бесшовно, если wrap). */
export function normalFromHeight(H, w, h, strength, wrap = true) {
  const c = canvas(w, h), ctx = c.getContext('2d'), img = ctx.createImageData(w, h), D = img.data;
  const at = (x, y) => {
    if (wrap) { x = (x + w) % w; y = (y + h) % h; } else { x = Math.max(0, Math.min(w - 1, x)); y = Math.max(0, Math.min(h - 1, y)); }
    return H[y * w + x];
  };
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const dx = (at(x + 1, y) - at(x - 1, y)) * strength, dy = (at(x, y + 1) - at(x, y - 1)) * strength;
    const l = Math.hypot(dx, dy, 1), i = (y * w + x) * 4;
    D[i] = (-dx / l * 0.5 + 0.5) * 255; D[i + 1] = (dy / l * 0.5 + 0.5) * 255; D[i + 2] = (1 / l * 0.5 + 0.5) * 255; D[i + 3] = 255;
  }
  ctx.putImageData(img, 0, 0);
  return c;
}

// ---------- камень ----------

/**
 * Светлый тёплый камень с синеватыми тенями, прожилками, трещинами и оранжевым лишайником.
 * Возвращает { H, C } — высоты (Float32Array) и цвет (Uint8ClampedArray RGBA) размера w×h.
 */
export function stoneLayers(w, h, seed, opts = {}) {
  const N = makeNoise(seed), tile = opts.tile ?? true;
  const light = hex(opts.light ?? '#d9cfbc'), mid = hex(opts.mid ?? '#b3aa9b'), shade = hex(opts.shade ?? '#8f8ea6');
  const lichen = hex(opts.lichen ?? '#c8893a'), dirt = hex('#6e5f52');
  const H = new Float32Array(w * h), C = new Uint8ClampedArray(w * h * 4);
  const fx = opts.freq ?? 3, ar = h / w;
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const u = x / w, v = y / h;
    const big = N.fbm(u, v * (tile ? 1 : ar), fx, 5, tile);
    const fine = N.fbm(u + 0.37, v * (tile ? 1 : ar) + 0.11, fx * 8, 3, tile);
    const crack = N.ridge(u + 0.5, v * (tile ? 1 : ar) + 0.3, fx * 1.5, 4, tile);   // 0 — в трещине
    const crackLine = 1 - clamp01(crack / 0.07);                                       // 1 — в трещине
    const strata = Math.sin((v * (tile ? 1 : ar) * fx * 3 + big * 1.5) * Math.PI * 2) * 0.5 + 0.5; // слои камня
    let hgt = big * 0.6 + fine * 0.15 + strata * 0.08 - crackLine * 0.55;
    H[y * w + x] = hgt;
    // основа: светлый камень с мягкими перепадами; холодная тень — только в низинах
    let col = mixC(mid, light, clamp01(0.55 + big * 0.9 + fine * 0.5 + (strata - 0.5) * 0.12));
    col = mixC(col, shade, clamp01((-big - 0.22) * 2.2) * 0.75);
    // лишайник — мелкими пятнышками, а не облаками
    const lich = clamp01((N.fbm(u + 0.7, v * (tile ? 1 : ar) + 0.9, fx * 3, 4, tile) - 0.32) * 7) * (opts.lichenAmount ?? 0.6);
    col = mixC(col, lichen, lich * clamp01(0.5 + fine * 1.5));
    col = mixC(col, dirt, crackLine * 0.7);
    // зернистость и поры
    const grain = ((Math.sin(x * 12.9898 + y * 78.233) * 43758.5453) % 1) * 0.09;
    const pore = N.n2(x * 0.45, y * 0.45) > 0.8 ? 0.13 : 0;
    const k = 1 - pore + grain - 0.045 + fine * 0.05;
    const i = (y * w + x) * 4;
    C[i] = col[0] * k; C[i + 1] = col[1] * k; C[i + 2] = col[2] * k; C[i + 3] = 255;
  }
  return { H, C };
}

/** Мазки поверх цвета — «рисованный» вид, как на концепте. */
export function paintStrokes(ctx, w, h, seed, palette, count, len = [8, 30], width = [2, 6], alpha = [0.08, 0.25], wrap = true) {
  const r = rng(seed);
  for (let i = 0; i < count; i++) {
    const x = r() * w, y = r() * h, l = mix(len[0], len[1], r()), a = r() * Math.PI;
    ctx.globalAlpha = mix(alpha[0], alpha[1], r());
    ctx.strokeStyle = palette[Math.floor(r() * palette.length)];
    ctx.lineWidth = mix(width[0], width[1], r()); ctx.lineCap = 'round';
    for (const ox of wrap ? [-w, 0, w] : [0]) for (const oy of wrap ? [-h, 0, h] : [0]) {
      ctx.beginPath(); ctx.moveTo(x + ox, y + oy); ctx.lineTo(x + ox + Math.cos(a) * l, y + oy + Math.sin(a) * l); ctx.stroke();
    }
  }
  ctx.globalAlpha = 1;
}

export function putColor(C, w, h) {
  const c = canvas(w, h), ctx = c.getContext('2d');
  ctx.putImageData(new ImageData(C, w, h), 0, 0);
  return c;
}

/** Плитка камня: { color, normal } (холсты). */
export function stoneTile(S, seed, opts) {
  const { H, C } = stoneLayers(S, S, seed, opts);
  const color = putColor(C, S, S);
  paintStrokes(color.getContext('2d'), S, S, seed + 1, ['#efe6d4', '#a9a3b8', '#c3b59c', '#8b8aa0'], S, [S / 60, S / 18], [S / 300, S / 120], [0.04, 0.12]);
  return { color, normal: normalFromHeight(H, S, S, opts?.normal ?? 6) };
}

// ---------- резьба (иероглифы, круги) ----------

/** Выдуманный знак: 2–5 штрихов на сетке 3×3 (линии, дуги, точки). Не настоящая письменность. */
export function glyph(ctx, cx, cy, size, r) {
  const g = (i) => (i - 1) * size * 0.36;
  const p = () => [cx + g(Math.floor(r() * 3)), cy + g(Math.floor(r() * 3))];
  ctx.lineCap = 'round'; ctx.lineJoin = 'round';
  const n = 2 + Math.floor(r() * 4);
  for (let k = 0; k < n; k++) {
    const t = r();
    ctx.beginPath();
    if (t < 0.5) { const [x1, y1] = p(), [x2, y2] = p(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); }
    else if (t < 0.8) { const [x1, y1] = p(); ctx.arc(x1, y1, size * (0.12 + r() * 0.22), r() * 6, r() * 6 + 2 + r() * 3); }
    else { const [x1, y1] = p(); ctx.arc(x1, y1, size * 0.07, 0, Math.PI * 2); ctx.fill(); continue; }
    ctx.stroke();
  }
}

/**
 * Резной камень: основа камня + «маска резьбы» (белое — вырезано), которую рисует draw(ctx, w, h, r).
 * Вырезанное — ниже (рельеф), темнее и с землёй в бороздах. Возвращает { color, normal }.
 */
export function carvedStone(w, h, seed, draw, opts = {}) {
  const { H, C } = stoneLayers(w, h, seed, { ...opts, tile: false });
  const mask = canvas(w, h), m = mask.getContext('2d');
  m.fillStyle = '#000'; m.fillRect(0, 0, w, h);
  m.strokeStyle = m.fillStyle = '#fff';
  draw(m, w, h, rng(seed + 7));
  // мягкий край резьбы — размытая копия
  const soft = canvas(w, h), s = soft.getContext('2d');
  s.filter = `blur(${Math.max(1.5, w / 260)}px)`; s.drawImage(mask, 0, 0); // скошенные края борозд
  const M = s.getImageData(0, 0, w, h).data;
  const groove = hex('#7a6656'), depth = opts.depth ?? 0.9;
  for (let i = 0, j = 0; j < H.length; i += 4, j++) {
    const k = M[i] / 255;
    H[j] -= k * depth;
    const ao = 1 - k * 0.3; // дно борозды чуть темнее — глубину дают свет и рельеф
    C[i] = mix(C[i], groove[0], k * 0.4) * ao; C[i + 1] = mix(C[i + 1], groove[1], k * 0.4) * ao; C[i + 2] = mix(C[i + 2], groove[2], k * 0.4) * ao;
  }
  // трещины (opts.cracks рисует их белым): узкие, глубже резьбы и темнее
  if (opts.cracks) {
    const cm = canvas(w, h), c2 = cm.getContext('2d');
    c2.fillStyle = '#000'; c2.fillRect(0, 0, w, h); c2.strokeStyle = '#fff';
    opts.cracks(c2, w, h, rng(seed + 11));
    const cs = canvas(w, h), c3 = cs.getContext('2d');
    c3.filter = `blur(${Math.max(1, w / 600)}px)`; c3.drawImage(cm, 0, 0);
    const K = c3.getImageData(0, 0, w, h).data, dark = hex('#3a2f28');
    for (let i = 0, j = 0; j < H.length; i += 4, j++) {
      const k = K[i] / 255;
      if (k <= 0) continue;
      H[j] -= k * depth * 1.3;
      C[i] = mix(C[i], dark[0], k * 0.85); C[i + 1] = mix(C[i + 1], dark[1], k * 0.85); C[i + 2] = mix(C[i + 2], dark[2], k * 0.85);
    }
  }
  const color = putColor(C, w, h);
  paintStrokes(color.getContext('2d'), w, h, seed + 3, ['#efe6d4', '#a9a3b8', '#c3b59c'], (w * h) / 1400, [w / 70, w / 22], [w / 400, w / 150], [0.03, 0.1], false);
  return { color, normal: normalFromHeight(H, w, h, opts.normal ?? 7, false) };
}

/** Ветвистые трещины: from(x, y, угол, длина, толщина). Каждый отрезок тоньше предыдущего. */
export function drawCracks(m, w, r, list) {
  m.lineCap = 'round';
  const crack = (x, y, ang, len, lw, depth) => {
    const dir = ang; let done = 0;
    while (done < len) {
      const step = w * (0.025 + r() * 0.035);             // угловатые отрезки разной длины
      ang = dir + (r() - 0.5) * 1.1;                      // излом, но общее направление держится
      const nx = x + Math.cos(ang) * step, ny = y + Math.sin(ang) * step;
      m.lineWidth = Math.max(1, lw * (1 - (done / len) * 0.55));
      m.beginPath(); m.moveTo(x, y); m.lineTo(nx, ny); m.stroke();
      x = nx; y = ny; done += step;
      if (depth < 1 && r() < 0.12) crack(x, y, dir + (r() < 0.5 ? -1 : 1) * (0.6 + r() * 0.5), (len - done) * (0.3 + r() * 0.3), lw * 0.65, depth + 1);
    }
  };
  for (const c of list) crack(...c, 0);
}

// ---------- мох ----------

/** Мох: { color — плитка мха (кочки, светлые верхушки, жёлтый лишайник), mask — пятна (где мох гуще) }. */
export function mossTile(S, seed) {
  const N = makeNoise(seed);
  const dark = hex('#283010'), base = hex('#4e5d24'), light = hex('#8b983d'), lich = hex('#c4a948');
  const C = new Uint8ClampedArray(S * S * 4), Mk = new Float32Array(S * S);
  let lo = 1e9, hi = -1e9;
  for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) {
    const u = x / S, v = y / S, j = y * S + x, i = j * 4;
    const m = N.fbm(u, v, 3, 6); Mk[j] = m; lo = Math.min(lo, m); hi = Math.max(hi, m);
    const clump = N.fbm(u + 0.3, v + 0.7, 20, 4), fine = N.fbm(u + 0.1, v + 0.2, 80, 2);
    let col = mixC(dark, base, clamp01(0.55 + clump * 1.8));
    col = mixC(col, light, clamp01(clump * 2.4 + fine * 0.9 - 0.2));
    col = mixC(col, lich, clamp01((N.fbm(u + 0.9, v + 0.4, 10, 3) - 0.3) * 8) * 0.55);
    const k = 0.9 + fine * 0.25;
    C[i] = col[0] * k; C[i + 1] = col[1] * k; C[i + 2] = col[2] * k; C[i + 3] = 255;
  }
  const mask = canvas(S), mc = mask.getContext('2d'), img = mc.createImageData(S, S);
  for (let j = 0; j < S * S; j++) { const g = ((Mk[j] - lo) / (hi - lo)) * 255; img.data[j * 4] = img.data[j * 4 + 1] = img.data[j * 4 + 2] = g; img.data[j * 4 + 3] = 255; }
  mc.putImageData(img, 0, 0);
  return { color: putColor(C, S, S), mask };
}

// ---------- трава, земля ----------

/** Плитка земли: оранжевая осенняя трава (мазки) или тропа. { color, normal } */
export function groundTile(S, seed, kind) {
  const N = makeNoise(seed);
  const pal = kind === 'grass'
    ? { base: hex('#cf8f30'), dark: hex('#9c5f24'), light: hex('#ebb350'), strokes: ['#f2c05a', '#dc9a36', '#b8702a', '#efd27a', '#a8632a', '#f7d98a'] }
    : { base: hex('#d4bf9c'), dark: hex('#b09a7a'), light: hex('#ebdcc0'), strokes: ['#e0cdaa', '#bfa784', '#f0e4cc', '#a89070', '#d8c4a2'] };
  const H = new Float32Array(S * S), C = new Uint8ClampedArray(S * S * 4);
  for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) {
    const u = x / S, v = y / S, a = N.fbm(u, v, 3, 5), b = N.fbm(u + 0.3, v + 0.6, 12, 3);
    let col = mixC(pal.dark, pal.base, clamp01(0.55 + a * 1.4));
    col = mixC(col, pal.light, clamp01(a * 1.2 + b * 0.6));
    const i = (y * S + x) * 4; C[i] = col[0]; C[i + 1] = col[1]; C[i + 2] = col[2]; C[i + 3] = 255;
    H[y * S + x] = a * 0.5 + b * 0.3;
  }
  const color = putColor(C, S, S), ctx = color.getContext('2d');
  if (kind === 'grass') {
    // травинки: тонкие изогнутые штрихи, ориентированы «вверх» с разбросом — как мазки на концепте
    const r = rng(seed + 5);
    for (let i = 0; i < S * 9; i++) {
      const x = r() * S, y = r() * S, l = S / 90 + r() * (S / 40), a = -Math.PI / 2 + (r() - 0.5) * 1.6;
      ctx.globalAlpha = 0.25 + r() * 0.55; ctx.strokeStyle = pal.strokes[Math.floor(r() * pal.strokes.length)];
      ctx.lineWidth = S / 800 + r() * (S / 350); ctx.lineCap = 'round';
      for (const ox of [-S, 0, S]) for (const oy of [-S, 0, S]) {
        ctx.beginPath(); ctx.moveTo(x + ox, y + oy);
        ctx.quadraticCurveTo(x + ox + Math.cos(a + 0.4) * l * 0.5, y + oy + Math.sin(a + 0.4) * l * 0.5, x + ox + Math.cos(a) * l, y + oy + Math.sin(a) * l);
        ctx.stroke();
      }
    }
  } else {
    paintStrokes(ctx, S, S, seed + 5, pal.strokes, S * 3, [S / 120, S / 40], [S / 500, S / 160], [0.15, 0.4]);
    // камешки
    const r = rng(seed + 9);
    for (let i = 0; i < S / 3; i++) {
      const x = r() * S, y = r() * S, rad = S / 400 + r() * S / 160;
      ctx.globalAlpha = 0.5; ctx.fillStyle = r() < 0.5 ? '#9a8a7c' : '#e0d2bc';
      ctx.beginPath(); ctx.ellipse(x, y, rad, rad * 0.7, r() * 3, 0, Math.PI * 2); ctx.fill();
    }
  }
  ctx.globalAlpha = 1;
  return { color, normal: normalFromHeight(H, S, S, 2) };
}

/** Пучок травинок на прозрачном фоне (для «карточек» травы). */
export function bladesSprite(W, Hh, seed) {
  const c = canvas(W, Hh), ctx = c.getContext('2d'), r = rng(seed);
  const cols = ['#f0a63a', '#e08a2c', '#c86a22', '#f7c25a', '#b65a1d', '#ffd27a'];
  for (let i = 0; i < 70; i++) {
    const x0 = W * (0.08 + r() * 0.84), len = Hh * (0.45 + r() * 0.53), bend = (r() - 0.5) * W * 0.35, wdt = W * (0.012 + r() * 0.02);
    const grd = ctx.createLinearGradient(0, Hh, 0, Hh - len);
    const col = cols[Math.floor(r() * cols.length)];
    grd.addColorStop(0, '#b0682a'); grd.addColorStop(0.3, col); grd.addColorStop(1, '#ffe2a0');
    ctx.fillStyle = grd;
    ctx.beginPath();
    ctx.moveTo(x0 - wdt, Hh);
    ctx.quadraticCurveTo(x0 + bend * 0.4 - wdt, Hh - len * 0.55, x0 + bend, Hh - len);
    ctx.quadraticCurveTo(x0 + bend * 0.4 + wdt, Hh - len * 0.55, x0 + wdt, Hh);
    ctx.fill();
  }
  return c;
}

/** Кора белого дерева (как стволы красных деревьев на концепте). */
export function birchBark(S, seed) {
  const { H, C } = stoneLayers(S, S, seed, { light: '#efe7da', mid: '#d6cbbb', shade: '#a9a2b2', lichen: '#d59a52', lichenAmount: 0.25, freq: 2 });
  const color = putColor(C, S, S), ctx = color.getContext('2d'), r = rng(seed + 3);
  for (let i = 0; i < 60; i++) { // тёмные поперечные отметины
    const x = r() * S, y = r() * S, l = S / 20 + r() * S / 8;
    ctx.globalAlpha = 0.5 + r() * 0.4; ctx.strokeStyle = '#3e3430'; ctx.lineWidth = S / 300 + r() * S / 150; ctx.lineCap = 'round';
    for (const ox of [-S, 0, S]) { ctx.beginPath(); ctx.moveTo(x + ox, y); ctx.lineTo(x + ox + l, y + (r() - 0.5) * 4); ctx.stroke(); }
  }
  ctx.globalAlpha = 1;
  return { color, normal: normalFromHeight(H, S, S, 4) };
}

/** Мягкое пятно для частиц (огонь/дым). */
export function puffSprite(S, inner, outer) {
  const c = canvas(S), ctx = c.getContext('2d');
  const g = ctx.createRadialGradient(S / 2, S / 2, 0, S / 2, S / 2, S / 2);
  g.addColorStop(0, inner); g.addColorStop(0.45, outer); g.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = g; ctx.fillRect(0, 0, S, S);
  return c;
}
