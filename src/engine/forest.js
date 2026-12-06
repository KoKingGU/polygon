// Three.js: лес огромных деревьев вокруг руин (zone "wildwood"). Стволы с корнями-контрфорсами
// и ветвями, пышные кроны из пучков листьев (мягкий свет «шаром», листва светится на просвет),
// подлесок (трава, папоротники), золотые лучи сквозь кроны, летающие светлые пылинки.
// Всё строится кодом; текстуры — assets/textures/forest (их рисует tools/forest/textures.py).

import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { makeCircle } from '../core/collision.js?v=release-36%20%2804904e4%29';
import { cutFloorRect } from './world.js?v=release-36%20%2804904e4%29';

const TEX = 'assets/textures/forest/';

/**
 * z: { center, clearing: [rx, rz] (поляна руин, где деревьев нет), outer (радиус леса), spacing,
 *      redRadius (ближе — красные кроны), avoid: [[x0, z0, x1, z1], ...], corridor: [[x, z], ...] (тропа) }
 * @returns { boxes, update(dt, ctx) }
 */
function loadTex(renderer, bust) {
  const loader = new THREE.TextureLoader();
  return async (name, srgb, repeat = true) => {
    const t = await loader.loadAsync(bust(TEX + name));
    t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
    if (repeat) t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.anisotropy = renderer.capabilities.getMaxAnisotropy();
    return t;
  };
}

/** Кора и листва (зелёная, красная) — общие для леса и деревьев у руин. */
async function treeKit(renderer, bust) {
  const tex = loadTex(renderer, bust);
  const [leafG, leafR, bark, barkN] = await Promise.all([
    tex('leaves_green.png', true, false), tex('leaves_red.png', true, false), tex('bark_color.jpg', true), tex('bark_normal.jpg', false),
  ]);
  const time = { value: 0 }, sunView = { value: new THREE.Vector3(0, 1, 0) };
  return {
    time, sunView,
    barkMat: new THREE.MeshStandardMaterial({ map: bark, normalMap: barkN, normalScale: new THREE.Vector2(1.3, 1.3), roughness: 0.95 }),
    leafG: foliageMaterial(leafG, time, sunView), leafR: foliageMaterial(leafR, time, sunView),
    update(dt, ctx, sunDir) {
      time.value += dt;
      if (ctx?.camera) sunView.value.copy(sunDir).transformDirection(ctx.camera.matrixWorldInverse);
    },
  };
}

/**
 * Небольшие деревья в том же стиле, что лес (для руин): list — [{ x, z, h, red }].
 * @returns { group, boxes, update(dt, ctx) }
 */
export async function buildSmallTrees(list, bust, renderer, sunDirection = [-0.45, 0.75, 0.5]) {
  const kit = await treeKit(renderer, bust);
  const sunDir = new THREE.Vector3(...sunDirection).normalize();
  const group = new THREE.Group(), boxes = [], parts = [], green = [], red = [];
  const rnd = seeded(91);
  for (const t of list) {
    const r = seeded(Math.floor(t.x * 97 + t.z * 53) | 0);
    const tr = giantTree(r, t.h, 0.3 + t.h * 0.012, 0.42);
    const m = new THREE.Matrix4().compose(new THREE.Vector3(t.x, 0, t.z), new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), r() * 6.28), new THREE.Vector3(1, 1, 1));
    tr.geo.applyMatrix4(m); parts.push(tr.geo);
    for (const c of tr.clusters) { c.p.applyMatrix4(m); (t.red ? red : green).push(c); }
    boxes.push(makeCircle(t.x, t.z, tr.collide));
  }
  if (parts.length) {
    const mesh = new THREE.Mesh(mergeGeometries(parts, false), kit.barkMat);
    mesh.castShadow = mesh.receiveShadow = true;
    group.add(mesh);
  }
  if (green.length) group.add(foliage(green, kit.leafG, rnd, [0.24, 0.62, 0.55]));
  if (red.length) group.add(foliage(red, kit.leafR, rnd, [0.02, 0.78, 0.5]));
  return { group, boxes, update: (dt, ctx) => kit.update(dt, ctx, sunDir) };
}

export async function buildForest(scene, z, bust, renderer, groundAt = () => null) {
  const tex = loadTex(renderer, bust);
  const [kit, floor, floorN, blades, fern] = await Promise.all([
    treeKit(renderer, bust), tex('floor_color.jpg', true), tex('floor_normal.jpg', false), tex('grass_blades.png', true, false), tex('fern.png', true, false),
  ]);
  const rnd = seeded(z.seed ?? 3);
  const [cx, cz] = z.center, [crx, crz] = z.clearing, outer = z.outer ?? 125;
  const group = new THREE.Group();
  group.name = 'Wildwood';
  scene.add(group);
  const time = kit.time;
  const sunDir = new THREE.Vector3(...(z.sunDirection ?? [-0.45, 0.75, 0.5])).normalize();
  const boxes = [];

  // ---------- где стоят деревья ----------
  const avoid = (x, zz, pad) => (z.avoid ?? []).some(([x0, z0, x1, z1]) => x > x0 - pad && x < x1 + pad && zz > z0 - pad && zz < z1 + pad);
  const corridorDist = (x, zz) => {
    const P = z.corridor ?? []; let best = 1e9;
    for (let i = 0; i < P.length - 1; i++) best = Math.min(best, segDist(x, zz, P[i], P[i + 1]));
    return best;
  };
  const clearQ = (x, zz) => ((x - cx) / crx) ** 2 + ((zz - cz) / crz) ** 2;  // < 1 — поляна
  const trees = [];
  const spacing = z.spacing ?? 15;
  for (let tries = 0; tries < 9000 && trees.length < (z.count ?? 170); tries++) {
    const a = rnd() * Math.PI * 2, rr = Math.sqrt(rnd());
    const x = cx + Math.cos(a) * outer * rr, zz = cz + Math.sin(a) * outer * rr;
    const q = clearQ(x, zz);
    // на скале над пещерой — тоже лес (стоит на её верхушке), но не у ущелья и не у щели
    let y = 0;
    if (avoid(x, zz, 6)) {
      const h = groundAt(x, zz);
      if (h === null || h < 3 || (z.avoidSpots ?? []).some(([sx, sz, sr]) => Math.hypot(x - sx, zz - sz) < sr)) continue;
      let edge = false;   // не у обрыва: вокруг на 7 м — тоже верх скалы
      for (let k = 0; k < 8 && !edge; k++) { const hh = groundAt(x + Math.cos(k * 0.785) * 7, zz + Math.sin(k * 0.785) * 7); edge = hh === null || hh < h - 3.5 || hh < 2; }
      if (edge) continue;
      y = h - 0.9;
    }
    if (q < 1.0 || corridorDist(x, zz) < 7) continue;
    const big = q < 1.6 ? 0.85 + rnd() * 0.35 : 0.75 + rnd() * 0.55;      // у поляны — пониже, чтобы её видно
    const minD = spacing * (0.75 + 0.5 * big);
    if (trees.some((t) => (t.x - x) ** 2 + (t.z - zz) ** 2 < minD * minD * 0.55)) continue;
    const dist = Math.sqrt(q);
    trees.push({ x, y, z: zz, big, red: dist < (z.redRadius ?? 1.45) && rnd() < 0.8 });
  }

  // ---------- деревья ----------
  const barkMat = kit.barkMat;
  const trunkParts = [], green = [], red = [];
  for (const t of trees) {
    const r = seeded(Math.floor(t.x * 131 + t.z * 71) | 0);
    const tr = giantTree(r, 26 + 16 * t.big, 0.9 + 0.8 * t.big);
    const m = new THREE.Matrix4().compose(new THREE.Vector3(t.x, t.y, t.z), new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), r() * 6.28), new THREE.Vector3(1, 1, 1));
    tr.geo.applyMatrix4(m);
    trunkParts.push(tr.geo);
    for (const c of tr.clusters) { c.p.applyMatrix4(m); (t.red ? red : green).push(c); }
    if (t.y === 0) {   // на скалу всё равно не забраться — там столкновения не нужны
      boxes.push(makeCircle(t.x, t.z, tr.collide));
      for (const rc of tr.rootColliders) { const p = rc.p.applyMatrix4(m); boxes.push(makeCircle(p.x, p.z, rc.r)); }
    }
    t.canopy = tr.canopy; t.r0 = tr.r0;
  }
  // стволы — несколькими кусками (меньше вызовов отрисовки, но работает отсечение)
  for (let i = 0; i < trunkParts.length; i += 24) {
    const mesh = new THREE.Mesh(mergeGeometries(trunkParts.slice(i, i + 24), false), barkMat);
    mesh.castShadow = mesh.receiveShadow = true;
    group.add(mesh);
  }
  group.add(foliage(green, kit.leafG, rnd, [0.24, 0.62, 0.55]), foliage(red, kit.leafR, rnd, [0.02, 0.78, 0.5]));

  // ---------- земля леса ----------
  const shade = shadeMap(trees, cx, cz, outer + 30);
  group.add(forestGround(z, floor, floorN, shade, cx, cz, outer + 30));
  cutFloorRect(scene, [cx - outer - 30, cz - outer - 30, cx + outer + 30, cz + outer + 30]);

  // ---------- подлесок ----------
  const inForest = (x, zz) => clearQ(x, zz) > 0.92 && !avoid(x, zz, 1) && corridorDist(x, zz) > 2.5 && Math.hypot(x - cx, zz - cz) < outer + 20;
  const grass = grassField(z, blades, time, rnd, inForest, shade, cx, cz, outer, clearQ);
  group.add(grass);
  group.add(ferns(fern, time, rnd, trees, inForest));

  // ---------- лучи сквозь кроны и пылинки ----------
  const rays = godRays(trees, sunDir, rnd, clearQ, time);
  group.add(rays);
  const motes = floatingMotes(renderer, rnd, cx, cz, crx, crz, time);
  group.add(motes.points);

  return {
    boxes,
    update(dt, ctx = {}) {
      kit.update(dt, ctx, sunDir);
      motes.update();
    },
  };
}

// ================= огромное дерево =================

/**
 * Ствол с расширением книзу и рёбрами-контрфорсами, корни, ветви. Возвращает геометрию коры (в осях дерева),
 * точки крон (p — центр пучка, s — размер), радиус столкновения ствола и точки корней.
 */
function giantTree(r, H, r0, cs = 1) {
  const parts = [];
  const phase = r() * 6.28, lean = [(r() - 0.5) * 0.06, (r() - 0.5) * 0.06], fins = 5 + Math.floor(r() * 3);
  // ---- ствол ----
  const rings = 44, seg = 22, pos = [], uv = [], idx = [];
  const spine = (t) => new THREE.Vector3(Math.sin(t * 2.4 + phase) * H * 0.02 + lean[0] * t * H, t * H - 0.6, Math.cos(t * 2.1 + phase) * H * 0.02 + lean[1] * t * H);
  const radius = (t, th) => {
    const y = t * H;
    let rad = r0 * (0.32 + 0.68 * Math.pow(1 - t, 1.25));
    rad *= 1 + 1.5 * Math.exp(-y / 1.7);                                         // расширение у земли
    rad *= 1 + 0.75 * Math.exp(-y / 2.8) * Math.pow(Math.max(0, Math.cos(fins * th + phase)), 4); // контрфорсы
    rad *= 1 + 0.05 * Math.sin(th * 7 + y * 0.6) + 0.03 * Math.sin(th * 13 - y * 1.3);
    return rad;
  };
  const circ = Math.max(2, Math.round((2 * Math.PI * r0 * 1.3) / 2.6));
  for (let i = 0; i <= rings; i++) {
    const t = Math.pow(i / rings, 1.6);                                          // кольца гуще внизу
    const c = spine(t);
    for (let j = 0; j <= seg; j++) {
      const th = (j / seg) * Math.PI * 2, rad = radius(t, th);
      pos.push(c.x + Math.cos(th) * rad, c.y, c.z + Math.sin(th) * rad);
      uv.push((j / seg) * circ, (t * H) / 3.2);
    }
  }
  for (let i = 0; i < rings; i++) for (let j = 0; j < seg; j++) {
    const a = i * (seg + 1) + j, b = a + seg + 1;
    idx.push(a, b, a + 1, a + 1, b, b + 1);   // грани наружу
  }
  const trunk = new THREE.BufferGeometry();
  trunk.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  trunk.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  trunk.setIndex(idx); trunk.computeVertexNormals();
  parts.push(trunk);
  // ---- корни: от рёбер ствола наружу, уходят в землю ----
  const rootColliders = [];
  for (let k = 0; k < fins; k++) {
    const th = (2 * Math.PI * k - phase) / fins + (r() - 0.5) * 0.2;
    const dir = new THREE.Vector3(Math.cos(th), 0, Math.sin(th));
    const len = r0 * (3.2 + r() * 2.2), h0 = (1.1 + r() * 0.8) * Math.min(1, r0 * 1.2);
    const pts = [];
    for (let s = 0; s <= 6; s++) {
      const u = s / 6;
      pts.push(dir.clone().multiplyScalar(r0 * 0.9 + u * len).setY(h0 * Math.pow(1 - u, 1.6) + 0.35 * Math.sin(Math.PI * u) - 0.3 * u));
    }
    parts.push(tube(pts, (u) => r0 * 0.55 * Math.pow(1 - u, 1.2) + 0.06, 9, 16));
    const mid = pts[3];
    if (mid.y > 0.3) rootColliders.push({ p: mid.clone().setY(0), r: r0 * 0.3 + 0.15 });
  }
  // ---- ветви и кроны ----
  const clusters = [];
  const nb = 5 + Math.floor(r() * 4);
  let canopy = 0;
  for (let k = 0; k < nb; k++) {
    const t = 0.55 + r() * 0.33, base = spine(t), th = (k / nb) * Math.PI * 2 + r() * 0.6;
    const out = new THREE.Vector3(Math.cos(th), 0, Math.sin(th));
    const L = H * (0.22 + r() * 0.16), up = 0.35 + r() * 0.45;
    const pts = [];
    for (let s = 0; s <= 5; s++) {
      const u = s / 5;
      pts.push(base.clone().addScaledVector(out, u * L).add(new THREE.Vector3(0, u * L * up - u * u * L * 0.18, 0)));
    }
    const rb = r0 * 0.34 * (1 - t * 0.5);
    parts.push(tube(pts, (u) => rb * (1 - u * 0.78) + 0.04, 8, 12));
    for (const [u, s] of [[0.55, 0.75], [0.8, 1.0], [1.0, 1.1]]) {
      const p = pts[Math.round(u * 5)].clone().add(new THREE.Vector3(0, 1.2 * cs, 0));
      clusters.push({ p, s: (3.4 + r() * 1.6) * s * (0.8 + H / 60) * cs });
      canopy = Math.max(canopy, out.clone().multiplyScalar(u * L).length());
    }
  }
  const top = spine(1);
  for (let k = 0; k < 4; k++) {
    clusters.push({ p: top.clone().add(new THREE.Vector3((r() - 0.5) * 6 * cs, (-1.5 + r() * 3) * cs, (r() - 0.5) * 6 * cs)), s: (4.2 + r() * 1.6) * cs });
  }
  const geo = mergeGeometries(parts.map((g) => g.index ? g : g), false);
  return { geo, clusters, collide: r0 * 1.85, rootColliders, canopy: canopy + 5, r0 };
}

/** Труба по точкам с переменной толщиной; кора идёт вдоль трубы. */
function tube(pts, rad, radial, tubular) {
  const curve = new THREE.CatmullRomCurve3(pts);
  const frames = curve.computeFrenetFrames(tubular, false);
  const pos = [], uv = [], idx = [];
  const len = curve.getLength();
  for (let i = 0; i <= tubular; i++) {
    const u = i / tubular, c = curve.getPointAt(u), N = frames.normals[i], B = frames.binormals[i], rr = rad(u);
    for (let j = 0; j <= radial; j++) {
      const a = (j / radial) * Math.PI * 2;
      pos.push(c.x + (Math.cos(a) * N.x + Math.sin(a) * B.x) * rr, c.y + (Math.cos(a) * N.y + Math.sin(a) * B.y) * rr, c.z + (Math.cos(a) * N.z + Math.sin(a) * B.z) * rr);
      uv.push(j / radial * Math.max(1, Math.round(rr * 2.5)), (u * len) / 3.2);
    }
  }
  for (let i = 0; i < tubular; i++) for (let j = 0; j < radial; j++) {
    const a = i * (radial + 1) + j, b = a + radial + 1;
    idx.push(a, a + 1, b, a + 1, b + 1, b);   // грани наружу
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx); g.computeVertexNormals();
  return g;
}

// ================= кроны =================

/**
 * Пучок листвы: ~40 карточек с листьями внутри шара. Нормали — от центра шара наружу:
 * так пучок освещается мягко, как один пушистый шар (рисованный стиль).
 */
export function clusterGeometry() {
  const r = seeded(5), parts = [];
  for (let k = 0; k < 40; k++) {
    const p = new THREE.PlaneGeometry(1.15, 1.15);
    const e = new THREE.Euler(r() * 6.28, r() * 6.28, r() * 6.28);
    p.applyMatrix4(new THREE.Matrix4().makeRotationFromEuler(e));
    const d = new THREE.Vector3(r() - 0.5, (r() - 0.5) * 0.8, r() - 0.5).normalize().multiplyScalar(0.25 + 0.5 * Math.sqrt(r()));
    p.translate(d.x, d.y, d.z);
    parts.push(p);
  }
  const g = mergeGeometries(parts, false);
  const P = g.attributes.position, N = g.attributes.normal, v = new THREE.Vector3();
  for (let i = 0; i < P.count; i++) {
    v.fromBufferAttribute(P, i); v.y *= 1.4; v.normalize();
    N.setXYZ(i, v.x, v.y * 0.8 + 0.2, v.z);
  }
  return g;
}

export function foliageMaterial(map, time, sunView) {
  const mat = new THREE.MeshLambertMaterial({ map, alphaTest: 0.5, side: THREE.DoubleSide });
  mat.onBeforeCompile = (sh) => {
    sh.uniforms.uTime = time;
    sh.uniforms.uSunView = sunView;
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nuniform float uTime;')
      .replace('#include <begin_vertex>', `#include <begin_vertex>
        vec3 ip = instanceMatrix[3].xyz;
        float w = sin( uTime * 0.9 + ip.x * 0.11 + ip.z * 0.07 ) * 0.6 + sin( uTime * 2.3 + ip.x * 0.31 + position.y * 2.0 ) * 0.25;
        transformed += vec3( w * 0.035, w * 0.012, w * 0.025 ) * ( 0.6 + position.y );`);
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <common>', '#include <common>\nuniform vec3 uSunView;')
      .replace('#include <map_fragment>', `
        vec4 sampledDiffuseColor = texture2D( map, vMapUv );
        sampledDiffuseColor.rgb /= max( sampledDiffuseColor.a, 0.05 );
        diffuseColor *= sampledDiffuseColor;`)
      .replace('#include <normal_fragment_begin>', `
        float faceDirection = 1.0;
        vec3 normal = normalize( vNormal );
        vec3 nonPerturbedNormal = normal;`)
      // листва на просвет: если смотрим в сторону солнца сквозь крону — края светятся
      .replace('#include <lights_fragment_end>', `#include <lights_fragment_end>
        vec3 vDirF = normalize( vViewPosition );
        float through = pow( max( dot( vDirF, -uSunView ), 0.0 ), 4.0 );
        float wrap = max( dot( normal, uSunView ) * 0.5 + 0.5, 0.0 );
        reflectedLight.directDiffuse += diffuseColor.rgb * ( through * 1.4 + wrap * 0.18 );`);
  };
  mat.customProgramCacheKey = () => 'foliage';
  return mat;
}

function foliage(list, mat, rnd, hsl) {
  const geo = clusterGeometry();
  const mesh = new THREE.InstancedMesh(geo, mat, Math.max(1, list.length));
  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), c = new THREE.Color();
  list.forEach((k, i) => {
    q.setFromEuler(new THREE.Euler(0, rnd() * 6.28, (rnd() - 0.5) * 0.3));
    m.compose(k.p, q, new THREE.Vector3(k.s * (0.9 + rnd() * 0.3), k.s * (0.7 + rnd() * 0.2), k.s * (0.9 + rnd() * 0.3)));
    mesh.setMatrixAt(i, m);
    mesh.setColorAt(i, c.setHSL(hsl[0] + (rnd() - 0.5) * 0.05, hsl[1], hsl[2] + (rnd() - 0.5) * 0.14).multiplyScalar(1.9));
  });
  mesh.count = list.length;
  mesh.castShadow = true; mesh.receiveShadow = true;
  mesh.customDepthMaterial = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking, map: mat.map, alphaTest: 0.5 });
  return mesh;
}

// ================= земля =================

/** Тень под кронами (картинка над всем лесом): темнее у стволов и под кронами. */
function shadeMap(trees, cx, cz, half) {
  const S = 1024, cv = document.createElement('canvas');
  cv.width = cv.height = S;
  const g = cv.getContext('2d');
  g.fillStyle = '#000'; g.fillRect(0, 0, S, S);
  const px = (v) => (v / (2 * half)) * S;
  for (const t of trees) {
    const x = px(t.x - cx + half), y = px(t.z - cz + half);
    for (const [rad, a] of [[t.canopy, 0.32], [t.r0 * 4.5, 0.45]]) {
      const gr = g.createRadialGradient(x, y, 0, x, y, px(rad));
      gr.addColorStop(0, `rgba(255,255,255,${a})`); gr.addColorStop(1, 'rgba(255,255,255,0)');
      g.fillStyle = gr; g.beginPath(); g.arc(x, y, px(rad), 0, Math.PI * 2); g.fill();
    }
  }
  const data = g.getImageData(0, 0, S, S).data;
  const t = new THREE.CanvasTexture(cv);
  t.colorSpace = THREE.NoColorSpace;
  return { tex: t, at: (x, z) => { const i = Math.floor(px(x - cx + half)), j = Math.floor(px(z - cz + half)); return i < 0 || j < 0 || i >= S || j >= S ? 0 : data[(j * S + i) * 4] / 255; } };
}

function forestGround(z, map, normalMap, shade, cx, cz, half) {
  const size = half * 2;
  map.repeat.set(size / 5, size / 5); normalMap.repeat.set(size / 5, size / 5);
  const mat = new THREE.MeshStandardMaterial({ map, normalMap, roughness: 0.95 });
  const avoid = (z.avoid ?? [])[0] ?? [0, 0, 0, 0];
  mat.onBeforeCompile = (sh) => {
    sh.uniforms.uShade = { value: shade.tex };
    sh.uniforms.uAvoid = { value: new THREE.Vector4(...avoid) };
    sh.uniforms.uBox = { value: new THREE.Vector3(cx, cz, half) };
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying vec2 vFw;')
      .replace('#include <project_vertex>', '#include <project_vertex>\nvFw = ( modelMatrix * vec4( transformed, 1.0 ) ).xz;');
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <common>', '#include <common>\nuniform sampler2D uShade; uniform vec4 uAvoid; uniform vec3 uBox; varying vec2 vFw;')
      .replace('void main() {', `void main() {
        if ( vFw.x > uAvoid.x && vFw.x < uAvoid.z && vFw.y > uAvoid.y && vFw.y < uAvoid.w ) discard;`)
      .replace('#include <map_fragment>', `#include <map_fragment>
        float shd = texture2D( uShade, ( vFw - uBox.xy + uBox.z ) / ( 2.0 * uBox.z ) ).r;
        diffuseColor.rgb *= 1.0 - shd * 0.55;`);
  };
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(size, size).rotateX(-Math.PI / 2), mat);
  mesh.position.set(cx, -0.02, cz);
  mesh.receiveShadow = true;
  mesh.name = 'ForestGround';
  return mesh;
}

// ================= подлесок =================

function grassField(z, blades, time, rnd, inForest, shade, cx, cz, outer, clearQ) {
  const parts = [];
  for (let k = 0; k < 3; k++) { const p = new THREE.PlaneGeometry(1.1, 0.9); p.translate(0, 0.45, 0); p.rotateY((k * Math.PI) / 3); parts.push(p); }
  const geo = mergeGeometries(parts, false);
  const n = geo.attributes.normal; for (let i = 0; i < n.count; i++) n.setXYZ(i, 0, 1, 0);
  const mat = new THREE.MeshLambertMaterial({ map: blades, alphaTest: 0.45, side: THREE.DoubleSide });
  mat.onBeforeCompile = (sh) => {
    sh.uniforms.uTime = time;
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nuniform float uTime;')
      .replace('#include <begin_vertex>', `#include <begin_vertex>
        vec4 ip = instanceMatrix[3];
        float sway = sin( uTime * 1.6 + ip.x * 0.35 + ip.z * 0.27 ) * 0.5 + sin( uTime * 3.0 + ip.x * 0.9 ) * 0.2;
        transformed.x += sway * 0.12 * uv.y; transformed.z += sway * 0.07 * uv.y;`);
    sh.fragmentShader = sh.fragmentShader.replace('#include <map_fragment>', `
        vec4 sampledDiffuseColor = texture2D( map, vMapUv );
        sampledDiffuseColor.rgb /= max( sampledDiffuseColor.a, 0.05 );
        diffuseColor *= sampledDiffuseColor;`)
      .replace('#include <normal_fragment_begin>', `float faceDirection = 1.0; vec3 normal = normalize( vNormal ); vec3 nonPerturbedNormal = normal;`);
  };
  mat.customProgramCacheKey = () => 'forest-grass';
  const count = z.grassCount ?? 14000;
  const mesh = new THREE.InstancedMesh(geo, mat, count);
  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), s = new THREE.Vector3(), p = new THREE.Vector3(), c = new THREE.Color();
  let placed = 0;
  for (let tries = 0; placed < count && tries < count * 10; tries++) {
    const a = rnd() * Math.PI * 2, rr = Math.sqrt(rnd());
    const x = cx + Math.cos(a) * (outer + 10) * rr, zz = cz + Math.sin(a) * (outer + 10) * rr;
    if (!inForest(x, zz)) continue;
    const sh = shade.at(x, zz), edge = Math.max(0, 1 - (Math.sqrt(clearQ(x, zz)) - 1) / 0.5);   // у поляны гуще
    if (rnd() > 0.25 + 0.75 * edge - sh * 0.4) continue;
    const sc = 0.5 + rnd() * 0.7;
    q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), rnd() * Math.PI);
    m.compose(p.set(x, 0, zz), q, s.set(sc * (0.8 + rnd() * 0.5), sc, sc * (0.8 + rnd() * 0.5)));
    mesh.setMatrixAt(placed, m);
    mesh.setColorAt(placed, c.setHSL(0.22 + rnd() * 0.07, 0.55, 0.5 + rnd() * 0.12).multiplyScalar(1.6 * (1 - sh * 0.45)));
    placed++;
  }
  mesh.count = placed;
  mesh.receiveShadow = true;
  mesh.frustumCulled = false;
  return mesh;
}

function ferns(map, time, rnd, trees, inForest) {
  // папоротник: 7 изогнутых листьев веером
  const parts = [];
  for (let k = 0; k < 7; k++) {
    const p = new THREE.PlaneGeometry(0.45, 1.35, 1, 6);
    const P = p.attributes.position;
    for (let i = 0; i < P.count; i++) {
      const t = (P.getY(i) + 0.675) / 1.35;                          // 0 — у центра, 1 — кончик
      P.setXYZ(i, P.getX(i) * (1 - 0.6 * t), t * 0.85 - t * t * 0.55, t * 1.05);   // дугой наружу, кончик ниже
    }
    p.rotateY((k / 7) * Math.PI * 2 + (k % 2) * 0.2);
    parts.push(p);
  }
  const geo = mergeGeometries(parts, false);
  const n = geo.attributes.normal; for (let i = 0; i < n.count; i++) n.setXYZ(i, 0, 1, 0);
  const mat = new THREE.MeshLambertMaterial({ map, alphaTest: 0.45, side: THREE.DoubleSide });
  mat.onBeforeCompile = (sh) => {
    sh.uniforms.uTime = time;
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nuniform float uTime;')
      .replace('#include <begin_vertex>', `#include <begin_vertex>
        vec4 ip = instanceMatrix[3];
        transformed.y += sin( uTime * 1.3 + ip.x * 0.5 + position.x * 3.0 ) * 0.03 * position.z;`);
    sh.fragmentShader = sh.fragmentShader.replace('#include <map_fragment>', `
        vec4 sampledDiffuseColor = texture2D( map, vMapUv );
        sampledDiffuseColor.rgb /= max( sampledDiffuseColor.a, 0.05 );
        diffuseColor *= sampledDiffuseColor;`)
      .replace('#include <normal_fragment_begin>', `float faceDirection = 1.0; vec3 normal = normalize( vNormal ); vec3 nonPerturbedNormal = normal;`);
  };
  mat.customProgramCacheKey = () => 'forest-fern';
  const count = 1400, mesh = new THREE.InstancedMesh(geo, mat, count);
  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), c = new THREE.Color();
  let placed = 0;
  for (let tries = 0; placed < count && tries < count * 6; tries++) {
    const t = trees[Math.floor(rnd() * trees.length)];
    const a = rnd() * 6.28, d = t.r0 * 2.2 + rnd() * 9;
    const x = t.x + Math.cos(a) * d, zz = t.z + Math.sin(a) * d;
    if (!inForest(x, zz)) continue;
    const sc = 0.8 + rnd() * 0.9;
    q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), rnd() * 6.28);
    m.compose(new THREE.Vector3(x, 0, zz), q, new THREE.Vector3(sc, sc, sc));
    mesh.setMatrixAt(placed, m);
    mesh.setColorAt(placed, c.setHSL(0.25 + rnd() * 0.05, 0.5, 0.45 + rnd() * 0.1).multiplyScalar(1.7));
    placed++;
  }
  mesh.count = placed;
  mesh.receiveShadow = true; mesh.castShadow = false;
  mesh.frustumCulled = false;
  return mesh;
}

// ================= лучи и пылинки =================

function godRays(trees, sunDir, rnd, clearQ, time) {
  const group = new THREE.Group();
  const mat = new THREE.ShaderMaterial({
    uniforms: { uTime: time },
    vertexShader: `varying vec2 vUv; varying vec3 vN; varying vec3 vV; varying float vD;
      void main(){ vUv = uv; vec4 w = modelMatrix * vec4( position, 1.0 ); vN = normalize( mat3( modelMatrix ) * normal );
        vV = normalize( cameraPosition - w.xyz ); vD = distance( cameraPosition, w.xyz ); gl_Position = projectionMatrix * viewMatrix * w; }`,
    fragmentShader: `uniform float uTime; varying vec2 vUv; varying vec3 vN; varying vec3 vV; varying float vD;
      void main(){
        float across = pow( 1.0 - abs( vUv.x * 2.0 - 1.0 ), 1.4 );
        float along = smoothstep( 0.0, 0.35, vUv.y ) * ( 1.0 - smoothstep( 0.85, 1.0, vUv.y ) ) * ( 0.55 + 0.45 * vUv.y );
        float face = smoothstep( 0.05, 0.55, abs( dot( vN, vV ) ) );
        float flick = 0.75 + 0.25 * sin( uTime * 0.35 + vUv.x * 5.0 + vUv.y * 2.0 );
        float a = across * along * face * flick * 0.48 * smoothstep( 3.0, 12.0, vD ) * ( 1.0 - smoothstep( 80.0, 130.0, vD ) );
        gl_FragColor = vec4( vec3( 1.0, 0.85, 0.55 ) * a, a );
      }`,
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
  });
  // тёплое пятно света на земле, куда падает луч
  const pool = new THREE.ShaderMaterial({
    uniforms: { uTime: time },
    vertexShader: `varying vec2 vUv; varying float vD; void main(){ vUv = uv; vec4 w = modelMatrix * vec4( position, 1.0 );
      vD = distance( cameraPosition, w.xyz ); gl_Position = projectionMatrix * viewMatrix * w; }`,
    fragmentShader: `uniform float uTime; varying vec2 vUv; varying float vD;
      void main(){ vec2 d = vUv * 2.0 - 1.0; float r = dot( d, d );
        float a = exp( -r * 3.2 ) * 0.5 * ( 1.0 - smoothstep( 80.0, 130.0, vD ) ) * ( 0.85 + 0.15 * sin( uTime * 0.5 + vUv.x * 4.0 ) );
        gl_FragColor = vec4( vec3( 1.0, 0.86, 0.6 ) * a, a ); }`,
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, polygonOffset: true, polygonOffsetFactor: -2,
  });
  const flat = new THREE.Vector3(sunDir.x, 0, sunDir.z).normalize();
  const ground = trees.filter((t) => t.y === 0);
  const near = ground.filter((t) => clearQ(t.x, t.z) < 2.0), deep = ground.filter((t) => clearQ(t.x, t.z) >= 2.0 && clearQ(t.x, t.z) < 6);
  const spots = [];
  for (const [list, n] of [[near, 18], [deep, 30]]) {
    for (let k = 0; k < n && list.length; k++) {
      const t = list[Math.floor(rnd() * list.length)];
      const a = rnd() * 6.28, d = t.canopy * (0.5 + rnd() * 0.6);
      const x = t.x + Math.cos(a) * d, z = t.z + Math.sin(a) * d;
      if (clearQ(x, z) < 1.05 || spots.some(([sx, sz]) => Math.hypot(sx - x, sz - z) < 7)) continue;
      spots.push([x, z]);
    }
  }
  for (const [x, z] of spots) {
    const bottom = new THREE.Vector3(x, 0, z);
    const top = bottom.clone().addScaledVector(sunDir, 34 / sunDir.y);   // от земли к солнцу — до высоты крон
    const axis = bottom.clone().sub(top), w = 1.4 + rnd() * 2.4;
    for (let j = 0; j < 4; j++) {
      const ang = (j / 4) * Math.PI;
      const side = new THREE.Vector3(Math.cos(ang), 0, Math.sin(ang)).projectOnPlane(axis.clone().normalize()).normalize().multiplyScalar(w);
      const pos = [], uv = [];
      for (const [s, tt] of [[-1, 0], [1, 0], [-1, 1], [1, 1]]) {
        const p = top.clone().addScaledVector(axis, tt).addScaledVector(side, s * (0.8 + 0.5 * tt));
        pos.push(p.x, p.y, p.z); uv.push((s + 1) / 2, tt);
      }
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
      g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
      g.setIndex([0, 2, 1, 1, 2, 3]); g.computeVertexNormals();
      const m = new THREE.Mesh(g, mat); m.renderOrder = 4;
      group.add(m);
    }
    const pg = new THREE.PlaneGeometry(w * 2.6, w * 2.6 * 1.6).rotateX(-Math.PI / 2);
    pg.rotateY(Math.atan2(flat.x, flat.z));
    const pm = new THREE.Mesh(pg, pool);
    pm.position.set(x, 0.04, z); pm.renderOrder = 3;
    group.add(pm);
  }
  group.name = 'GodRays';
  return group;
}

function floatingMotes(renderer, rnd, cx, cz, crx, crz, time) {
  const N = 420, pos = new Float32Array(N * 3), seed = new Float32Array(N * 2);
  for (let i = 0; i < N; i++) {
    const a = rnd() * 6.28, q = 0.85 + rnd() * 0.6;
    pos.set([cx + Math.cos(a) * crx * q, 0.4 + rnd() * 7, cz + Math.sin(a) * crz * q], i * 3);
    seed.set([rnd() * 100, 0.4 + rnd() * 0.6], i * 2);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setAttribute('aSeed', new THREE.BufferAttribute(seed, 2));
  const mat = new THREE.ShaderMaterial({
    uniforms: { uTime: time, uScale: { value: 1 } },
    vertexShader: `attribute vec2 aSeed; uniform float uTime, uScale; varying float vA;
      void main(){
        vec3 p = position;
        float t = uTime * aSeed.y + aSeed.x;
        p += vec3( sin( t * 0.7 ) * 0.9, sin( t * 0.5 + 1.3 ) * 0.5, cos( t * 0.6 ) * 0.9 );
        vec4 mv = modelViewMatrix * vec4( p, 1.0 ); gl_Position = projectionMatrix * mv;
        gl_PointSize = max( 1.0, 0.05 * uScale / -mv.z );
        vA = ( 0.5 + 0.5 * sin( t * 2.3 ) ) * smoothstep( 60.0, 20.0, -mv.z );
      }`,
    fragmentShader: `varying float vA;
      void main(){ float d = length( gl_PointCoord - 0.5 ) * 2.0; float a = exp( -d * d * 4.0 ) * vA;
        if ( a < 0.01 ) discard; gl_FragColor = vec4( vec3( 1.0, 0.9, 0.55 ) * a, a ); }`,
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
  });
  const points = new THREE.Points(g, mat);
  points.frustumCulled = false;
  const v2 = new THREE.Vector2();
  return { points, update() { renderer.getDrawingBufferSize(v2); mat.uniforms.uScale.value = v2.y * 0.866; } };
}

// ================= мелочи =================

function segDist(x, z, a, b) {
  const dx = b[0] - a[0], dz = b[1] - a[1];
  const t = Math.max(0, Math.min(1, ((x - a[0]) * dx + (z - a[1]) * dz) / (dx * dx + dz * dz)));
  return Math.hypot(x - a[0] - dx * t, z - a[1] - dz * t);
}

function seeded(s) {
  return () => { s |= 0; s = (s + 0x6d2b79f5) | 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
