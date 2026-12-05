// Three.js: тяжёлый меч (второе оружие). Широкий клинок: чёрная середина в латунной кованой оправе,
// острие — стрельчатая арка. Гарда — поперечина с головами зверей на концах, в центре — череп
// над грудной клеткой и шип, уходящий в чёрную середину клинка. Рукоять — чёрные сегменты между
// латунными кольцами, тяжёлое латунное навершие с острым концом. Всё построено кодом, текстуры —
// картинки из assets/textures/greatsword (их рисует tools/greatsword/bake.html).
//
// Оси меча (как у src/engine/sword.js): +Y — вдоль клинка (кулак около 0, острие вверху),
// X — ширина клинка, Z — толщина.

import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';

const DIR = 'assets/textures/greatsword/';

/** Размеры (м). Клинок 0.86 + гарда + рукоять под одну руку с запасом + навершие ≈ 1.29 м. */
const G = {
  y0: 0.118,          // где начинается клинок (над гардой)
  length: 0.86,       // длина клинка
  width: 0.124,       // ширина у основания
  thick: 0.0125,      // толщина по латунной оправе у основания
  panel: 0.42,        // ширина чёрной середины — доля ширины клинка
  panelEnd: 0.885,    // где чёрная середина сходится в арку (доля длины)
  tipStart: 0.8,      // где начинается острие
  guardY: 0.088,      // центр поперечины гарды
  gripTop: 0.062, gripBottom: -0.238,
};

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
  const [bC, bR, bN, dC, dR, dN] = await Promise.all([
    tex('brass_color.jpg', true), tex('brass_rough.jpg', false), tex('brass_normal.jpg', false),
    tex('dark_color.jpg', true), tex('dark_rough.jpg', false), tex('dark_normal.jpg', false),
  ]);
  const env = cfg.envMap ?? neutralEnvironment(renderer, cfg.sunDirection);
  const brass = new THREE.MeshStandardMaterial({
    map: bC, roughnessMap: bR, normalMap: bN, normalScale: new THREE.Vector2(0.9, 0.9),
    metalness: 1, roughness: 1, envMap: env, envMapIntensity: 1.15,
  });
  const dark = new THREE.MeshStandardMaterial({
    map: dC, roughnessMap: dR, normalMap: dN, normalScale: new THREE.Vector2(0.7, 0.7),
    metalness: 0.55, roughness: 1, envMap: env, envMapIntensity: 0.9,
  });
  // мелкие латунные детали: та же латунь, вмятины мельче и мягче
  const brassSmall = brass.clone(); brassSmall.normalScale = new THREE.Vector2(0.45, 0.45);

  const group = new THREE.Group();
  group.name = 'Greatsword';
  const add = (geo, mat) => { const m = new THREE.Mesh(geo, mat); m.castShadow = m.receiveShadow = true; group.add(m); return m; };

  // клинок: группы вершин 0 — латунь, 1 — чёрная середина
  const blade = bladeGeometry();
  add(blade, [brass, dark]);

  // латунные детали: гарда, кольца, навершие (одна геометрия — меньше вызовов отрисовки)
  const brassParts = [...guardParts(), ...gripRings(), pommel()];
  add(boxUV(mergeGeometries(brassParts.map((g) => g.index ? g.toNonIndexed() : g), false), 16), brassSmall);
  // чёрное: сегменты рукояти и глазницы черепа
  add(boxUV(mergeGeometries([...gripCore(), ...skullSockets()].map((g) => g.index ? g.toNonIndexed() : g), false), 9), dark);

  const pt = (s) => new THREE.Vector3(0, G.y0 + s * G.length, 0);
  return { group, base: pt(0.3), tip: pt(0.99) };
}

// ---------------------------------------------------------------- клинок

const sm = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

/** Половина ширины клинка на доле длины s: почти параллельные края, у острия — арка. */
function halfWidth(s) {
  const w0 = G.width / 2, wT = w0 * 0.84;
  if (s < G.tipStart) return w0 + (wT - w0) * (s / G.tipStart);
  const t = (s - G.tipStart) / (1 - G.tipStart);
  return wT * Math.pow(Math.max(0, 1 - t * t), 0.62);
}

/** Половина ширины чёрной середины: вдоль клинка — доля ширины, к panelEnd сходится аркой. */
function panelHalf(s) {
  const a = G.panelEnd - 0.17;
  const p = halfWidth(Math.min(s, a)) * G.panel;
  if (s <= a) return p;
  const t = (s - a) / (G.panelEnd - a);
  return t >= 1 ? 0 : p * Math.sqrt(1 - t * t);
}

/**
 * Сечение — 8 точек по одной стороне (от левой кромки к правой): кромка, латунная оправа (скос и
 * плоский бортик), ступенька вниз, чёрная середина, ступенька вверх, бортик, скос, кромка.
 * Обратная сторона — зеркально. Кромки острые (общая точка с z = 0).
 */
function section(s) {
  const w = halfWidth(s), p = panelHalf(s);
  const k = 1 - 0.5 * s;                                           // к острию тоньше
  const tRim = (G.thick / 2) * k, close = sm(G.panelEnd - 0.06, G.panelEnd, s);
  const tPanel = tRim * (0.72 + 0.28 * close);                     // середина утоплена, у арки выходит на уровень оправы
  const wall = 0.0016 * (1 - close);
  const rim = Math.max(0.0005, Math.min(0.0075, w - p - wall - 0.006));
  const y = G.y0 + s * G.length;
  return [
    [-w, y, 0], [-(p + wall + rim), y, tRim], [-(p + wall), y, tRim], [-p, y, tPanel],
    [p, y, tPanel], [p + wall, y, tRim], [p + wall + rim, y, tRim], [w, y, 0],
  ];
}

function bladeGeometry() {
  const n = 160, pos = [], uv = [], idx = [];
  const groups = [];
  const UVS = 1 / 0.26;                              // одна плитка текстуры — 26 см
  // полосы: [точка a, точка b, материал]
  const strips = [[0, 1, 0], [1, 2, 0], [2, 3, 0], [3, 4, 1], [4, 5, 0], [5, 6, 0], [6, 7, 0]];
  for (const side of [1, -1]) {
    for (const [a, b, mat] of strips) {
      const start = pos.length / 3, istart = idx.length;
      for (let i = 0; i <= n; i++) {
        const s = Math.pow(i / n, 1.0), P = section(s);
        for (const q of [P[a], P[b]]) {
          pos.push(q[0], q[1], q[2] * side);
          uv.push(q[0] * UVS + (side < 0 ? 0.5 : 0), q[1] * UVS);
        }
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
  for (let i = 0; i < 7; i++) idx.push(c + i, c + i + 1, c + 8 + i, c + i + 1, c + 9 + i, c + 8 + i);
  groups.push([ist, idx.length - ist, 0]);

  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx);
  for (const [st, cnt, m] of groups) g.addGroup(st, cnt, m);
  g.computeVertexNormals();
  // нормали — наружу: проверяем на середине клинка (сторона +Z должна смотреть в +Z)
  const probe = (Math.floor(n / 2) * 2) + (3 * (n + 1) * 2);    // полоса «середина», сторона +Z
  if (g.attributes.normal.getZ(probe) < 0) {
    const I = g.index.array; for (let i = 0; i < I.length; i += 3) [I[i + 1], I[i + 2]] = [I[i + 2], I[i + 1]];
    g.computeVertexNormals();
  }
  return g;
}

// ---------------------------------------------------------------- гарда

/** Поперечина, головы зверей на концах, череп с грудной клеткой в центре, шип в клинок. */
function guardParts() {
  const out = [], gy = G.guardY;
  // центральная муфта: снизу уже, к клинку расширяется (клинок «сидит» в ней)
  const collar = new THREE.LatheGeometry([
    [0.0, -0.03], [0.021, -0.03], [0.027, -0.022], [0.032, -0.008], [0.046, 0.012], [0.066, 0.025], [0.069, 0.031], [0.0, 0.031],
  ].map(([r, y]) => new THREE.Vector2(r, y)), 8, Math.PI / 8);
  collar.scale(1, 1, 0.34); collar.translate(0, gy, 0);
  out.push(collar);
  // поперечина: круглая, к концам чуть тоньше, с кольцами
  for (const sx of [1, -1]) {
    const bar = new THREE.CylinderGeometry(0.0115, 0.0145, 0.066, 18, 1);
    bar.rotateZ(-sx * Math.PI / 2); bar.translate(sx * 0.062, gy, 0);
    out.push(bar);
    for (const x of [0.05, 0.084]) {
      const ring = new THREE.TorusGeometry(0.0145 - (x - 0.03) * 0.05, 0.0032, 8, 22);
      ring.rotateY(Math.PI / 2); ring.translate(sx * x, gy, 0);
      out.push(ring);
    }
    out.push(...beastHead(sx, gy));
  }
  // шип, уходящий в чёрную середину клинка (по обе стороны)
  for (const sz of [1, -1]) {
    const spike = new THREE.ConeGeometry(0.0095, 0.07, 4, 1);
    spike.rotateY(Math.PI / 4); spike.scale(1, 1, 0.35);
    spike.translate(0, G.y0 + 0.035, sz * (G.thick / 2) * 0.72);
    out.push(spike);
    out.push(...skullAndRibs(sz, gy));
  }
  return out;
}

/** Голова зверя на конце поперечины: череп, вытянутая морда, рога назад-вверх, нижняя челюсть. */
function beastHead(sx, gy) {
  const parts = [], x0 = sx * 0.104, S = 1.25;
  const head = new THREE.SphereGeometry(0.0145 * S, 16, 12); head.scale(1.05, 0.9, 0.85); head.translate(x0, gy + 0.002, 0);
  const snout = new THREE.CylinderGeometry(0.0065 * S, 0.0105 * S, 0.026 * S, 12); snout.rotateZ(-sx * Math.PI / 2);
  snout.rotateZ(sx * 0.18); snout.translate(x0 + sx * 0.019 * S, gy - 0.002, 0);
  const nose = new THREE.SphereGeometry(0.0068 * S, 10, 8); nose.translate(x0 + sx * 0.032 * S, gy - 0.004, 0);
  const jaw = new THREE.BoxGeometry(0.02 * S, 0.0045 * S, 0.012 * S); jaw.translate(x0 + sx * 0.016 * S, gy - 0.0115 * S, 0);
  parts.push(head, snout, nose, jaw);
  for (const sz of [1, -1]) {
    // рог: изогнутая трубка, назад к центру и вверх
    const curve = new THREE.CatmullRomCurve3([
      new THREE.Vector3(x0 - sx * 0.002, gy + 0.012, sz * 0.01),
      new THREE.Vector3(x0 - sx * 0.014, gy + 0.024, sz * 0.015),
      new THREE.Vector3(x0 - sx * 0.03, gy + 0.029, sz * 0.013),
    ]);
    const horn = new THREE.TubeGeometry(curve, 8, 0.0038, 6);
    // кончик рога тоньше
    const P = horn.attributes.position;
    for (let i = 0; i < P.count; i++) {
      const seg = Math.floor(i / 7) / 8, c = curve.getPoint(seg), k = 1 - 0.65 * seg;
      P.setXYZ(i, c.x + (P.getX(i) - c.x) * k, c.y + (P.getY(i) - c.y) * k, c.z + (P.getZ(i) - c.z) * k);
    }
    const eye = new THREE.SphereGeometry(0.0038, 8, 6); eye.translate(x0 + sx * 0.01, gy + 0.007, sz * 0.0128);
    parts.push(horn, eye);
  }
  return parts;
}

/** На каждой стороне гарды: череп (над поперечиной) и грудная клетка — рёбра дугами под ним. */
function skullAndRibs(sz, gy) {
  const parts = [], z0 = sz * 0.0135;
  const skull = new THREE.SphereGeometry(0.0128, 18, 14); skull.scale(1.0, 1.05, 0.62); skull.translate(0, gy + 0.02, z0 + sz * 0.002);
  const cheek = new THREE.SphereGeometry(0.0085, 12, 10); cheek.scale(1.05, 0.8, 0.6); cheek.translate(0, gy + 0.0105, z0 + sz * 0.0035);
  parts.push(cheek);
  const jaw = new THREE.BoxGeometry(0.0135, 0.007, 0.007); jaw.translate(0, gy + 0.0065, z0 + sz * 0.003);
  parts.push(skull, jaw);
  // позвоночник
  const spine = new THREE.CylinderGeometry(0.0026, 0.0026, 0.038, 8); spine.translate(0, gy - 0.014, z0 + sz * 0.003);
  parts.push(spine);
  // рёбра: пары дуг, от позвоночника в стороны и вниз
  for (let i = 0; i < 4; i++) {
    const y = gy - 0.0005 - i * 0.0078, span = 0.021 - i * 0.0022;
    for (const sx of [1, -1]) {
      const curve = new THREE.CatmullRomCurve3([
        new THREE.Vector3(sx * 0.003, y, z0 + sz * 0.0045),
        new THREE.Vector3(sx * span * 0.6, y + 0.0005, z0 + sz * 0.0055),
        new THREE.Vector3(sx * span, y - 0.006, z0 + sz * 0.0035),
        new THREE.Vector3(sx * span * 0.85, y - 0.012, z0 + sz * 0.001),
      ]);
      parts.push(new THREE.TubeGeometry(curve, 10, 0.0021, 6));
    }
  }
  return parts;
}

/** Глазницы черепа и ноздри зверей — тёмные вставки. */
function skullSockets() {
  const out = [], gy = G.guardY;
  for (const sz of [1, -1]) for (const sx of [1, -1]) {
    const e = new THREE.SphereGeometry(0.0039, 8, 6); e.scale(1, 0.9, 0.5);
    e.translate(sx * 0.0048, gy + 0.0188, sz * (0.0135 + 0.0081));
    out.push(e);
  }
  for (const sx of [1, -1]) {
    const n = new THREE.SphereGeometry(0.0032, 6, 5); n.translate(sx * (0.104 + 0.04), gy - 0.005, 0); out.push(n);
  }
  return out;
}

// ---------------------------------------------------------------- рукоять и навершие

/** Позиции колец по рукояти (сверху вниз); 'band' — широкий узорный поясок. */
const RINGS = [
  [0.058, 'ring'], [0.03, 'ring'], [0.004, 'ring'], [-0.024, 'ring'], [-0.052, 'band'],
  [-0.084, 'ring'], [-0.112, 'ring'], [-0.14, 'ring'], [-0.168, 'band'], [-0.198, 'ring'], [-0.226, 'ring'],
];

/** Чёрные сегменты: каждый слегка выпуклый (бочонок) между кольцами. */
function gripCore() {
  const out = [], ys = RINGS.map((r) => r[0]);
  for (let i = 0; i < ys.length - 1; i++) {
    const a = ys[i], b = ys[i + 1], pts = [];
    for (let k = 0; k <= 8; k++) {
      const t = k / 8, y = a + (b - a) * t;
      pts.push(new THREE.Vector2(0.0148 + 0.0022 * Math.sin(Math.PI * t), y));
    }
    out.push(new THREE.LatheGeometry(pts.reverse(), 20));
  }
  return out;
}

function gripRings() {
  const out = [];
  for (const [y, kind] of RINGS) {
    if (kind === 'ring') {
      const r = new THREE.TorusGeometry(0.0168, 0.0032, 8, 24); r.rotateX(Math.PI / 2); r.translate(0, y, 0);
      out.push(r);
    } else {
      // поясок: высокое кольцо с выпуклыми бусинами по кругу
      const band = new THREE.LatheGeometry([
        [0.0, -0.011], [0.0172, -0.011], [0.0196, -0.0085], [0.0196, 0.0085], [0.0172, 0.011], [0.0, 0.011],
      ].map(([rr, yy]) => new THREE.Vector2(rr, y + yy)), 24);
      out.push(band);
      for (let k = 0; k < 8; k++) {
        const a = (k / 8) * Math.PI * 2, bead = new THREE.SphereGeometry(0.0042, 8, 6);
        bead.scale(1, 1.4, 1); bead.translate(Math.cos(a) * 0.0196, y, Math.sin(a) * 0.0196);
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
  ].map(([r, yy]) => new THREE.Vector2(r, yy)), 28);
  const parts = [g];
  // венец: зубцы по кругу на луковице
  for (let k = 0; k < 8; k++) {
    const a = (k / 8) * Math.PI * 2, tooth = new THREE.ConeGeometry(0.0045, 0.012, 4);
    tooth.translate(0, y - 0.009, 0);
    tooth.rotateY(a); tooth.translate(Math.cos(a) * 0.0235, 0, Math.sin(a) * 0.0235);
    parts.push(tooth);
  }
  return mergeGeometries(parts.map((p) => p.index ? p.toNonIndexed() : p), false);
}

// ---------------------------------------------------------------- UV по проекции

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

/** Отражения для латуни: нейтрально-серое небо, тёплый мягкий горизонт, тёмная земля и солнце. */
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
