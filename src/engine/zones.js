// Three.js: локации на полигоне (data/level.json → zones). Каждая локация — участок со своей
// землёй поверх клетчатого пола; за её краем пол дальше идёт клетками.
//
// Сейчас есть тип "forest": трава с земляной тропой. Текстуры рисуются кодом (в «рисованном»
// стиле), поэтому ничего не надо скачивать. Края участка мягко растворяются в полигоне.

import * as THREE from 'three';
import { buildRuins } from './ruins.js?v=release-36%20%2804904e4%29';
import { buildCave } from './cave.js?v=release-36%20%2804904e4%29';
import { buildForest } from './forest.js?v=release-36%20%2804904e4%29';
import { createGroundHeight } from './ground_height.js?v=release-36%20%2804904e4%29';

/**
 * Строит локации. Возвращает { boxes — столкновения, groundHeight(x, z, maxY) — высота под ногами,
 * cameraClip(x, y, z) — может ли там быть камера, shadowFocus(pos) — где держать тени,
 * light() — насколько светло вокруг героя (0 — пещера, 1 — снаружи), update(dt, ctx) — анимация,
 * portals — проходы в другие локации, arrivals — где появиться, придя через проход (см. travel.js) }.
 * bust — добавляет к адресу файла метку версии; renderer — нужен для частиц и качества текстур.
 */
export async function buildZones(scene, zones = [], makeBox, bust = (u) => u, renderer = null) {
  const boxes = [], updaters = [], walk = [], grounds = [], clips = [], focus = [], lights = [], portals = [], arrivals = {};
  for (const z of zones) {
    if (z.type === 'forest') scene.add(forestGround(z));
    else if (z.type === 'ruins') {
      const r = await buildRuins(scene, z, makeBox, bust, renderer);
      boxes.push(...r.boxes); walk.push(...(r.walk ?? [])); updaters.push(r.update);
      portals.push(...(r.portals ?? [])); Object.assign(arrivals, r.arrivals ?? {});
    } else if (z.type === 'wildwood') {
      const f = await buildForest(scene, z, bust, renderer, (x, zz) => { for (const g of grounds) { const h = g(x, zz); if (h !== null) return h; } return null; });
      boxes.push(...f.boxes); updaters.push(f.update);
    } else if (z.type === 'cave') {
      const c = await buildCave(scene, z, bust, renderer);
      boxes.push(...c.boxes); grounds.push(c.ground); clips.push(c.cameraClip); focus.push(c.shadowFocus);
      lights.push(c.light); updaters.push(c.update);
    } else console.warn('Неизвестный тип локации', z);
  }
  return {
    boxes, portals, arrivals,
    groundHeight: createGroundHeight(walk, grounds),
    cameraClip: clips.length ? (x, y, z) => clips.every((f) => f(x, y, z)) : null,
    shadowFocus: (p) => { for (const f of focus) { const r = f(p); if (r) return r; } return null; },
    light: () => lights.reduce((m, f) => Math.min(m, f()), 1),
    update: (dt, ctx) => { for (const u of updaters) u(dt, ctx); },
  };
}

// ---------- Земля леса ----------

/**
 * z: { center:[x,z], size:[ширина, длина], path:[[x,z]...], pathWidth, tile, colors{...} }
 * Маска участка (R — тропа, G — пятна светлее/темнее, A — край) + две повторяющиеся текстуры
 * (трава, земля), смешанные в шейдере. Свет, тени и туман — обычные (Lambert).
 */
function forestGround(z) {
  const [cx, cz] = z.center;
  const [w, h] = z.size;
  // Первый цвет — фон плитки, остальные — мазки. Можно задать свои в level.json: "colors": { "grass": [...] }
  const c = { grass: ['#3d6634', '#4a7a3a', '#5c8c3e', '#77a046', '#36592f', '#93b552', '#2c4b2c'],
    dirt: ['#a48d6d', '#b59e7e', '#937a5c', '#c4b091', '#85704f'], ...(z.colors ?? {}) };

  const mask = new THREE.CanvasTexture(drawMask(z, 1024));
  mask.colorSpace = THREE.NoColorSpace; // значения маски — как есть
  const grass = tileTexture(512, c.grass, 'grass');
  const dirt = tileTexture(512, c.dirt, 'dirt');

  const mat = new THREE.MeshLambertMaterial({ map: mask, alphaHash: true });
  const tiles = new THREE.Vector2(w / (z.tile ?? 4), h / (z.tile ?? 4));
  mat.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, { grassMap: { value: grass }, dirtMap: { value: dirt }, uTiles: { value: tiles } });
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <map_pars_fragment>', `#include <map_pars_fragment>
        uniform sampler2D grassMap; uniform sampler2D dirtMap; uniform vec2 uTiles;`)
      .replace('#include <map_fragment>', `
        vec4 m = texture2D( map, vMapUv );
        vec2 tuv = vMapUv * uTiles;
        // две выборки с разным масштабом — чтобы повтор плитки не бросался в глаза
        vec3 g = mix( texture2D( grassMap, tuv ).rgb, texture2D( grassMap, tuv * 0.37 + 0.21 ).rgb, 0.35 );
        vec3 d = mix( texture2D( dirtMap, tuv ).rgb, texture2D( dirtMap, tuv * 0.41 + 0.13 ).rgb, 0.3 );
        vec3 col = pow( mix( g, d, m.r ), vec3( 2.2 ) );   // sRGB → линейный
        col *= mix( 0.78, 1.18, m.g );                       // пятна светлее/темнее
        diffuseColor.rgb *= col;
        diffuseColor.a *= m.a;                                // мягкий край участка
      `);
  };
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(w, h).rotateX(-Math.PI / 2), mat);
  mesh.position.set(cx, 0.02, cz); // чуть выше клеток
  mesh.receiveShadow = true;
  mesh.name = `zone:${z.id ?? 'forest'}`;
  return mesh;
}

/** Маска участка: тропа (R), пятна (G), растворение краёв (A). Север участка — верх картинки. */
function drawMask(z, S) {
  const [cx, cz] = z.center;
  const [w, h] = z.size;
  const px = (x, zz) => [((x - (cx - w / 2)) / w) * S, ((zz - (cz - h / 2)) / h) * S];

  // R — тропа: сглаженная кривая через точки, с размытыми краями
  const r = document.createElement('canvas'); r.width = r.height = S;
  const g1 = r.getContext('2d');
  g1.fillStyle = '#000'; g1.fillRect(0, 0, S, S);
  if (z.path?.length >= 2) {
    const pts = z.path.map(([x, zz]) => px(x, zz));
    g1.strokeStyle = '#fff'; g1.lineCap = 'round'; g1.lineJoin = 'round';
    g1.lineWidth = ((z.pathWidth ?? 4) / w) * S;
    g1.filter = `blur(${Math.max(2, g1.lineWidth * 0.18)}px)`;
    g1.beginPath(); g1.moveTo(...pts[0]);
    for (let i = 0; i < pts.length - 1; i++) { // Catmull-Rom → кривые Безье
      const p0 = pts[Math.max(0, i - 1)], p1 = pts[i], p2 = pts[i + 1], p3 = pts[Math.min(pts.length - 1, i + 2)];
      g1.bezierCurveTo(p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6,
        p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6, p2[0], p2[1]);
    }
    g1.stroke();
  }

  // G — пятна: случайные мягкие круги (всегда одинаковые — фиксированное зерно)
  const gc = document.createElement('canvas'); gc.width = gc.height = S;
  const g2 = gc.getContext('2d');
  g2.fillStyle = '#808080'; g2.fillRect(0, 0, S, S);
  const rnd = seeded(z.seed ?? 7);
  for (let i = 0; i < 160; i++) {
    const x = rnd() * S, y = rnd() * S, rad = (0.03 + rnd() * 0.09) * S, v = rnd() < 0.5 ? 255 : 0;
    const grd = g2.createRadialGradient(x, y, 0, x, y, rad);
    grd.addColorStop(0, `rgba(${v},${v},${v},0.35)`); grd.addColorStop(1, `rgba(${v},${v},${v},0)`);
    g2.fillStyle = grd; g2.fillRect(x - rad, y - rad, rad * 2, rad * 2);
  }

  // Сборка RGBA
  const out = document.createElement('canvas'); out.width = out.height = S;
  const o = out.getContext('2d');
  const R = g1.getImageData(0, 0, S, S).data, G = g2.getImageData(0, 0, S, S).data;
  const img = o.createImageData(S, S), D = img.data;
  const fade = (z.edgeFade ?? 6) / Math.min(w, h); // доля, на которой край растворяется
  for (let y = 0; y < S; y++) {
    for (let x = 0; x < S; x++) {
      const i = (y * S + x) * 4;
      const e = Math.min(x / S, 1 - x / S, y / S, 1 - y / S);
      const n = (G[i] - 128) / 255 * fade * 0.8; // край неровный — по тем же пятнам
      D[i] = R[i]; D[i + 1] = G[i]; D[i + 2] = 0;
      D[i + 3] = Math.max(0, Math.min(255, ((e + n) / fade) * 255));
    }
  }
  o.putImageData(img, 0, 0);
  return out;
}

/** Повторяющаяся «рисованная» плитка: короткие мазки разных оттенков (трава) или пятна (земля). */
function tileTexture(S, palette, kind) {
  const cv = document.createElement('canvas'); cv.width = cv.height = S;
  const g = cv.getContext('2d');
  g.fillStyle = palette[0]; g.fillRect(0, 0, S, S);
  const rnd = seeded(kind === 'grass' ? 11 : 23);
  const n = kind === 'grass' ? 5200 : 2600;
  for (let i = 0; i < n; i++) {
    const x = rnd() * S, y = rnd() * S;
    g.globalAlpha = 0.35 + rnd() * 0.5;
    g.strokeStyle = g.fillStyle = palette[1 + Math.floor(rnd() * (palette.length - 1))];
    for (const ox of [-S, 0, S]) for (const oy of [-S, 0, S]) { // рисуем с переносом через край — плитка без швов
      if (kind === 'grass') {
        const len = 3 + rnd() * 7, a = rnd() * Math.PI * 2; // мазки во все стороны — без полос
        g.lineWidth = 1.5 + rnd() * 2.5; g.lineCap = 'round';
        g.beginPath(); g.moveTo(x + ox, y + oy); g.lineTo(x + ox + Math.cos(a) * len, y + oy + Math.sin(a) * len); g.stroke();
      } else {
        g.beginPath(); g.ellipse(x + ox, y + oy, 1.5 + rnd() * 5, 1 + rnd() * 3, rnd() * Math.PI, 0, Math.PI * 2); g.fill();
      }
    }
  }
  g.globalAlpha = 1;
  const t = new THREE.CanvasTexture(cv);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.anisotropy = 4;
  return t;
}

/** Простой генератор случайных чисел с зерном — картинка одинаковая при каждом запуске. */
function seeded(seed) {
  let s = seed >>> 0;
  return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
}
