// Three.js: модели леса, построенные кодом (без файлов моделей).
// Арки из огромных стволов вдоль тропы: два ствола по сторонам тропы срастаются вверху,
// у основания — расширение и корни. Кора и мох рисуются кодом. Всё одной геометрией — один вызов отрисовки.

import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';

/**
 * zone.arches: { every, start, height:[min,max], span:[min,max], radius:[min,max], seed }
 * Возвращает { mesh, boxes } — boxes: прямоугольники столкновений у оснований стволов.
 */
export function buildArches(zone, makeBox) {
  const a = { every: 24, start: 18, height: [20, 30], span: [17, 22], radius: [2.0, 2.6], ...zone.arches };
  const rnd = seeded(a.seed ?? 3);
  const path = densePath(zone.path ?? [], 2);
  const geos = [], boxes = [];
  for (let s = a.start; s < path.length - 4; s += a.every * (0.85 + rnd() * 0.3)) {
    const { p, t } = pointAt(path, s);
    const H = lerp(a.height[0], a.height[1], rnd());
    const S = lerp(a.span[0], a.span[1], rnd());
    const R = lerp(a.radius[0], a.radius[1], rnd());
    const warm = rnd() < 0.35; // часть арок — с тёплым красноватым оттенком коры (как на картинке справа)
    const g = archGeometry(H, S, R, rnd, warm);
    // Поворот: плоскость арки — поперёк тропы.
    const across = new THREE.Vector3(t.z, 0, -t.x); // поперёк тропы (правая тройка осей: across, вверх, вдоль)
    const m = new THREE.Matrix4().makeBasis(across, new THREE.Vector3(0, 1, 0), t.clone()).setPosition(p.x, 0, p.y);
    g.applyMatrix4(m);
    geos.push(g);
    for (const side of [-1, 1]) {
      const b = across.clone().multiplyScalar((side * S) / 2);
      boxes.push(makeBox(p.x + b.x, p.y + b.z, R * 2.4, R * 2.4));
    }
  }
  if (!geos.length) return { mesh: null, boxes };
  const mesh = new THREE.Mesh(mergeGeometries(geos, false), new THREE.MeshLambertMaterial({ map: barkTexture(), vertexColors: true }));
  mesh.castShadow = mesh.receiveShadow = true;
  mesh.name = `arches:${zone.id ?? ''}`;
  return { mesh, boxes };
}

// ---------- Одна арка ----------

function archGeometry(H, S, R, rnd, warm) {
  const w = S / 2, zz = () => (rnd() - 0.5) * 3; // лёгкий изгиб вбок — чтобы не выглядело трубой
  const curve = new THREE.CatmullRomCurve3([
    new THREE.Vector3(-w, -1.5, 0),
    new THREE.Vector3(-w * 0.97, H * 0.3, zz()),
    new THREE.Vector3(-w * 0.75, H * 0.72, zz()),
    new THREE.Vector3(-w * 0.32, H * 0.96, zz()),
    new THREE.Vector3(0, H, zz() * 0.5),
    new THREE.Vector3(w * 0.32, H * 0.96, zz()),
    new THREE.Vector3(w * 0.75, H * 0.72, zz()),
    new THREE.Vector3(w * 0.97, H * 0.3, zz()),
    new THREE.Vector3(w, -1.5, 0),
  ], false, 'centripetal');
  const L = curve.getLength();
  const top = R * 0.55;
  const radius = (t) => {
    const fromEnd = Math.min(t, 1 - t) * L;                     // метры от земли вдоль ствола
    let r = top + (R - top) * Math.pow(1 - Math.sin(Math.PI * t), 0.7);
    r *= 1 + 0.5 * Math.exp(-fromEnd / 2.2);                   // расширение у земли
    r *= 1 + 0.28 * Math.exp(-(((t - 0.5) / 0.07) ** 2));      // утолщение там, где стволы срослись
    return r;
  };
  const parts = [tube(curve, radius, 140, 28, rnd, 0.12, L / 7)];
  // Корни: по 6 с каждой стороны, расходятся по земле.
  for (const side of [-1, 1]) {
    const n = 5 + Math.floor(rnd() * 3);
    for (let k = 0; k < n; k++) {
      const ang = (k / n) * Math.PI * 2 + rnd() * 0.6;
      const d = new THREE.Vector3(Math.cos(ang), 0, Math.sin(ang));
      const base = new THREE.Vector3(side * w, 0, 0);
      const len = R * (1.6 + rnd() * 1.4);
      const rc = new THREE.CatmullRomCurve3([
        base.clone().addScaledVector(d, R * 0.5).setY(2.2 + rnd()),
        base.clone().addScaledVector(d, R * 1.15).setY(0.9),
        base.clone().addScaledVector(d, R + len * 0.6).setY(0.25),
        base.clone().addScaledVector(d, R + len).setY(-0.4),
      ]);
      const r0 = R * (0.38 + rnd() * 0.12);
      parts.push(tube(rc, (t) => r0 * (1 - t * 0.85), 26, 10, rnd, 0.1, rc.getLength() / 5));
    }
  }
  const g = mergeGeometries(parts, false);
  paintMoss(g, rnd, warm);
  return g;
}

/** Труба переменной толщины вдоль кривой, с бороздами коры и неровностями. */
function tube(curve, radius, segs, radial, rnd, bumpy, vRepeat) {
  const frames = curve.computeFrenetFrames(segs, false);
  const pos = [], uv = [], idx = [];
  const P = new THREE.Vector3(), dir = new THREE.Vector3();
  const phase = rnd() * 10;
  for (let i = 0; i <= segs; i++) {
    const t = i / segs;
    curve.getPointAt(t, P);
    const N = frames.normals[i], B = frames.binormals[i], r = radius(t);
    for (let j = 0; j <= radial; j++) {
      const a = (j / radial) * Math.PI * 2;
      dir.copy(N).multiplyScalar(Math.cos(a)).addScaledVector(B, Math.sin(a));
      const groove = 0.06 * Math.sin(a * 7 + t * 9 + phase);              // продольные борозды
      const bump = bumpy * noise3(P.x * 0.35 + dir.x, P.y * 0.35 + dir.y, P.z * 0.35 + dir.z); // наплывы
      const rr = r * (1 + groove + bump);
      pos.push(P.x + dir.x * rr, P.y + dir.y * rr, P.z + dir.z * rr);
      uv.push((j / radial) * 2, t * vRepeat);
    }
  }
  for (let i = 0; i < segs; i++) for (let j = 0; j < radial; j++) {
    const a = i * (radial + 1) + j, b = a + radial + 1;
    idx.push(a, b, a + 1, b, b + 1, a + 1);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx);
  g.computeVertexNormals();
  return g;
}

/** Цвет вершин: мох на верхних поверхностях и у земли, остальное — кора (тёплая или холодная). */
function paintMoss(g, rnd, warm) {
  const P = g.attributes.position, N = g.attributes.normal, col = [];
  const bark = warm ? new THREE.Color(1.15, 0.78, 0.72) : new THREE.Color(1, 1, 1);
  const moss = new THREE.Color('#8fbf4a').convertSRGBToLinear().multiplyScalar(1.9);
  const c = new THREE.Color();
  for (let i = 0; i < P.count; i++) {
    const y = P.getY(i), ny = N.getY(i);
    let m = smooth(0.35, 0.85, ny) * 0.85 + (y < 2.5 ? 0.6 * (1 - y / 2.5) : 0);
    m += 0.35 * noise3(P.getX(i) * 0.25, y * 0.25, P.getZ(i) * 0.25);
    c.copy(bark).lerp(moss, Math.min(1, Math.max(0, m)));
    col.push(c.r, c.g, c.b);
  }
  g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
}

/** Кора: вертикальные мазки сиреневато-серых оттенков, плитка без швов. */
function barkTexture() {
  const S = 512, cv = document.createElement('canvas'); cv.width = cv.height = S;
  const g = cv.getContext('2d');
  g.fillStyle = '#a7a3bd'; g.fillRect(0, 0, S, S);
  const pal = ['#8b88a3', '#b9b5cc', '#9792ae', '#c9c5d8', '#78758f', '#a8919c'];
  const rnd = seeded(41);
  for (let i = 0; i < 1400; i++) {
    const x = rnd() * S, y = rnd() * S, len = 20 + rnd() * 90;
    g.strokeStyle = pal[Math.floor(rnd() * pal.length)];
    g.globalAlpha = 0.3 + rnd() * 0.5; g.lineWidth = 2 + rnd() * 6; g.lineCap = 'round';
    for (const ox of [-S, 0, S]) for (const oy of [-S, 0, S]) {
      g.beginPath(); g.moveTo(x + ox, y + oy);
      g.quadraticCurveTo(x + ox + (rnd() - 0.5) * 8, y + oy + len / 2, x + ox + (rnd() - 0.5) * 6, y + oy + len);
      g.stroke();
    }
  }
  g.globalAlpha = 1;
  const t = new THREE.CanvasTexture(cv);
  t.colorSpace = THREE.SRGBColorSpace;
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.anisotropy = 4;
  return t;
}

// ---------- Тропа: точки через каждые step метров ----------

export function densePath(points, step) {
  if (points.length < 2) return [];
  const curve = new THREE.CatmullRomCurve3(points.map(([x, z]) => new THREE.Vector3(x, 0, z)));
  const n = Math.max(2, Math.round(curve.getLength() / step));
  return curve.getSpacedPoints(n).map((v) => new THREE.Vector2(v.x, v.z));
}

/** Точка тропы на расстоянии s метров от начала и направление тропы там. */
function pointAt(path, s) {
  const step = path[1].distanceTo(path[0]);
  const i = Math.min(path.length - 2, Math.floor(s / step));
  const p = path[i].clone().lerp(path[i + 1], s / step - i);
  const d = path[i + 1].clone().sub(path[i]).normalize();
  return { p, t: new THREE.Vector3(d.x, 0, d.y) };
}

// ---------- Мелочи ----------

const lerp = (a, b, t) => a + (b - a) * t;
const smooth = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

function seeded(seed) {
  let s = seed >>> 0;
  return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
}

/** Плавный шум (value noise) от −1 до 1. */
function noise3(x, y, z) {
  const xi = Math.floor(x), yi = Math.floor(y), zi = Math.floor(z);
  const xf = x - xi, yf = y - yi, zf = z - zi;
  const h = (a, b, c) => { let n = (a * 374761393 + b * 668265263 + c * 1274126177) | 0; n = (n ^ (n >>> 13)) * 1274126177; return ((n ^ (n >>> 16)) & 0xffff) / 32767.5 - 1; };
  const s = (t) => t * t * (3 - 2 * t);
  const u = s(xf), v = s(yf), w = s(zf);
  const l = (a, b, t) => a + (b - a) * t;
  return l(l(l(h(xi, yi, zi), h(xi + 1, yi, zi), u), l(h(xi, yi + 1, zi), h(xi + 1, yi + 1, zi), u), v),
    l(l(h(xi, yi, zi + 1), h(xi + 1, yi, zi + 1), u), l(h(xi, yi + 1, zi + 1), h(xi + 1, yi + 1, zi + 1), u), v), w);
}
