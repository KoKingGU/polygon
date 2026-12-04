// Three.js: обработка кадра. Свечение (bloom) — мягкий ореол вокруг ярких мест
// (солнечные пятна, просветы), и цветокоррекция (tone mapping) под «кино».
// Выключается в CONFIG.graphics (качество low) — тогда кадр рисуется напрямую, без потерь в скорости.

import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';

/** bloom — { strength, radius, threshold } или null (выключено). */
export function createPost(renderer, scene, camera, bloom) {
  if (!bloom) {
    return { render: () => renderer.render(scene, camera), setSize: () => {} };
  }
  const composer = new EffectComposer(renderer);
  composer.addPass(new RenderPass(scene, camera));
  // Свечение считается в уменьшенном разрешении (bloom.resolution: 0.25 — четверть экрана):
  // так в разы дешевле, а на вид почти так же — ореол всё равно размытый.
  const k = bloom.resolution ?? 0.5;
  const pr = renderer.getPixelRatio();
  const pass = new UnrealBloomPass(new THREE.Vector2(256, 256), bloom.strength, bloom.radius, bloom.threshold);
  composer.addPass(pass);
  composer.addPass(new OutputPass()); // tone mapping + sRGB
  const halfSize = (w, h) => pass.setSize(Math.max(64, Math.round(w * pr * k)), Math.max(64, Math.round(h * pr * k)));
  halfSize(window.innerWidth, window.innerHeight); // addPass ставит полный размер — уменьшаем
  return {
    render: () => composer.render(),
    setSize: (w, h) => { composer.setSize(w, h); halfSize(w, h); },
  };
}
