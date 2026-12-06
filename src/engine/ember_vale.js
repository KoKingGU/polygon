// Three.js: Долина Тлеющего Света (Ember Vale) — отдельная локация 1×1 км из assets/ember_vale
// (выгрузка из Blender, исходники — location_ember_vale/). Здесь она собирается для игры:
//   • рельеф — 100 участков с THREE.LOD (три уровня детализации);
//   • постройки, ориентиры, вода, пещера — как в выгрузке; парящие объекты покачиваются;
//   • камни, натёки, растения — InstancedMesh на каждый вариант и уровень детализации; раскладка
//     пересчитывается, когда камера сдвинулась на 4 м; трава — только рядом;
//   • небо, отражения, туман (дальность × высота — формула из выгрузки), солнце с тенью, 8 ближайших фонарей;
//     под землёй (в пещере) небо и солнце гаснут.
// Для героя: земля — карта высот, пол пещеры (сетка из tools/ember_vale/prepare.py), мост и причал;
// препятствия — срезы выпуклых тел (камни, скалы, дома, стволы) на высоте тела; стены пещеры и слишком
// крутые склоны — клетки 0.5 м, в которых нет пола, на который можно шагнуть.

import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { makePolygon, pushOutOfBox } from '../core/collision.js?v=release-36%20%2804904e4%29';
import { loadValeStyle } from './vale_style.js?v=release-36%20%2804904e4%29';
import { createValeTrees } from './vale_trees.js?v=release-36%20%2804904e4%29';

const DIR = 'assets/ember_vale/';
const HEAD = 1.85;      // сколько нужно места над полом, м
const STEP = 0.6;       // на сколько клетка может быть выше ног, чтобы на неё шагнуть (иначе — стена), м
const CELL = 0.5;       // клетка проверки стен и склонов, м

/** Туман из выгрузки: f = max·(1 − e^(−d/distance))·e^(−max(y − height0, 0)/falloff). Меняет шейдеры Three.js. */
function installHeightFog(f) {
  const C = THREE.ShaderChunk;
  C.fog_pars_vertex = '#ifdef USE_FOG\n varying vec3 vFogWorld;\n#endif';
  C.fog_vertex = `#ifdef USE_FOG
    vec4 fogP = vec4( transformed, 1.0 );
    #ifdef USE_BATCHING
      fogP = batchingMatrix * fogP;
    #endif
    #ifdef USE_INSTANCING
      fogP = instanceMatrix * fogP;
    #endif
    #ifdef USE_SKINNING
      fogP = vec4( transformed, 1.0 );
    #endif
    vFogWorld = ( modelMatrix * fogP ).xyz;
  #endif`;
  C.fog_pars_fragment = `#ifdef USE_FOG
    uniform vec3 fogColor; uniform float fogNear; uniform float fogFar;
    varying vec3 vFogWorld;
  #endif`;
  C.fog_fragment = `#ifdef USE_FOG
    float fogD = length( vFogWorld - cameraPosition );
    float fogF = ${f.max.toFixed(3)} * ( 1.0 - exp( - fogD / fogNear ) ) * exp( - max( vFogWorld.y - ${f.height0.toFixed(2)}, 0.0 ) / fogFar );
    gl_FragColor.rgb = mix( gl_FragColor.rgb, fogColor, clamp( fogF, 0.0, 1.0 ) );
  #endif`;
}

/**
 * @returns {
 *   scene, sun, spawn:[x,y,z], markers, exposure, sunDirection, bloom,
 *   world: { boxes (живой список — обновляется сам), groundHeight(x,z,maxY), cameraClip(x,y,z),
 *            cameraGround(x,z), shadowFocus, light(), update(dt, ctx), ownsSun }
 * }
 */
export async function buildEmberVale(renderer, bust = (u) => u, quality = {}, ours = null) {
  const url = (f) => bust(DIR + f);
  const level = await (await fetch(url('ember_vale_level.json'))).json();
  // стиль нашего мира (текстуры, ветер, свет); ?valeraw — как в выгрузке
  const raw = new URLSearchParams(location.search).has('valeraw');
  if (!raw && ours) {
    // свет как у нас: тёплое солнце, наша подсветка неба/земли, туман теплее (как наша дымка у земли)
    const L = ours.lighting ?? {};
    level.sun.color = L.sun ?? level.sun.color;
    level.sun.intensity = ours.valeSunIntensity ?? 3.9;
    level.ambient.bounce = { ...level.ambient.bounce, sky: L.sky ?? level.ambient.bounce.sky, ground: L.ground ?? level.ambient.bounce.ground };
    const fc = new THREE.Color(level.fog.color).lerp(new THREE.Color(ours.sky?.haze?.color ?? '#e8c98c'), 0.3);
    level.fog.color = '#' + fc.getHexString();
  }
  installHeightFog(level.fog);
  const loader = new GLTFLoader();
  const glb = (f) => loader.loadAsync(url(f));

  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(level.fog.color, level.fog.distance, level.fog.height_falloff);

  // ---------------------------------------------------------------- небо, солнце, подсветка
  const sky = await new THREE.TextureLoader().loadAsync(url(level.sky.equirect));
  sky.mapping = THREE.EquirectangularReflectionMapping; sky.colorSpace = THREE.SRGBColorSpace;
  scene.background = sky;
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromEquirectangular(sky).texture;
  pmrem.dispose();
  const ENV = level.ambient.environment_intensity;
  scene.environmentIntensity = ENV;

  const sunDir = new THREE.Vector3(...level.sun.direction_to_sun).normalize();
  const sun = new THREE.DirectionalLight(level.sun.color, level.sun.intensity);
  sun.userData.dir = sunDir.clone();
  sun.castShadow = true;
  const sh = level.sun.shadow, half = sh.area / 2;
  const map = Math.max(sh.map, quality.shadowMap ?? 0);
  sun.shadow.mapSize.set(map, map);
  Object.assign(sun.shadow.camera, { left: -half, right: half, top: half, bottom: -half, near: 1, far: 1200 });
  sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.06;
  scene.add(sun, sun.target);
  const BO = level.ambient.bounce;
  const bounce = new THREE.HemisphereLight(BO.sky, BO.ground, BO.intensity);
  scene.add(bounce);

  // ---------------------------------------------------------------- загрузка всего остального
  const [terr, stat, cave, kitsG, instBuf, colG, heightsBuf, col] = await Promise.all([
    glb(level.files.terrain), glb(level.files.static), glb(level.files.cave), glb(level.files.kits),
    fetch(url(level.instances.file)).then((r) => r.arrayBuffer()), glb(level.files.collision),
    fetch(url(level.terrain.heights.file)).then((r) => r.arrayBuffer()),
    fetch(url('game_collision.json')).then((r) => r.json()),
  ]);
  const caveBuf = await fetch(url(col.cave.file)).then((r) => r.arrayBuffer());
  const style = raw || !ours ? null : await loadValeStyle(renderer, bust);
  // пышные кроны (пучки листьев, как в нашем лесу) — вместе с нашим стилем
  const trees = style ? await createValeTrees(renderer, bust, level.sun.direction_to_sun) : null;
  if (trees) for (const l of Object.values(trees.layers)) scene.add(l.mesh);
  const styled = new Set();
  const paint = (m, opts) => {
    if (!style || styled.has(m) || m.userData?.engine_hint === 'water' || m.userData?.engine_hint === 'waterfall') return;
    styled.add(m); style.painted(m, opts);
  };

  // ---------------------------------------------------------------- рельеф
  const tmesh = {};
  terr.scene.traverse((o) => { if (o.isMesh) tmesh[o.name] = o; });
  const [d1, d2] = level.terrain.lod_distances;
  for (const [key, t] of Object.entries(level.terrain.tiles)) {
    const lod = new THREE.LOD(); lod.name = 'Tile_' + key;
    const ls = Object.keys(t.lods).map(Number).sort();
    let cy = 0;
    for (const l of ls) {
      const m = tmesh[t.lods[l].name];
      if (!m) continue;
      m.geometry.computeBoundingBox(); cy = (m.geometry.boundingBox.min.y + m.geometry.boundingBox.max.y) / 2;
      m.geometry.translate(-t.center[0], -cy, -t.center[1]);
      m.receiveShadow = true; m.castShadow = l < 2;
      if (m.material.map) m.material.map.anisotropy = renderer.capabilities.getMaxAnisotropy();
      if (style && !styled.has(m.material)) { styled.add(m.material); style.terrain(m.material); }
      lod.addLevel(m, l === 0 ? 0 : l === 1 ? (ls[0] === 1 ? 0 : d1) : d2);
    }
    lod.position.set(t.center[0], cy, t.center[1]);
    scene.add(lod);
  }

  // ---------------------------------------------------------------- постройки, ориентиры, пещера
  for (const g of [stat.scene, cave.scene]) {
    g.traverse((o) => {
      if (!o.isMesh) return;
      o.castShadow = true; o.receiveShadow = true;
      const hint = o.material.userData?.engine_hint;
      if (hint === 'water') { o.material.envMapIntensity = 1.2; o.material.depthWrite = false; o.castShadow = false; }
      if (hint === 'waterfall') { o.material.depthWrite = false; o.castShadow = false; }
      paint(o.material, { rockTex: g === cave.scene ? 'rock' : 'stone', leaf: false });   // постройки: без рисунка листвы
    });
    scene.add(g);
  }
  const floating = [];
  for (const n of level.floating) {
    const o = stat.scene.getObjectByName(n);
    if (o) floating.push({ o, y: o.position.y, ph: (floating.length * 2.39) % 6.28 });
  }

  // ---------------------------------------------------------------- камни, натёки, растения (экземпляры)
  const parts = {};
  for (const node of kitsG.scene.children) {
    const p = [];
    node.traverse((o) => { if (o.isMesh) { p.push({ geometry: o.geometry, material: o.material }); paint(o.material, { rockTex: 'stone', wind: true }); } });
    parts[node.name] = p;
  }
  const F = new Float32Array(instBuf), CH = level.instances.chunk, kits = [];
  // деревья с пышной кроной: вблизи — ствол без угловатой кроны (свой материал) + пучки листьев
  const trunkMats = new Map();
  const trunkOnly = (m, near) => {
    const key = m.uuid + near;
    if (!trunkMats.has(key)) { const c = m.clone(); style.painted(c, { rockTex: 'stone', wind: true, trunkOnly: true, near }); trunkMats.set(key, c); }
    return trunkMats.get(key);
  };
  let seedN = 1;
  const m4 = new THREE.Matrix4(), pp = new THREE.Vector3(), qq = new THREE.Quaternion(), ss = new THREE.Vector3();
  for (const e of level.instances.kits) {
    const rule = level.instances.rules[e.category];
    let levels = e.lods.map((n) => parts[n]).filter(Boolean);
    if (!levels.length || !e.count) continue;
    let dist2 = rule.lod.slice(0, levels.length - 1).map((d) => d * d), clusters = null, layer = null;
    if (trees && (e.category === 'tree' || e.category === 'bush') && !/Lumen/.test(e.lods[0]) && levels.length >= 2) {
      layer = trees.layers[e.category];
      clusters = layer.analyze(levels[0].map((p) => p.geometry), seedN++ * 7919);
      if (clusters.length) {
        // вблизи — нулевой уровень без кроны + пучки; дальше — как в выгрузке
        const far = rule.lod[1] ?? rule.lod[0] * 3;
        levels = [levels[0].map((p) => ({ geometry: p.geometry, material: trunkOnly(p.material, layer.near) })), ...levels.slice(1)];
        dist2 = [layer.near * layer.near, ...(levels.length > 2 ? [far * far] : [])];
      } else { clusters = null; layer = null; }
    }
    const n = e.count, mats = new Float32Array(n * 16), pos = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) {
      const b = (e.offset + i) * 10;
      pp.set(F[b], F[b + 1], F[b + 2]); qq.set(F[b + 3], F[b + 4], F[b + 5], F[b + 6]); ss.set(F[b + 7], F[b + 8], F[b + 9]);
      m4.compose(pp, qq, ss).toArray(mats, i * 16);
      pos[i * 3] = pp.x; pos[i * 3 + 1] = pp.y; pos[i * 3 + 2] = pp.z;
    }
    const ims = levels.map((lp) => lp.map((p) => {
      const im = new THREE.InstancedMesh(p.geometry, p.material, n);
      im.count = 0; im.frustumCulled = false;
      im.castShadow = rule.shadow; im.receiveShadow = true;
      im.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
      scene.add(im); return im;
    }));
    kits.push({ e, rule, ims, mats, pos, dist2, clusters, layer, cull2: rule.cull * rule.cull });
  }
  function updateInstances(c) {
    if (trees) for (const l of Object.values(trees.layers)) l.begin();
    for (const k of kits) {
      const cnt = k.ims.map(() => 0);
      for (const [cx, cz, start, count] of k.e.chunks) {
        const dc = Math.hypot((cx + 0.5) * CH - c.x, (cz + 0.5) * CH - c.z) - CH * 0.72;
        if (dc > k.rule.cull) continue;
        for (let i = start; i < start + count; i++) {
          const dx = k.pos[i * 3] - c.x, dy = k.pos[i * 3 + 1] - c.y, dz = k.pos[i * 3 + 2] - c.z;
          const d2 = dx * dx + dy * dy + dz * dz;
          if (d2 > k.cull2) continue;
          let L = 0;
          while (L < k.dist2.length && d2 > k.dist2[L]) L++;
          const slot = cnt[L]++;
          const src = k.mats.subarray(i * 16, i * 16 + 16);
          for (const im of k.ims[L]) im.instanceMatrix.array.set(src, slot * 16);
          if (L === 0 && k.clusters) k.layer.add(k.mats, i * 16, k.clusters);
        }
      }
      k.ims.forEach((lv, L) => lv.forEach((im) => { im.count = cnt[L]; im.instanceMatrix.needsUpdate = true; }));
    }
    if (trees) for (const l of Object.values(trees.layers)) l.end();
  }

  // ---------------------------------------------------------------- фонари: светят 8 ближайших
  const pool = [];
  for (let i = 0; i < level.point_light_budget; i++) {
    const l = new THREE.PointLight(0xffffff, 0, 10, 2); scene.add(l); pool.push(l);
  }
  function updateLights(c) {
    const near = level.lights.map((l) => [l, (l.position[0] - c.x) ** 2 + (l.position[1] - c.y) ** 2 + (l.position[2] - c.z) ** 2])
      .sort((a, b) => a[1] - b[1]).slice(0, pool.length);
    pool.forEach((pl, i) => {
      const it = near[i];
      if (!it) { pl.intensity = 0; return; }
      const l = it[0];
      pl.position.set(...l.position); pl.color.set(l.color);
      pl.intensity = l.intensity; pl.distance = l.distance;
    });
  }

  // ---------------------------------------------------------------- земля: рельеф, пол пещеры, мост и причал
  const HB = level.terrain.heights, heights = new Float32Array(heightsBuf);
  /** Высота рельефа; null — вне карты или вырез (вход в пещеру). */
  function terrainAt(x, z) {
    const gx = (x - HB.x0) / HB.step, gy = (-z - HB.y0_blender) / HB.step;
    if (gx < 0 || gy < 0 || gx > HB.n - 1 || gy > HB.n - 1) return null;
    const j = Math.min(Math.floor(gx), HB.n - 2), i = Math.min(Math.floor(gy), HB.n - 2);
    const fx = gx - j, fy = gy - i, h = (r, c) => heights[r * HB.n + c];
    const v = (h(i, j) * (1 - fx) + h(i, j + 1) * fx) * (1 - fy) + (h(i + 1, j) * (1 - fx) + h(i + 1, j + 1) * fx) * fy;
    return Number.isNaN(v) ? null : v;
  }
  const CG = col.cave, NL = CG.layers, ncell = CG.nx * CG.nz;
  const caveI16 = new Int16Array(caveBuf), cFloor = caveI16.subarray(0, ncell * NL), cCeil = caveI16.subarray(ncell * NL);
  /** Пол пещеры не выше maxY, над которым есть место для роста; null — нет. */
  function caveFloorAt(x, z, maxY) {
    const i = Math.floor((x - CG.x0) / CG.cell), k = Math.floor((z - CG.z0) / CG.cell);
    if (i < 0 || k < 0 || i >= CG.nx || k >= CG.nz) return null;
    let best = null;
    for (let L = 0; L < NL; L++) {
      const f = cFloor[(k * CG.nx + i) * NL + L];
      if (f === CG.none) break;
      const y = f / 100, c = cCeil[(k * CG.nx + i) * NL + L];
      if (y > maxY) continue;
      if (c !== CG.open && c / 100 - y < HEAD) continue;
      if (best === null || y > best) best = y;
    }
    return best;
  }
  /** Внутри пещеры (между полом и потолком какого-то уровня)? Для камеры. */
  function inCaveAir(x, y, z) {
    const i = Math.floor((x - CG.x0) / CG.cell), k = Math.floor((z - CG.z0) / CG.cell);
    if (i < 0 || k < 0 || i >= CG.nx || k >= CG.nz) return false;
    for (let L = 0; L < NL; L++) {
      const f = cFloor[(k * CG.nx + i) * NL + L];
      if (f === CG.none) break;
      const c = cCeil[(k * CG.nx + i) * NL + L];
      if (y > f / 100 + 0.05 && (c === CG.open || y < c / 100 - 0.15)) return true;
    }
    return false;
  }
  // мост и причал: по ним ходят (луч сверху вниз)
  const walkMeshes = [];
  colG.scene.traverse((o) => { if (o.isMesh && o.userData?.walkable) { o.visible = false; walkMeshes.push(o); } });
  colG.scene.updateMatrixWorld(true);
  const walkItems = walkMeshes.map((m) => {
    m.geometry.computeBoundingSphere();
    const s = m.geometry.boundingSphere.clone().applyMatrix4(m.matrixWorld);
    return { m, x: s.center.x, z: s.center.z, r: s.radius };
  });
  const ray = new THREE.Raycaster(), rayO = new THREE.Vector3(), DOWN = new THREE.Vector3(0, -1, 0), hits = [];
  function walkAt(x, z, maxY) {
    let best = null;
    for (const it of walkItems) {
      if ((x - it.x) ** 2 + (z - it.z) ** 2 > it.r * it.r) continue;
      rayO.set(x, maxY, z); ray.set(rayO, DOWN); ray.far = 40;
      hits.length = 0; it.m.raycast(ray, hits);
      for (const h of hits) if (best === null || h.point.y > best) best = h.point.y;
    }
    return best;
  }
  /** Самая высокая опора не выше maxY; null — опоры нет. */
  function support(x, z, maxY) {
    let y = null;
    const t = terrainAt(x, z);
    if (t !== null && t <= maxY) y = t;
    const c = caveFloorAt(x, z, maxY);
    if (c !== null && (y === null || c > y)) y = c;
    const w = walkAt(x, z, maxY);
    if (w !== null && (y === null || w > y)) y = w;
    return y;
  }
  /**
   * Высота под ногами (maxY = ноги + шаг). Пол засчитывается с запасом 0.3 м: на ступенях и неровном
   * полу соседние клетки сетки отличаются до 0.5 м, а ноги чуть отстают от подъёма. Куда шагнуть
   * нельзя, решает проверка стен (wallCheck). Если опоры всё же нет — ближайший пол чуть выше
   * (подняться), иначе остаёмся на месте: проваливаться сквозь мир нельзя.
   */
  function groundHeight(x, z, maxY) {
    const y = support(x, z, maxY + 0.3);
    if (y !== null) return y;
    const up = support(x, z, maxY + 1.5);
    if (up !== null) return up;
    return maxY - 0.45;
  }

  // ---------------------------------------------------------------- препятствия
  // срезы через dh по высоте: для тела героя (от ног +0.3 до +1.8 м) берём оболочку срезов на этой высоте
  const obs = col.obstacles.map((o) => {
    let cx = 0, cz = 0, n = 0, br = 0;
    for (const s of o.s) for (const p of s) { cx += p[0]; cz += p[1]; n++; }
    cx /= n || 1; cz /= n || 1;
    for (const s of o.s) for (const p of s) br = Math.max(br, Math.hypot(p[0] - cx, p[1] - cz));
    return { ...o, cx, cz, br };
  });
  const OB_GRID = 32, obGrid = new Map();     // клетки 32 м → препятствия рядом
  for (const o of obs) {
    const i0 = Math.floor((o.cx - o.br) / OB_GRID), i1 = Math.floor((o.cx + o.br) / OB_GRID);
    const k0 = Math.floor((o.cz - o.br) / OB_GRID), k1 = Math.floor((o.cz + o.br) / OB_GRID);
    for (let i = i0; i <= i1; i++) for (let k = k0; k <= k1; k++) {
      const key = i * 100003 + k;
      if (!obGrid.has(key)) obGrid.set(key, []);
      obGrid.get(key).push(o);
    }
  }
  function nearObstacles(x, z, R) {
    const out = new Set();
    for (let i = Math.floor((x - R) / OB_GRID); i <= Math.floor((x + R) / OB_GRID); i++)
      for (let k = Math.floor((z - R) / OB_GRID); k <= Math.floor((z + R) / OB_GRID); k++)
        for (const o of obGrid.get(i * 100003 + k) ?? []) if (Math.hypot(o.cx - x, o.cz - z) < R + o.br) out.add(o);
    return out;
  }
  /** Контур препятствия на высоте тела (ноги y): оболочка срезов от y+0.3 до y+1.8; null — тело выше/ниже. */
  function polyAt(o, y) {
    const a = y + 0.3, b = y + 1.8;
    if (b < o.y0 || a > o.y1) return null;
    const pts = [];
    for (let k = 0; k < o.s.length; k++) {
      const h = o.h0 + k * o.dh;
      if (h < a - o.dh || h > b + o.dh) continue;
      for (const p of o.s[k]) pts.push(p);
    }
    return pts.length >= 3 ? makePolygon(pts) : null;
  }

  // стены пещеры и слишком крутые склоны: клетка — стена, если в ней не на что шагнуть
  const wallCheck = {
    kind: 'custom',
    resolve(pos, r) {
      const y = pos.y, ci = Math.floor(pos.x / CELL), ck = Math.floor(pos.z / CELL);
      const n = Math.ceil(r / CELL);
      for (let i = ci - n; i <= ci + n; i++) {
        for (let k = ck - n; k <= ck + n; k++) {
          if (i === ci && k === ck) continue;              // своя клетка — не выталкиваем (иначе дрожь)
          const x = (i + 0.5) * CELL, z = (k + 0.5) * CELL;
          if (support(x, z, y + STEP) !== null) continue;
          pushOutOfBox(pos, r, { x, z, hx: CELL / 2, hz: CELL / 2 });
        }
      }
    },
  };

  const boxes = [wallCheck];
  let nearKey = null, nearList = [];
  function refreshObstacles(p) {
    const key = `${Math.round(p.x / 2)}|${Math.round(p.z / 2)}|${Math.round(p.y * 2)}`;
    if (key === nearKey) return;
    nearKey = key;
    nearList = [...nearObstacles(p.x, p.z, 20)];
    boxes.length = 1;
    for (const o of nearList) { const poly = polyAt(o, p.y); if (poly) boxes.push(poly); }
  }

  // ---------------------------------------------------------------- камера
  let playerY = 0, camNear = [];
  function inSolid(x, y, z) {
    for (const o of camNear) {
      if (y < o.y0 || y > o.y1 || Math.hypot(x - o.cx, z - o.cz) > o.br) continue;
      const k = Math.round((y - o.h0) / o.dh), s = o.s[Math.max(0, Math.min(o.s.length - 1, k))];
      if (s.length >= 3 && insideConvex(s, x, z)) return true;
    }
    return false;
  }
  function cameraClip(x, y, z) {
    const t = terrainAt(x, z);
    const air = (t === null || y > t + 0.15) || inCaveAir(x, y, z);
    if (!air) {
      // под рельефом, но не в пещере: если пещеры тут нет и рельеф вырезан — воздух
      return false;
    }
    return !inSolid(x, y, z);
  }
  const cameraGround = (x, z) => groundHeight(x, z, playerY + 2.5);

  // ---------------------------------------------------------------- метки
  const markers = Object.fromEntries(level.markers.map((m) => [m.name, m]));
  const sp = markers.Spawn_Player?.position ?? [0, 50, 0];
  const spawn = [sp[0], support(sp[0], sp[2], sp[1] + 1) ?? sp[1], sp[2]];
  // Перевальные ворота: проход обратно в наш мир (к воротам в руинах); прибытие — в 8 м перед ними,
  // лицом к долине (+Z)
  const gate = markers.Exit_PassGate?.position;
  const portals = gate ? [{ id: 'pass_gate', to: 'world', arrive: 'ruins_gate', x: gate[0], z: gate[2], r: markers.Exit_PassGate.radius ?? 3 }] : [];
  const arrivals = gate ? { pass_gate: { pos: [gate[0], support(gate[0], gate[2] + 8, gate[1] + 3) ?? gate[1], gate[2] + 8], facing: 0 } } : {};

  // ---------------------------------------------------------------- кадр
  let outdoor = 1, lastUpd = new THREE.Vector3(1e9, 0, 0), t = 0;
  const camPos = new THREE.Vector3(), fwd = new THREE.Vector3(), focus = new THREE.Vector3();
  function update(dt, ctx) {
    t += dt;
    const p = ctx.player.pos;
    playerY = p.y;
    refreshObstacles(p);
    const cam = ctx.camera;
    cam.getWorldPosition(camPos);
    camNear = nearList;
    if (camPos.distanceToSquared(lastUpd) > 16) { updateInstances(camPos); updateLights(camPos); lastUpd.copy(camPos); }
    // тени — квадрат вокруг точки впереди камеры; солнце далеко, чтобы тень давали и скалы
    cam.getWorldDirection(fwd); fwd.y = 0; fwd.normalize();
    focus.set(p.x, p.y, p.z).addScaledVector(fwd, half * 0.35);
    sun.target.position.copy(focus); sun.position.copy(focus).addScaledVector(sunDir, 500);
    // под землёй (герой в пещере) — небо и солнце гаснут
    const tg = terrainAt(p.x, p.z), under = tg === null ? (caveFloorAt(p.x, p.z, p.y + 0.5) !== null ? 6 : 0) : tg - p.y;
    const target = THREE.MathUtils.clamp(1 - (under - 3) / 5, 0, 1);
    outdoor += (target - outdoor) * Math.min(1, dt * 3);
    const k = level.ambient.cave_factor + (1 - level.ambient.cave_factor) * outdoor;
    scene.environmentIntensity = ENV * k; sun.intensity = level.sun.intensity * outdoor; bounce.intensity = BO.intensity * k;
    for (const f of floating) f.o.position.y = f.y + Math.sin(t * 0.7 + f.ph) * 0.35;
    style?.update(dt);
    trees?.update(dt, cam);
  }

  return {
    scene, sun, spawn, markers,
    exposure: level.tone_mapping.exposure,
    ourLook: !!style,          // свет и обработка кадра — как в нашем мире
    sunDirection: level.sun.direction_to_sun,
    // свечение: как в выгрузке; в нашем стиле — наше, но с порогом выше (белый камень на солнце не светится)
    bloom: style ? { strength: 0.42, radius: 0.55, threshold: 1.08, resolution: 0.35 } : { strength: 0.28, radius: 0.4, threshold: 1.6, resolution: 0.5 },
    world: {
      boxes, groundHeight, cameraClip, cameraGround, ownsSun: true, portals, arrivals,
      shadowFocus: () => null,
      light: () => level.ambient.cave_factor + (1 - level.ambient.cave_factor) * outdoor,
      update,
      _debug: { terrainAt, caveFloorAt, support, polyAt, nearObstacles },
    },
  };
}

/** Точка внутри выпуклого многоугольника (порядок обхода — любой). */
function insideConvex(P, x, z) {
  let sign = 0;
  for (let i = 0; i < P.length; i++) {
    const a = P[i], b = P[(i + 1) % P.length];
    const c = (b[0] - a[0]) * (z - a[1]) - (b[1] - a[1]) * (x - a[0]);
    if (Math.abs(c) < 1e-9) continue;
    const s = c > 0 ? 1 : -1;
    if (sign === 0) sign = s; else if (s !== sign) return false;
  }
  return true;
}
