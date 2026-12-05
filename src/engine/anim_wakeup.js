// Пробная анимация «лежит → медленно встаёт» для манекена (скелет Quaternius UAL), собранная кодом.
// Опорные позы берутся из готовых клипов (конец падения Death01, присед, стойка) и правятся вручную;
// между ними — плавные переходы с запаздыванием рук и головы (движение выглядит живее).

import * as THREE from 'three';

/** Позы костей из клипа в момент t: { имя кости: { q, p } }. */
function samplePose(model, clip, t) {
  const mixer = new THREE.AnimationMixer(model);
  const a = mixer.clipAction(clip);
  a.play(); a.time = Math.min(t, clip.duration - 1e-3);
  mixer.update(0);
  const pose = {};
  model.traverse((o) => { if (o.isBone) pose[o.name] = { q: o.quaternion.clone(), p: o.position.clone() }; });
  a.stop(); mixer.uncacheRoot(model);
  return pose;
}

const clonePose = (P) => Object.fromEntries(Object.entries(P).map(([k, v]) => [k, { q: v.q.clone(), p: v.p.clone() }]));

/** Повернуть кость (в её локальных осях) на углы в градусах. */
function turn(P, bone, x = 0, y = 0, z = 0) {
  const D = Math.PI / 180;
  P[bone].q.multiply(new THREE.Quaternion().setFromEuler(new THREE.Euler(x * D, y * D, z * D)));
}

const ease = (u) => u * u * (3 - 2 * u);

/** Поставить позу на модель (для расчётов в мировых осях). */
function applyPose(model, P) {
  model.traverse((o) => { if (o.isBone && P[o.name]) { o.quaternion.copy(P[o.name].q); o.position.copy(P[o.name].p); } });
  model.updateMatrixWorld(true);
}

/** Повернуть кость вокруг оси МИРА (axis — 'x' | 'y' | 'z' или вектор) на deg градусов; дети поворачиваются вместе. */
function turnWorld(model, P, bone, axis, deg) {
  applyPose(model, P);
  const b = model.getObjectByName(bone);
  const ax = typeof axis === 'string' ? new THREE.Vector3(axis === 'x' ? 1 : 0, axis === 'y' ? 1 : 0, axis === 'z' ? 1 : 0) : axis.clone().normalize();
  const delta = new THREE.Quaternion().setFromAxisAngle(ax, (deg * Math.PI) / 180);
  const pw = new THREE.Quaternion(); b.parent.getWorldQuaternion(pw);
  // local' = parentW⁻¹ · delta · parentW · local
  const q = pw.clone().invert().multiply(delta).multiply(pw).multiply(P[bone].q);
  P[bone].q.copy(q);
}

/** Сдвинуть кость (обычно pelvis) на вектор в мировых осях. */
function moveWorld(model, P, bone, dx, dy, dz) {
  applyPose(model, P);
  const b = model.getObjectByName(bone);
  const w = b.getWorldPosition(new THREE.Vector3()).add(new THREE.Vector3(dx, dy, dz));
  P[bone].p.copy(b.parent.worldToLocal(w));
}

/** Направить кость (от неё к child) по направлению dir в мировых осях. */
function aim(model, P, bone, child, dir) {
  applyPose(model, P);
  const b = model.getObjectByName(bone), c = model.getObjectByName(child);
  const from = c.getWorldPosition(new THREE.Vector3()).sub(b.getWorldPosition(new THREE.Vector3())).normalize();
  const delta = new THREE.Quaternion().setFromUnitVectors(from, new THREE.Vector3(...dir).normalize());
  const pw = new THREE.Quaternion(); b.parent.getWorldQuaternion(pw);
  P[bone].q.copy(pw.clone().invert().multiply(delta).multiply(pw).multiply(P[bone].q));
}

/** Мировая точка кости в позе P. */
function worldAt(model, P, bone) {
  applyPose(model, P);
  return model.getObjectByName(bone).getWorldPosition(new THREE.Vector3());
}

/** Поставить таз так, чтобы точка кости оказалась в (x, z) по горизонтали. */
function alignXZ(model, P, bone, x, z) {
  const w = worldAt(model, P, bone);
  moveWorld(model, P, 'pelvis', x - w.x, 0, z - w.z);
}

/**
 * keys: [{ t, pose }], lag: { кость: доля запаздывания }. Плотно (30 кадров/с) — свои кривые скорости.
 */
function buildClip(name, keys, lag = {}) {
  const fps = 30, T = keys[keys.length - 1].t, n = Math.round(T * fps) + 1;
  const bones = Object.keys(keys[0].pose), tracks = [];
  const times = Array.from({ length: n }, (_, i) => i / fps);
  const at = (t, bone) => {
    const L = lag[bone] ?? 0;
    for (let k = 0; k < keys.length - 1; k++) {
      const a = keys[k], b = keys[k + 1];
      if (t <= b.t || k === keys.length - 2) {
        const span = b.t - a.t;
        let u = Math.min(1, Math.max(0, (t - a.t - L * span) / (span * (1 - L))));
        u = ease(u);
        return [a.pose[bone], b.pose[bone], u];
      }
    }
  };
  for (const bone of bones) {
    const qv = [], pv = [];
    const q = new THREE.Quaternion(), p = new THREE.Vector3();
    for (const t of times) {
      const [A, B, u] = at(t, bone);
      q.slerpQuaternions(A.q, B.q, u); qv.push(q.x, q.y, q.z, q.w);
      p.lerpVectors(A.p, B.p, u); pv.push(p.x, p.y, p.z);
    }
    tracks.push(new THREE.QuaternionKeyframeTrack(`${bone}.quaternion`, times, qv));
    if (bone === 'pelvis' || bone === 'root') tracks.push(new THREE.VectorKeyframeTrack(`${bone}.position`, times, pv));
  }
  return new THREE.AnimationClip(name, T, tracks);
}

export function makeWakeUpClip(clips, model) {
  const lying = samplePose(model, clips.Death01, clips.Death01.duration);
  const crouch = samplePose(model, clips.Crouch_Idle_Loop, 0);
  const stand = samplePose(model, clips.Idle_Loop, 0);
  window.__dbg = { lying: worldAt(model, lying, 'pelvis'), crouch: worldAt(model, crouch, 'pelvis'), stand: worldAt(model, stand, 'pelvis'),
    footL: worldAt(model, lying, 'foot_l'), head: worldAt(model, lying, 'Head') };

  // «сел»: корпус поднят (вокруг мировой X), ноги на земле, колени согнуты, руки упёрты в землю позади
  const sit = clonePose(lying);
  turnWorld(model, sit, 'pelvis', 'x', 62);
  turnWorld(model, sit, 'spine_01', 'x', 10);
  turnWorld(model, sit, 'spine_02', 'x', 8);
  for (const s of ['l', 'r']) {
    turnWorld(model, sit, `thigh_${s}`, 'x', -62 - 38);
    turnWorld(model, sit, `calf_${s}`, 'x', 80);
  }
  moveWorld(model, sit, 'pelvis', 0, 0.12, 0);
  for (const [s, x] of [['l', 1], ['r', -1]]) {
    const side = worldAt(model, sit, `upperarm_${s}`).x > worldAt(model, sit, 'pelvis').x ? 1 : -1;
    aim(model, sit, `upperarm_${s}`, `lowerarm_${s}`, [0.32 * side, -0.82, -0.48]);
    aim(model, sit, `lowerarm_${s}`, `hand_${s}`, [0.12 * side, -0.95, -0.25]);
  }
  turnWorld(model, sit, 'Head', 'x', 14);   // смотрит вперёд-вниз

  // «на колено»: присед, правая рука на колене, левая — опора о землю
  const kneel = clonePose(crouch);
  const feet = (P) => worldAt(model, P, 'foot_l').add(worldAt(model, P, 'foot_r')).multiplyScalar(0.5);
  const sitFeet = feet(sit);
  {
    const f = feet(kneel); moveWorld(model, kneel, 'pelvis', sitFeet.x - f.x, 0, sitFeet.z - f.z);
    const knee = worldAt(model, kneel, 'calf_r');
    const sh = worldAt(model, kneel, 'upperarm_r');
    aim(model, kneel, 'upperarm_r', 'lowerarm_r', knee.clone().sub(sh).setY(-0.25).toArray());
    aim(model, kneel, 'lowerarm_r', 'hand_r', [0.05, -0.85, 0.5]);
    const sl = worldAt(model, kneel, 'upperarm_l');
    aim(model, kneel, 'upperarm_l', 'lowerarm_l', [Math.sign(sl.x - worldAt(model, kneel, 'pelvis').x) * 0.25, -0.9, 0.3]);
    aim(model, kneel, 'lowerarm_l', 'hand_l', [0.0, -1, 0.15]);
  }
  // «встал»: стопы там же, где были в приседе
  const up = clonePose(stand);
  { const f = feet(up), k = feet(kneel); moveWorld(model, up, 'pelvis', k.x - f.x, 0, k.z - f.z); }
  window.__end = worldAt(model, up, 'pelvis');
  return buildClip('WakeUp', [
    { t: 0.0, pose: lying },
    { t: 1.2, pose: lying },
    { t: 2.7, pose: sit },
    { t: 4.1, pose: kneel },
    { t: 5.5, pose: up },
  ], { Head: 0.15, neck_01: 0.1, upperarm_l: 0.12, upperarm_r: 0.12, lowerarm_l: 0.18, lowerarm_r: 0.18, hand_l: 0.2, hand_r: 0.2 });
}
