// Three.js: локация «руины» (level.json → zones, type "ruins"). Всё построено кодом,
// текстуры — заранее нарисованные картинки из assets/textures/ruins (их рисует tools/ruins/bake.html).
//
// Что внутри: оранжевая трава и тропа, круглый резной камень в земле на тропе, 7 колонн с иероглифами
// по кругу, руины стен, валуны, красные деревья с кроной-«пламенем», оранжевые кусты и пучки травы
// (качаются от ветра), жаровня с огнём и дымом.

import * as THREE from 'three';
import { mergeGeometries, mergeVertices } from 'three/addons/utils/BufferGeometryUtils.js';
import { makePolygon } from '../core/collision.js';
import { CONFIG } from '../config.js';

const DIR = 'assets/textures/ruins/';

/**
 * @returns { boxes, walk, update(dt) } — препятствия (точная форма предметов на высоте тела),
 *          меши, на которые можно встать (круг, блоки, камни), и обновление (ветер, огонь, дым).
 */
export async function buildRuins(scene, z, makeBox, bust, renderer) {
  const loader = new THREE.TextureLoader();
  const tex = async (name, srgb = true, repeat = null) => {
    const t = await loader.loadAsync(bust(DIR + name));
    t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
    t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.anisotropy = renderer.capabilities.getMaxAnisotropy();
    if (repeat) t.repeat.set(repeat, repeat);
    return t;
  };
  const T = Object.fromEntries(await Promise.all([
    ['stone', 'stone_color.jpg', true, 0.33], ['stoneN', 'stone_normal.jpg', false, 0.33],
    ['disc', 'disc_color.jpg'], ['discN', 'disc_normal.jpg', false],
    ...[0, 1, 2].flatMap((i) => [[`stele${i}`, `stele${i}_color.jpg`], [`stele${i}N`, `stele${i}_normal.jpg`, false]]),
    ['grass', 'grass_color.jpg'], ['grassN', 'grass_normal.jpg', false], ['dirt', 'dirt_color.jpg'],
    ['blades', 'blades.png'], ['birch', 'birch_color.jpg', true], ['birchN', 'birch_normal.jpg', false],
    ['fire', 'fire.png'], ['smoke', 'smoke.png'], ['moss', 'moss_color.jpg'], ['mossMask', 'moss_mask.jpg', false],
  ].map(async ([k, f, srgb, rep]) => [k, await tex(f, srgb ?? true, rep)])));

  const rnd = seeded(z.seed ?? 5);
  const N = makeNoise3(z.seed ?? 5);
  const group = new THREE.Group(); group.name = `zone:${z.id}`;
  scene.add(group);
  const boxes = [];
  const walk = [];   // на это можно встать (высота под ногами)
  const updaters = [];
  // Препятствие по настоящей форме: точки предмета на высоте тела (выше ступеньки и ниже 2.2 м),
  // их выпуклая оболочка сверху. Ниже ступеньки — можно встать (walk).
  const STEP = CONFIG.player.stepHeight ?? 0.45;
  const solid = (points) => { const p = makePolygon(points); if (p) boxes.push(p); };
  const bodyPoints = (g, matrix = null) => {
    const P = g.attributes.position, v = new THREE.Vector3(), out = [];
    for (let i = 0; i < P.count; i++) {
      v.fromBufferAttribute(P, i); if (matrix) v.applyMatrix4(matrix);
      if (v.y > STEP && v.y < 2.2) out.push([v.x, v.z]);
    }
    return out;
  };
  const rock = (mesh) => { mesh.updateMatrix(); walk.push(mesh); solid(bodyPoints(mesh.geometry, mesh.matrix)); };
  const stoneMat = new THREE.MeshStandardMaterial({ map: T.stone, normalMap: T.stoneN, normalScale: new THREE.Vector2(1.2, 1.2), roughness: 0.92 });

  // ---------- земля ----------
  const [cx, cz] = z.center, [w, h] = z.size;
  const path = densePath(z.path ?? [], 1.5);
  const pathDist = (x, zz) => { let d = 1e9; for (const p of path) d = Math.min(d, (p.x - x) ** 2 + (p.y - zz) ** 2); return Math.sqrt(d); };
  const inside = (x, zz, margin = 0) => { // неровный край участка
    const u = (x - (cx - w / 2)) / w, v = (zz - (cz - h / 2)) / h;
    const e = Math.min(u, 1 - u, v, 1 - v) * Math.min(w, h);
    return e + N(x * 0.08, 0, zz * 0.08) * 4 > 2 + margin;
  };
  group.add(ground(z, T, inside, path));

  // ---------- круглый камень на тропе ----------
  const ring = z.ring ?? { pos: [cx, cz], radius: 4.5 };
  const [rx, rz] = ring.pos, R = ring.radius;
  {
    const disc = new THREE.Mesh(new THREE.CylinderGeometry(R, R * 1.02, 0.3, 128, 1),
      [stoneMat, new THREE.MeshStandardMaterial({ map: T.disc, normalMap: T.discN, normalScale: new THREE.Vector2(1.6, 1.6), roughness: 0.88 }), stoneMat]);
    disc.position.set(rx, 0.0, rz); disc.rotation.y = rnd() * 6;
    disc.receiveShadow = true; group.add(disc); walk.push(disc);
    // кольцо из отдельных блоков; несколько выпали, некоторые сдвинуты
    const blocks = [];
    const n = 22;
    for (let k = 0; k < n; k++) {
      if (rnd() < 0.12) continue;
      const a0 = (k / n) * Math.PI * 2 + 0.02, a1 = ((k + 1) / n) * Math.PI * 2 - 0.02;
      const sh = new THREE.Shape();
      sh.absarc(0, 0, R + 1.0, a0, a1, false); sh.absarc(0, 0, R + 0.08, a1, a0, true);
      const hgt = 0.25 + rnd() * 0.2;
      const g = new THREE.ExtrudeGeometry(sh, { depth: hgt, bevelEnabled: true, bevelThickness: 0.05, bevelSize: 0.05, bevelSegments: 2, curveSegments: 6 });
      g.rotateX(-Math.PI / 2);
      g.translate(0, -0.12, 0);
      const m = new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler((rnd() - 0.5) * 0.08, 0, (rnd() - 0.5) * 0.08));
      const push = rnd() < 0.2 ? 0.25 + rnd() * 0.3 : 0; // сдвинутый наружу
      const mid = (a0 + a1) / 2;
      m.setPosition(rx + Math.cos(mid) * push, 0, rz - Math.sin(mid) * push);
      g.applyMatrix4(m);
      blocks.push(g);
    }
    for (const g of blocks) walk.push(new THREE.Mesh(g)); // каждый блок отдельно — для высоты под ногами
    const ringMesh = new THREE.Mesh(mergeGeometries(blocks, false), stoneMat);
    ringMesh.castShadow = ringMesh.receiveShadow = true;
    group.add(ringMesh);
  }

  // ---------- 7 колонн по кругу ----------
  const col = { count: 7, radius: 11.5, height: [6.5, 8], width: [2.2, 2.6], ...z.columns };
  const pathAngles = [];
  for (const p of path) { const d = Math.hypot(p.x - rx, p.y - rz); if (Math.abs(d - col.radius) < 1.5) pathAngles.push(Math.atan2(p.y - rz, p.x - rx)); }
  const angles = spreadAngles(col.count, pathAngles, 0.45);
  angles.forEach((a, i) => {
    const W = lerp(col.width[0], col.width[1], rnd()), broken = i === 2 || i === 5;
    const H = broken ? lerp(3.5, 4.8, rnd()) : lerp(col.height[0], col.height[1], rnd());
    const D = W * 0.38;
    const v = i % 3;
    const panel = new THREE.MeshStandardMaterial({ map: T[`stele${v}`], normalMap: T[`stele${v}N`], normalScale: new THREE.Vector2(1.5, 1.5), roughness: 0.9 });
    const sides = stoneMat.clone();
    const mossH = 0.35 + lerp(1.0, 2.1, rnd()); // докуда поднимается мох (0.35 — колонна утоплена в землю)
    addMoss(panel, T, mossH); addMoss(sides, T, mossH);
    const g = steleGeometry(W, broken ? lerp(6.5, 8, rnd()) : H, D, broken ? H : null, rnd);
    const m = new THREE.Mesh(g, [panel, sides]);
    const x = rx + Math.cos(a) * col.radius, zz = rz + Math.sin(a) * col.radius;
    m.position.set(x, -0.35, zz);
    m.rotation.order = 'YXZ';
    m.rotation.y = Math.atan2(rx - x, rz - zz); // лицом к центру
    if (rnd() < 0.55) { m.rotation.x = (rnd() - 0.5) * 0.14; m.rotation.z = (rnd() - 0.5) * 0.12; } // наклон
    m.castShadow = m.receiveShadow = true;
    group.add(m);
    // столкновение — точный повёрнутый (и наклонённый) прямоугольник колонны на высоте тела
    m.updateMatrix();
    const hw = W / 2 + 0.07, hd = D / 2 + 0.07, pts = [];
    for (const yl of [STEP + 0.35, 2.2 + 0.35]) for (const [px, pz] of [[-hw, -hd], [hw, -hd], [hw, hd], [-hw, hd]]) {
      const v = new THREE.Vector3(px, yl, pz).applyMatrix4(m.matrix); pts.push([v.x, v.z]);
    }
    solid(pts);
    // обломки у основания
    for (let k = 0; k < (broken ? 6 : 2); k++) {
      const s = broken ? 0.35 + rnd() * 0.5 : 0.2 + rnd() * 0.3;
      rock(addBoulder(group, stoneMat, N, rnd, x + (rnd() - 0.5) * W * 1.8, zz + (rnd() - 0.5) * W * 1.8, s));
    }
  });

  // ---------- руины стен ----------
  for (const wall of z.walls ?? []) {
    const blocks = [];
    for (let s = 0; s < wall.length - 1; s++) {
      const [x0, z0] = wall[s], [x1, z1] = wall[s + 1];
      const len = Math.hypot(x1 - x0, z1 - z0), ang = Math.atan2(z1 - z0, x1 - x0);
      const n = Math.max(1, Math.round(len / 1.25));
      for (let k = 0; k < n; k++) {
        const t = (k + 0.5) / n, bx = lerp(x0, x1, t), bz = lerp(z0, z1, t);
        const rows = Math.max(0, Math.round((wall.height ?? 2.2) / 0.7 * (0.3 + 0.7 * Math.abs(N(bx * 0.3, 1, bz * 0.3) * 1.6))));
        if (rnd() < 0.15) continue; // провал в стене
        const stack = [];
        for (let r = 0; r < Math.max(1, rows); r++) {
          if (r > 0 && rnd() < 0.18) break;
          const g = blockGeometry(1.2, 0.62, 0.85, N, rnd);
          const off = r % 2 ? 0.3 : 0;
          const m = new THREE.Matrix4().makeRotationY(-ang + (rnd() - 0.5) * 0.12)
            .setPosition(bx + Math.cos(ang) * off, 0.29 + r * 0.6, bz + Math.sin(ang) * off);
          g.applyMatrix4(m);
          blocks.push(g); stack.push(...bodyPoints(g));
        }
        solid(stack);
      }
    }
    if (blocks.length) {
      const mesh = new THREE.Mesh(mergeGeometries(blocks, false), stoneMat);
      mesh.castShadow = mesh.receiveShadow = true; group.add(mesh);
    }
  }

  // ---------- валуны ----------
  for (const [bx, bz, s] of z.boulders ?? []) {
    rock(addBoulder(group, stoneMat, N, rnd, bx, bz, s));
  }

  // ---------- красные деревья, кусты ----------
  const trunks = [], crowns = [];
  for (const [tx, tz, th] of z.trees ?? []) {
    const t = flameTree(th ?? 8, rnd, N);
    t.trunk.translate(tx, 0, tz); t.crown.translate(tx, 0, tz);
    trunks.push(t.trunk); crowns.push(t.crown);
    solid(bodyPoints(t.trunk));
  }
  for (const [bx, bz, s] of z.bushes ?? []) {
    const b = blob(N, rnd, 3, 0.35); b.scale(s, s * 0.8, s); b.translate(bx, s * 0.55, bz);
    paintFoliage(b, rnd() < 0.5 ? 'orange' : 'red');
    crowns.push(b);
  }
  if (trunks.length) {
    const m = new THREE.Mesh(mergeGeometries(trunks, false), new THREE.MeshStandardMaterial({ map: T.birch, normalMap: T.birchN, roughness: 0.85 }));
    m.castShadow = m.receiveShadow = true; group.add(m);
  }
  if (crowns.length) {
    const m = new THREE.Mesh(mergeGeometries(crowns, false), new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.95 }));
    m.castShadow = m.receiveShadow = true; group.add(m);
  }

  // ---------- пучки оранжевой травы (качаются) ----------
  const grass = grassTufts(z, T, rnd, inside, pathDist, (x, zz) => {
    if (Math.hypot(x - rx, zz - rz) < R + 1.2) return 0;
    let near = 0;
    for (const a of angles) near = Math.max(near, 1 - Math.hypot(x - (rx + Math.cos(a) * col.radius), zz - (rz + Math.sin(a) * col.radius)) / 6);
    return 0.35 + near * 0.65;
  });
  group.add(grass.mesh);
  updaters.push(grass.update);

  // ---------- летающие лепестки и пылинки вокруг колонн ----------
  if (z.petals !== false) {
    const pt = petalsAndDust(new THREE.Vector3(rx, 0, rz), col.radius + 5, z.petals?.count ?? 200, rnd, renderer);
    group.add(pt.points); updaters.push(pt.update);
  }

  // ---------- жаровня ----------
  if (z.brazier) {
    const [fx, fz] = z.brazier;
    const g = new THREE.LatheGeometry([
      [0, 0], [0.75, 0], [0.75, 0.12], [0.5, 0.22], [0.32, 0.3], [0.28, 0.85], [0.42, 0.95], [0.7, 1.15], [0.78, 1.32], [0.7, 1.36], [0.5, 1.2], [0, 1.18],
    ].map(([r, y]) => new THREE.Vector2(r, y)), 32);
    const m = new THREE.Mesh(g, stoneMat); m.position.set(fx, 0, fz);
    m.castShadow = m.receiveShadow = true; group.add(m);
    solid(bodyPoints(g).map(([x, zz]) => [x + fx, zz + fz]));
    const fire = fireAndSmoke(T, renderer, new THREE.Vector3(fx, 1.25, fz));
    group.add(fire.object);
    updaters.push(fire.update);
  }

  return { boxes, walk, update: (dt) => { for (const u of updaters) u(dt); } };
}

// ================= земля =================

function ground(z, T, inside, path) {
  const [cx, cz] = z.center, [w, h] = z.size, S = 1024;
  const cv = document.createElement('canvas'); cv.width = cv.height = S;
  const g = cv.getContext('2d');
  g.fillStyle = '#000'; g.fillRect(0, 0, S, S);
  const px = (x, zz) => [((x - (cx - w / 2)) / w) * S, ((zz - (cz - h / 2)) / h) * S];
  if (path.length > 1) { // тропа (R)
    g.strokeStyle = '#f00'; g.lineCap = g.lineJoin = 'round';
    g.lineWidth = ((z.pathWidth ?? 4) / w) * S; g.filter = `blur(${g.lineWidth * 0.2}px)`;
    g.beginPath(); g.moveTo(...px(path[0].x, path[0].y));
    for (const p of path) g.lineTo(...px(p.x, p.y));
    g.stroke(); g.filter = 'none';
  }
  const img = g.getImageData(0, 0, S, S), D = img.data;
  for (let y = 0; y < S; y++) for (let x = 0; x < S; x++) {
    const wx = cx - w / 2 + ((x + 0.5) / S) * w, wz = cz - h / 2 + ((y + 0.5) / S) * h, i = (y * S + x) * 4;
    D[i + 3] = inside(wx, wz) ? 255 : 0; // чёткий неровный край
  }
  g.putImageData(img, 0, 0);
  const mask = new THREE.CanvasTexture(cv); mask.colorSpace = THREE.NoColorSpace;
  const tiles = new THREE.Vector2(w / (z.tile ?? 5), h / (z.tile ?? 5));
  const grassN = T.grassN.clone(); grassN.repeat.copy(tiles); grassN.needsUpdate = true;
  const mat = new THREE.MeshStandardMaterial({ map: mask, alphaTest: 0.5, roughness: 1, normalMap: grassN, normalScale: new THREE.Vector2(0.8, 0.8) });
  mat.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, { grassMap: { value: T.grass }, dirtMap: { value: T.dirt }, uTiles: { value: tiles } });
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <map_pars_fragment>', `#include <map_pars_fragment>
        uniform sampler2D grassMap; uniform sampler2D dirtMap; uniform vec2 uTiles;`)
      .replace('#include <map_fragment>', `
        vec4 m = texture2D( map, vMapUv );
        vec2 tuv = vMapUv * uTiles;
        vec3 g = mix( texture2D( grassMap, tuv ).rgb, texture2D( grassMap, tuv * 0.31 + 0.17 ).rgb, 0.4 );
        vec3 d = mix( texture2D( dirtMap, tuv * 1.6 ).rgb, texture2D( dirtMap, tuv * 0.5 + 0.3 ).rgb, 0.35 );
        diffuseColor.rgb *= pow( mix( g, d, m.r ), vec3( 2.2 ) );
        diffuseColor.a *= m.a;
      `);
  };
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(w, h).rotateX(-Math.PI / 2), mat);
  mesh.position.set(cx, 0.03, cz); mesh.receiveShadow = true;
  return mesh;
}

// ================= колонна =================

/** Стела: прямоугольник с полукруглым верхом (или обломанным), с фаской. Лицевые стороны — резьба. */
function steleGeometry(W, H, D, brokenAt, rnd) {
  const arch = H * 0.14, s = new THREE.Shape();
  s.moveTo(-W / 2, 0); s.lineTo(W / 2, 0);
  if (brokenAt) { // обломанный верх — неровная линия
    s.lineTo(W / 2, brokenAt - 0.3);
    const n = 7; for (let k = 1; k < n; k++) s.lineTo(W / 2 - (W * k) / n, brokenAt + (rnd() - 0.5) * 0.9);
    s.lineTo(-W / 2, brokenAt - 0.1);
  } else {
    s.lineTo(W / 2, H - arch);
    s.absellipse(0, H - arch, W / 2, arch, 0, Math.PI, false);
  }
  s.lineTo(-W / 2, 0);
  const uv = { // лицевые стороны: вся плоскость стелы → вся текстура; бока — камень в метрах
    generateTopUV(g, v, a, b, c) {
      return [a, b, c].map((i) => new THREE.Vector2((v[i * 3] + W / 2) / W, v[i * 3 + 1] / H));
    },
    generateSideWallUV(g, v, a, b, c, d) {
      const P = (i) => [v[i * 3], v[i * 3 + 1], v[i * 3 + 2]];
      const [A, B, C, Dd] = [P(a), P(b), P(c), P(d)];
      const useX = Math.abs(A[1] - B[1]) < Math.abs(A[0] - B[0]);
      return [A, B, C, Dd].map((p) => new THREE.Vector2(useX ? p[0] : p[1], 1 - p[2]));
    },
  };
  const g = new THREE.ExtrudeGeometry(s, { depth: D, bevelEnabled: true, bevelThickness: 0.07, bevelSize: 0.07, bevelSegments: 3, curveSegments: 28, UVGenerator: uv });
  g.translate(0, 0, -D / 2);
  return g;
}

// ================= камни =================

function blockGeometry(w, h, d, N, rnd) {
  let g = new THREE.BoxGeometry(w * (0.85 + rnd() * 0.3), h * (0.85 + rnd() * 0.25), d * (0.9 + rnd() * 0.2), 4, 3, 3);
  g.deleteAttribute('normal'); g.deleteAttribute('uv');
  g = mergeVertices(g);
  const P = g.attributes.position, sx = rnd() * 50;
  for (let i = 0; i < P.count; i++) {
    const x = P.getX(i), y = P.getY(i), z = P.getZ(i), n = N(x * 2 + sx, y * 2, z * 2) * 0.06;
    P.setXYZ(i, x * (1 + n), y * (1 + n), z * (1 + n));
  }
  boxUV(g);
  g.computeVertexNormals();
  return g;
}

function addBoulder(group, mat, N, rnd, x, z, s) {
  let g = blob(N, rnd, 4, 0.28);
  g.scale(s * (1 + rnd() * 0.4), s * (0.6 + rnd() * 0.3), s * (1 + rnd() * 0.3));
  g.rotateY(rnd() * 6);
  boxUV(g);
  const m = new THREE.Mesh(g, mat); m.position.set(x, s * 0.2, z);
  m.castShadow = m.receiveShadow = true; group.add(m);
  return m;
}

/** Неровный шар (камень, крона, куст). */
function blob(N, rnd, detail, rough) {
  let g = new THREE.IcosahedronGeometry(1, detail);
  g.deleteAttribute('normal'); g.deleteAttribute('uv');
  g = mergeVertices(g);
  const P = g.attributes.position, o = rnd() * 100;
  for (let i = 0; i < P.count; i++) {
    const x = P.getX(i), y = P.getY(i), z = P.getZ(i);
    const n = 1 + rough * (N(x * 1.3 + o, y * 1.3, z * 1.3) + 0.5 * N(x * 3 + o, y * 3, z * 3));
    P.setXYZ(i, x * n, y * n, z * n);
  }
  g.computeVertexNormals();
  return g;
}

/** Развёртка «по кубу»: координаты в метрах — текстура камня одинакового масштаба на всём. */
function boxUV(g) {
  const P = g.attributes.position, uv = [];
  g.computeVertexNormals();
  const Nn = g.attributes.normal;
  for (let i = 0; i < P.count; i++) {
    const ax = Math.abs(Nn.getX(i)), ay = Math.abs(Nn.getY(i)), az = Math.abs(Nn.getZ(i));
    if (ay >= ax && ay >= az) uv.push(P.getX(i), P.getZ(i));
    else if (ax >= az) uv.push(P.getZ(i), P.getY(i));
    else uv.push(P.getX(i), P.getY(i));
  }
  g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
}

// ================= красное дерево =================

/** Белый изогнутый ствол и крона-«пламя»: шары вдоль S-образной кривой, вверху — язычок. */
function flameTree(H, rnd, N) {
  const lean = rnd() * Math.PI * 2, bend = 0.4 + rnd() * 0.5;
  const tc = new THREE.CatmullRomCurve3([
    new THREE.Vector3(0, -0.3, 0), new THREE.Vector3(Math.cos(lean) * 0.25, H * 0.15, Math.sin(lean) * 0.25),
    new THREE.Vector3(-Math.cos(lean) * 0.2 * bend, H * 0.3, -Math.sin(lean) * 0.2 * bend), new THREE.Vector3(0, H * 0.42, 0),
  ]);
  const trunk = tube(tc, (t) => 0.28 * (1 - t * 0.55) * (1 + 0.6 * Math.exp(-t * 12)), 32, 10, H * 0.4 / 1.5);
  // Крона-«пламя»: закрученный столб из «языков» — вытянутых изогнутых капель, которые
  // поднимаются по спирали и сужаются кверху (как мазки на концепте).
  const crown = [];
  const sw = rnd() * Math.PI * 2, n = 16;
  const axis = (t) => { const off = Math.sin(t * Math.PI * 1.5 + sw) * H * 0.1 * (0.2 + t); return [Math.cos(lean) * off, H * 0.45 + t * H * 0.55, Math.sin(lean) * off]; };
  for (let k = 0; k < n; k++) {
    const t = k / (n - 1);
    const R = H * 0.15 * Math.pow(1 - t, 0.7) + H * 0.025;                   // ширина столба на этой высоте
    const ang = t * Math.PI * 5 + sw + rnd() * 0.8;                          // спираль
    const [ax, ay, az] = axis(t);
    const tongue = flameTongue(N, rnd, R * (0.5 + rnd() * 0.25), R * (2.2 + rnd() * 1.2), ang);
    tongue.translate(ax + Math.cos(ang) * R * 0.45, ay - R * 0.4, az + Math.sin(ang) * R * 0.45);
    crown.push(tongue);
  }
  const core = blob(N, rnd, 2, 0.3); // плотная середина, чтобы не просвечивало
  const [c0x, c0y, c0z] = axis(0.2); core.scale(H * 0.12, H * 0.2, H * 0.12); core.translate(c0x, c0y, c0z);
  crown.push(core);
  const g = mergeGeometries(crown, false);
  paintFoliage(g, 'red', H * 0.42, H * 1.1);
  return { trunk, crown: g };
}

/** Цвет листвы: тёмная внизу и в глубине, яркая сверху и на освещённых боках. */
function paintFoliage(g, kind, y0, y1) {
  const P = g.attributes.position, Nn = g.attributes.normal, c = [];
  const pal = kind === 'red'
    ? [new THREE.Color('#5e130f'), new THREE.Color('#b8261a'), new THREE.Color('#f0532f')]
    : [new THREE.Color('#7a3a10'), new THREE.Color('#d9771f'), new THREE.Color('#ffb347')];
  g.computeBoundingBox();
  const lo = y0 ?? g.boundingBox.min.y, hi = y1 ?? g.boundingBox.max.y;
  const col = new THREE.Color();
  for (let i = 0; i < P.count; i++) {
    const t = Math.min(1, Math.max(0, (P.getY(i) - lo) / (hi - lo)));
    const up = Nn.getY(i) * 0.5 + 0.5;
    const k = Math.min(1, t * 0.6 + up * 0.55);
    col.copy(pal[0]).lerp(pal[1], Math.min(1, k * 1.6));
    if (k > 0.62) col.lerp(pal[2], (k - 0.62) / 0.38);
    c.push(col.r, col.g, col.b);
  }
  g.setAttribute('color', new THREE.Float32BufferAttribute(c, 3));
}

/** «Язык пламени»: вытянутая капля, загнутая кончиком вверх и по кругу (ang). */
function flameTongue(N, rnd, r, len, ang) {
  const g = blob(N, rnd, 2, 0.18);
  const P = g.attributes.position, bend = 0.5 + rnd() * 0.4;
  for (let i = 0; i < P.count; i++) {
    let x = P.getX(i), y = P.getY(i), z = P.getZ(i);
    const t = Math.min(1, Math.max(0, (y + 1.3) / 2.6)); // 0 — низ, 1 — кончик (шар после шума чуть больше 1)
    const k = Math.pow(1 - t, 0.6) * 0.9 + 0.1;  // сужение к кончику
    x *= r * k; z *= r * k; y = t * len;
    x += Math.sin(t * Math.PI * 0.9) * len * 0.12 + t * t * len * bend * 0.35; // изгиб наружу и вверх
    P.setXYZ(i, x, y, z);
  }
  g.rotateY(-ang);
  g.computeVertexNormals();
  return g;
}

function tube(curve, radius, segs, radial, vRepeat) {
  const frames = curve.computeFrenetFrames(segs, false), pos = [], uv = [], idx = [];
  const P = new THREE.Vector3(), d = new THREE.Vector3();
  for (let i = 0; i <= segs; i++) {
    const t = i / segs; curve.getPointAt(t, P);
    for (let j = 0; j <= radial; j++) {
      const a = (j / radial) * Math.PI * 2, r = radius(t);
      d.copy(frames.normals[i]).multiplyScalar(Math.cos(a)).addScaledVector(frames.binormals[i], Math.sin(a));
      pos.push(P.x + d.x * r, P.y + d.y * r, P.z + d.z * r); uv.push(j / radial, t * vRepeat);
    }
  }
  for (let i = 0; i < segs; i++) for (let j = 0; j < radial; j++) {
    const a = i * (radial + 1) + j, b = a + radial + 1; idx.push(a, b, a + 1, b, b + 1, a + 1);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx); g.computeVertexNormals();
  return g;
}

// ================= трава =================

/** Пучки травы — «карточки» крест-накрест, тысячи копий за один вызов отрисовки; качаются от ветра. */
function grassTufts(z, T, rnd, inside, pathDist, density) {
  const parts = [];
  for (let k = 0; k < 3; k++) { const p = new THREE.PlaneGeometry(1, 0.8); p.translate(0, 0.4, 0); p.rotateY((k * Math.PI) / 3); parts.push(p); }
  const geo = mergeGeometries(parts, false);
  const n = geo.attributes.normal; for (let i = 0; i < n.count; i++) n.setXYZ(i, 0, 1, 0); // свет как у земли — без тёмных изнанок
  const mat = new THREE.MeshLambertMaterial({ map: T.blades, alphaTest: 0.45, side: THREE.DoubleSide });
  const uTime = { value: 0 };
  mat.onBeforeCompile = (sh) => {
    sh.uniforms.uTime = uTime;
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nuniform float uTime;')
      .replace('#include <begin_vertex>', `#include <begin_vertex>
        vec4 ip = instanceMatrix[3];
        float sway = sin( uTime * 1.7 + ip.x * 0.35 + ip.z * 0.27 ) * 0.5 + sin( uTime * 3.1 + ip.x * 0.9 ) * 0.2;
        transformed.x += sway * 0.14 * uv.y; transformed.z += sway * 0.08 * uv.y;`);
    // Прозрачные места картинки хранятся чёрными; вдали (мип-уровни) чёрное подмешивается к травинкам
    // и они темнеют. Делим цвет на прозрачность — возвращаем настоящий цвет травинки.
    sh.fragmentShader = sh.fragmentShader.replace('#include <map_fragment>', `
      vec4 sampledDiffuseColor = texture2D( map, vMapUv );
      sampledDiffuseColor.rgb /= max( sampledDiffuseColor.a, 0.05 );
      diffuseColor *= sampledDiffuseColor;`)
      // Обратная сторона травинок не должна темнеть: нормаль у пучка всегда «вверх» (как у земли),
      // а для двусторонних материалов Three.js переворачивает её у изнанки — отключаем переворот.
      .replace('#include <normal_fragment_begin>', `
      float faceDirection = 1.0;
      vec3 normal = normalize( vNormal );
      vec3 nonPerturbedNormal = normal;`);
  };
  const [cx, cz] = z.center, [w, h] = z.size, count = z.grassCount ?? 9000;
  const mesh = new THREE.InstancedMesh(geo, mat, count);
  const m = new THREE.Matrix4(), q = new THREE.Quaternion(), s = new THREE.Vector3(), p = new THREE.Vector3(), c = new THREE.Color();
  let placed = 0;
  for (let tries = 0; placed < count && tries < count * 8; tries++) {
    const x = cx + (rnd() - 0.5) * w, zz = cz + (rnd() - 0.5) * h;
    if (!inside(x, zz, 1)) continue;
    const pd = pathDist(x, zz);
    if (pd < (z.pathWidth ?? 4) / 2 + 0.2) continue;
    const near = pd < (z.pathWidth ?? 4) / 2 + 2 ? 0.35 : 0; // гуще по краям тропы
    if (rnd() > Math.min(1, density(x, zz) + near)) continue;
    const sc = 0.4 + rnd() * 0.6;
    q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), rnd() * Math.PI);
    m.compose(p.set(x, 0, zz), q, s.set(sc * (0.8 + rnd() * 0.5), sc, sc * (0.8 + rnd() * 0.5)));
    mesh.setMatrixAt(placed, m);
    mesh.setColorAt(placed, c.setHSL(0.085 + rnd() * 0.04, 0.7, 0.6 + rnd() * 0.15).multiplyScalar(1.25)); // золотисто-оранжевая
    placed++;
  }
  mesh.count = placed;
  mesh.receiveShadow = true;
  mesh.frustumCulled = false;
  return { mesh, update: (dt) => { uTime.value += dt; } };
}

// ================= огонь и дым =================

function fireAndSmoke(T, renderer, at) {
  const obj = new THREE.Group();
  const light = new THREE.PointLight('#ff8a33', 25, 14, 1.6);
  light.position.copy(at).add(new THREE.Vector3(0, 0.6, 0));
  obj.add(light);
  const fire = particles(70, T.fire, THREE.AdditiveBlending, renderer);
  const smoke = particles(45, T.smoke, THREE.NormalBlending, renderer);
  obj.add(fire.points, smoke.points);
  const r = Math.random;
  const spawnFire = (p) => { p.x = at.x + (r() - 0.5) * 0.6; p.y = at.y; p.z = at.z + (r() - 0.5) * 0.6; p.vy = 1.2 + r() * 1.2; p.vx = (r() - 0.5) * 0.3; p.vz = (r() - 0.5) * 0.3; p.life = p.max = 0.5 + r() * 0.5; };
  const spawnSmoke = (p) => { p.x = at.x + (r() - 0.5) * 0.3; p.y = at.y + 0.9; p.z = at.z + (r() - 0.5) * 0.3; p.vy = 0.7 + r() * 0.5; p.vx = 0.25 + r() * 0.25; p.vz = (r() - 0.5) * 0.2; p.life = p.max = 3 + r() * 2.5; };
  fire.list.forEach((p) => { spawnFire(p); p.life *= r(); });
  smoke.list.forEach((p) => { spawnSmoke(p); p.life *= r(); });
  let time = 0;
  return {
    object: obj,
    update(dt) {
      time += dt;
      light.intensity = 22 + Math.sin(time * 17) * 3 + Math.sin(time * 7.3) * 4;
      fire.step(dt, spawnFire, (p, k) => { // k: 1 — только родилась, 0 — гаснет
        p.size = 0.55 * (0.4 + k * 0.8); p.a = Math.min(1, k * 2.2);
        p.c.setRGB(1, 0.35 + k * 0.55, 0.1 + k * 0.25);
      });
      smoke.step(dt, spawnSmoke, (p, k) => {
        p.vx *= 1 + dt * 0.1;
        p.size = 0.7 + (1 - k) * 2.8; p.a = Math.min(1, (1 - k) * 4) * k * 0.55;
        p.c.setRGB(0.3, 0.27, 0.25);
      });
    },
  };
}

/** Простые частицы-спрайты (свой шейдер: размер и прозрачность у каждой частицы свои). */
function particles(n, map, blending, renderer) {
  const pos = new Float32Array(n * 3), size = new Float32Array(n), alpha = new Float32Array(n), col = new Float32Array(n * 3);
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setAttribute('aSize', new THREE.BufferAttribute(size, 1));
  g.setAttribute('aAlpha', new THREE.BufferAttribute(alpha, 1));
  g.setAttribute('aColor', new THREE.BufferAttribute(col, 3));
  const mat = new THREE.ShaderMaterial({
    uniforms: { uMap: { value: map }, uScale: { value: 1 } },
    vertexShader: `attribute float aSize; attribute float aAlpha; attribute vec3 aColor; uniform float uScale;
      varying float vA; varying vec3 vC;
      void main(){ vec4 mv = modelViewMatrix * vec4(position,1.0); gl_Position = projectionMatrix * mv;
        gl_PointSize = aSize * uScale / -mv.z; vA = aAlpha; vC = aColor; }`,
    fragmentShader: `uniform sampler2D uMap; varying float vA; varying vec3 vC;
      void main(){ vec4 t = texture2D(uMap, gl_PointCoord); gl_FragColor = vec4(vC * t.rgb, t.a * vA); }`,
    transparent: true, depthWrite: false, blending,
  });
  const points = new THREE.Points(g, mat);
  points.frustumCulled = false;
  const list = Array.from({ length: n }, () => ({ x: 0, y: 0, z: 0, vx: 0, vy: 0, vz: 0, life: 0, max: 1, size: 0, a: 0, c: new THREE.Color() }));
  return {
    points, list,
    step(dt, spawn, shape) {
      const v = new THREE.Vector2(); renderer.getDrawingBufferSize(v);
      mat.uniforms.uScale.value = v.y * 0.866; // высота кадра / (2·tg(fov/2)) при fov 60°
      list.forEach((p, i) => {
        p.life -= dt;
        if (p.life <= 0) spawn(p);
        p.x += p.vx * dt; p.y += p.vy * dt; p.z += p.vz * dt;
        shape(p, p.life / p.max);
        pos[i * 3] = p.x; pos[i * 3 + 1] = p.y; pos[i * 3 + 2] = p.z;
        size[i] = p.size; alpha[i] = p.a; col[i * 3] = p.c.r; col[i * 3 + 1] = p.c.g; col[i * 3 + 2] = p.c.b;
      });
      for (const k of ['position', 'aSize', 'aAlpha', 'aColor']) g.attributes[k].needsUpdate = true;
    },
  };
}

// ================= мох на колоннах =================

/**
 * Мох снизу колонны: поднимается до высоты mossH (в метрах от низа колонны) рваным краем,
 * заходит выше в борозды резьбы и трещины, лежит пятнами на верхних гранях (обломы, верх арки).
 * Где мох — камень матовый и рельеф мягче.
 */
function addMoss(mat, T, mossH) {
  mat.onBeforeCompile = (sh) => {
    sh.uniforms.uMossMask = { value: T.mossMask };
    sh.uniforms.uMossColor = { value: T.moss };
    sh.uniforms.uMossH = { value: mossH };
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vMossP; varying vec3 vMossN;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvMossP = position; vMossN = normal;');
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <common>', `#include <common>
        uniform sampler2D uMossMask, uMossColor; uniform float uMossH;
        varying vec3 vMossP; varying vec3 vMossN;`)
      .replace('#include <map_fragment>', `#include <map_fragment>
        vec3 mAn = abs( normalize( vMossN ) );
        vec2 mUv = mAn.y > max( mAn.x, mAn.z ) ? vMossP.xz : ( mAn.x > mAn.z ? vMossP.zy : vMossP.xy );
        float mBig = texture2D( uMossMask, mUv * 0.32 ).r;          // большие пятна
        float mSmall = texture2D( uMossMask, mUv * 1.9 + 0.37 ).r;  // рваный край
        float mLum = dot( diffuseColor.rgb, vec3( 0.299, 0.587, 0.114 ) );
        float mEdge = uMossH + ( mBig - 0.5 ) * 1.4 + ( mSmall - 0.5 ) * 0.5 + clamp( 0.32 - mLum, 0.0, 0.3 ) * 2.5; // в бороздах — выше
        float mossAmt = 1.0 - smoothstep( mEdge - 0.12, mEdge + 0.12, vMossP.y );
        mossAmt = max( mossAmt, smoothstep( 0.55, 0.9, normalize( vMossN ).y ) * smoothstep( 0.5, 0.62, mBig * 0.7 + mSmall * 0.3 ) );
        mossAmt *= smoothstep( 0.18, 0.4, mSmall + mossAmt * 0.35 );
        vec3 mCol = texture2D( uMossColor, mUv * 0.8 ).rgb;
        diffuseColor.rgb = mix( diffuseColor.rgb, mCol * ( 0.9 + 0.35 * mSmall ), mossAmt );`)
      .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\nroughnessFactor = mix( roughnessFactor, 1.0, mossAmt );')
      .replace('#include <normal_fragment_maps>', '#include <normal_fragment_maps>\nnormal = normalize( mix( normal, nonPerturbedNormal, mossAmt * 0.6 ) );');
  };
}

// ================= лепестки и пылинки =================

/**
 * Оранжевые лепестки (кувыркаются) и светлые пылинки: ветер несёт их по кругу вокруг center
 * в радиусе R, у края круга и у земли/вверху они плавно исчезают. Всё движение — в шейдере.
 */
function petalsAndDust(center, R, count, rnd, renderer) {
  const nPetal = Math.round(count * 0.7);
  const pos = new Float32Array(count * 3), seed = new Float32Array(count * 4), col = new Float32Array(count * 3);
  const c = new THREE.Color();
  for (let i = 0; i < count; i++) {
    const petal = i < nPetal;
    pos[i * 3] = (rnd() * 2 - 1) * R; pos[i * 3 + 1] = 0.2 + rnd() * 5; pos[i * 3 + 2] = (rnd() * 2 - 1) * R;
    seed[i * 4] = rnd(); seed[i * 4 + 1] = rnd();
    seed[i * 4 + 2] = petal ? 0.15 + rnd() * 0.1 : 0.04 + rnd() * 0.04; // размер, м
    seed[i * 4 + 3] = petal ? 1 : 0;
    if (petal) c.setHSL(0.015 + rnd() * 0.075, 0.85, 0.42 + rnd() * 0.14);
    else c.setRGB(1, 0.86, 0.62);
    col[i * 3] = c.r; col[i * 3 + 1] = c.g; col[i * 3 + 2] = c.b;
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  g.setAttribute('aSeed', new THREE.BufferAttribute(seed, 4));
  g.setAttribute('aColor', new THREE.BufferAttribute(col, 3));
  const mat = new THREE.ShaderMaterial({
    uniforms: { uTime: { value: 0 }, uScale: { value: 1 }, uR: { value: R }, uCenter: { value: center }, uWind: { value: new THREE.Vector2(0.55, 0.22) } },
    vertexShader: `attribute vec4 aSeed; attribute vec3 aColor;
      uniform float uTime, uScale, uR; uniform vec3 uCenter; uniform vec2 uWind;
      varying vec3 vC; varying float vA, vKind, vSpin, vFlip;
      void main(){
        float sp = mix( 0.6, 1.0, aSeed.x ), t = uTime + aSeed.y * 100.0;
        vec3 p = position;
        p.xz += uWind * sp * uTime + vec2( sin( t * 0.8 + aSeed.y * 6.28 ), cos( t * 0.63 + aSeed.y * 4.1 ) ) * 0.7; // ветер + кружение
        p.y += sin( t * 1.1 ) * 0.25 - 0.16 * sp * uTime * aSeed.w;                                             // лепестки медленно падают
        p.xz = mod( p.xz + uR, 2.0 * uR ) - uR;
        p.y = 0.2 + mod( p.y - 0.2, 5.0 );
        vA = ( 1.0 - smoothstep( uR * 0.72, uR * 0.98, length( p.xz ) ) ) * smoothstep( 0.2, 0.7, p.y ) * ( 1.0 - smoothstep( 4.3, 5.2, p.y ) );
        vec4 mv = modelViewMatrix * vec4( p + uCenter, 1.0 );
        gl_Position = projectionMatrix * mv;
        gl_PointSize = aSeed.z * uScale / -mv.z;
        vC = aColor; vKind = aSeed.w;
        vSpin = t * ( 1.2 + aSeed.x * 2.0 ); vFlip = cos( t * ( 1.8 + aSeed.x * 2.5 ) );
      }`,
    fragmentShader: `varying vec3 vC; varying float vA, vKind, vSpin, vFlip;
      void main(){
        vec2 q = gl_PointCoord - 0.5;
        float a; vec3 col = vC;
        if ( vKind > 0.5 ) {               // лепесток: капля, крутится и переворачивается
          float cs = cos( vSpin ), sn = sin( vSpin );
          q = mat2( cs, -sn, sn, cs ) * q;
          q.x /= max( abs( vFlip ), 0.2 );
          float d = length( vec2( q.x * 2.3, q.y * 1.2 + q.x * q.x * 2.0 ) );
          a = 1.0 - smoothstep( 0.4, 0.5, d );
          col *= ( 0.7 + 0.3 * abs( vFlip ) ) * ( 1.1 - 0.4 * d );
        } else {                           // пылинка: мягкая светлая точка
          float d = length( q ) * 2.0;
          a = exp( -d * d * 5.0 ) * 0.75;
        }
        a *= vA;
        if ( a < 0.02 ) discard;
        gl_FragColor = vec4( col, a );
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
    transparent: true, depthWrite: false,
  });
  const points = new THREE.Points(g, mat);
  points.frustumCulled = false;
  const size = new THREE.Vector2();
  return {
    points,
    update(dt) {
      mat.uniforms.uTime.value = (mat.uniforms.uTime.value + dt) % 10000;
      renderer.getDrawingBufferSize(size);
      mat.uniforms.uScale.value = size.y * 0.866; // высота кадра / (2·tg(fov/2)) при fov 60°
    },
  };
}

// ================= мелочи =================

function spreadAngles(n, avoid, gap) {
  // n углов по кругу, равномерно, сдвигаем так, чтобы не попасть на тропу (avoid ± gap)
  let best = 0, bestD = -1;
  for (let s = 0; s < 64; s++) {
    const off = (s / 64) * ((Math.PI * 2) / n);
    let dmin = 9;
    for (let k = 0; k < n; k++) for (const a of avoid) {
      let d = Math.abs(((off + (k / n) * Math.PI * 2 - a + Math.PI * 3) % (Math.PI * 2)) - Math.PI);
      dmin = Math.min(dmin, d);
    }
    if (dmin > bestD) { bestD = dmin; best = off; }
  }
  return Array.from({ length: n }, (_, k) => best + (k / n) * Math.PI * 2);
}

function densePath(points, step) {
  if (points.length < 2) return [];
  const curve = new THREE.CatmullRomCurve3(points.map(([x, z]) => new THREE.Vector3(x, 0, z)));
  return curve.getSpacedPoints(Math.max(2, Math.round(curve.getLength() / step))).map((v) => new THREE.Vector2(v.x, v.z));
}

const lerp = (a, b, t) => a + (b - a) * t;

function seeded(seed) { let s = seed >>> 0; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); }

/** Плавный шум −1..1 в 3D. */
function makeNoise3(seed) {
  const o = seed * 17.17;
  const h = (a, b, c) => { let n = (a * 374761393 + b * 668265263 + c * 1274126177 + seed * 9176) | 0; n = (n ^ (n >>> 13)) * 1274126177; return ((n ^ (n >>> 16)) & 0xffff) / 32767.5 - 1; };
  const sm = (t) => t * t * (3 - 2 * t), l = (a, b, t) => a + (b - a) * t;
  return (x, y, z) => {
    x += o;
    const xi = Math.floor(x), yi = Math.floor(y), zi = Math.floor(z), u = sm(x - xi), v = sm(y - yi), w = sm(z - zi);
    return l(l(l(h(xi, yi, zi), h(xi + 1, yi, zi), u), l(h(xi, yi + 1, zi), h(xi + 1, yi + 1, zi), u), v),
      l(l(h(xi, yi, zi + 1), h(xi + 1, yi, zi + 1), u), l(h(xi, yi + 1, zi + 1), h(xi + 1, yi + 1, zi + 1), u), v), w);
  };
}
