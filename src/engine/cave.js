// Three.js: пещера начала игры (zone "cave"). Камень, карта пола и раскладку строит заранее
// tools/cave/build.py (assets/cave/*), здесь — материалы, вода, водопад, луч света из щели,
// светящиеся грибы, сталактиты, ступени и «привыкание глаз» к темноте.

import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { steleGeometry } from './ruins.js?v=release-36%20%2804904e4%29';
import { cutFloorRect } from './world.js?v=release-36%20%2804904e4%29';

const DIR = 'assets/cave/', TEX = 'assets/textures/cave/', RUINS = 'assets/textures/ruins/';

/**
 * @returns { boxes, ground(x, z) → высота пола | null, cameraClip(x, y, z) → в воздухе ли точка,
 *            shadowFocus(pos) → { center, area } | null, light() → 0 (темно) … 1 (снаружи), update(dt, ctx) }
 */
export async function buildCave(scene, z, bust, renderer) {
  const loader = new THREE.TextureLoader();
  const tex = async (name, srgb, dir = TEX) => {
    const t = await loader.loadAsync(bust(dir + name));
    t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
    t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.anisotropy = renderer.capabilities.getMaxAnisotropy();
    return t;
  };
  const [L, gridBuf, gltf, rock, rockN, flo, floN, waterN, flag, flagN, stone, stoneN, moss, mossN, ...steles] = await Promise.all([
    fetch(bust(DIR + 'cave.json')).then((r) => r.json()),
    fetch(bust(DIR + 'grid.bin')).then((r) => r.arrayBuffer()),
    new GLTFLoader().loadAsync(bust(DIR + 'cave.glb')),
    tex('rock_color.jpg', true), tex('rock_normal.jpg', false), tex('floor_color.jpg', true), tex('floor_normal.jpg', false),
    tex('water_normal.jpg', false), tex('flag_color.jpg', true), tex('flag_normal.jpg', false),
    tex('stone_color.jpg', true, RUINS), tex('stone_normal.jpg', false, RUINS),
    tex('floor_color.jpg', true, 'assets/textures/forest/'), tex('floor_normal.jpg', false, 'assets/textures/forest/'),
    ...[0, 1, 2].flatMap((i) => [tex(`stele${i}_color.jpg`, true, RUINS), tex(`stele${i}_normal.jpg`, false, RUINS)]),
  ]);
  const grid = makeGrid(L.grid, gridBuf);
  const group = new THREE.Group();
  group.name = 'Cave';
  scene.add(group);
  const updaters = [];
  const time = { value: 0 };

  // ---------- камень ----------
  const hemiComp = { value: 1 };
  const rockMat = rockMaterial({ side: rock, sideN: rockN, top: flo, topN: floN, rs: 0.3, ts: 0.42, flag, flagN, hall: L.hall, moss, mossN }, hemiComp);
  // камень храма (тёсаный) и резные лица с иероглифами — как у колонн у руин
  const stoneMat = rockMaterial({ side: stone, sideN: stoneN, top: stone, topN: stoneN, rs: 0.33, ts: 0.33 }, hemiComp);
  const glyphMats = [0, 1, 2].map((i) => caveLit(new THREE.MeshStandardMaterial({
    map: steles[i * 2], normalMap: steles[i * 2 + 1], normalScale: new THREE.Vector2(1.5, 1.5), roughness: 0.88,
  }), hemiComp, `glyph${i}`));
  gltf.scene.traverse((o) => {
    if (!o.isMesh) return;
    o.material = rockMat; o.castShadow = o.receiveShadow = true;
  });
  group.add(gltf.scene);
  group.add(stairsMesh(L, rockMat, grid));
  group.add(stalactitesMesh(L, rockMat, grid));
  group.add(templeParts(L, stoneMat, glyphMats, grid));
  group.add(basinRim(L, stoneMat, grid));

  // ---------- вода ----------
  const waterEnv = darkEnvironment(renderer, L.sun);
  group.add(poolMesh(L, waterN, waterEnv, time));
  group.add(streamMesh(L, waterN, waterEnv, time));
  const fall = waterfall(L, time, renderer);
  group.add(fall.group); updaters.push(fall.update);

  // ---------- луч солнца из щели, пылинки в нём ----------
  const shaft = lightShaft(L, time, renderer);
  group.add(shaft.group); updaters.push(shaft.update);
  const bounce = new THREE.PointLight('#ffe0b0', 9, 15, 2); // свет, отражённый от освещённого пятна
  bounce.position.set(...L.bounce);
  group.add(bounce);

  // ---------- светящиеся грибы ----------
  const m = mushrooms(L);
  group.add(m.group);

  // ---------- пол-полигон над пещерой не нужен ----------
  cutFloorRect(scene, L.region);

  // ---------- глаза привыкают к темноте ----------
  const hemi = scene.children.find((o) => o.isHemisphereLight);
  const hemiBase = hemi ? hemi.intensity : 1, expBase = renderer.toneMappingExposure;
  const DARK = z.darkness ?? 0.05, EXP = z.exposureInside ?? 1.9;
  let adapt = 1;
  const inRegion = (p) => p.x > L.region[0] && p.x < L.region[2] && p.z > L.region[1] && p.z < L.region[3];

  return {
    boxes: [grid.obstacle],
    ground: grid.ground,
    cameraClip: grid.clip,
    spawn: L.spawn,
    light: () => adapt,
    shadowFocus: (p) => (inRegion(p) && p.y < -0.5 ? { center: new THREE.Vector3(6, -6, 62), area: 36 } : null),
    update(dt, ctx = {}) {
      time.value += dt;
      for (const u of updaters) u(dt, ctx);
      const p = ctx.player?.pos;
      const target = p ? (grid.inside(p.x, p.z) ? grid.skyAt(p.x, p.z) : 1) : 1;
      adapt += (target - adapt) * Math.min(1, dt * 1.6);
      const k = DARK + (1 - DARK) * adapt;
      if (hemi) hemi.intensity = hemiBase * k;
      hemiComp.value = 1 / k;                    // камень сам знает, сколько неба видит
      renderer.toneMappingExposure = expBase * (EXP + (1 - EXP) * adapt);
    },
  };
}

// ================= карта пола (2.5D) =================

function makeGrid(g, buf) {
  const n = g.nx * g.nz;
  const floor = new Float32Array(buf, 0, n), ceil = new Float32Array(buf, 4 * n, n);
  const sky = new Float32Array(buf, 8 * n, n), walk = new Uint8Array(buf, 12 * n, n);
  const X1 = g.x0 + (g.nx - 1) * g.cell, Z1 = g.z0 + (g.nz - 1) * g.cell;
  const inside = (x, z) => x >= g.x0 && x <= X1 && z >= g.z0 && z <= Z1;
  // по 4 соседним клеткам, только проходимым (иначе у стены пол «прилипнет» к скале)
  const bil = (arr, x, z, fallback) => {
    const fx = (x - g.x0) / g.cell, fz = (z - g.z0) / g.cell;
    const i = Math.min(g.nx - 2, Math.max(0, Math.floor(fx))), j = Math.min(g.nz - 2, Math.max(0, Math.floor(fz)));
    const tx = fx - i, tz = fz - j;
    let s = 0, w = 0;
    for (const [di, dj, ww] of [[0, 0, (1 - tx) * (1 - tz)], [1, 0, tx * (1 - tz)], [0, 1, (1 - tx) * tz], [1, 1, tx * tz]]) {
      const k = (j + dj) * g.nx + i + di;
      if (!walk[k]) continue;
      s += arr[k] * ww; w += ww;
    }
    if (w > 1e-4) return s / w;
    const k = Math.round(fz) * g.nx + Math.round(fx);
    return fallback ?? arr[Math.max(0, Math.min(n - 1, k))];
  };
  const cellAt = (x, z) => {
    const i = Math.round((x - g.x0) / g.cell), j = Math.round((z - g.z0) / g.cell);
    return (i < 0 || j < 0 || i >= g.nx || j >= g.nz) ? -1 : j * g.nx + i;
  };
  return {
    inside,
    ground: (x, z) => (inside(x, z) ? bil(floor, x, z) : null),
    skyAt: (x, z) => bil(sky, x, z, 0),
    clip(x, y, z) {
      const k = cellAt(x, z);
      if (k < 0) return y > 0.15;
      return y > floor[k] + 0.15 && y < ceil[k] - 0.2;
    },
    obstacle: { kind: 'grid', x0: g.x0, z0: g.z0, cell: g.cell, nx: g.nx, nz: g.nz, walk },
  };
}

// ================= материал камня =================

/**
 * Свет в пещере для любого материала: цвет вершин R — затенение в углах, B — сколько неба видно
 * (столько рассеянного света и получаем; uHemiComp снимает общее затемнение, когда герой внутри).
 */
function patchCaveLight(sh, hemiComp) {
  sh.uniforms.uHemiComp = hemiComp;
  sh.vertexShader = sh.vertexShader
    .replace('#include <common>', '#include <common>\nattribute vec4 color;\nvarying vec4 vCave;')
    .replace('#include <project_vertex>', '#include <project_vertex>\nvCave = color;');
  sh.fragmentShader = sh.fragmentShader
    .replace('#include <common>', '#include <common>\nuniform float uHemiComp; varying vec4 vCave;')
    .replace('#include <lights_fragment_begin>', THREE.ShaderChunk.lights_fragment_begin.replace(
      'irradiance += getHemisphereLightIrradiance( hemisphereLights[ i ], geometryNormal );',
      'irradiance += getHemisphereLightIrradiance( hemisphereLights[ i ], geometryNormal ) * max( vCave.b, 0.07 ) * uHemiComp;'))
    .replace('#include <aomap_fragment>', `#include <aomap_fragment>
      reflectedLight.indirectDiffuse *= vCave.r; reflectedLight.indirectSpecular *= vCave.r;`);
}

function caveLit(mat, hemiComp, key) {
  mat.onBeforeCompile = (sh) => patchCaveLight(sh, hemiComp);
  mat.customProgramCacheKey = () => 'cave-lit-' + key;
  return mat;
}

/**
 * Камень без развёртки (трипланарно): стены — side, горизонтальные места — top. В зале храма (hall)
 * вместо осадка — каменные плиты (flag), местами под пылью. Цвет вершин: G — влажность
 * (темнее и глянцевее), A — оттенок; R и B — см. patchCaveLight.
 */
function rockMaterial(T, hemiComp) {
  const mat = new THREE.MeshStandardMaterial({ color: '#ffffff', roughness: 0.9, metalness: 0 });
  const hall = T.hall;
  mat.onBeforeCompile = (sh) => {
    patchCaveLight(sh, hemiComp);
    Object.assign(sh.uniforms, {
      uRock: { value: T.side }, uRockN: { value: T.sideN }, uFloor: { value: T.top }, uFloorN: { value: T.topN },
      uFlag: { value: T.flag ?? T.top }, uFlagN: { value: T.flagN ?? T.topN },
      uMoss: { value: T.moss ?? T.top }, uMossN: { value: T.mossN ?? T.topN }, uMossOn: { value: T.moss ? 1 : 0 },
      uHall: { value: hall ? new THREE.Vector4(hall.c[0], hall.c[1], hall.r[0], hall.r[1]) : new THREE.Vector4(0, 0, 0.001, 0.001) },
      uHallY: { value: hall ? hall.floor + 0.9 : -999 },
    });
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vWPos; varying vec3 vWNrm;')
      .replace('#include <project_vertex>', `#include <project_vertex>
        vWPos = ( modelMatrix * vec4( transformed, 1.0 ) ).xyz;
        vWNrm = normalize( mat3( modelMatrix ) * objectNormal );`);
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <common>', `#include <common>
        uniform sampler2D uRock, uRockN, uFloor, uFloorN, uFlag, uFlagN, uMoss, uMossN; uniform vec4 uHall; uniform float uHallY, uMossOn;
        varying vec3 vWPos; varying vec3 vWNrm;
        const float RS = ${T.rs.toFixed(3)}; const float FS = ${T.ts.toFixed(3)}; const float GS = 0.208;
        float ch2( vec2 p ) { return fract( sin( dot( p, vec2( 127.1, 311.7 ) ) ) * 43758.5453 ); }
        float cvn( vec2 p ) { vec2 i = floor( p ), f = fract( p ); f = f * f * ( 3.0 - 2.0 * f );
          return mix( mix( ch2( i ), ch2( i + vec2( 1, 0 ) ), f.x ), mix( ch2( i + vec2( 0, 1 ) ), ch2( i + vec2( 1, 1 ) ), f.x ), f.y ); }`)
      .replace('#include <map_fragment>', `
        vec3 cwn = normalize( vWNrm );
        vec3 bw = pow( abs( cwn ), vec3( 4.0 ) ); bw /= ( bw.x + bw.y + bw.z );
        float topW = smoothstep( 0.42, 0.8, cwn.y );
        vec2 hq = ( vWPos.xz - uHall.xy ) / uHall.zw;
        float flagW = topW * ( 1.0 - smoothstep( 0.86, 0.98, dot( hq, hq ) ) ) * ( 1.0 - step( uHallY, vWPos.y ) )
          * smoothstep( 0.28, 0.5, cvn( vWPos.xz * 0.32 ) * 0.7 + cvn( vWPos.xz * 1.1 ) * 0.3 );
        vec3 cX = texture2D( uRock, vWPos.zy * RS ).rgb;
        vec3 cZ = texture2D( uRock, vWPos.xy * RS ).rgb;
        // снаружи на верхушке скалы — лесная подстилка с мхом (холм в лесу)
        float outW = uMossOn * smoothstep( 0.35, 0.7, vCave.b ) * smoothstep( 0.2, 1.2, vWPos.y );   // снаружи пещеры
        float mossW = outW * smoothstep( 0.35, 0.6, cvn( vWPos.xz * 0.21 ) * 0.45 + cwn.y * 0.75 );
        vec3 cTop = mix( mix( texture2D( uFloor, vWPos.xz * FS ).rgb, texture2D( uFlag, vWPos.xz * GS ).rgb, flagW ),
                         texture2D( uMoss, vWPos.xz * 0.2 ).rgb * 1.1, mossW );
        vec3 cY = mix( texture2D( uRock, vWPos.xz * RS ).rgb, cTop, topW );
        vec3 cc = cX * bw.x + cY * bw.y + cZ * bw.z;
        cc *= mix( 1.0, 1.75, outW * ( 1.0 - topW ) );               // снаружи камень обветренный, светлее
        // мох и по крутым местам — пятнами
        cc = mix( cc, texture2D( uMoss, vWPos.xz * 0.2 + vWPos.y * 0.1 ).rgb * 0.95, outW * ( 1.0 - topW ) * smoothstep( 0.55, 0.75, cvn( vWPos.xz * 0.35 + vWPos.y * 0.3 ) ) * 0.85 );
        float wet = vCave.g;
        cc *= mix( 0.84, 1.16, vCave.a ) * mix( 1.0, 0.5, wet * ( 1.0 - outW ) );
        diffuseColor.rgb *= cc;`)
      .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
        roughnessFactor = mix( 0.93, 0.16, wet * wet * 0.7 + wet * 0.3 );`)
      .replace('#include <normal_fragment_maps>', `
        vec3 tX = texture2D( uRockN, vWPos.zy * RS ).xyz * 2.0 - 1.0;
        vec3 tZ = texture2D( uRockN, vWPos.xy * RS ).xyz * 2.0 - 1.0;
        vec3 tTop = mix( mix( texture2D( uFloorN, vWPos.xz * FS ).xyz, texture2D( uFlagN, vWPos.xz * GS ).xyz, flagW ),
                         texture2D( uMossN, vWPos.xz * 0.2 ).xyz, mossW );
        vec3 tY = mix( texture2D( uRockN, vWPos.xz * RS ).xyz, tTop, topW ) * 2.0 - 1.0;
        tX = vec3( tX.xy + cwn.zy, abs( tX.z ) * cwn.x );
        tY = vec3( tY.xy + cwn.xz, abs( tY.z ) * cwn.y );
        tZ = vec3( tZ.xy + cwn.xy, abs( tZ.z ) * cwn.z );
        vec3 nW = normalize( tX.zyx * bw.x + tY.xzy * bw.y + tZ.xyz * bw.z );
        normal = normalize( ( viewMatrix * vec4( nW, 0.0 ) ).xyz );`);
  };
  mat.customProgramCacheKey = () => 'cave-rock-' + T.rs + (hall ? '-hall' : '');
  return mat;
}

/** Добавить геометрии цвет вершин для камня: затенение, влажность, небо (из карты), оттенок. */
function paintRock(g, ao, wet, grid, tint) {
  const P = g.attributes.position, c = new Uint8Array(P.count * 4);
  for (let i = 0; i < P.count; i++) {
    const x = P.getX(i), z = P.getZ(i);
    const sky = grid.inside(x, z) ? grid.skyAt(x, z) : 1;
    c.set([ao * 255, wet * 255, Math.min(1, sky) * 255, tint * 255], i * 4);
  }
  g.setAttribute('color', new THREE.BufferAttribute(c, 4, true));
  return g;
}

// ================= ступени =================

function stairsMesh(L, mat, grid) {
  const rnd = seeded(5);
  const parts = [];
  for (const [cx, top, zc, run] of L.stairs) {
    const w = L.stairWidth, h = 0.75, d = run + 0.16;
    const g = new THREE.BoxGeometry(w, h, d, 16, 2, 3);
    const P = g.attributes.position, v = new THREE.Vector3();
    for (let i = 0; i < P.count; i++) {
      v.fromBufferAttribute(P, i);
      // сколы и стёртые края: верхняя кромка круглее, особенно посередине (где ходили)
      const edgeZ = Math.abs(v.z) / (d / 2), top_ = v.y > 0;
      const wear = top_ ? (edgeZ > 0.99 ? 0.05 + 0.05 * (1 - Math.abs(v.x) / (w / 2)) : 0.0) : 0;
      v.y -= wear + (top_ ? Math.abs(noise1(v.x * 1.7 + zc * 3.1)) * 0.025 : 0);
      v.z += (rnd() - 0.5) * 0.03; v.x += (rnd() - 0.5) * 0.03;
      P.setXYZ(i, v.x, v.y, v.z);
    }
    g.computeVertexNormals();
    g.rotateY((rnd() - 0.5) * 0.03);
    g.translate(cx + (rnd() - 0.5) * 0.12, top - h / 2 + (rnd() - 0.5) * 0.02, zc);
    parts.push(paintRock(g.toNonIndexed(), 0.9, 0.12, grid, 0.45 + rnd() * 0.25));
  }
  const mesh = new THREE.Mesh(mergeGeometries(parts.map(stripUv), false), mat);
  mesh.castShadow = mesh.receiveShadow = true;
  mesh.name = 'CaveStairs';
  return mesh;
}

// ================= храм =================

/** Тёсаный блок со сколами по краям (вершины чуть сдвинуты шумом). */
function chippedBox(w, h, d, rnd, seg = 3) {
  const g = new THREE.BoxGeometry(w, h, d, seg, seg, seg);
  const P = g.attributes.position, k = rnd() * 100;
  for (let i = 0; i < P.count; i++) {
    const x = P.getX(i), y = P.getY(i), z = P.getZ(i);
    const edge = (Math.abs(x) > w / 2 - 1e-3) + (Math.abs(y) > h / 2 - 1e-3) + (Math.abs(z) > d / 2 - 1e-3);
    if (edge < 2) continue;                                  // только рёбра и углы
    const n = 0.5 + 0.5 * Math.sin(x * 7.1 + y * 5.3 + z * 6.7 + k);
    const c = 0.05 + 0.07 * n;
    P.setXYZ(i, x - Math.sign(x) * c * (Math.abs(x) > w / 2 - 1e-3), y - Math.sign(y) * c * (Math.abs(y) > h / 2 - 1e-3), z - Math.sign(z) * c * (Math.abs(z) > d / 2 - 1e-3));
  }
  g.computeVertexNormals();
  return g;
}

/** Ствол колонны: лица с иероглифами (панель повторяется по высоте), верх и низ — камень. Обломанный верх — рваный. */
function shaftGeometry(w, h, broken, rnd) {
  const g = new THREE.BoxGeometry(w, h, w, 2, Math.max(2, Math.round(h * 1.5)), 2);
  const P = g.attributes.position, uv = g.attributes.uv, rep = h / (w / 0.375);
  for (let i = 0; i < uv.count; i++) uv.setY(i, uv.getY(i) * rep);
  if (broken) {
    for (let i = 0; i < P.count; i++) {
      if (P.getY(i) < h / 2 - 1e-3) continue;
      const x = P.getX(i), z = P.getZ(i);
      P.setY(i, h / 2 - (0.15 + 0.6 * (0.5 + 0.5 * Math.sin(x * 4.3 + z * 3.1 + rnd() * 0.01 + 1.7))));
    }
  }
  g.computeVertexNormals();
  return g;
}

function templeParts(L, stone, glyph, grid) {
  const group = new THREE.Group();
  group.name = 'Temple';
  const rnd = seeded(13);
  const put = (geo, mats, x, y, z, yaw = 0, rx = 0, rz = 0) => {
    geo.applyMatrix4(new THREE.Matrix4().compose(new THREE.Vector3(x, y, z),
      new THREE.Quaternion().setFromEuler(new THREE.Euler(rx, yaw, rz, 'YXZ')), new THREE.Vector3(1, 1, 1)));
    paintRock(geo, 0.92, 0.1, grid, 0.35 + rnd() * 0.35);
    const m = new THREE.Mesh(geo, mats);
    m.castShadow = m.receiveShadow = true;
    group.add(m);
  };
  const faces = (v) => [glyph[v], glyph[v], stone, stone, glyph[v], glyph[v]]; // +x −x +y −y +z −z
  for (const t of L.temple) {
    if (t.t === 'pillar') {
      const base = 0.55, cap = t.broken ? 0 : 0.5;
      put(chippedBox(t.w + 0.36, base, t.w + 0.36, rnd), stone, t.x, t.y + base / 2 - 0.05, t.z, t.yaw);
      const sh = t.h - base - cap;
      if (sh > 0.3) put(shaftGeometry(t.w, sh, t.broken, rnd), faces(t.v), t.x, t.y + base + sh / 2 - 0.02, t.z, t.yaw);
      if (cap) put(chippedBox(t.w + 0.42, cap, t.w + 0.42, rnd), stone, t.x, t.y + t.h - cap / 2, t.z, t.yaw);
    } else if (t.t === 'drum') {      // кусок упавшей колонны — лежит
      const g = shaftGeometry(t.w, t.len, true, rnd);
      g.rotateZ(Math.PI / 2);
      put(g, faces(t.v), t.x, t.y, t.z, t.yaw, t.roll ?? 0);
    } else if (t.t === 'panel') {     // резная плита у стены
      const g = steleGeometry(t.w, t.h, t.d, t.broken || null, rnd);
      put(g, [glyph[t.v], stone], t.x, t.y, t.z, t.yaw, t.tilt ?? 0);
    } else if (t.t === 'lintel') {
      put(chippedBox(t.len, t.h, t.d, rnd, 4), stone, t.x, t.y, t.z, t.yaw, 0, t.rz ?? 0);
    } else if (t.t === 'block') {
      put(chippedBox(t.w, t.h, t.d, rnd), stone, t.x, t.y, t.z, t.yaw, 0, t.rz ?? 0);
    } else if (t.t === 'spout') {     // жёлоб: дно и бортики, выходит из стены в сторону чаши (локальная +z)
      const parts = [
        [chippedBox(0.84, 0.2, t.len, rnd), 0, -0.22, t.len / 2],
        [chippedBox(0.18, 0.42, t.len, rnd), -0.34, -0.03, t.len / 2],
        [chippedBox(0.18, 0.42, t.len, rnd), 0.34, -0.03, t.len / 2],
        [chippedBox(1.5, 1.1, 0.5, rnd), 0, 0.05, 0.05],
      ];
      for (const [g, x, y, z] of parts) { g.translate(x, y, z); put(g, stone, t.x, t.y, t.z, t.yaw); }
    }
  }
  return group;
}

/** Край каменной чаши: блоки по кругу, в сторону хода — пролом (там вытекает ручей); часть блоков сдвинута. */
function basinRim(L, stone, grid) {
  const P = L.pool, rnd = seeded(21), parts = [];
  const r0 = P.r, r1 = P.r + P.rim, H = P.rimH + (P.floor - P.bottom) + 0.06;
  for (const [a0, a1, low] of P.blocks) {                // те же блоки, что в карте проходимости
    const sh = new THREE.Shape(), n = 6;
    for (let i = 0; i <= n; i++) { const a = a0 + (a1 - a0) * (i / n); const v = [Math.cos(a) * r0, -Math.sin(a) * r0]; i ? sh.lineTo(...v) : sh.moveTo(...v); }
    for (let i = n; i >= 0; i--) { const a = a0 + (a1 - a0) * (i / n); sh.lineTo(Math.cos(a) * r1, -Math.sin(a) * r1); }
    const g = new THREE.ExtrudeGeometry(sh, { depth: H - low, bevelEnabled: true, bevelThickness: 0.03, bevelSize: 0.03, bevelSegments: 1 });
    g.rotateX(-Math.PI / 2);
    g.rotateY((rnd() - 0.5) * 0.03);
    g.translate(P.c[0] + (rnd() - 0.5) * 0.05, P.bottom - 0.05 - rnd() * 0.04, P.c[1] + (rnd() - 0.5) * 0.05);
    parts.push(stripUv(paintRock(g, 0.9, 0.55, grid, 0.4 + rnd() * 0.3)));
  }
  const mesh = new THREE.Mesh(mergeGeometries(parts, false), stone);
  mesh.castShadow = mesh.receiveShadow = true;
  mesh.name = 'BasinRim';
  return mesh;
}

// ================= сталактиты =================

function stalactitesMesh(L, mat, grid) {
  const rnd = seeded(9), parts = [];
  for (const [x, y, z, len, r] of L.stalactites) {
    const pts = [];
    const n = 9;
    for (let k = 0; k <= n; k++) {
      const t = k / n;
      const rad = r * Math.pow(1 - t, 1.35) * (1 + 0.12 * Math.sin(t * 9 + x * 3)) + (k === n ? 0 : 0.004);
      pts.push(new THREE.Vector2(Math.max(0, rad), -t * len));
    }
    pts.reverse(); // снизу вверх — тогда грани смотрят наружу
    const g = new THREE.LatheGeometry(pts, 9);
    g.rotateZ((rnd() - 0.5) * 0.08); g.rotateX((rnd() - 0.5) * 0.08);
    g.translate(x, y, z);
    parts.push(stripUv(paintRock(g.toNonIndexed(), 0.75, 0.8, grid, 0.3 + rnd() * 0.4)));
  }
  const mesh = new THREE.Mesh(mergeGeometries(parts, false), mat);
  mesh.castShadow = true; mesh.receiveShadow = true;
  mesh.name = 'Stalactites';
  return mesh;
}

// ================= вода =================

/** Отражения для воды: тёмная пещера и яркое пятно щели в стороне солнца. */
function darkEnvironment(renderer, sun) {
  const s = new THREE.Scene();
  s.add(new THREE.Mesh(new THREE.SphereGeometry(10, 24, 12), new THREE.MeshBasicMaterial({ color: '#06090b', side: THREE.BackSide })));
  const crack = new THREE.Mesh(new THREE.SphereGeometry(1.4, 16, 8), new THREE.MeshBasicMaterial({ color: new THREE.Color(5, 4.6, 4) }));
  crack.position.set(...sun).multiplyScalar(8);
  s.add(crack);
  const pm = new THREE.PMREMGenerator(renderer);
  const env = pm.fromScene(s, 0.03).texture;
  pm.dispose();
  return env;
}

function waterMaterial(waterN, env, time, flow, scale) {
  const mat = new THREE.MeshStandardMaterial({
    color: '#0b2a31', roughness: 0.05, metalness: 0, transparent: true, opacity: 0.82,
    normalMap: waterN, normalScale: new THREE.Vector2(0.5, 0.5), envMap: env, envMapIntensity: 1.0, depthWrite: false,
  });
  mat.onBeforeCompile = (sh) => {
    sh.uniforms.uTime = time;
    sh.uniforms.uFlow = { value: new THREE.Vector2(...flow) };
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <common>', '#include <common>\nuniform float uTime; uniform vec2 uFlow;')
      .replace('vec3 mapN = texture2D( normalMap, vNormalMapUv ).xyz * 2.0 - 1.0;', `
        vec3 mA = texture2D( normalMap, vNormalMapUv * ${scale.toFixed(2)} + uFlow * uTime ).xyz * 2.0 - 1.0;
        vec3 mB = texture2D( normalMap, vNormalMapUv * ${(scale * 1.7).toFixed(2)} - uFlow.yx * uTime * 0.7 + 0.37 ).xyz * 2.0 - 1.0;
        vec3 mapN = normalize( vec3( mA.xy + mB.xy, mA.z * mB.z ) );`);
  };
  mat.customProgramCacheKey = () => `cave-water-${flow.join(',')}-${scale}`;
  return mat;
}

function poolMesh(L, waterN, env, time) {
  const { c, r, level } = L.pool, sh = new THREE.Shape(), n = 56;
  for (let k = 0; k <= n; k++) {
    const a = (k / n) * Math.PI * 2, rr = r * (0.97 + 0.08 * Math.sin(a * 3 + 1) + 0.05 * Math.sin(a * 7));
    const x = Math.cos(a) * rr, y = Math.sin(a) * rr;
    k ? sh.lineTo(x, y) : sh.moveTo(x, y);
  }
  const g = new THREE.ShapeGeometry(sh, 4);
  g.rotateX(-Math.PI / 2);
  const P = g.attributes.position, uv = g.attributes.uv;
  for (let i = 0; i < P.count; i++) uv.setXY(i, (P.getX(i) + c[0]) * 0.35, (P.getZ(i) + c[1]) * 0.35);
  g.translate(c[0], level, c[1]);
  const mesh = new THREE.Mesh(g, waterMaterial(waterN, env, time, [0.012, 0.008], 1));
  mesh.receiveShadow = true;
  mesh.renderOrder = 2;
  return mesh;
}

function streamMesh(L, waterN, env, time) {
  const pc = L.pool.c;
  const pts = L.stream.map(([x, y, z]) => new THREE.Vector3(x, Math.hypot(x - pc[0], z - pc[1]) < L.pool.r ? L.pool.level - 0.005 : y, z));
  const curve = new THREE.CatmullRomCurve3(pts, false, 'centripetal');
  const N = 160, half = 0.62, pos = [], uv = [], idx = [];
  let len = 0, prev = null;
  for (let k = 0; k <= N; k++) {
    const t = k / N, p = curve.getPointAt(t), d = curve.getTangentAt(t);
    if (prev) len += p.distanceTo(prev);
    prev = p;
    const side = new THREE.Vector3(-d.z, 0, d.x).normalize();
    const w = half * (0.9 + 0.15 * Math.sin(t * 23));
    pos.push(p.x + side.x * w, p.y, p.z + side.z * w, p.x - side.x * w, p.y, p.z - side.z * w);
    uv.push(len * 0.4, 0, len * 0.4, 0.5);
    if (k < N) { const a = k * 2; idx.push(a, a + 2, a + 1, a + 1, a + 2, a + 3); }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx); g.computeVertexNormals();
  // ориентация треугольников — вверх
  if (g.attributes.normal.getY(0) < 0) { const I = g.index.array; for (let i = 0; i < I.length; i += 3) [I[i + 1], I[i + 2]] = [I[i + 2], I[i + 1]]; g.computeVertexNormals(); }
  const mesh = new THREE.Mesh(g, waterMaterial(waterN, env, time, [-0.35, 0.0], 1));
  mesh.receiveShadow = true;
  mesh.renderOrder = 2;
  return mesh;
}

// ================= водопад =================

function waterfall(L, time, renderer) {
  const F = L.fall, top = new THREE.Vector3(...F.top), dir = new THREE.Vector3(...F.dir);
  const side = new THREE.Vector3(-dir.z, 0, dir.x);
  const rows = 40, cols = 8, pos = [], uv = [], idx = [];
  const v0 = 0.9, g = 9.8, tEnd = Math.sqrt((2 * (top.y - F.bottom)) / g);
  for (let r = 0; r <= rows; r++) {
    const t = (r / rows) * tEnd, f = r / rows;
    const c = top.clone().addScaledVector(dir, 0.08 + v0 * t);
    c.y = top.y - 0.5 * g * t * t;
    const w = F.width * (0.5 + 0.5 * (0.85 + 0.35 * f));
    for (let k = 0; k <= cols; k++) {
      const s = k / cols - 0.5, bulge = Math.cos(s * Math.PI) * 0.08;
      pos.push(c.x + side.x * s * w + dir.x * bulge, c.y, c.z + side.z * s * w + dir.z * bulge);
      uv.push(k / cols, f);
    }
  }
  for (let r = 0; r < rows; r++) for (let k = 0; k < cols; k++) {
    const a = r * (cols + 1) + k, b = a + cols + 1;
    idx.push(a, b, a + 1, a + 1, b, b + 1);
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  geo.setIndex(idx);
  const NOISE = `
    float h2( vec2 p ) { return fract( sin( dot( p, vec2( 127.1, 311.7 ) ) ) * 43758.5453 ); }
    float vn( vec2 p ) { vec2 i = floor( p ), f = fract( p ); f = f * f * ( 3.0 - 2.0 * f );
      return mix( mix( h2( i ), h2( i + vec2( 1, 0 ) ), f.x ), mix( h2( i + vec2( 0, 1 ) ), h2( i + vec2( 1, 1 ) ), f.x ), f.y ); }`;
  const sheet = new THREE.Mesh(geo, new THREE.ShaderMaterial({
    uniforms: { uTime: time },
    vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 ); }`,
    fragmentShader: `uniform float uTime; varying vec2 vUv; ${NOISE}
      void main(){
        float s1 = vn( vec2( vUv.x * 14.0, vUv.y * 3.0 - uTime * 2.6 ) );
        float s2 = vn( vec2( vUv.x * 31.0 + 3.0, vUv.y * 7.0 - uTime * 4.1 ) );
        float streak = smoothstep( 0.35, 0.95, s1 * 0.65 + s2 * 0.45 );
        float edge = smoothstep( 0.0, 0.18, vUv.x ) * smoothstep( 1.0, 0.82, vUv.x );
        float a = ( 0.22 + 0.7 * streak ) * edge * smoothstep( 0.0, 0.06, vUv.y );
        vec3 col = mix( vec3( 0.32, 0.46, 0.52 ), vec3( 0.86, 0.94, 0.97 ), streak );
        gl_FragColor = vec4( col, a );
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
    transparent: true, depthWrite: false, side: THREE.DoubleSide,
  }));
  sheet.renderOrder = 3;
  // пена в месте падения
  const bottom = top.clone().addScaledVector(dir, 0.08 + v0 * tEnd); bottom.y = F.bottom + 0.02;
  const foam = new THREE.Mesh(new THREE.CircleGeometry(1.25, 40).rotateX(-Math.PI / 2), new THREE.ShaderMaterial({
    uniforms: { uTime: time },
    vertexShader: `varying vec2 vP; void main(){ vP = position.xz; gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 ); }`,
    fragmentShader: `uniform float uTime; varying vec2 vP; ${NOISE}
      void main(){
        float r = length( vP ) / 1.25;
        float ring = vn( vec2( atan( vP.y, vP.x ) * 4.0, r * 9.0 - uTime * 2.2 ) );
        float bub = vn( vP * 9.0 + uTime * 0.6 );
        float a = ( 1.0 - smoothstep( 0.25, 1.0, r ) ) * ( 0.25 + 0.55 * smoothstep( 0.45, 0.9, ring * 0.6 + bub * 0.5 ) );
        gl_FragColor = vec4( vec3( 0.85, 0.93, 0.96 ), a );
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
    transparent: true, depthWrite: false,
  }));
  foam.position.copy(bottom); foam.renderOrder = 3;
  // брызги и водяная пыль
  const mist = particles(90, renderer, { additive: false });
  const drops = [];
  const r = Math.random;
  const group = new THREE.Group();
  group.add(sheet, foam, mist.points);
  return {
    group,
    update(dt) {
      while (drops.length < 90) {
        const life = 0.7 + r() * 1.1;
        drops.push({ p: bottom.clone().add(new THREE.Vector3((r() - 0.5) * 0.9, 0, (r() - 0.5) * 0.9)),
          v: new THREE.Vector3((r() - 0.5) * 1.2, 0.6 + r() * 1.4, (r() - 0.5) * 1.2), life, max: life, size: 0.25 + r() * 0.45 });
      }
      for (let i = drops.length - 1; i >= 0; i--) {
        const d = drops[i];
        d.life -= dt;
        if (d.life <= 0) { drops.splice(i, 1); continue; }
        d.v.y -= 1.2 * dt; d.v.multiplyScalar(Math.exp(-1.6 * dt));
        d.p.addScaledVector(d.v, dt);
      }
      mist.set(drops.map((d) => {
        const k = d.life / d.max;
        return { p: d.p, size: d.size * (1.6 - k * 0.6), a: Math.min(1, (1 - k) * 4) * k * 0.22, c: [0.75, 0.84, 0.88] };
      }));
    },
  };
}

// ================= луч солнца =================

function lightShaft(L, time, renderer) {
  const S = L.shaft, top = new THREE.Vector3(...S.top), bot = new THREE.Vector3(...S.bottom);
  const U = new THREE.Vector3(...S.u), V = new THREE.Vector3(...S.v);
  const group = new THREE.Group();
  const mat = new THREE.ShaderMaterial({
    uniforms: { uTime: time },
    vertexShader: `varying vec2 vUv; varying vec3 vN; varying vec3 vV; varying float vD;
      void main(){ vUv = uv; vec4 w = modelMatrix * vec4( position, 1.0 ); vN = normalize( mat3( modelMatrix ) * normal );
        vV = normalize( cameraPosition - w.xyz ); vD = distance( cameraPosition, w.xyz ); gl_Position = projectionMatrix * viewMatrix * w; }`,
    fragmentShader: `uniform float uTime; varying vec2 vUv; varying vec3 vN; varying vec3 vV; varying float vD;
      float h2( vec2 p ) { return fract( sin( dot( p, vec2( 127.1, 311.7 ) ) ) * 43758.5453 ); }
      float vn( vec2 p ) { vec2 i = floor( p ), f = fract( p ); f = f * f * ( 3.0 - 2.0 * f );
        return mix( mix( h2( i ), h2( i + vec2( 1, 0 ) ), f.x ), mix( h2( i + vec2( 0, 1 ) ), h2( i + vec2( 1, 1 ) ), f.x ), f.y ); }
      void main(){
        float across = 1.0 - pow( abs( vUv.x * 2.0 - 1.0 ), 1.6 );
        float along = smoothstep( 0.1, 0.3, vUv.y ) * ( 1.0 - smoothstep( 0.86, 1.0, vUv.y ) );
        float face = smoothstep( 0.05, 0.6, abs( dot( vN, vV ) ) );
        float rays = 0.65 + 0.35 * vn( vec2( vUv.x * 9.0 + uTime * 0.05, vUv.y * 1.5 ) );
        float a = across * along * face * rays * 0.34 * smoothstep( 1.5, 5.0, vD ); // вблизи камеры — тает
        gl_FragColor = vec4( vec3( 1.0, 0.93, 0.8 ) * a, a );
      }`,
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
  });
  const axis = bot.clone().sub(top);
  for (let k = 0; k < 6; k++) {
    const a = (k / 6) * Math.PI;
    const dir = U.clone().multiplyScalar(Math.cos(a) * S.half[0]).addScaledVector(V, Math.sin(a) * S.half[1]);
    const grow = 1.15; // книзу луч чуть шире
    const pos = [], uv = [];
    for (const [s, t] of [[-1, 0], [1, 0], [-1, 1], [1, 1]]) {
      const p = top.clone().addScaledVector(axis, t).addScaledVector(dir, s * (1 + (grow - 1) * t));
      pos.push(p.x, p.y, p.z); uv.push((s + 1) / 2, t);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
    g.setIndex([0, 2, 1, 1, 2, 3]); g.computeVertexNormals();
    const m = new THREE.Mesh(g, mat); m.renderOrder = 4; m.frustumCulled = false;
    group.add(m);
  }
  // пылинки, которые видно только в луче
  const motes = particles(260, renderer, { additive: true });
  const r = seeded(77), list = [];
  for (let i = 0; i < 260; i++) list.push({ t: 0.35 + r() * 0.62, s: r() * 2 - 1, q: r() * 2 - 1, ph: r() * 100, sp: 0.02 + r() * 0.05, size: 0.012 + r() * 0.02 });
  group.add(motes.points);
  return {
    group,
    update() {
      const tt = time.value;
      motes.set(list.map((m) => {
        const t = (m.t + tt * m.sp * 0.05) % 1;
        const p = top.clone().addScaledVector(axis, 0.3 + t * 0.68)
          .addScaledVector(U, (m.s + 0.08 * Math.sin(tt * 0.3 + m.ph)) * S.half[0] * 0.9)
          .addScaledVector(V, (m.q + 0.1 * Math.cos(tt * 0.27 + m.ph)) * S.half[1] * 0.9);
        const tw = 0.55 + 0.45 * Math.sin(tt * 2.1 + m.ph);
        return { p, size: m.size, a: 0.85 * tw * (1 - Math.abs(m.s) ** 4), c: [1, 0.93, 0.78] };
      }));
    },
  };
}

// ================= светящиеся грибы =================

function mushrooms(L) {
  const group = new THREE.Group(), parts = [];
  let lights = 0;
  for (const [x, y, z, count, seed, light] of L.mushrooms) {
    const r = seeded(seed);
    for (let k = 0; k < count; k++) {
      const a = r() * Math.PI * 2, d = Math.sqrt(r()) * 0.4;
      const px = x + Math.cos(a) * d, pz = z + Math.sin(a) * d;
      const big = r() < 0.25 ? 1.7 : 1;
      const H = (0.07 + r() * 0.22) * big, R = (0.035 + r() * 0.07) * big, rt = R * 0.22;
      // ножка (чуть изогнута)
      const stem = new THREE.CylinderGeometry(rt, rt * 1.35, H, 7, 4, true);
      stem.translate(0, H / 2, 0);
      const bend = (r() - 0.5) * 0.25 * H, P = stem.attributes.position;
      for (let i = 0; i < P.count; i++) { const t = P.getY(i) / H; P.setX(i, P.getX(i) + bend * t * t); }
      glow(stem, (yy) => 0.12 + 0.3 * (yy / H));
      // шляпка: купол и светящиеся пластинки снизу
      const ch = R * (0.45 + r() * 0.35);
      const cap = new THREE.LatheGeometry([
        [rt * 1.1, -ch * 0.25], [R * 0.6, -ch * 0.16], [R * 0.97, -ch * 0.02], [R, ch * 0.12], [R * 0.88, ch * 0.5], [R * 0.55, ch * 0.88], [0, ch],
      ].map(([a_, b]) => new THREE.Vector2(a_, b)), 14);
      glow(cap, (yy) => (yy < 0 ? 1.4 : 0.45 + 0.4 * (1 - yy / ch)));
      cap.translate(bend, H, 0);
      const g = mergeGeometries([stem.toNonIndexed(), cap.toNonIndexed()].map(stripUv), false);
      g.rotateZ((r() - 0.5) * 0.35); g.rotateX((r() - 0.5) * 0.35);
      g.translate(px, y - 0.02, pz);
      parts.push(g);
    }
    if (light && lights < 14) {
      const pl = new THREE.PointLight('#4fb6ff', 2.6, 6.5, 2);
      pl.position.set(x, y + 0.35, z);
      group.add(pl); lights++;
    }
  }
  const mat = new THREE.MeshStandardMaterial({ color: '#3d8fd6', vertexColors: true, roughness: 0.5, emissive: '#147aff', emissiveIntensity: 0.7 });
  mat.onBeforeCompile = (sh) => {
    sh.fragmentShader = sh.fragmentShader.replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\ntotalEmissiveRadiance *= vColor.r;');
  };
  const mesh = new THREE.Mesh(mergeGeometries(parts, false), mat);
  mesh.name = 'GlowMushrooms';
  group.add(mesh);
  return { group };
}

function glow(g, f) {
  const P = g.attributes.position, c = new Float32Array(P.count * 3);
  for (let i = 0; i < P.count; i++) { const v = f(P.getY(i)); c.set([v, v, v], i * 3); }
  g.setAttribute('color', new THREE.BufferAttribute(c, 3));
}

// ================= мелочи =================

/** Точки-частицы: set([{ p, size (м), a, c: [r, g, b] }]). */
function particles(max, renderer, { additive }) {
  const pos = new Float32Array(max * 3), size = new Float32Array(max), alpha = new Float32Array(max), col = new Float32Array(max * 3);
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3).setUsage(THREE.DynamicDrawUsage));
  g.setAttribute('aSize', new THREE.BufferAttribute(size, 1).setUsage(THREE.DynamicDrawUsage));
  g.setAttribute('aAlpha', new THREE.BufferAttribute(alpha, 1).setUsage(THREE.DynamicDrawUsage));
  g.setAttribute('aColor', new THREE.BufferAttribute(col, 3).setUsage(THREE.DynamicDrawUsage));
  const mat = new THREE.ShaderMaterial({
    uniforms: { uScale: { value: 1 } },
    vertexShader: `attribute float aSize; attribute float aAlpha; attribute vec3 aColor; uniform float uScale;
      varying float vA; varying vec3 vC;
      void main(){ vec4 mv = modelViewMatrix * vec4( position, 1.0 ); gl_Position = projectionMatrix * mv;
        gl_PointSize = max( 1.0, aSize * uScale / -mv.z ); vA = aAlpha; vC = aColor; }`,
    fragmentShader: `varying float vA; varying vec3 vC;
      void main(){ float d = length( gl_PointCoord - 0.5 ) * 2.0; float a = exp( -d * d * 3.5 ) * vA;
        if ( a < 0.004 ) discard; gl_FragColor = vec4( vC, a ); }`,
    transparent: true, depthWrite: false, blending: additive ? THREE.AdditiveBlending : THREE.NormalBlending,
  });
  const points = new THREE.Points(g, mat);
  points.frustumCulled = false; points.renderOrder = 5;
  const v2 = new THREE.Vector2();
  return {
    points,
    set(list) {
      renderer.getDrawingBufferSize(v2);
      mat.uniforms.uScale.value = v2.y * 0.866;
      const n = Math.min(max, list.length);
      for (let i = 0; i < n; i++) {
        const q = list[i];
        pos.set([q.p.x, q.p.y, q.p.z], i * 3); size[i] = q.size; alpha[i] = q.a; col.set(q.c, i * 3);
      }
      g.setDrawRange(0, n);
      for (const k of ['position', 'aSize', 'aAlpha', 'aColor']) g.attributes[k].needsUpdate = true;
    },
  };
}

function stripUv(g) {
  for (const k of Object.keys(g.attributes)) if (!['position', 'normal', 'color'].includes(k)) g.deleteAttribute(k);
  return g;
}

function seeded(s) {
  return () => { s |= 0; s = (s + 0x6d2b79f5) | 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}

function noise1(x) { return Math.sin(x * 1.7) * 0.5 + Math.sin(x * 4.3 + 1.1) * 0.3 + Math.sin(x * 9.1 + 2.3) * 0.2; }
