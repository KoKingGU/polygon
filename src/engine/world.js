// Three.js: рендер, свет, пол и объекты карты из data/level.json.
// При переезде на другой движок переписывается только папка src/engine.

import * as THREE from 'three';
import { clone as cloneModel } from 'three/addons/utils/SkeletonUtils.js';

export function createRenderer(container, quality) {
  const renderer = new THREE.WebGLRenderer({ antialias: quality.antialias, powerPreference: 'high-performance' });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, quality.pixelRatio));
  renderer.setSize(window.innerWidth, window.innerHeight);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap; // дешевле, чем PCFSoft
  container.appendChild(renderer.domElement);
  return renderer;
}

export function createScene(level, cfg, quality) {
  const scene = new THREE.Scene();
  const sky = level.sky ?? {};
  const horizon = new THREE.Color(sky.horizon ?? '#c3d0dd');
  scene.background = horizon;
  // Туман прячет край пола и делает даль светлее — видно горизонт, как в Spellbreak.
  scene.fog = new THREE.Fog(horizon, sky.fogNear ?? 30, sky.fogFar ?? 75);
  const haze = sky.haze ? setupHaze(sky.haze) : null; // оранжевая дымка у земли вдали
  scene.add(createSky(sky.top ?? '#7fa3cf', horizon, haze));

  // Рассеянный свет (небо сверху, земля снизу) + солнце с тенью. Цвета и сила — level.lighting.
  const L = level.lighting ?? {};
  scene.add(new THREE.HemisphereLight(L.sky ?? '#b4c4dc', L.ground ?? '#3a4556', L.hemiIntensity ?? 2.0));
  const sun = new THREE.DirectionalLight(L.sun ?? '#fff6e8', L.sunIntensity ?? 4.2);
  const [dx, dy, dz] = L.sunDirection ?? cfg.sun.direction;
  sun.userData.dir = new THREE.Vector3(dx, dy, dz).normalize();
  if (cfg.sun.shadows) {
    sun.castShadow = true;
    sun.shadow.mapSize.set(quality.shadowMap, quality.shadowMap);
    const a = cfg.sun.shadowArea;
    Object.assign(sun.shadow.camera, { left: -a, right: a, top: a, bottom: -a, near: 1, far: 160 });
    sun.shadow.bias = -0.0005;
    sun.shadow.normalBias = 0.02;
  }
  scene.add(sun, sun.target);

  const floor = createFloor(level.floor);
  scene.add(floor);

  const objects = new THREE.Group();
  objects.name = 'Objects';
  scene.add(objects);

  return { scene, sun, floor, objects };
}

/**
 * Солнце и область теней ездят за игроком — тени чёткие при маленькой карте теней.
 * area — другой размер области (например, вся пещера целиком, чтобы внутрь не светило сквозь скалу).
 */
export function followSun(sun, target, area = null) {
  const cam = sun.shadow.camera;
  const a = area ?? sun.userData.area ?? (sun.userData.area = cam.right);
  if (cam.right !== a) { Object.assign(cam, { left: -a, right: a, top: a, bottom: -a }); cam.updateProjectionMatrix(); }
  sun.target.position.copy(target);
  sun.position.copy(target).addScaledVector(sun.userData.dir, 70); // далеко — чтобы тени давали и высокие объекты
}

/**
 * Дымка у земли вдали (level.sky.haze): тёплый воздух над землёй. Рядом с героем её нет (start, м),
 * дальше гуще (density), выше над землёй — прозрачнее (falloff), сильнее amount — не бывает.
 * Встраивается в туман Three.js, поэтому действует на всё, у чего туман включён.
 */
function setupHaze(h) {
  const c = new THREE.Color(h.color ?? '#f0b06a'), num = (v) => Number(v).toFixed(5);
  const color = `linearToOutputTexel( vec4( ${num(c.r)}, ${num(c.g)}, ${num(c.b)}, 1.0 ) ).rgb`;
  const S = THREE.ShaderChunk;
  S.fog_pars_vertex = S.fog_pars_vertex.replace('varying float vFogDepth;', 'varying float vFogDepth;\n\tvarying vec3 vHazeWorld;');
  S.fog_vertex = S.fog_vertex.replace('vFogDepth = - mvPosition.z;', 'vFogDepth = - mvPosition.z;\n\tvHazeWorld = cameraPosition + mvPosition.xyz * mat3( viewMatrix );');
  S.fog_pars_fragment = S.fog_pars_fragment.replace('varying float vFogDepth;', 'varying float vFogDepth;\n\tvarying vec3 vHazeWorld;');
  S.fog_fragment += `
#ifdef USE_FOG
	{
		float hzD = length( vHazeWorld.xz - cameraPosition.xz );
		float hz = ( 1.0 - exp( - max( hzD - ${num(h.start ?? 12)}, 0.0 ) * ${num(h.density ?? 0.018)} ) )
			* exp( - max( vHazeWorld.y, 0.0 ) * ${num(h.falloff ?? 0.3)} )
			* smoothstep( -4.0, -0.5, vHazeWorld.y ); // под землёй (пещера, ущелье) дымки нет
		gl_FragColor.rgb = mix( gl_FragColor.rgb, ${color}, hz * ${num(h.amount ?? 0.6)} );
	}
#endif`;
  // на небе — полоса у горизонта того же цвета, чтобы земля и небо сходились без шва
  const sky = `gl_FragColor.rgb = mix( gl_FragColor.rgb, ${color}, ${num(h.amount ?? 0.6)} * ( 1.0 - smoothstep( -0.02, ${num(h.skyHeight ?? 0.12)}, normalize( vSkyDir ).y ) ) );`;
  return { sky };
}

/** Небо: большая сфера с градиентом (сверху синее, у горизонта светлее). Ездит за камерой. */
function createSky(topColor, horizon, haze = null) {
  const geo = new THREE.SphereGeometry(300, 16, 12);
  const top = new THREE.Color(topColor);
  const colors = [];
  const pos = geo.attributes.position;
  for (let i = 0; i < pos.count; i++) {
    const t = Math.max(0, pos.getY(i) / 300); // 0 у горизонта, 1 в зените
    const c = horizon.clone().lerp(top, Math.pow(t, 0.6));
    colors.push(c.r, c.g, c.b);
  }
  geo.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3));
  const mesh = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({
    vertexColors: true, side: THREE.BackSide, fog: false, depthWrite: false,
  }));
  if (haze) mesh.material.onBeforeCompile = (sh) => {
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vSkyDir;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvSkyDir = position;');
    sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec3 vSkyDir;')
      .replace('#include <colorspace_fragment>', '#include <colorspace_fragment>\n' + haze.sky);
  };
  mesh.name = 'Sky';
  mesh.renderOrder = -1;
  mesh.onBeforeRender = (r, s, camera) => mesh.position.copy(camera.position);
  return mesh;
}

// ---------- Пол ----------

/** Шахматный пол: текстура рисуется кодом, квадрат пола едет за игроком («бесконечный» пол). */
function createFloor(f) {
  const tile = f.tile ?? 1.5;
  const px = 128;
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = px * 2;
  const g = canvas.getContext('2d');
  for (let i = 0; i < 2; i++) {
    for (let j = 0; j < 2; j++) {
      g.fillStyle = (i + j) % 2 ? f.colorB : f.colorA;
      g.fillRect(i * px, j * px, px, px);
    }
  }
  g.strokeStyle = f.line;
  g.lineWidth = 2;
  for (let k = 0; k <= 2; k++) {
    g.beginPath(); g.moveTo(k * px, 0); g.lineTo(k * px, px * 2); g.stroke();
    g.beginPath(); g.moveTo(0, k * px); g.lineTo(px * 2, k * px); g.stroke();
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.anisotropy = 4;

  const size = f.size ?? 160;
  const period = tile * 2; // текстура = 2×2 клетки
  tex.repeat.set(size / period, size / period);
  const mesh = new THREE.Mesh(
    new THREE.PlaneGeometry(size, size).rotateX(-Math.PI / 2),
    new THREE.MeshLambertMaterial({ map: tex }),
  );
  mesh.receiveShadow = true;
  mesh.name = 'Floor';
  mesh.userData.period = period;
  return mesh;
}

/** Сдвигает пол за игроком шагом в период текстуры — клетки остаются на месте. */
export function followFloor(floor, target) {
  const p = floor.userData.period;
  floor.position.set(Math.round(target.x / p) * p, 0, Math.round(target.z / p) * p);
}

// ---------- Объекты карты ----------

/**
 * Создаёт объекты из level.objects. Возвращает { boxes — прямоугольники для столкновений,
 * enemies — враги (манекены) }. Поддерживаемые типы — см. README («Как добавить объект»).
 */
export async function buildObjects(group, list, loader, makeBox) {
  const boxes = [];
  const enemies = [];
  const models = new Map();
  for (const o of list) {
    const [x, y, z] = o.pos ?? [0, 0, 0];
    const rotY = ((o.rotY ?? 0) * Math.PI) / 180;
    let node;
    if (o.type === 'box' || o.type === 'cylinder') {
      const [w, h, d] = o.size ?? [1, 1, 1];
      const geo = o.type === 'box'
        ? new THREE.BoxGeometry(w, h, d)
        : new THREE.CylinderGeometry(w / 2, w / 2, h, o.segments ?? 16);
      node = new THREE.Mesh(geo, new THREE.MeshLambertMaterial({ color: o.color ?? '#888888' }));
      node.position.set(x, y + h / 2, z); // pos — точка на полу под центром объекта
      if (o.collide !== false) {
        // поворот учитываем только кратный 90° (для простоты)
        const swap = Math.round(Math.abs(o.rotY ?? 0) / 90) % 2 === 1;
        boxes.push(makeBox(x, z, swap ? d : w, swap ? w : d));
      }
    } else if (o.type === 'dummy') {
      node = buildDummy(o.color);
      node.position.set(x, y, z);
      boxes.push(makeBox(x, z, 0.5, 0.5));
      enemies.push({ x, z, radius: 0.3, node, hitT: 99 });
    } else if (o.type === 'model') {
      if (!models.has(o.src)) models.set(o.src, loader.loadAsync(o.src));
      const gltf = await models.get(o.src);
      node = cloneModel(gltf.scene); // обычный clone() ломает модели с костями
      node.position.set(x, y, z);
      node.scale.setScalar(o.scale ?? 1);
      if (Array.isArray(o.collide)) boxes.push(makeBox(x, z, o.collide[0], o.collide[1]));
    } else {
      console.warn('Неизвестный тип объекта', o);
      continue;
    }
    node.rotation.y = rotY;
    node.name = o.id ?? o.type;
    node.traverse((n) => { if (n.isMesh) { n.castShadow = true; n.receiveShadow = true; } });
    group.add(node);
  }
  return { boxes, enemies };
}

// ---------- Манекен ----------

/** Тренировочный манекен: столб, соломенное тело, голова. Качается и краснеет от удара. */
function buildDummy(color = '#c9a25e') {
  const g = new THREE.Group();
  const wood = new THREE.MeshLambertMaterial({ color: '#5b412a' });
  const straw = new THREE.MeshLambertMaterial({ color });
  const base = new THREE.Mesh(new THREE.CylinderGeometry(0.35, 0.4, 0.12, 12), wood);
  base.position.y = 0.06;
  const pivot = new THREE.Group(); // качается вокруг основания
  pivot.position.y = 0.12;
  const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 1.5, 8), wood);
  pole.position.y = 0.75;
  const body = new THREE.Mesh(new THREE.CylinderGeometry(0.24, 0.2, 0.75, 10), straw);
  body.position.y = 1.15;
  const arms = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 1.0, 6).rotateZ(Math.PI / 2), wood);
  arms.position.y = 1.35;
  const head = new THREE.Mesh(new THREE.SphereGeometry(0.17, 12, 8), straw);
  head.position.y = 1.7;
  pivot.add(pole, body, arms, head);
  g.add(base, pivot);
  g.userData.pivot = pivot;
  g.userData.straw = straw;
  g.userData.color = new THREE.Color(color);
  return g;
}

/** Удар по манекену: запоминаем, откуда били, чтобы качнуть его от героя. */
export function hitDummy(enemy, fromX, fromZ) {
  enemy.hitT = 0;
  const dx = enemy.x - fromX, dz = enemy.z - fromZ;
  const d = Math.hypot(dx, dz) || 1;
  enemy.hitDir = [dx / d, dz / d];
}

export function updateDummies(enemies, dt) {
  const red = new THREE.Color('#e04a3a');
  for (const e of enemies) {
    e.hitT += dt;
    const { pivot, straw, color } = e.node.userData;
    const t = e.hitT;
    const tilt = t < 1.2 ? 0.35 * Math.exp(-t * 4) * Math.cos(t * 16) : 0; // затухающее покачивание
    const [hx, hz] = e.hitDir ?? [0, 0];
    pivot.rotation.set(hz * tilt, 0, -hx * tilt); // наклон от героя (в локальных осях манекена без поворота)
    straw.color.copy(color).lerp(red, Math.max(0, 1 - t * 4));
  }
}

// ---------- Метка цели ----------

/** Кружок на земле под врагом, на которого наведён удар (мягкое наведение). */
export function createTargetMarker() {
  const ring = new THREE.Mesh(
    new THREE.RingGeometry(0.48, 0.58, 40).rotateX(-Math.PI / 2),
    new THREE.MeshBasicMaterial({ color: '#ffd36b', transparent: true, opacity: 0.85, depthWrite: false }),
  );
  ring.name = 'TargetMarker';
  ring.renderOrder = 1;
  ring.visible = false;
  return ring;
}

/** target — враг из PlayerLogic.target (или null): метка видна, пока идёт удар по цели. */
export function updateTargetMarker(marker, target) {
  marker.visible = !!target;
  if (target) marker.position.set(target.x, 0.02, target.z);
}

/** Клетчатый пол полигона не рисуется внутри прямоугольника (тут уже своя земля). Можно звать несколько раз. */
export function cutFloorRect(scene, rect) {
  const floor = scene.getObjectByName('Floor');
  if (!floor) return;
  const cuts = (floor.userData.cuts ??= []);
  cuts.push(new THREE.Vector4(...rect));
  floor.material.onBeforeCompile = (sh) => {
    sh.uniforms.uCuts = { value: cuts };
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying vec2 vCutW;')
      .replace('#include <project_vertex>', '#include <project_vertex>\nvCutW = ( modelMatrix * vec4( transformed, 1.0 ) ).xz;');
    sh.fragmentShader = sh.fragmentShader.replace('#include <common>', `#include <common>\nuniform vec4 uCuts[ ${cuts.length} ]; varying vec2 vCutW;`)
      .replace('void main() {', `void main() {
        for ( int i = 0; i < ${cuts.length}; i ++ ) { vec4 c = uCuts[ i ]; if ( vCutW.x > c.x && vCutW.x < c.z && vCutW.y > c.y && vCutW.y < c.w ) discard; }`);
  };
  floor.material.customProgramCacheKey = () => 'floor-cut-' + cuts.length;
  floor.material.needsUpdate = true;
}

