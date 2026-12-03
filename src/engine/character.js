// Three.js: модель персонажа (.glb), анимации и щит на левой руке.

import * as THREE from 'three';

export class CharacterView {
  /** gltf — результат GLTFLoader, cfg — CONFIG.player */
  constructor(gltf, cfg) {
    this.root = new THREE.Group();          // поворот и положение персонажа
    this.model = gltf.scene;
    this.model.scale.setScalar(cfg.scale);
    this.root.add(this.model);
    this.model.traverse((n) => {
      if (!n.isMesh) return;
      n.castShadow = true;
      n.frustumCulled = false; // у анимированных моделей рамка не обновляется
      n.material = toLambert(n.material);
    });

    // Анимации: в .glb имена бывают с суффиксом -loop (Idle-loop) — убираем его.
    this.mixer = new THREE.AnimationMixer(this.model);
    this.actions = {};
    for (const clip of gltf.animations) {
      const name = clip.name.replace(/-loop$/, '');
      const action = this.mixer.clipAction(clip);
      if (!['Idle', 'Walk', 'Run'].includes(name)) {
        action.setLoop(THREE.LoopOnce);
        action.clampWhenFinished = true;
      }
      this.actions[name] = action;
    }
    this.current = null;

    if (cfg.shield) attachShield(this.model);
  }

  /** Длины анимаций, с — нужны логике, чтобы знать, когда кончается удар. */
  animLengths() {
    const out = {};
    for (const [n, a] of Object.entries(this.actions)) out[n] = a.getClip().duration;
    return out;
  }

  /** Применяет состояние из PlayerLogic. */
  sync(logic, dt) {
    this.root.position.set(logic.pos.x, logic.pos.y, logic.pos.z);
    this.root.rotation.y = logic.facing;
    const { name, speed, restart } = logic.anim;
    const next = this.actions[name];
    if (next && (next !== this.current || restart)) {
      next.reset().play();
      if (this.current && this.current !== next) next.crossFadeFrom(this.current, restart ? 0.06 : 0.15, false);
      this.current = next;
    }
    if (this.current) this.current.timeScale = speed;
    this.mixer.update(dt);
  }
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

// ---------- Щит ----------

const SHIELD = {
  bone: 'LeftHand',
  radius: 0.3,
  forward: 0.12,  // насколько щит впереди кисти, м
  wood: '#6b4a2e',
  metal: '#8d9099',
};

/**
 * Круглый щит из примитивов на левой кисти. Ставится по позе покоя (T-поза) лицом вперёд:
 * когда рука опускается, он остаётся повернут вперёд.
 */
function attachShield(model) {
  let bone = null;
  model.traverse((n) => { if (n.isBone && n.name === SHIELD.bone) bone = n; });
  if (!bone) return;
  const shield = buildShield();

  model.updateMatrixWorld(true);
  const toModel = new THREE.Matrix4().copy(model.matrixWorld).invert();
  const boneInModel = new THREE.Matrix4().multiplyMatrices(toModel, bone.matrixWorld);
  const handPos = new THREE.Vector3().setFromMatrixPosition(boneInModel);

  // В координатах модели: вперёд +Z, вверх +Y, влево +X. Ось диска (Y щита) — вперёд.
  const want = new THREE.Matrix4().makeBasis(
    new THREE.Vector3(1, 0, 0), new THREE.Vector3(0, 0, 1), new THREE.Vector3(0, -1, 0),
  );
  want.setPosition(handPos.x, handPos.y, handPos.z + SHIELD.forward / model.scale.x);
  const local = new THREE.Matrix4().copy(boneInModel).invert().multiply(want);
  local.decompose(shield.position, shield.quaternion, shield.scale);
  shield.scale.multiplyScalar(1 / model.scale.x); // размеры щита — в метрах мира
  bone.add(shield);
}

function buildShield() {
  const g = new THREE.Group();
  g.name = 'Shield';
  const wood = new THREE.MeshLambertMaterial({ color: SHIELD.wood });
  const metal = new THREE.MeshLambertMaterial({ color: SHIELD.metal });
  const r = SHIELD.radius;
  const disc = new THREE.Mesh(new THREE.CylinderGeometry(r, r, 0.05, 20), wood);
  const rim = new THREE.Mesh(new THREE.TorusGeometry(r - 0.008, 0.022, 6, 24).rotateX(Math.PI / 2), metal);
  const boss = new THREE.Mesh(new THREE.SphereGeometry(0.08, 12, 6, 0, Math.PI * 2, 0, Math.PI / 2), metal);
  boss.position.y = 0.025;
  for (const m of [disc, rim, boss]) { m.castShadow = true; g.add(m); }
  return g;
}
