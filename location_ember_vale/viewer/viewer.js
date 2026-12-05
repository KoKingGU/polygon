// Ember Vale — проверка экспорта в Three.js (r170 из vendor/). Не часть игры: показывает, что файлы из
// location_ember_vale/export/ собираются в движке так, как задумано, и сколько это стоит (вызовы, треугольники).
//   • рельеф — тайлы с THREE.LOD (LOD0/1/2) по дистанциям из level.json;
//   • камни, натёки и растения — InstancedMesh на каждый вариант и уровень LOD; раскладка по уровням
//     пересчитывается, когда камера сдвинулась на несколько метров; трава — только в радиусе около игрока;
//   • туман — та же формула, что в рендерах Blender (дальность × затухание по высоте);
//   • из десятков фонарей светят только 8 ближайших (бюджет точечных источников).
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';

const DIR = '../export/';
const Q = new URLSearchParams(location.search);
const hud = document.getElementById('hud');
const status = (t) => { hud.textContent = t; };

// ---------------------------------------------------------------- туман: дальность × высота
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

const loader = new GLTFLoader();
const glb = (f) => loader.loadAsync(DIR + f);

async function main() {
  status('загрузка level.json…');
  const level = await (await fetch(DIR + 'ember_vale_level.json')).json();
  const shots = await (await fetch('shots.json')).json().catch(() => ({}));
  installHeightFog(level.fog);

  const W = innerWidth, H = innerHeight;
  const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance', preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.setSize(W, H);
  renderer.toneMapping = THREE.AgXToneMapping;
  renderer.toneMappingExposure = level.tone_mapping.exposure;
  renderer.shadowMap.enabled = !Q.get('noshadow'); renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  document.body.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(55, W / H, 0.3, 6000);
  scene.fog = new THREE.Fog(level.fog.color, level.fog.distance, level.fog.height_falloff);

  // небо и окружение
  status('небо…');
  const sky = await new THREE.TextureLoader().loadAsync(DIR + level.sky.equirect);
  sky.mapping = THREE.EquirectangularReflectionMapping; sky.colorSpace = THREE.SRGBColorSpace;
  scene.background = sky;
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromEquirectangular(sky).texture;
  const ENV = level.ambient.environment_intensity;
  scene.environmentIntensity = ENV;
  scene.backgroundIntensity = 1.0;

  // солнце + небесная подсветка
  const sunDir = new THREE.Vector3(...level.sun.direction_to_sun).normalize();
  const sun = new THREE.DirectionalLight(level.sun.color, level.sun.intensity);
  sun.castShadow = true;
  const sh = level.sun.shadow;
  sun.shadow.mapSize.set(sh.map, sh.map);
  Object.assign(sun.shadow.camera, { left: -sh.area / 2, right: sh.area / 2, top: sh.area / 2, bottom: -sh.area / 2, near: 1, far: 1200 });
  sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.06;
  scene.add(sun, sun.target);

  // высоты рельефа: под землёй (в пещере) гасим небо и солнце
  const HB = level.terrain.heights;
  const heights = new Float32Array(await (await fetch(DIR + HB.file)).arrayBuffer());
  function groundAt(x, z) {                       // Three.js x, z → высота; Blender y = −z
    const gx = (x - HB.x0) / HB.step, gy = (-z - HB.y0_blender) / HB.step;
    const j = THREE.MathUtils.clamp(Math.floor(gx), 0, HB.n - 2), i = THREE.MathUtils.clamp(Math.floor(gy), 0, HB.n - 2);
    const fx = THREE.MathUtils.clamp(gx - j, 0, 1), fy = THREE.MathUtils.clamp(gy - i, 0, 1);
    const h = (r, c) => heights[r * HB.n + c];
    const v = (h(i, j) * (1 - fx) + h(i, j + 1) * fx) * (1 - fy) + (h(i + 1, j) * (1 - fx) + h(i + 1, j + 1) * fx) * fy;
    return Number.isNaN(v) ? -Infinity : v;          // вырез рельефа: «над головой» неба ничего не закрывает
  }
  let outdoor = 1;
  const BO = level.ambient.bounce;
  const bounce = new THREE.HemisphereLight(BO.sky, BO.ground, BO.intensity);
  scene.add(bounce);

  // ---------------------------------------------------------------- рельеф
  status('рельеф…');
  const terr = await glb(level.files.terrain);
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
      lod.addLevel(m, l === 0 ? 0 : l === 1 ? (ls[0] === 1 ? 0 : d1) : d2);
    }
    lod.position.set(t.center[0], cy, t.center[1]);
    scene.add(lod);
  }

  // ---------------------------------------------------------------- статика и пещера
  status('постройки, ориентиры, пещера…');
  const [stat, cave] = await Promise.all([glb(level.files.static), glb(level.files.cave)]);
  const floating = [];
  for (const g of [stat.scene, cave.scene]) {
    g.traverse((o) => {
      if (!o.isMesh) return;
      o.castShadow = true; o.receiveShadow = true;
      const m = o.material;
      if (m.userData && m.userData.engine_hint === 'water') { m.envMapIntensity = 1.2; m.depthWrite = false; o.castShadow = false; }
      if (m.userData && m.userData.engine_hint === 'waterfall') { m.depthWrite = false; o.castShadow = false; }
    });
    scene.add(g);
  }
  for (const n of level.floating) {
    const o = stat.scene.getObjectByName(n);
    if (o) floating.push({ o, y: o.position.y, ph: Math.random() * 6.28 });
  }

  // ---------------------------------------------------------------- наборы и экземпляры
  status('наборы и экземпляры…');
  const [kitsG, instBuf] = await Promise.all([glb(level.files.kits), fetch(DIR + level.instances.file).then((r) => r.arrayBuffer())]);
  const parts = {};
  for (const node of kitsG.scene.children) {
    const p = [];
    node.traverse((o) => { if (o.isMesh) p.push({ geometry: o.geometry, material: o.material }); });
    parts[node.name] = p;
  }
  const F = new Float32Array(instBuf);
  const CH = level.instances.chunk;
  const kits = [];
  const m4 = new THREE.Matrix4(), pp = new THREE.Vector3(), qq = new THREE.Quaternion(), ss = new THREE.Vector3();
  for (const e of level.instances.kits) {
    const rule = level.instances.rules[e.category];
    const levels = e.lods.map((n) => parts[n]).filter(Boolean);
    if (!levels.length || !e.count) continue;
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
    const dist2 = rule.lod.slice(0, levels.length - 1).map((d) => d * d);
    kits.push({ e, rule, ims, mats, pos, dist2, cull2: rule.cull * rule.cull });
  }

  let lastUpd = new THREE.Vector3(1e9, 0, 0);
  function updateInstances(c) {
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
        }
      }
      k.ims.forEach((lv, L) => lv.forEach((im) => { im.count = cnt[L]; im.instanceMatrix.needsUpdate = true; }));
    }
  }

  // ---------------------------------------------------------------- фонари: 8 ближайших
  const pool = [];
  for (let i = 0; i < level.point_light_budget; i++) {
    const l = new THREE.PointLight(0xffffff, 0, 10, 2); scene.add(l); pool.push(l);
  }
  const LSCALE = Number(Q.get('lights') || 1);
  function updateLights(c) {
    const near = level.lights.map((l) => [l, (l.position[0] - c.x) ** 2 + (l.position[1] - c.y) ** 2 + (l.position[2] - c.z) ** 2])
      .sort((a, b) => a[1] - b[1]).slice(0, pool.length);
    pool.forEach((pl, i) => {
      const it = near[i];
      if (!it) { pl.intensity = 0; return; }
      const l = it[0];
      pl.position.set(...l.position); pl.color.set(l.color);
      pl.intensity = l.intensity * LSCALE; pl.distance = l.distance;
    });
  }

  // ---------------------------------------------------------------- свечение
  const composer = new EffectComposer(renderer);
  composer.addPass(new RenderPass(scene, camera));
  composer.addPass(new UnrealBloomPass(new THREE.Vector2(W, H), 0.28, 0.4, 1.6));
  composer.addPass(new OutputPass());

  // ---------------------------------------------------------------- камера
  const look = { yaw: 0, pitch: 0 };
  function setView(p, t, fovV) {
    camera.position.set(...p);
    const d = new THREE.Vector3(...t).sub(camera.position).normalize();
    look.yaw = Math.atan2(-d.x, -d.z); look.pitch = Math.asin(d.y);
    if (fovV) { camera.fov = fovV; camera.updateProjectionMatrix(); }
  }
  const shotNames = Object.keys(shots).sort();
  const want = Q.get('shot');
  const first = shotNames.find((s) => want && s.startsWith(want)) || shotNames.find((s) => s.startsWith('05')) || shotNames[0];
  const fovOf = (s) => THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(Math.atan(18 / s.lens)) / (W / H)));
  if (first) setView(shots[first].camera, shots[first].target, fovOf(shots[first]));
  else setView([0, 120, 300], [0, 20, 0]);
  let current = first;

  const keys = new Set();
  addEventListener('keydown', (e) => {
    keys.add(e.code);
    const dig = e.code.startsWith('Digit') ? Number(e.code.slice(5)) : -1;
    if (dig >= 0) {
      const s = shotNames[(dig === 0 ? 10 : dig) - 1 + (e.shiftKey ? 10 : 0)];
      if (s) { setView(shots[s].camera, shots[s].target, fovOf(shots[s])); current = s; }
    }
    if (e.code === 'KeyF') scene.fog = scene.fog ? null : new THREE.Fog(level.fog.color, level.fog.distance, level.fog.height_falloff);
  });
  addEventListener('keyup', (e) => keys.delete(e.code));
  let drag = false;
  addEventListener('mousedown', () => { drag = true; });
  addEventListener('mouseup', () => { drag = false; });
  addEventListener('mousemove', (e) => {
    if (!drag) return;
    look.yaw -= e.movementX * 0.003; look.pitch = THREE.MathUtils.clamp(look.pitch - e.movementY * 0.003, -1.5, 1.5);
  });
  addEventListener('resize', () => {
    camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix();
    renderer.setSize(innerWidth, innerHeight); composer.setSize(innerWidth, innerHeight);
  });

  // ---------------------------------------------------------------- цикл
  const clock = new THREE.Clock();
  let frames = 0, fpsT = 0, fps = 0;
  const focus = new THREE.Vector3();
  function frame() {
    const dt = Math.min(clock.getDelta(), 0.1);
    const v = (keys.has('ShiftLeft') ? 60 : 14) * dt;
    camera.rotation.set(look.pitch, look.yaw, 0, 'YXZ');
    const fwd = new THREE.Vector3(0, 0, -1).applyQuaternion(camera.quaternion);
    const right = new THREE.Vector3(1, 0, 0).applyQuaternion(camera.quaternion);
    if (keys.has('KeyW')) camera.position.addScaledVector(fwd, v);
    if (keys.has('KeyS')) camera.position.addScaledVector(fwd, -v);
    if (keys.has('KeyD')) camera.position.addScaledVector(right, v);
    if (keys.has('KeyA')) camera.position.addScaledVector(right, -v);
    if (keys.has('KeyE')) camera.position.y += v;
    if (keys.has('KeyQ')) camera.position.y -= v;

    if (camera.position.distanceToSquared(lastUpd) > 16) {
      updateInstances(camera.position); updateLights(camera.position); lastUpd.copy(camera.position);
    }
    // тени — квадрат вокруг точки ~40 м впереди камеры
    focus.copy(camera.position).addScaledVector(fwd.setY(0).normalize(), 40);
    sun.target.position.copy(focus); sun.position.copy(focus).addScaledVector(sunDir, 500);
    // в пещере: камера на несколько метров ниже поверхности рельефа → небо и солнце гаснут
    const under = groundAt(camera.position.x, camera.position.z) - camera.position.y;
    const target = THREE.MathUtils.clamp(1 - (under - 3) / 5, 0, 1);
    outdoor = outdoor < 0 ? target : outdoor + (target - outdoor) * Math.min(1, dt * 3);
    const k = level.ambient.cave_factor + (1 - level.ambient.cave_factor) * outdoor;
    scene.environmentIntensity = ENV * k; sun.intensity = level.sun.intensity * outdoor; bounce.intensity = BO.intensity * k;
    const t = clock.elapsedTime;
    for (const f of floating) f.o.position.y = f.y + Math.sin(t * 0.7 + f.ph) * 0.35;

    renderer.info.reset();
    composer.render();
    frames++; fpsT += dt;
    if (fpsT > 0.5) { fps = frames / fpsT; frames = 0; fpsT = 0; }
    const info = renderer.info.render;
    const st = { shot: current, fps: Math.round(fps), calls: info.calls, triangles: info.triangles,
      instancesDrawn: kits.reduce((a, k) => a + k.ims.reduce((b, lv) => b + (lv[0] ? lv[0].count : 0), 0), 0),
      geometries: renderer.info.memory.geometries, textures: renderer.info.memory.textures };
    window.__stats = st;
    hud.textContent = `Ember Vale · ${current || 'свободная камера'}\nFPS ${st.fps}   вызовов ${st.calls}   треугольников ${st.triangles.toLocaleString('ru')}\nэкземпляров в кадре ${st.instancesDrawn.toLocaleString('ru')}`;
    requestAnimationFrame(frame);
  }
  renderer.info.autoReset = false;   // считаем все проходы кадра: тени, сцена, свечение
  updateInstances(camera.position); updateLights(camera.position); lastUpd.copy(camera.position);
  window.__goto = (s) => { setView(shots[s].camera, shots[s].target, fovOf(shots[s])); current = s; lastUpd.set(1e9, 0, 0); outdoor = -1; };
  window.__shots = shotNames;
  // отладка: что под точкой экрана (nx, ny в −1…1)
  window.__pick = (nx, ny) => {
    const rc = new THREE.Raycaster(); rc.setFromCamera(new THREE.Vector2(nx, ny), camera);
    return rc.intersectObjects(scene.children, true).slice(0, 4).map((h) => {
      let o = h.object, n = o.name; while (!n && o.parent) { o = o.parent; n = o.name; }
      return `${n || h.object.type} ${h.distance.toFixed(1)}m ${h.object.material && h.object.material.name}`;
    });
  };
  window.__ready = true;
  frame();
}

main().catch((e) => { status('ошибка: ' + e.message); console.error(e); window.__error = String(e && e.stack || e); });
