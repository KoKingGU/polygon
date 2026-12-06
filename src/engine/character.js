// Three.js: модель персонажа (.glb), анимации по таблице CONFIG.player.animations и меч в руке.

import * as THREE from 'three';

export class CharacterView {
  /** gltf — результат GLTFLoader, cfg — CONFIG.player, blade — готовый меч ({ group, base, tip }) или null */
  constructor(gltf, cfg, blade = null) {
    this.cfg = cfg;
    this.root = new THREE.Group();          // поворот и положение персонажа
    this.model = gltf.scene;
    this.model.scale.setScalar(cfg.scale);
    this.root.add(this.model);
    this.model.traverse((n) => {
      if (!n.isMesh) return;
      n.castShadow = true;
      n.receiveShadow = true; // в тени скал (пещера) герой тоже в тени
      n.frustumCulled = false; // у анимированных моделей рамка не обновляется
      n.material = toLambert(n.material);
    });

    // Анимации: «что делает герой» → клип из файла. Один клип может стоять у нескольких
    // действий (attack1..3) — тогда у каждого своя копия, чтобы плавные переходы не ломались.
    const clips = new Map(gltf.animations.map((c) => [c.name, c]));
    this.mixer = new THREE.AnimationMixer(this.model);
    this.actions = {};
    const missing = [];
    const used = new Set();
    this.rootMotion = {};
    for (const [name, a] of Object.entries(cfg.animations)) {
      let clip = clips.get(a.clip);
      if (!clip) { missing.push(a.clip); continue; }
      if (used.has(clip) || a.rootMotion) clip = clip.clone();
      used.add(clip);
      if (a.rootMotion) {
        const rm = extractRootMotion(clip, this.model, cfg.rootBone ?? 'root');
        if (rm) this.rootMotion[name] = rm;
      }
      const action = this.mixer.clipAction(clip);
      if (a.loop === false) {
        action.setLoop(THREE.LoopOnce);
        action.clampWhenFinished = true;
      }
      this.actions[name] = action;
    }
    if (missing.length) {
      console.warn('Нет анимаций в модели:', missing.join(', '),
        '\nЕсть:', [...clips.keys()].join(', '));
    }
    this.current = null;

    this.sword = attachSword(this.model, cfg.sword, blade?.group);
    // две точки на клинке (в осях меча) — для следа удара
    const L = cfg.sword?.length ?? 0.9;
    this.bladePts = blade ? { base: blade.base, tip: blade.tip }
      : { base: new THREE.Vector3(0, 0.1 + L * 0.2, 0), tip: new THREE.Vector3(0, 0.1 + L * 0.7, 0) };
  }

  /** Точки клинка в мире (base — ближе к гарде, tip — острие). false — меча нет. */
  bladeWorld(base, tip) {
    if (!this.sword) return false;
    const s = this.sword.children[0];
    s.updateWorldMatrix(true, false);
    base.copy(this.bladePts.base).applyMatrix4(s.matrixWorld);
    tip.copy(this.bladePts.tip).applyMatrix4(s.matrixWorld);
    return true;
  }

  /** Длины анимаций по действиям, с — нужны логике (когда кончается удар, кувырок…). */
  animLengths() {
    const out = {};
    for (const [n, a] of Object.entries(this.actions)) out[n] = a.getClip().duration;
    return out;
  }

  /** Применяет состояние из PlayerLogic. */
  sync(logic, dt) {
    this.root.position.set(logic.pos.x, logic.pos.y, logic.pos.z);
    this.root.rotation.y = logic.facing;
    if (this.sword) this.sword.visible = logic.armed;

    const { name, speed, restart, startAt } = logic.anim;
    const next = this.actions[name] ?? this.actions.idle;
    if (next && (next !== this.current || restart)) {
      const fade = logic.state === 'attack' || logic.state === 'roll' ? 0.08 : 0.18;
      next.reset().play();
      if (restart && startAt) next.time = startAt;
      if (this.current && this.current !== next) next.crossFadeFrom(this.current, fade, false);
      this.current = next;
    }
    if (this.current) this.current.timeScale = speed;
    this.mixer.update(dt);
  }
}

/**
 * Root motion: анимация, в которой скелет сам едет вперёд (например Roll_RM).
 * Вынимаем из неё горизонтальное движение корневой кости — модель остаётся на месте,
 * а логика двигает героя ровно на столько же (и упирается в стены, а не проходит сквозь).
 * Возвращает кривую { t:[с], x:[м], z:[м] } в осях персонажа (z — вперёд, x — влево).
 */
function extractRootMotion(clip, model, boneName) {
  const track = clip.tracks.find((t) => t.name === `${boneName}.position`);
  const bone = model.getObjectByName(boneName);
  if (!track || !bone) return null;
  model.updateMatrixWorld(true);
  // Из пространства родителя кости — в пространство модели (без масштаба самой модели).
  const toModel = new THREE.Matrix4().copy(model.matrixWorld).invert().multiply(bone.parent.matrixWorld);
  const L = new THREE.Matrix3().setFromMatrix4(toModel);
  const Linv = L.clone().invert();
  const scale = model.scale.x;
  const v = track.values;
  // Кривая — сколько проехал с начала клипа (удары в наборе идут цепочкой: возврат начинается
  // там, где кончился удар, поэтому считаем от первого кадра).
  const p0 = new THREE.Vector3(v[0], v[1], v[2]).applyMatrix3(L);
  // А модель ставим по горизонтали туда, где кость стоит в исходной позе, — чтобы не отъезжала от героя.
  const rest = bone.position.clone().applyMatrix3(L);
  const out = { t: Array.from(track.times), x: [], z: [] };
  const p = new THREE.Vector3(), d = new THREE.Vector3();
  for (let i = 0; i < track.times.length; i++) {
    p.set(v[3 * i], v[3 * i + 1], v[3 * i + 2]).applyMatrix3(L);
    out.x.push((p.x - p0.x) * scale);
    out.z.push((p.z - p0.z) * scale);
    // убираем горизонтальный сдвиг из анимации, высоту оставляем
    d.set(p.x - rest.x, 0, p.z - rest.z).applyMatrix3(Linv);
    v[3 * i] -= d.x; v[3 * i + 1] -= d.y; v[3 * i + 2] -= d.z;
  }
  return out;
}

/** Материалы из .glb (Standard) → Lambert: тот же цвет, но заметно дешевле для слабой видеокарты. */
function toLambert(m) {
  if (Array.isArray(m)) return m.map(toLambert);
  const out = new THREE.MeshLambertMaterial({
    color: m.color, map: m.map ?? null, side: m.side, transparent: m.transparent, opacity: m.opacity,
  });
  out.name = m.name;
  return out;
}

// ---------- Меч ----------

/**
 * Меч в правой руке, виден только в бою: готовая модель (model) или, если её нет, простой из примитивов.
 */
function attachSword(model, cfg, swordModel = null) {
  if (!cfg) return null;
  let bone = null;
  model.traverse((n) => { if (!bone && n.isBone && cfg.bone.test(n.name)) bone = n; });
  if (!bone) {
    console.warn('Не найдена кость для меча');
    return null;
  }
  const L = cfg.length ?? 0.9;
  const steel = new THREE.MeshLambertMaterial({ color: '#c9ced6' });
  const dark = new THREE.MeshLambertMaterial({ color: '#4a3526' });
  const gold = new THREE.MeshLambertMaterial({ color: '#b08d3c' });
  const sword = new THREE.Group();
  sword.name = 'Sword';
  const parts = [
    [new THREE.BoxGeometry(0.05, L * 0.72, 0.012), steel, L * 0.36 + 0.1], // клинок
    [new THREE.BoxGeometry(0.2, 0.03, 0.04), gold, 0.1],                    // гарда
    [new THREE.CylinderGeometry(0.018, 0.018, 0.16, 8), dark, 0],           // рукоять
    [new THREE.SphereGeometry(0.028, 8, 6), gold, -0.09],                   // навершие
  ];
  if (swordModel) sword.add(swordModel);
  else for (const [geo, mat, y] of parts) {
    const m = new THREE.Mesh(geo, mat);
    m.position.y = y;
    m.castShadow = true;
    sword.add(m);
  }
  // Хват: рукоять идёт поперёк костяшек — от мизинца к указательному пальцу, клинок выходит
  // со стороны большого пальца; плоскость клинка — вдоль пальцев. Считается по костям ладони,
  // поэтому подходит любой модели с пальцами; sword.offset / rotationDeg — для подстройки.
  model.updateMatrixWorld(true);
  const local = (re) => {
    let b = null;
    bone.traverse((n) => { if (!b && n !== bone && re.test(n.name)) b = n; });
    return b && bone.worldToLocal(new THREE.Vector3().setFromMatrixPosition(b.matrixWorld));
  };
  const index = local(/index_?0?1/i), pinky = local(/pinky_?0?1/i), middle = local(/middle_?0?1/i);
  const holder = new THREE.Group();
  if (index && pinky && middle) {
    const up = index.clone().sub(pinky).normalize();                     // вдоль клинка
    const along = middle.clone().projectOnPlane(up).normalize();          // вдоль пальцев
    const side = new THREE.Vector3().crossVectors(along, up).normalize();
    holder.quaternion.setFromRotationMatrix(new THREE.Matrix4().makeBasis(along, up, side));
    holder.position.copy(middle).multiplyScalar(0.55);                    // в кулаке, а не в запястье
  }
  const s = new THREE.Vector3();
  bone.matrixWorld.decompose(new THREE.Vector3(), new THREE.Quaternion(), s);
  holder.scale.setScalar(1 / s.x); // размеры меча — в метрах мира
  const [ox, oy, oz] = cfg.offset ?? [0, 0, 0];
  const [rx, ry, rz] = (cfg.rotationDeg ?? [0, 0, 0]).map((d) => (d * Math.PI) / 180);
  sword.position.set(ox, oy, oz);
  sword.rotation.set(rx, ry, rz);
  holder.add(sword);
  bone.add(holder);
  holder.visible = false;
  return holder;
}
