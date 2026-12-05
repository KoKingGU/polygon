// Точка входа: грузит карту и персонажа, крутит игровой цикл.
// Связывает логику (src/core — без движка) и отрисовку (src/engine — Three.js).

import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { CONFIG } from './config.js?v=%D1%82%D0%B5%D1%81%D1%82%20PR%20%231%20%2857fb7a4%29';
import { Input } from './core/input.js?v=%D1%82%D0%B5%D1%81%D1%82%20PR%20%231%20%2857fb7a4%29';
import { makeBox } from './core/collision.js?v=%D1%82%D0%B5%D1%81%D1%82%20PR%20%231%20%2857fb7a4%29';
import { PlayerLogic } from './core/player_logic.js?v=%D1%82%D0%B5%D1%81%D1%82%20PR%20%231%20%2857fb7a4%29';
import {
  createRenderer, createScene, buildObjects, followFloor, followSun, hitDummy, updateDummies,
} from './engine/world.js?v=%D1%82%D0%B5%D1%81%D1%82%20PR%20%231%20%2857fb7a4%29';
import { CharacterView } from './engine/character.js?v=%D1%82%D0%B5%D1%81%D1%82%20PR%20%231%20%2857fb7a4%29';
import { CameraRig } from './engine/camera_rig.js?v=%D1%82%D0%B5%D1%81%D1%82%20PR%20%231%20%2857fb7a4%29';

const V = window.GAME_VERSION && !window.GAME_VERSION.startsWith('__') ? window.GAME_VERSION : 'dev';
const bust = (url) => (V === 'dev' ? url : `${url}?v=${encodeURIComponent(V)}`);

const ui = {
  loading: document.getElementById('loading'),
  version: document.getElementById('version'),
  fps: document.getElementById('fps'),
};

async function start() {
  ui.version.textContent = `Polygon · ${V}`;
  const qName = new URLSearchParams(location.search).get('quality') ?? 'normal';
  const quality = CONFIG.graphics[qName] ?? CONFIG.graphics.normal;

  const level = await (await fetch(bust('data/level.json'))).json();
  const renderer = createRenderer(document.body, quality);
  const { scene, sun, floor, objects } = createScene(level, CONFIG, quality);
  const loader = new GLTFLoader();

  const [gltf, { boxes, enemies }] = await Promise.all([
    loader.loadAsync(bust(CONFIG.player.model)),
    buildObjects(objects, level.objects ?? [], loader, makeBox),
  ]);
  const view = new CharacterView(gltf, CONFIG.player);
  scene.add(view.root);
  const player = new PlayerLogic(CONFIG.player, level.spawn ?? [0, 0, 0], view.animLengths(), view.rootMotion);

  const rig = new CameraRig(CONFIG.camera, window.innerWidth / window.innerHeight);
  const input = new Input(window);
  input.setPointerLockTarget(renderer.domElement);
  const target = new THREE.Vector3(player.pos.x, player.pos.y, player.pos.z);
  rig.snapTo(target);

  window.addEventListener('resize', () => {
    renderer.setSize(window.innerWidth, window.innerHeight);
    rig.resize(window.innerWidth / window.innerHeight);
  });

  if (new URLSearchParams(location.search).has('debug')) window.game = { player, view, rig, enemies }; // для отладки в консоли
  ui.loading.remove();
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
    }, { boxes, enemies });
    for (const e of hits) hitDummy(e, player.pos.x, player.pos.z);
    updateDummies(enemies, dt);
    view.sync(player, dt);

    target.set(player.pos.x, player.pos.y, player.pos.z);
    rig.update(target, dt);
    followFloor(floor, target);
    followSun(sun, target);
    renderer.render(scene, rig.camera);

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
