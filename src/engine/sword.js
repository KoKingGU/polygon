// Three.js: изогнутый клинок (свой дизайн). Светлая сталь с долом и линией закалки, гарда из
// стальных листьев, рукоять в бирюзовой обмотке, навершие-бутон. Всё построено кодом,
// текстуры — картинки из assets/textures/sword (их рисует tools/sword/bake.html).
//
// Оси меча: +Y — вдоль клинка (рукоять около 0, острие вверху), +X — сторона лезвия, Z — толщина.

import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';

const DIR = 'assets/textures/sword/';

/**
 * @returns { group, base, tip } — модель и две точки на клинке (в осях меча) для следа удара.
 */
export async function buildSword(renderer, bust = (u) => u, cfg = {}) {
  const loader = new THREE.TextureLoader();
  const tex = async (name, srgb, rx = 1, ry = 1) => {
    const t = await loader.loadAsync(bust(DIR + name));
    t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
    t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.repeat.set(rx, ry);
    t.anisotropy = renderer.capabilities.getMaxAnisotropy();
    return t;
  };
  const [bladeC, bladeR, bladeN, gripC, gripN, leafC, leafN] = await Promise.all([
    tex('blade_color.jpg', true), tex('blade_rough.jpg', false), tex('blade_normal.jpg', false),
    tex('grip_color.jpg', true, 1, 4), tex('grip_normal.jpg', false, 1, 4),
    tex('leaf_color.jpg', true), tex('leaf_normal.jpg', false),
  ]);
  const env = swordEnvironment(renderer, cfg.sunDirection);

  const bladeMat = new THREE.MeshStandardMaterial({
    map: bladeC, roughnessMap: bladeR, normalMap: bladeN, metalness: 1, roughness: 1, envMap: env, envMapIntensity: 1.1,
  });
  const steelMat = new THREE.MeshStandardMaterial({ color: '#c6ccd3', metalness: 1, roughness: 0.3, envMap: env });
  const leafMat = new THREE.MeshStandardMaterial({ map: leafC, normalMap: leafN, metalness: 1, roughness: 0.34, envMap: env });
  const gripMat = new THREE.MeshStandardMaterial({ map: gripC, normalMap: gripN, normalScale: new THREE.Vector2(1.2, 1.2), roughness: 0.78 });

  const B = { length: 0.78, width: 0.033, thick: 0.0068, curve: 0.036, y0: 0.135, ...cfg.blade };
  const group = new THREE.Group();
  group.name = 'CurvedBlade';
  const add = (geo, mat) => { const m = new THREE.Mesh(geo, mat); m.castShadow = m.receiveShadow = true; group.add(m); return m; };

  add(bladeGeometry(B), bladeMat);

  // упор у клинка (стальная муфта) и диск гарды
  const collar = new THREE.BoxGeometry(B.width + 0.008, 0.026, B.thick + 0.008, 1, 1, 1);
  collar.translate(0, B.y0 - 0.013, 0);
  const disc = new THREE.CylinderGeometry(0.03, 0.03, 0.014, 32);
  disc.scale(1, 1, 0.62); disc.translate(0, B.y0 - 0.033, 0);
  // кольца на концах рукояти
  const ferA = new THREE.CylinderGeometry(0.0188, 0.0188, 0.009, 24); ferA.scale(1, 1, 0.86); ferA.translate(0, 0.091, 0);
  const ferB = ferA.clone(); ferB.translate(0, -0.182, 0);
  // навершие — стальной бутон
  const pommel = new THREE.LatheGeometry([
    [0.0, -0.095], [0.017, -0.097], [0.022, -0.11], [0.021, -0.125], [0.014, -0.138], [0.006, -0.148], [0.0, -0.153],
  ].map(([r, y]) => new THREE.Vector2(r, y)), 24);
  pommel.scale(1, 1, 0.86);
  add(mergeGeometries([collar, disc, ferA, ferB, pommel].map((g) => g.toNonIndexed()), false), steelMat);

  // гарда: два больших листа вдоль лезвия/обуха, два малых — поперёк; кончики загнуты к клинку
  const gy = B.y0 - 0.03;
  const leaves = [
    leafGeometry(0.085, 0.024, 0.028, 0, gy),
    leafGeometry(0.075, 0.021, 0.024, Math.PI, gy),
    leafGeometry(0.045, 0.016, 0.012, Math.PI / 2, gy - 0.002),
    leafGeometry(0.045, 0.016, 0.012, -Math.PI / 2, gy - 0.002),
  ];
  add(mergeGeometries(leaves, false), leafMat);

  // рукоять (овальная, в обмотке)
  const grip = new THREE.CylinderGeometry(0.0165, 0.0165, 0.174, 32, 1, true);
  grip.scale(1, 1, 0.84);
  add(grip, gripMat);

  // точки для следа: от трети клинка до острия (в осях меча)
  const pt = (s) => new THREE.Vector3(-B.curve * s * s, B.y0 + s * B.length, 0);
  return { group, base: pt(0.3), tip: pt(0.99) };
}

/**
 * Клинок: обух сзади (−X), лезвие спереди (+X), изгиб к обуху. Сечение — обух, две плоскости,
 * два спуска к лезвию (острые грани — у каждой полосы свои вершины). У острия лезвие загибается к обуху.
 */
function bladeGeometry(B) {
  const n = 90, strips = [[0, 1, 0.04, 0.66], [1, 2, 0.66, 1], [2, 3, 1, 0.66], [3, 4, 0.66, 0.04], [4, 0, 0.0, 0.04]];
  const pos = [], uv = [], idx = [];
  const section = (s) => {
    const tipStart = 0.86;
    const shape = s < tipStart ? 1 : Math.sqrt(Math.max(0, 1 - ((s - tipStart) / (1 - tipStart)) ** 2));
    const e = B.width * (1 - 0.2 * s) * shape;                 // ширина: от обуха до лезвия
    const t = B.thick * (1 - 0.45 * s) * Math.sqrt(shape) + 0.0004;
    const xs = -B.width / 2 - B.curve * s * s, y = B.y0 + s * B.length;
    return [[xs, y, t / 2], [xs + e * 0.66, y, t * 0.42], [xs + e, y, 0], [xs + e * 0.66, y, -t * 0.42], [xs, y, -t / 2]];
  };
  for (const [a, b, va, vb] of strips) {
    const start = pos.length / 3;
    for (let i = 0; i <= n; i++) {
      const s = i / n, P = section(s);
      pos.push(...P[a], ...P[b]);
      uv.push(s, va, s, vb);
    }
    for (let i = 0; i < n; i++) {
      const k = start + i * 2;
      idx.push(k, k + 2, k + 1, k + 1, k + 2, k + 3);
    }
  }
  // торец у гарды (закрыт муфтой, но пусть будет)
  const P0 = section(0), c = pos.length / 3;
  for (const p of P0) { pos.push(...p); uv.push(0, 0.5); }
  idx.push(c, c + 2, c + 1, c, c + 3, c + 2, c, c + 4, c + 3);
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  g.setIndex(idx);
  g.computeVertexNormals();
  // нормали должны смотреть наружу: проверяем по плоскости (+Z у первой полосы)
  const nz = g.attributes.normal.getZ(Math.floor(n / 2) * 2);
  if (nz < 0) { const I = g.index.array; for (let i = 0; i < I.length; i += 3) [I[i + 1], I[i + 2]] = [I[i + 2], I[i + 1]]; g.computeVertexNormals(); }
  return g;
}

/** Стальной лист: контур-капля, толщина, кончик загнут вверх (к клинку). ang — куда смотрит (вокруг Y). */
function leafGeometry(len, wid, curl, ang, y) {
  const sh = new THREE.Shape();
  sh.moveTo(0, 0);
  sh.bezierCurveTo(len * 0.25, wid * 1.1, len * 0.7, wid * 0.8, len, 0);
  sh.bezierCurveTo(len * 0.7, -wid * 0.8, len * 0.25, -wid * 1.1, 0, 0);
  const uvGen = {
    generateTopUV(g, v, a, b, c) { return [a, b, c].map((i) => new THREE.Vector2(v[i * 3] / len, v[i * 3 + 1] / (wid * 2.2) + 0.5)); },
    generateSideWallUV(g, v, a, b, c, d) { return [a, b, c, d].map((i) => new THREE.Vector2(v[i * 3] / len, 0.5)); },
  };
  const g = new THREE.ExtrudeGeometry(sh, { depth: 0.004, bevelEnabled: true, bevelThickness: 0.0018, bevelSize: 0.0015, bevelSegments: 2, curveSegments: 16, UVGenerator: uvGen });
  g.translate(0, 0, -0.002);
  // лист стоит в плоскости клинка (контур виден сбоку), кончик загибается вверх — к клинку
  const P = g.attributes.position;
  for (let i = 0; i < P.count; i++) {
    const x = P.getX(i);
    P.setY(i, P.getY(i) + curl * (x / len) ** 2);
  }
  g.translate(0.012, 0, 0); // от центра гарды
  g.rotateY(ang);
  g.translate(0, y, 0);
  g.computeVertexNormals();
  return g;
}

/** Отражения для металла: небо, тёплый горизонт, оранжевая земля и солнце (свой маленький мир). */
function swordEnvironment(renderer, sunDir = [-0.45, 0.75, 0.5]) {
  const scene = new THREE.Scene();
  const geo = new THREE.SphereGeometry(10, 48, 24);
  const P = geo.attributes.position, col = [];
  const sky = new THREE.Color('#7fa8d4'), hor = new THREE.Color('#f4dcbc'), gnd = new THREE.Color('#c07035'), low = new THREE.Color('#6b3d1f');
  const c = new THREE.Color();
  for (let i = 0; i < P.count; i++) {
    const y = P.getY(i) / 10;
    if (y >= 0) c.copy(hor).lerp(sky, Math.pow(y, 0.5));
    else c.copy(gnd).lerp(low, Math.pow(-y, 0.6));
    col.push(c.r, c.g, c.b);
  }
  geo.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
  scene.add(new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.BackSide })));
  const sun = new THREE.Mesh(new THREE.SphereGeometry(0.9, 16, 8), new THREE.MeshBasicMaterial({ color: new THREE.Color(6, 5.4, 4.6) }));
  sun.position.set(...sunDir).normalize().multiplyScalar(8);
  scene.add(sun);
  const pmrem = new THREE.PMREMGenerator(renderer);
  const env = pmrem.fromScene(scene, 0.02).texture;
  pmrem.dispose();
  return env;
}
