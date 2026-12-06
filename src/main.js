// Точка входа: грузит карту и персонажа, крутит игровой цикл.
// Связывает логику (src/core — без движка) и отрисовку (src/engine — Three.js).

import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { CONFIG } from './config.js?v=release-36%20%2804904e4%29';
import { Input } from './core/input.js?v=release-36%20%2804904e4%29';
import { makeBox } from './core/collision.js?v=release-36%20%2804904e4%29';
import { PlayerLogic } from './core/player_logic.js?v=release-36%20%2804904e4%29';
import {
  createRenderer, createScene, buildObjects, followFloor, followSun, hitDummy, updateDummies,
  createTargetMarker, updateTargetMarker,
} from './engine/world.js?v=release-36%20%2804904e4%29';
import { CharacterView } from './engine/character.js?v=release-36%20%2804904e4%29';
import { buildSword } from './engine/sword.js?v=release-36%20%2804904e4%29';
import { BladeTrail, HitSparks } from './engine/effects.js?v=release-36%20%2804904e4%29';
import { createAudio } from './engine/audio.js?v=release-36%20%2804904e4%29';
import { CameraRig } from './engine/camera_rig.js?v=release-36%20%2804904e4%29';
import { buildZones } from './engine/zones.js?v=release-36%20%2804904e4%29';
import { createPost } from './engine/post.js?v=release-36%20%2804904e4%29';
import { buildEmberVale } from './engine/ember_vale.js?v=release-36%20%2804904e4%29';
import { createFade, arrivalFromUrl, createPortals } from './engine/travel.js?v=release-36%20%2804904e4%29';

const V = window.GAME_VERSION && !window.GAME_VERSION.startsWith('__') ? window.GAME_VERSION : 'dev';
const bust = (url) => (V === 'dev' ? url : `${url}?v=${encodeURIComponent(V)}`);

const ui = {
  loading: document.getElementById('loading'),
  version: document.getElementById('version'),
  fps: document.getElementById('fps'),
};

async function start() {
  ui.version.textContent = `Polygon · ${V}`;
  const fade = createFade(ui.loading); // после перехода из другой локации — чёрный экран, пока грузится
  const qName = new URLSearchParams(location.search).get('quality') ?? 'normal';
  const quality = CONFIG.graphics[qName] ?? CONFIG.graphics.normal;

  const level = await (await fetch(bust('data/level.json'))).json();
  const renderer = createRenderer(document.body, quality);
  // ?vale — Долина Тлеющего Света (отдельная локация, assets/ember_vale); иначе — наш мир из data/level.json
  const vale = new URLSearchParams(location.search).has('vale') ? await buildEmberVale(renderer, bust, quality, level) : null;
  let scene, sun, floor = null, objects = null, zonesReady, spawn = level.spawn ?? [0, 0, 0];
  const L = level.lighting ?? {};
  if (vale) {
    ({ scene, sun, spawn } = vale);
    zonesReady = Promise.resolve(vale.world);
    // в нашем стиле — наша «киношная» цветокоррекция (ACES); как в выгрузке (?valeraw) — AgX
    renderer.toneMapping = vale.ourLook ? THREE.ACESFilmicToneMapping : THREE.AgXToneMapping;
    renderer.toneMappingExposure = vale.ourLook ? (L.exposure ?? 1.2) * 0.88 : vale.exposure;
  } else {
    ({ scene, sun, floor, objects } = createScene(level, CONFIG, quality));
    zonesReady = buildZones(scene, level.zones, makeBox, bust, renderer); // локации на полигоне
    // Цветокоррекция: «кино» (ACES) или как есть; яркость — exposure. Задаётся в level.lighting.
    renderer.toneMapping = L.toneMapping === 'aces' ? THREE.ACESFilmicToneMapping : THREE.NoToneMapping;
    renderer.toneMappingExposure = L.exposure ?? 1;
  }
  const loader = new GLTFLoader();

  const [gltf, { boxes, enemies }, zones, blade] = await Promise.all([
    loader.loadAsync(bust(CONFIG.player.model)),
    vale ? { boxes: [], enemies: [] } : buildObjects(objects, level.objects ?? [], loader, makeBox),
    zonesReady,
    buildSword(renderer, bust, { sunDirection: vale ? vale.sunDirection : L.sunDirection }).catch((e) => { console.warn('Меч не загрузился, будет простой', e); return null; }),
  ]);
  // пришли через проход из другой локации — появляемся у него
  const arrival = arrivalFromUrl(zones.arrivals);
  if (arrival) spawn = arrival.pos;
  // в долине список препятствий живой (меняется по мере движения героя) — берём его как есть
  const obstacles = vale ? zones.boxes : boxes;
  if (!vale) boxes.push(...zones.boxes);
  const view = new CharacterView(gltf, CONFIG.player, blade);
  scene.add(view.root);
  // эффекты удара и звуки клинка
  const swordCfg = CONFIG.player.sword ?? {}, trailCfg = swordCfg.trail ?? {};
  const trail = new BladeTrail(trailCfg);
  const sparks = new HitSparks(renderer);
  scene.add(trail.mesh, sparks.object);
  const audio = createAudio(CONFIG.audio?.sounds, CONFIG.audio?.volume ?? 0.7, bust);
  const bladeA = new THREE.Vector3(), bladeB = new THREE.Vector3(), hitAt = new THREE.Vector3();
  let lastSwing = 0, wasArmed = false, wasDead = false;
  const swordEnvMats = [];
  blade?.group.traverse((o) => { if (o.material?.envMap) { o.material.userData.envBase = o.material.envMapIntensity; swordEnvMats.push(o.material); } });
  const player = new PlayerLogic(CONFIG.player, spawn, view.animLengths(), view.rootMotion);
  if (arrival) player.facing = arrival.facing;
  const portals = createPortals(zones.portals, fade);
  const marker = createTargetMarker(); // кружок под целью удара
  scene.add(marker);

  const rig = new CameraRig(CONFIG.camera, window.innerWidth / window.innerHeight);
  if (arrival) rig.yaw = arrival.facing + Math.PI; // камера — за спиной
  rig.setWorld(zones.cameraClip, zones.cameraGround ?? ((x, z) => zones.groundHeight(x, z, 99))); // камера не лезет в скалы
  if (vale) { rig.camera.far = 3000; rig.camera.updateProjectionMatrix(); } // долина — 1 км, видно далеко
  const input = new Input(window);
  input.setPointerLockTarget(renderer.domElement);
  const target = new THREE.Vector3(player.pos.x, player.pos.y, player.pos.z);
  rig.snapTo(target);
  const post = vale
    ? createPost(renderer, scene, rig.camera, quality.bloom ? vale.bloom : null,
      vale.ourLook && quality.shadowMap > 512 ? CONFIG.graphics.grade : null)
    : createPost(renderer, scene, rig.camera, quality.bloom ? CONFIG.graphics.bloom : null,
      quality.shadowMap > 512 ? CONFIG.graphics.grade : null);

  window.addEventListener('resize', () => {
    renderer.setSize(window.innerWidth, window.innerHeight);
    post.setSize(window.innerWidth, window.innerHeight);
    rig.resize(window.innerWidth / window.innerHeight);
  });

  if (new URLSearchParams(location.search).has('debug')) window.game = { player, view, rig, enemies, scene, renderer, boxes, zones, trail, sparks, audio }; // для отладки в консоли
  ui.loading.remove();
  fade.show();
  const clock = new THREE.Clock();
  let frames = 0, fpsTime = 0;

  renderer.setAnimationLoop(() => {
    const dt = Math.min(clock.getDelta(), 1 / 20); // после паузы вкладки — без рывка
    const m = input.mouseDelta();
    rig.rotate(m.dx, m.dy, m.wheel);

    const { hits } = player.update(dt, {
      move: input.moveVector(),
      cameraYaw: rig.yaw,
      sprint: input.held('sprint'),
      crouchToggle: input.justPressed('crouch'),
      roll: input.justPressed('roll'),
      attack: input.justPressed('attack'),
      die: input.justPressed('die'),
      aimAtCamera: true,
    }, { boxes: obstacles, enemies, groundHeight: zones.groundHeight });
    for (const e of hits) hitDummy(e, player.pos.x, player.pos.z);
    portals.check(player.pos); // зашёл в проход — переход в другую локацию
    updateDummies(enemies, dt);
    zones.update(dt, { player, camera: rig.camera });
    updateTargetMarker(marker, player.target);
    view.sync(player, dt);

    // ---- эффекты и звуки клинка ----
    const hasBlade = view.bladeWorld(bladeA, bladeB);
    const st = player.slashTime();
    const slashing = hasBlade && st !== null && st >= -(trailCfg.before ?? 0.2) && st <= (trailCfg.after ?? 0.1);
    trail.update(dt, slashing, bladeA, bladeB);
    if (slashing && player.swingId !== lastSwing) { // начался взмах — свист
      lastSwing = player.swingId;
      audio.play(['swing1', 'swing2', 'swing3'][player.swing] ?? 'swing3');
    }
    for (const e of hits) { // попадание — искры со вспышкой и звук
      const dx = player.pos.x - e.x, dz = player.pos.z - e.z, d = Math.hypot(dx, dz) || 1;
      const y = Math.min(1.6, Math.max(0.8, (bladeA.y + bladeB.y) / 2));
      hitAt.set(e.x + (dx / d) * 0.25, y, e.z + (dz / d) * 0.25);
      sparks.burst(hitAt, { x: dx / d, z: dz / d }, swordCfg.sparks ?? 18);
      audio.play('hit');
    }
    sparks.update(dt);
    const dead = player.state === 'dead';
    if (player.armed !== wasArmed && !dead && !wasDead) audio.play(player.armed ? 'draw' : 'sheathe', { volume: 0.8 });
    wasArmed = player.armed; wasDead = dead;

    target.set(player.pos.x, player.pos.y, player.pos.z);
    rig.update(target, dt);
    if (floor) followFloor(floor, target);
    if (!zones.ownsSun) {
      const focus = zones.shadowFocus(player.pos); // в пещере тени держим на всю пещеру
      followSun(sun, focus?.center ?? target, focus?.area);
    }
    // в темноте отражения неба на клинке гаснут
    const lightK = Math.max(0.06, zones.light());
    for (const m of swordEnvMats) m.envMapIntensity = m.userData.envBase * lightK;
    post.render();

    if (input.justPressed('debug')) ui.fps.hidden = !ui.fps.hidden;
    frames++; fpsTime += dt;
    if (fpsTime >= 0.5) {
      ui.fps.textContent = `${Math.round(frames / fpsTime)} FPS · ${renderer.info.render.calls} draw calls`;
      frames = 0; fpsTime = 0;
    }
    input.endFrame();
  });
}

start().catch((e) => {
  console.error(e);
  ui.loading.textContent = 'Ошибка загрузки: ' + e.message;
});
