// Three.js: тяжёлый меч (второе оружие). Клинок широкий у гарды и плавно сужается к острию
// (выпуклая линия, а не треугольник): чёрная середина в гладкой золотой оправе с острыми фасками,
// на чёрной середине — золотые знаки (те же, что на камнях храма). Гарда — золотая крестовая
// пластина с круглой выпуклой серединой, по бокам — перекладины из чёрных сегментов между
// золотыми кольцами и заострённые наконечники. Рукоять — чёрные сегменты между кольцами,
// навершие с венцом и острым концом. Всё построено кодом, текстуры — assets/textures/greatsword
// (их рисует tools/greatsword/bake.html).
//
// Оси меча (как у src/engine/sword.js): +Y — вдоль клинка (кулак около 0, острие вверху),
// X — ширина клинка, Z — толщина.

import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';

const DIR = 'assets/textures/greatsword/';

/** Размеры (м). */
const G = {
  y0: 0.104,          // где начинается клинок (основание — внутри гарды)
  length: 0.88,       // длина клинка
  width: 0.13,        // ширина у гарды
  thick: 0.013,       // толщина по оправе у гарды
  panel: 0.42,        // ширина чёрной середины — доля ширины клинка
  panelEnd: 0.86,     // где чёрная середина сходится в арку (доля длины)
  glyphs: [0.1, 0.74], // где идут знаки (доли длины)
  guardY: 0.088,      // центр гарды
  gripBottom: -0.238,
};
const CELLS = 14;     // знаков в столбике текстуры glyphs.png

/**
 * @returns { group, base, tip } — модель и две точки на клинке (в осях меча) для следа удара.
 */
export async function buildGreatsword(renderer, bust = (u) => u, cfg = {}) {
  const loader = new THREE.TextureLoader();
  const tex = async (name, srgb) => {
    const t = await loader.loadAsync(bust(DIR + name));
    t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
    t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.anisotropy = renderer.capabilities.getMaxAnisotropy();
    return t;
  };
  const [gC, gR, gN, dC, dR, dN, glyphs] = await Promise.all([
    tex('gold_color.jpg', true), tex('gold_rough.jpg', false), tex('gold_normal.jpg', false),
    tex('dark_color.jpg', true), tex('dark_rough.jpg', false), tex('dark_normal.jpg', false),
    tex('glyphs.png', false),
  ]);
  glyphs.wrapS = THREE.ClampToEdgeWrapping;
  const env = cfg.envMap ?? neutralEnvironment(renderer, cfg.sunDirection);
  const gold = new THREE.MeshStandardMaterial({
    map: gC, roughnessMap: gR, normalMap: gN, normalScale: new THREE.Vector2(0.35, 0.35),
    metalness: 1, roughness: 1, envMap: env, envMapIntensity: 1.2,
  });
  const dark = new THREE.MeshStandardMaterial({
    map: dC, roughnessMap: dR, normalMap: dN, normalScale: new THREE.Vector2(0.5, 0.5),
    metalness: 0.55, roughness: 1, envMap: env, envMapIntensity: 0.9,
  });
  // знаки: то же золото, вырезано по маске (чёткий край), чуть над чёрной поверхностью
  const glyphMat = gold.clone();
  Object.assign(glyphMat, { alphaMap: glyphs, alphaTest: 0.5, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2, normalMap: null });

  const group = new THREE.Group();
  group.name = 'Greatsword';
  const add = (geo, mat) => { const m = new THREE.Mesh(geo, mat); m.castShadow = m.receiveShadow = true; group.add(m); return m; };

  add(bladeGeometry(), [gold, dark]);                         // группы: 0 — золото, 1 — чёрная середина
  add(glyphStrip(), glyphMat).castShadow = false;
  const nonIdx = (list) => list.map((g) => (g.index ? g.toNonIndexed() : g));
  add(boxUV(mergeGeometries(nonIdx([...guardGold(), ...gripRings(), pommel()]), false), 10), gold);
  add(boxUV(mergeGeometries(nonIdx([...guardDark(), ...gripCore()]), false), 9), dark);

  const pt = (s) => new THREE.Vector3(0, G.y0 + s * G.length, 0);
  return { group, base: pt(0.3), tip: pt(0.99) };
}

// ---------------------------------------------------------------- клинок

const sm = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

/** Половина ширины клинка на доле длины s: от гарды плавно уже, к острию — выпуклой дугой в точку. */
function halfWidth(s) {
  return (G.width / 2) * (1 - 0.2 * s) * Math.pow(Math.max(0, 1 - Math.pow(s, 2.3)), 0.5);
}

/** Половина ширины чёрной середины: доля ширины клинка, к panelEnd сходится аркой. */
function panelHalf(s) {
  const a = G.panelEnd - 0.14;
  if (s <= a) return halfWidth(s) * G.panel;
  const t = (s - a) / (G.panelEnd - a);
  return t >= 1 ? 0 : halfWidth(s) * G.panel * Math.sqrt(1 - t * t);
}

/** Толщина оправы и утопленной середины (у арки середина выходит на уровень оправы). */
function thick(s) {
  const tRim = (G.thick / 2) * (1 - 0.55 * s), close = sm(G.panelEnd - 0.05, G.panelEnd, s);
  return { tRim, tPanel: tRim * (0.7 + 0.3 * close), close };
}

/**
 * Сечение — 10 точек по одной стороне (слева направо): кромка, острая фаска кромки, скос оправы,
 * плоский бортик, ступенька вниз, чёрная середина, ступенька вверх, бортик, скос, фаска, кромка.
 * Обратная сторона — зеркально.
 */
function section(s) {
  const w = halfWidth(s), p = panelHalf(s), { tRim, tPanel, close } = thick(s);
  const wall = 0.0014 * (1 - close);
  const edge = Math.min(0.0055, w * 0.12);                          // ширина острой фаски кромки
  const flat = Math.max(0.0004, Math.min(0.0045, (w - p - wall - edge) * 0.35));
  const y = G.y0 + s * G.length;
  const tE = tRim * 0.22;                                            // толщина на фаске
  return [
    [-w, y, 0], [-(w - edge), y, tE], [-(p + wall + flat), y, tRim], [-(p + wall), y, tRim], [-p, y, tPanel],
    [p, y, tPanel], [p + wall, y, tRim], [p + wall + flat, y, tRim], [w - edge, y, tE], [w, y, 0],
  ];
}

function bladeGeometry() {
  const n = 200, pos = [], uv = [], idx = [], groups = [];
  const UVS = 1 / 0.3;                                              // плитка текстуры — 30 см
  const strips = [[0, 1, 0], [1, 2, 0], [2, 3, 0], [3, 4, 0], [4, 5, 1], [5, 6, 0], [6, 7, 0], [7, 8, 0], [8, 9, 0]];
  for (const side of [1, -1]) {
    for (const [a, b, mat] of strips) {
      const start = pos.length / 3, istart = idx.length;
      for (let i = 0; i <= n; i++) {
        const P = section(i / n);
        for (const q of [P[a], P[b]]) { pos.push(q[0], q[1], q[2] * side); uv.push(q[0] * UVS + (side < 0 ? 0.5 : 0), q[1] * UVS); }
      }
      for (let i = 0; i < n; i++) {
        const k = start + i * 2;
        if (side > 0) idx.push(k, k + 1, k + 2, k + 1, k + 3, k + 2);
        else idx.push(k, k + 2, k + 1, k + 1, k + 2, k + 3);
      }
      groups.push([istart, idx.length - istart, mat]);
    }
  }
  // торец у гарды (закрыт гардой)
  const P0 = section(0), c = pos.length / 3, ist = idx.length;
  for (const side of [1, -1]) for (const q of P0) { pos.push(q[0], q[1], q[2] * side); uv.push(0, 0); }
  for (let i = 0; i < 9; i++) idx.push(c + i, c + i + 1, c + 10 + i, c + i + 1, c + 11 + i, c + 10 + i);
  groups.push([ist, idx.length - ist, 0]);
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx);
  for (const [st, cnt, m] of groups) g.addGroup(st, cnt, m);
  return sharpNormals(g);
}

/**
 * Полоса знаков на чёрной середине (обе стороны). Ширина — 80% середины; по длине каждая клетка
 * текстуры — квадрат шириной с полосу, поэтому знаки не растягиваются и к острию мельчают вместе
 * с клинком. Полоса кончается на целом знаке.
 */
function glyphStrip() {
  const [sA, sB] = G.glyphs, n = 160, pos = [], uv = [], idx = [];
  const units = [0];   // сколько «квадратов» от начала полосы
  for (let i = 1; i <= n; i++) {
    const s0 = sA + (sB - sA) * (i - 1) / n, s1 = sA + (sB - sA) * i / n;
    units.push(units[i - 1] + (s1 - s0) * G.length / (2 * panelHalf((s0 + s1) / 2) * 0.8));
  }
  const k = Math.max(1, Math.floor(units[n])) / units[n];
  for (const side of [1, -1]) {
    const start = pos.length / 3;
    for (let i = 0; i <= n; i++) {
      const s = sA + (sB - sA) * i / n, p = panelHalf(s) * 0.8, z = (thick(s).tPanel + 0.0003) * side, y = G.y0 + s * G.length;
      pos.push(-p, y, z, p, y, z);
      const v = 1 - (units[i] * k) / CELLS;
      uv.push(side > 0 ? 0 : 1, v, side > 0 ? 1 : 0, v);
    }
    for (let i = 0; i < n; i++) {
      const q = start + i * 2;
      if (side > 0) idx.push(q, q + 1, q + 2, q + 1, q + 3, q + 2);
      else idx.push(q, q + 2, q + 1, q + 1, q + 2, q + 3);
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx);
  g.computeVertexNormals();
  return g;
}

// ---------------------------------------------------------------- гарда

/** Контур пластины гарды (плоскость XY, центр — середина гарды): прямой верх под клинком с языком
 *  вверх, боковые острия, снизу — вогнутые «крылья» и круглый выступ вокруг выпуклой середины. */
function plateShape() {
  const s = new THREE.Shape(), top = 0.02;
  s.moveTo(-0.068, top);
  s.lineTo(-0.012, top);
  s.quadraticCurveTo(-0.0055, top + 0.02, 0, top + 0.056);         // язык вверх, в чёрную середину клинка
  s.quadraticCurveTo(0.0055, top + 0.02, 0.012, top);
  s.lineTo(0.068, top);
  s.quadraticCurveTo(0.082, top - 0.002, 0.09, 0.004);              // правое остриё
  s.quadraticCurveTo(0.07, -0.002, 0.05, -0.006);                   // вогнутое крыло
  s.quadraticCurveTo(0.034, -0.008, 0.026, -0.016);
  s.absarc(0, -0.016, 0.026, 0, -Math.PI, true);                    // круглый выступ вниз
  s.quadraticCurveTo(-0.034, -0.008, -0.05, -0.006);
  s.quadraticCurveTo(-0.07, -0.002, -0.09, 0.004);
  s.quadraticCurveTo(-0.082, top - 0.002, -0.068, top);
  return s;
}

/** Пластина гарды с фаской по краю и тонкий бортик по контуру на обеих сторонах. */
function crossPlate() {
  const depth = 0.014, shape = plateShape();
  const g = new THREE.ExtrudeGeometry(shape, { depth, bevelEnabled: true, bevelThickness: 0.0028, bevelSize: 0.0024, bevelSegments: 2, curveSegments: 24 });
  g.translate(0, G.guardY, -depth / 2);
  const out = [g];
  // бортик: контур, сжатый к центру на 5 мм, — тонкая трубка на лицевой стороне
  const pts = shape.getSpacedPoints(220);
  const c = new THREE.Vector2(0, -0.004);
  const inset = pts.map((p) => { const d = p.clone().sub(c), l = d.length(); return c.clone().add(d.multiplyScalar(Math.max(0, l - 0.0052) / l)); });
  for (const sz of [1, -1]) {
    const curve = new THREE.CatmullRomCurve3(inset.map((p) => new THREE.Vector3(p.x, G.guardY + p.y, sz * (depth / 2 + 0.0028))), true);
    out.push(new THREE.TubeGeometry(curve, 400, 0.00085, 6, true));
  }
  return out;
}

function guardGold() {
  const out = [...crossPlate()], gy = G.guardY;
  // шейка между гардой и рукоятью
  out.push(new THREE.LatheGeometry([[0, 0.056], [0.0165, 0.056], [0.0182, 0.0615], [0.0156, 0.067], [0.0175, 0.072], [0.0, 0.072]]
    .map(([r, y]) => new THREE.Vector2(r, y)), 36));
  // круглая выпуклая середина с двумя кольцами — с обеих сторон
  for (const sz of [1, -1]) {
    const dome = new THREE.SphereGeometry(0.0175, 32, 16, 0, Math.PI * 2, 0, Math.PI / 2);
    dome.scale(1, 0.55, 1); dome.rotateX(sz * Math.PI / 2); dome.translate(0, gy - 0.009, sz * 0.0095);
    const ring = new THREE.TorusGeometry(0.0195, 0.0021, 10, 40); ring.translate(0, gy - 0.009, sz * 0.0098);
    const ring2 = new THREE.TorusGeometry(0.0115, 0.0012, 8, 32); ring2.translate(0, gy - 0.009, sz * (0.0095 + 0.0062));
    out.push(dome, ring, ring2);
  }
  // перекладины: золотые кольца между чёрными сегментами, на конце — наконечник
  for (const sx of [1, -1]) {
    for (const x of [0.082, 0.102, 0.122]) {
      const r = new THREE.TorusGeometry(0.0128, 0.0026, 10, 28); r.rotateY(Math.PI / 2); r.translate(sx * x, gy, 0);
      out.push(r);
    }
    out.push(finial(sx, 0.124, gy));
  }
  return out;
}

/** Чёрные сегменты перекладин (бочонки между кольцами). */
function guardDark() {
  const out = [], gy = G.guardY;
  for (const sx of [1, -1]) for (const [a, b] of [[0.072, 0.082], [0.082, 0.102], [0.102, 0.122]]) {
    const pts = [];
    for (let k = 0; k <= 8; k++) { const t = k / 8; pts.push(new THREE.Vector2(0.0098 + 0.0018 * Math.sin(Math.PI * t), a + (b - a) * t)); }
    const g = new THREE.LatheGeometry(pts, 24);
    g.rotateZ(-Math.PI / 2); if (sx < 0) g.rotateZ(Math.PI);       // ось лепки (Y) → наружу по X
    g.translate(0, gy, 0);
    out.push(g);
  }
  return out;
}

/** Наконечник перекладины: воротник, венец, луковица и острие — от x0 наружу. */
function finial(sx, x0, gy) {
  const prof = [[0, 0], [0.012, 0], [0.014, 0.0035], [0.0124, 0.007], [0.0146, 0.011], [0.016, 0.016], [0.0146, 0.022],
    [0.0097, 0.028], [0.0051, 0.035], [0.0014, 0.044], [0, 0.046]];
  const g = new THREE.LatheGeometry(prof.map(([r, y]) => new THREE.Vector2(r, y)), 28);
  g.rotateZ(-Math.PI / 2); if (sx < 0) g.rotateZ(Math.PI);
  g.translate(sx * x0, gy, 0);
  return g;
}

// ---------------------------------------------------------------- рукоять и навершие

/** Позиции колец по рукояти (сверху вниз); 'band' — широкий узорный поясок. */
const RINGS = [
  [0.058, 'ring'], [0.03, 'ring'], [0.004, 'ring'], [-0.024, 'ring'], [-0.052, 'band'],
  [-0.084, 'ring'], [-0.112, 'ring'], [-0.14, 'ring'], [-0.168, 'band'], [-0.198, 'ring'], [-0.226, 'ring'],
];

function gripCore() {
  const out = [], ys = RINGS.map((r) => r[0]);
  for (let i = 0; i < ys.length - 1; i++) {
    const a = ys[i], b = ys[i + 1], pts = [];
    for (let k = 0; k <= 10; k++) { const t = k / 10; pts.push(new THREE.Vector2(0.0148 + 0.0022 * Math.sin(Math.PI * t), a + (b - a) * t)); }
    out.push(new THREE.LatheGeometry(pts.reverse(), 28));
  }
  return out;
}

function gripRings() {
  const out = [];
  for (const [y, kind] of RINGS) {
    if (kind === 'ring') {
      const r = new THREE.TorusGeometry(0.0168, 0.0032, 12, 36); r.rotateX(Math.PI / 2); r.translate(0, y, 0);
      out.push(r);
    } else {
      // поясок: высокое кольцо с острыми гранями и бусинами по кругу
      const band = new THREE.LatheGeometry([
        [0.0, -0.011], [0.0172, -0.011], [0.0198, -0.0088], [0.0198, -0.0072], [0.0186, -0.006], [0.0186, 0.006],
        [0.0198, 0.0072], [0.0198, 0.0088], [0.0172, 0.011], [0.0, 0.011],
      ].map(([rr, yy]) => new THREE.Vector2(rr, y + yy)), 36);
      out.push(band);
      for (let k = 0; k < 8; k++) {
        const a = (k / 8) * Math.PI * 2, bead = new THREE.SphereGeometry(0.0036, 12, 8);
        bead.scale(1, 1.3, 1); bead.translate(Math.cos(a) * 0.0188, y, Math.sin(a) * 0.0188);
        out.push(bead);
      }
    }
  }
  return out;
}

/** Навершие: воротник, венец из зубцов, луковица и острый конец. */
function pommel() {
  const y = G.gripBottom;
  const g = new THREE.LatheGeometry([   // точки снизу вверх — нормали наружу
    [0.0, y - 0.078], [0.0015, y - 0.076], [0.006, y - 0.064], [0.012, y - 0.054], [0.02, y - 0.044], [0.026, y - 0.034],
    [0.027, y - 0.024], [0.022, y - 0.012], [0.018, y - 0.004], [0.021, y + 0.004], [0.019, y + 0.012], [0.0, y + 0.012],
  ].map(([r, yy]) => new THREE.Vector2(r, yy)), 36);
  const parts = [g];
  for (let k = 0; k < 8; k++) {
    const a = (k / 8) * Math.PI * 2, tooth = new THREE.ConeGeometry(0.0045, 0.012, 4);
    tooth.translate(0, y - 0.009, 0);
    tooth.rotateY(a); tooth.translate(Math.cos(a) * 0.0235, 0, Math.sin(a) * 0.0235);
    parts.push(tooth);
  }
  return mergeGeometries(parts.map((p) => (p.index ? p.toNonIndexed() : p)), false);
}

// ---------------------------------------------------------------- служебное

/** Нормали без сглаживания между полосами сечения: каждая полоса гладкая вдоль клинка, грани между полосами чёткие. */
function sharpNormals(g) {
  const ng = g.toNonIndexed();
  ng.clearGroups();
  for (const gr of g.groups) ng.addGroup(gr.start, gr.count, gr.materialIndex);
  ng.computeVertexNormals();
  const P = ng.attributes.position, N = ng.attributes.normal, acc = new Map();
  // полоса вершины = номер треугольника / треугольников в полосе (полосы идут подряд, по 2n треугольников)
  const strip = (i) => Math.floor(i / 3 / 400);
  for (let i = 0; i < P.count; i++) {
    const k = `${strip(i)}|${P.getX(i).toFixed(5)}|${P.getY(i).toFixed(5)}|${P.getZ(i).toFixed(5)}`;
    const e = acc.get(k) || [0, 0, 0, []];
    e[0] += N.getX(i); e[1] += N.getY(i); e[2] += N.getZ(i); e[3].push(i); acc.set(k, e);
  }
  for (const [, [x, y, z, list]] of acc) {
    const l = Math.hypot(x, y, z) || 1;
    for (const i of list) N.setXYZ(i, x / l, y / l, z / l);
  }
  return ng;
}

/** UV из координат по главной оси нормали (кубическая проекция): текстура ложится без растяжек. */
function boxUV(g, scale) {
  g.computeVertexNormals();
  const P = g.attributes.position, N = g.attributes.normal, uv = new Float32Array(P.count * 2);
  for (let i = 0; i < P.count; i++) {
    const ax = Math.abs(N.getX(i)), ay = Math.abs(N.getY(i)), az = Math.abs(N.getZ(i));
    let u, v;
    if (ax >= ay && ax >= az) { u = P.getZ(i); v = P.getY(i); }
    else if (ay >= az) { u = P.getX(i); v = P.getZ(i); }
    else { u = P.getX(i); v = P.getY(i); }
    uv[i * 2] = u * scale; uv[i * 2 + 1] = v * scale;
  }
  g.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
  return g;
}

/** Отражения для золота: нейтрально-серое небо, тёплый мягкий горизонт, тёмная земля и солнце. */
function neutralEnvironment(renderer, sunDir = [-0.45, 0.75, 0.5]) {
  const scene = new THREE.Scene();
  const geo = new THREE.SphereGeometry(10, 48, 24);
  const P = geo.attributes.position, col = [];
  const sky = new THREE.Color('#9aa6b4'), hor = new THREE.Color('#e9e1d2'), gnd = new THREE.Color('#5d5246'), low = new THREE.Color('#2b2722');
  const c = new THREE.Color();
  for (let i = 0; i < P.count; i++) {
    const y = P.getY(i) / 10;
    if (y >= 0) c.copy(hor).lerp(sky, Math.pow(y, 0.45));
    else c.copy(gnd).lerp(low, Math.pow(-y, 0.6));
    col.push(c.r, c.g, c.b);
  }
  geo.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
  scene.add(new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.BackSide })));
  const sun = new THREE.Mesh(new THREE.SphereGeometry(0.9, 16, 8), new THREE.MeshBasicMaterial({ color: new THREE.Color(5, 4.7, 4.2) }));
  sun.position.set(...sunDir).normalize().multiplyScalar(8);
  scene.add(sun);
  const pmrem = new THREE.PMREMGenerator(renderer);
  const env = pmrem.fromScene(scene, 0.02).texture;
  pmrem.dispose();
  return env;
}
