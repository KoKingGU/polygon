// Three.js: пышные кроны для деревьев Долины Тлеющего Света — такие же пучки листьев, как в нашем лесу
// (карточки листьев внутри шара, мягкий свет «шаром», листва светится на просвет, качается от ветра).
// Стволы и ветки — из выгрузки; угловатая крона вблизи скрыта, вместо неё — пучки. Где стоят пучки
// и какого они цвета, берётся из самой кроны в выгрузке (клетки по 1.7 м, где были листья).
// Кусты — так же, клетки мельче. Вдали (дальше NEAR) — прежние простые кроны: так кадр не перегружается;
// на границе одно плавно сменяется другим (точками на экране, без скачка).

import * as THREE from 'three';
import { clusterGeometry, foliageMaterial } from './forest.js?v=release-36%20%2804904e4%29';

export const NEAR = { tree: 110, bush: 70 };   // ближе — пучки листьев, дальше — кроны из выгрузки, м
export const BAND = 18;           // на последних BAND м крона из выгрузки плавно сменяется пучками (точками)
const CELL = { tree: 1.7, bush: 0.75 };          // клетка, по которой крона делится на пучки, м
const MAX = { tree: 20000, bush: 8000 };          // пучков в кадре не больше

/** Плавная смена (одна и та же сетка точек на экране — у пучков и у кроны дополняют друг друга). */
export const DITHER_GLSL = `
  float valeIgn( vec2 p ) { return fract( 52.9829189 * fract( dot( p, vec2( 0.06711056, 0.00583715 ) ) ) ); }`;

/** Лист как в нашем лесу, но серый (оттенок задаёт цвет пучка): из assets/textures/forest/leaves_green.png. */
async function neutralLeaves(renderer, bust) {
  const img = await new THREE.ImageLoader().loadAsync(bust('assets/textures/forest/leaves_green.png'));
  const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
  const g = c.getContext('2d'); g.drawImage(img, 0, 0);
  const d = g.getImageData(0, 0, c.width, c.height), D = d.data;
  let s = 0, n = 0;
  for (let i = 0; i < D.length; i += 4) if (D[i + 3] > 128) { s += 0.2126 * D[i] + 0.7152 * D[i + 1] + 0.0722 * D[i + 2]; n++; }
  const mean = s / Math.max(1, n);
  for (let i = 0; i < D.length; i += 4) {
    const l = (0.2126 * D[i] + 0.7152 * D[i + 1] + 0.0722 * D[i + 2]) / mean;     // в среднем 1
    const v = Math.min(255, 205 * l);
    D[i] = D[i + 1] = D[i + 2] = v;
  }
  g.putImageData(d, 0, 0);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = renderer.capabilities.getMaxAnisotropy();
  return t;
}

/** Листва ли это по цвету вершины (как в шейдере vale_style: относительная насыщенность в гамме экрана;
 *  тёмное бурое — кора, даже если насыщенное). */
export function isLeafColor(r, g, b) {
  if (r >= g && g >= b && r < 0.2) return false;                // тёмное бурое — ствол и ветки
  const sr = Math.sqrt(Math.max(r, 0)), sg = Math.sqrt(Math.max(g, 0)), sb = Math.sqrt(Math.max(b, 0));
  const mx = Math.max(sr, sg, sb), mn = Math.min(sr, sg, sb);
  return (mx - mn) / Math.max(mx, 1e-3) > 0.49 && Math.max(r, g, b) > 0.08;
}

export async function createValeTrees(renderer, bust, sunDirection) {
  const time = { value: 0 }, sunView = { value: new THREE.Vector3(0, 1, 0) };
  const sunDir = new THREE.Vector3(...sunDirection).normalize();
  const leaves = await neutralLeaves(renderer, bust);
  const geo = clusterGeometry();
  const layers = {};
  for (const kind of ['tree', 'bush']) layers[kind] = makeLayer(kind);
  return {
    layers,
    update(dt, camera) {
      time.value += dt;
      if (camera) sunView.value.copy(sunDir).transformDirection(camera.matrixWorldInverse);
    },
  };

  /** Слой пучков (деревья или кусты): своя дальность и размер клетки. */
  function makeLayer(kind) {
  const near = NEAR[kind], cellSize = CELL[kind];
  const mat = foliageMaterial(leaves, time, sunView);
  const baseCompile = mat.onBeforeCompile;
  mat.onBeforeCompile = (sh, r) => {
    baseCompile(sh, r);
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vFolW;')
      .replace('#include <project_vertex>', '#include <project_vertex>\nvFolW = ( modelMatrix * instanceMatrix * vec4( transformed, 1.0 ) ).xyz;');
    sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec3 vFolW;' + DITHER_GLSL)
      .replace('void main() {', `void main() {
        // у границы дальности пучки проявляются точками (там же точками исчезает крона из выгрузки)
        if ( valeIgn( gl_FragCoord.xy ) < smoothstep( ${(near - BAND).toFixed(1)}, ${near.toFixed(1)}, length( vFolW - cameraPosition ) ) ) discard;`);
  };
  mat.customProgramCacheKey = () => `vale-foliage-${near}`;
  const mesh = new THREE.InstancedMesh(geo, mat, MAX[kind]);
  mesh.count = 0;
  mesh.frustumCulled = false;
  mesh.castShadow = false;          // тень даёт крона из выгрузки (её форма почти та же)
  mesh.receiveShadow = true;
  mesh.setColorAt(0, new THREE.Color(1, 1, 1));
  mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
  mesh.name = `ValeFoliage_${kind}`;

  /**
   * Пучки одного вида дерева (по сетке его кроны): [{ m — матрица пучка в осях дерева, c — цвет }].
   * geometries — все сетки нулевого уровня детализации этого дерева.
   */
  function analyze(geometries, seed = 1) {
    const cells = new Map();
    let tx = 0, ty = 0, tz = 0, tw = 0;
    const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3(), e1 = new THREE.Vector3(), e2 = new THREE.Vector3();
    for (const g of geometries) {
      const P = g.attributes.position, C = g.attributes.color;
      if (!C) continue;
      const I = g.index ? g.index.array : null, nt = (I ? I.length : P.count) / 3;
      for (let t = 0; t < nt; t++) {
        const i0 = I ? I[t * 3] : t * 3, i1 = I ? I[t * 3 + 1] : t * 3 + 1, i2 = I ? I[t * 3 + 2] : t * 3 + 2;
        const cr = (C.getX(i0) + C.getX(i1) + C.getX(i2)) / 3, cg = (C.getY(i0) + C.getY(i1) + C.getY(i2)) / 3, cb = (C.getZ(i0) + C.getZ(i1) + C.getZ(i2)) / 3;
        if (!isLeafColor(cr, cg, cb)) continue;
        a.fromBufferAttribute(P, i0); b.fromBufferAttribute(P, i1); c.fromBufferAttribute(P, i2);
        const w = e1.subVectors(b, a).cross(e2.subVectors(c, a)).length() * 0.5 + 1e-4;
        const x = (a.x + b.x + c.x) / 3, y = (a.y + b.y + c.y) / 3, z = (a.z + b.z + c.z) / 3;
        const key = `${Math.floor(x / cellSize)}|${Math.floor(y / cellSize)}|${Math.floor(z / cellSize)}`;
        let k = cells.get(key);
        if (!k) cells.set(key, k = { x: 0, y: 0, z: 0, w: 0, r: 0, g: 0, b: 0 });
        k.x += x * w; k.y += y * w; k.z += z * w; k.w += w; k.r += cr * w; k.g += cg * w; k.b += cb * w;
        tx += x * w; ty += y * w; tz += z * w; tw += w;
      }
    }
    if (!tw) return [];
    const ctr = new THREE.Vector3(tx / tw, ty / tw, tz / tw);
    let s = seed >>> 0;
    const rnd = () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296);
    const out = [], p = new THREE.Vector3(), q = new THREE.Quaternion(), sc = new THREE.Vector3();
    const minW = 0.12 * cellSize * cellSize;
    for (const k of cells.values()) {
      if (k.w < minW) continue;
      p.set(k.x / k.w, k.y / k.w, k.z / k.w);
      p.lerp(ctr, Math.min(0.9, (0.2 * cellSize) / Math.max(0.3, p.distanceTo(ctr))));   // чуть внутрь кроны
      q.setFromEuler(new THREE.Euler(0, rnd() * 6.28, (rnd() - 0.5) * 0.3));
      const S = cellSize * (1.0 + rnd() * 0.25);
      out.push({
        m: new THREE.Matrix4().compose(p, q, sc.set(S * (0.95 + rnd() * 0.2), S * (0.75 + rnd() * 0.15), S * (0.95 + rnd() * 0.2))),
        c: new THREE.Color(k.r / k.w, k.g / k.w, k.b / k.w).multiplyScalar(0.95 + rnd() * 0.15),
      });
    }
    return out;
  }

  // ---- раскладка на кадр: begin() → add(матрица дерева, пучки) для каждого близкого дерева → end() ----
  let n = 0;
  const wm = new THREE.Matrix4(), tm = new THREE.Matrix4();
  return {
    mesh, analyze, near,
    begin() { n = 0; },
    add(treeMatrixArray, offset, clusters) {
      tm.fromArray(treeMatrixArray, offset);
      for (const k of clusters) {
        if (n >= MAX[kind]) return;
        wm.multiplyMatrices(tm, k.m);
        mesh.setMatrixAt(n, wm);
        mesh.setColorAt(n, k.c);
        n++;
      }
    },
    end() {
      mesh.count = n;
      mesh.instanceMatrix.needsUpdate = true;
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    },
  };
  }
}
