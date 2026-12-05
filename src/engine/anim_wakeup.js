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
 * keys: [{ t, pose }] — позы, через которые тело проходит БЕЗ остановок (сплайн Катмулла–Рома:
 * в промежуточных позах скорость не нулевая; останавливается только в начале и в конце).
 * lag: { кость: секунды } — кость отстаёт от тела (руки и голова догоняют — движение живее).
 */
function buildClip(name, keys, lag = {}) {
  const fps = 30, T = keys[keys.length - 1].t, n = Math.round(T * fps) + 1;
  const bones = Object.keys(keys[0].pose), tracks = [];
  const times = Array.from({ length: n }, (_, i) => i / fps);
  const K = keys.length, kt = keys.map((k) => k.t);
  const hermite = (p0, m0, p1, m1, u, dt) => {
    const u2 = u * u, u3 = u2 * u;
    return (2 * u3 - 3 * u2 + 1) * p0 + (u3 - 2 * u2 + u) * dt * m0 + (-2 * u3 + 3 * u2) * p1 + (u3 - u2) * dt * m1;
  };
  for (const bone of bones) {
    // значения в ключах (кватернионы — в одной «половине», чтобы не крутились длинным путём)
    const Q = [], Pp = [];
    for (let k = 0; k < K; k++) {
      const q = keys[k].pose[bone].q.clone();
      if (k && Q[k - 1].dot(q) < 0) q.set(-q.x, -q.y, -q.z, -q.w);
      Q.push(q); Pp.push(keys[k].pose[bone].p.clone());
    }
    const comp = (k) => [Q[k].x, Q[k].y, Q[k].z, Q[k].w, Pp[k].x, Pp[k].y, Pp[k].z];
    const V = Array.from({ length: K }, (_, k) => comp(k));
    const M = V.map((_, k) => (k === 0 || k === K - 1) ? V[k].map(() => 0)
      : V[k].map((_, c) => (V[k + 1][c] - V[k - 1][c]) / (kt[k + 1] - kt[k - 1])));
    const qv = [], pv = [], L = lag[bone] ?? 0;
    for (const t0 of times) {
      const t = Math.min(T, Math.max(0, t0 - L));
      let k = 0; while (k < K - 2 && t > kt[k + 1]) k++;
      const dt = kt[k + 1] - kt[k], u = Math.min(1, Math.max(0, (t - kt[k]) / dt));
      const v = V[k].map((_, c) => hermite(V[k][c], M[k][c], V[k + 1][c], M[k + 1][c], u, dt));
      const q = new THREE.Quaternion(v[0], v[1], v[2], v[3]).normalize();
      qv.push(q.x, q.y, q.z, q.w); pv.push(v[4], v[5], v[6]);
    }
    tracks.push(new THREE.QuaternionKeyframeTrack(`${bone}.quaternion`, times, qv));
    if (bone === 'pelvis' || bone === 'root') tracks.push(new THREE.VectorKeyframeTrack(`${bone}.position`, times, pv));
  }
  return new THREE.AnimationClip(name, T, tracks);
}

/** Смесь двух поз (k: 0 — A, 1 — B). */
function blendPose(A, B, k) {
  const out = {};
  for (const n of Object.keys(A)) out[n] = { q: A[n].q.clone().slerp(B[n].q, k), p: A[n].p.clone().lerp(B[n].p, k) };
  return out;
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

  // ---- приходит в себя (лежит): вдохи, поворот головы, шевелится рука ----
  const inhale = (P, k = 1) => { const o = clonePose(P); turnWorld(model, o, 'spine_02', 'x', 2.5 * k); turnWorld(model, o, 'spine_03', 'x', 3.5 * k); turnWorld(model, o, 'Head', 'x', -3 * k); return o; };
  const L1 = inhale(lying, 0.7);
  const L2 = clonePose(lying); turnWorld(model, L2, 'Head', 'z', 28);                       // голова поворачивается набок
  const L3 = inhale(L2, 1.1); turnWorld(model, L3, 'Head', 'z', 8);
  for (const s of ['r']) { turnWorld(model, L3, `upperarm_${s}`, 'y', 14); turnWorld(model, L3, `lowerarm_${s}`, 'x', -20); }   // рука шевельнулась
  // подготовка: подбородок к груди, колени чуть подтянуты, локти упираются
  const prep = clonePose(lying);
  turnWorld(model, prep, 'Head', 'x', 18); turnWorld(model, prep, 'spine_03', 'x', 6);
  for (const s of ['l', 'r']) { turnWorld(model, prep, `thigh_${s}`, 'x', -22); turnWorld(model, prep, `calf_${s}`, 'x', 38); }

  // ---- вес: наклон вперёд над стопами и толчок руками ----
  const push = blendPose(sit, kneel, 0.45);
  turnWorld(model, push, 'pelvis', 'x', 16); turnWorld(model, push, 'spine_02', 'x', 10);
  moveWorld(model, push, 'pelvis', 0, -0.04, 0);
  for (const s of ['l', 'r']) {
    const side = worldAt(model, push, `upperarm_${s}`).x > worldAt(model, push, 'pelvis').x ? 1 : -1;
    aim(model, push, `upperarm_${s}`, `lowerarm_${s}`, [0.25 * side, -0.9, 0.2]);
    aim(model, push, `lowerarm_${s}`, `hand_${s}`, [0.05 * side, -1, 0.05]);
  }
  // выпрямляется с «перелётом»: грудь вверх-назад, потом оседает (колени мягко сгибаются) и встаёт
  const rise = clonePose(up);
  turnWorld(model, rise, 'spine_02', 'x', -5); turnWorld(model, rise, 'spine_03', 'x', -5); turnWorld(model, rise, 'Head', 'x', -4);
  moveWorld(model, rise, 'pelvis', 0, -0.03, 0);
  const settle = clonePose(up);
  for (const s of ['l', 'r']) { turnWorld(model, settle, `thigh_${s}`, 'x', -9); turnWorld(model, settle, `calf_${s}`, 'x', 17); turnWorld(model, settle, `foot_${s}`, 'x', -8); }
  moveWorld(model, settle, 'pelvis', 0, -0.045, 0);
  turnWorld(model, settle, 'spine_02', 'x', 4); turnWorld(model, settle, 'Head', 'x', 5);

  return buildClip('WakeUp', [
    { t: 0.0, pose: lying },
    { t: 1.0, pose: L1 },        // вдох
    { t: 1.8, pose: L2 },        // выдох, голова набок
    { t: 2.6, pose: L3 },        // вдох, рука шевельнулась
    { t: 3.3, pose: prep },      // подбородок к груди, колени подтянуты
    { t: 4.15, pose: sit },      // сел, упёрся руками
    { t: 4.75, pose: push },     // наклон и толчок
    { t: 5.3, pose: kneel },     // на колене
    { t: 6.1, pose: rise },      // выпрямился, грудь вверх
    { t: 6.65, pose: settle },   // осел
    { t: 7.3, pose: up },        // стоит
  ], { Head: 0.14, neck_01: 0.08, spine_03: 0.03, clavicle_l: 0.06, clavicle_r: 0.06, upperarm_l: 0.1, upperarm_r: 0.1,
    lowerarm_l: 0.16, lowerarm_r: 0.16, hand_l: 0.2, hand_r: 0.2 });
}
