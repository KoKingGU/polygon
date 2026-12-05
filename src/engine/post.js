// Three.js: обработка кадра. Свечение (bloom) — мягкий ореол вокруг ярких мест
// (солнечные пятна, просветы), и цветокоррекция (tone mapping) под «кино».
// Выключается в CONFIG.graphics (качество low) — тогда кадр рисуется напрямую, без потерь в скорости.

import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';

/**
 * Цветокоррекция «как в фэнтези-игре»: насыщенность, мягкий контраст, тёплые света и холодные тени,
 * затемнение по краям кадра. Работает с готовой картинкой (после tone mapping).
 */
const GradeShader = {
  uniforms: { tDiffuse: { value: null }, uSat: { value: 1.15 }, uCon: { value: 1.06 }, uWarm: { value: 0.04 }, uVig: { value: 0.3 } },
  vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 ); }',
  fragmentShader: `uniform sampler2D tDiffuse; uniform float uSat, uCon, uWarm, uVig; varying vec2 vUv;
    void main(){
      vec3 c = texture2D( tDiffuse, vUv ).rgb;
      float l = dot( c, vec3( 0.2126, 0.7152, 0.0722 ) );
      c = mix( vec3( l ), c, uSat );                                   // насыщенность
      c = ( c - 0.5 ) * uCon + 0.5;                                    // контраст
      c += vec3( uWarm, uWarm * 0.35, -uWarm ) * smoothstep( 0.35, 1.0, l );          // тёплые света
      c += vec3( -uWarm * 0.5, uWarm * 0.1, uWarm * 0.8 ) * ( 1.0 - smoothstep( 0.0, 0.4, l ) ); // холодные тени
      vec2 d = vUv - 0.5;
      c *= 1.0 - uVig * smoothstep( 0.25, 0.85, dot( d, d ) * 2.0 );   // края кадра темнее
      gl_FragColor = vec4( clamp( c, 0.0, 1.0 ), 1.0 );
    }`,
};

/** bloom — { strength, radius, threshold } или null (выключено); grade — { saturation, contrast, warmth, vignette } или null. */
export function createPost(renderer, scene, camera, bloom, grade = null) {
  if (!bloom && !grade) {
    return { render: () => renderer.render(scene, camera), setSize: () => {} };
  }
  const composer = new EffectComposer(renderer);
  composer.addPass(new RenderPass(scene, camera));
  if (!bloom) {
    composer.addPass(new OutputPass());
    addGrade(composer, grade);
    return { render: () => composer.render(), setSize: (w, h) => composer.setSize(w, h) };
  }
  // Свечение считается в уменьшенном разрешении (bloom.resolution: 0.25 — четверть экрана):
  // так в разы дешевле, а на вид почти так же — ореол всё равно размытый.
  const k = bloom.resolution ?? 0.5;
  const pr = renderer.getPixelRatio();
  const pass = new UnrealBloomPass(new THREE.Vector2(256, 256), bloom.strength, bloom.radius, bloom.threshold);
  composer.addPass(pass);
  composer.addPass(new OutputPass()); // tone mapping + sRGB
  if (grade) addGrade(composer, grade);
  const halfSize = (w, h) => pass.setSize(Math.max(64, Math.round(w * pr * k)), Math.max(64, Math.round(h * pr * k)));
  halfSize(window.innerWidth, window.innerHeight); // addPass ставит полный размер — уменьшаем
  return {
    render: () => composer.render(),
    setSize: (w, h) => { composer.setSize(w, h); halfSize(w, h); },
  };
}

function addGrade(composer, g) {
  const pass = new ShaderPass(GradeShader);
  pass.uniforms.uSat.value = g.saturation ?? 1.15;
  pass.uniforms.uCon.value = g.contrast ?? 1.06;
  pass.uniforms.uWarm.value = g.warmth ?? 0.04;
  pass.uniforms.uVig.value = g.vignette ?? 0.3;
  composer.addPass(pass);
}
