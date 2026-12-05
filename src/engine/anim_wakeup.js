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
function buildClip(name, keys, lag = {}, post = null) {
  const fps = 30, T = keys[keys.length - 1].t, n = Math.round(T * fps) + 1;
  const bones = Object.keys(keys[0].pose), tracks = [];
  const times = Array.from({ length: n }, (_, i) => i / fps);
  const K = keys.length, kt = keys.map((k) => k.t);
  const hermite = (p0, m0, p1, m1, u, dt) => {
    const u2 = u * u, u3 = u2 * u;
    return (2 * u3 - 3 * u2 + 1) * p0 + (u3 - 2 * u2 + u) * dt * m0 + (-2 * u3 + 3 * u2) * p1 + (u3 - u2) * dt * m1;
  };
  // 1) сплайн по каждой кости → позы во всех кадрах
  const frames = times.map(() => ({}));
  for (const bone of bones) {
    // значения в ключах (кватернионы — в одной «половине», чтобы не крутились длинным путём)
    const Q = [], Pp = [];
    for (let k = 0; k < K; k++) {
      const q = keys[k].pose[bone].q.clone();
      if (k && Q[k - 1].dot(q) < 0) q.set(-q.x, -q.y, -q.z, -q.w);
      Q.push(q); Pp.push(keys[k].pose[bone].p.clone());
    }
    const V = Q.map((q, k) => [q.x, q.y, q.z, q.w, Pp[k].x, Pp[k].y, Pp[k].z]);
    const M = V.map((_, k) => (k === 0 || k === K - 1) ? V[k].map(() => 0)
      : V[k].map((_, c) => (V[k + 1][c] - V[k - 1][c]) / (kt[k + 1] - kt[k - 1])));
    const L = lag[bone] ?? 0;
    times.forEach((t0, f) => {
      const t = Math.min(T, Math.max(0, t0 - L));
      let k = 0; while (k < K - 2 && t > kt[k + 1]) k++;
      const dt = kt[k + 1] - kt[k], u = Math.min(1, Math.max(0, (t - kt[k]) / dt));
      const v = V[k].map((_, c) => hermite(V[k][c], M[k][c], V[k + 1][c], M[k + 1][c], u, dt));
      frames[f][bone] = { q: new THREE.Quaternion(v[0], v[1], v[2], v[3]).normalize(), p: new THREE.Vector3(v[4], v[5], v[6]) };
    });
  }
  // 2) правки по кадрам (земля, руки на полу)
  if (post) times.forEach((t, f) => post(frames[f], t, f));
  // 3) дорожки анимации
  for (const bone of bones) {
    const qv = [], pv = [];
    for (const P of frames) { const { q, p } = P[bone]; qv.push(q.x, q.y, q.z, q.w); pv.push(p.x, p.y, p.z); }
    tracks.push(new THREE.QuaternionKeyframeTrack(`${bone}.quaternion`, times, qv));
    if (bone === 'pelvis' || bone === 'root') tracks.push(new THREE.VectorKeyframeTrack(`${bone}.position`, times, pv));
  }
  return new THREE.AnimationClip(name, T, tracks);
}

/**
 * Нижняя точка тела (по вершинам модели, кроме предплечий и кистей) — на уровень пола: тело не уходит в пол и не висит.
 */
function makeGrounder(model) {
  const meshes = [];
  model.traverse((o) => { if (o.isSkinnedMesh) meshes.push(o); });
  const hand = /lowerarm|hand|thumb|index|middle|ring|pinky/;   // предплечья и кисти ставит IK, их не считаем
  const lists = meshes.map((m) => {
    const si = m.geometry.attributes.skinIndex, sw = m.geometry.attributes.skinWeight, keep = [];
    for (let i = 0; i < si.count; i += 2) {
      let best = 0, bw = -1;
      for (let c = 0; c < 4; c++) { const w = sw.getComponent(i, c); if (w > bw) { bw = w; best = si.getComponent(i, c); } }
      if (!hand.test(m.skeleton.bones[best].name)) keep.push(i);
    }
    return keep;
  });
  const v = new THREE.Vector3();
  return (P) => {
    applyPose(model, P);
    let minY = Infinity;
    meshes.forEach((m, k) => { for (const i of lists[k]) { m.getVertexPosition(i, v); v.applyMatrix4(m.matrixWorld); if (v.y < minY) minY = v.y; } });
    return minY;
  };
}

/**
 * Рука на точке target (мировые координаты кисти): плечо и локоть считаются по длинам костей,
 * локоть смотрит в сторону pole. w — сила (0 — как в анимации, 1 — точно в точке).
 */
function armIK(model, P, s, target, pole, w) {
  if (w <= 0) return;
  const before = { u: P[`upperarm_${s}`].q.clone(), l: P[`lowerarm_${s}`].q.clone() };
  const S = worldAt(model, P, `upperarm_${s}`), E0 = worldAt(model, P, `lowerarm_${s}`), H0 = worldAt(model, P, `hand_${s}`);
  const a = E0.distanceTo(S), b = H0.distanceTo(E0);
  const to = target.clone().sub(S), d = Math.min(Math.max(to.length(), Math.abs(a - b) + 1e-3), a + b - 1e-3);
  const u = to.normalize();
  const pl = new THREE.Vector3(...pole).normalize(); const wv = pl.sub(u.clone().multiplyScalar(pl.dot(u))).normalize();
  const x = (a * a - b * b + d * d) / (2 * d), h = Math.sqrt(Math.max(a * a - x * x, 0));
  const E = S.clone().addScaledVector(u, x).addScaledVector(wv, h);
  aim(model, P, `upperarm_${s}`, `lowerarm_${s}`, E.clone().sub(S).toArray());
  const E1 = worldAt(model, P, `lowerarm_${s}`);
  aim(model, P, `lowerarm_${s}`, `hand_${s}`, target.clone().sub(E1).toArray());
  P[`upperarm_${s}`].q.copy(before.u.slerp(P[`upperarm_${s}`].q, w));
  P[`lowerarm_${s}`].q.copy(before.l.slerp(P[`lowerarm_${s}`].q, w));
}

/** Ладонь вниз, пальцы — по направлению fingers (мировые оси). w — сила. */
function palmDown(model, P, s, fingers, w) {
  if (w <= 0) return;
  applyPose(model, P);
  const hb = model.getObjectByName(`hand_${s}`);
  const at = (n) => model.getObjectByName(n).getWorldPosition(new THREE.Vector3());
  const H = at(`hand_${s}`), m1 = at(`middle_01_${s}`), m3 = at(`middle_03_${s}`);
  const f0 = m1.clone().sub(H).normalize();
  const c = m3.clone().sub(m1); const n0 = c.sub(f0.clone().multiplyScalar(c.dot(f0))).normalize();   // куда сгибаются пальцы — ладонь
  const f1 = new THREE.Vector3(...fingers).setY(0).normalize(), n1 = new THREE.Vector3(0, -1, 0);
  const B0 = new THREE.Matrix4().makeBasis(f0, n0, f0.clone().cross(n0));
  const B1 = new THREE.Matrix4().makeBasis(f1, n1, f1.clone().cross(n1));
  const R = new THREE.Quaternion().setFromRotationMatrix(B1.multiply(B0.transpose()));
  const hw = hb.getWorldQuaternion(new THREE.Quaternion()), pw = hb.parent.getWorldQuaternion(new THREE.Quaternion());
  const local = pw.invert().multiply(R.multiply(hw));
  P[`hand_${s}`].q.slerp(local, w);
}

/**
 * Правки кадра: 1) нижняя точка тела — на полу; 2) ладони лежат на полу в точках plant с ~2.3 с до толчка
 *    (отпускает, когда рука выпрямилась — тело ушло вперёд), локти назад-в стороны.
 */
function postProcess(model, phases) {
  const lowest = makeGrounder(model);
  let prevLift = null, tPrev = null;
  const wPrev = {};
  const ramp = (t, a, b) => Math.min(1, Math.max(0, (t - a) / (b - a)));
  return (P, t) => {
    // земля: сглаживаем, чтобы не дрожало
    const lift = 0.004 - lowest(P);
    const L = prevLift === null ? lift : prevLift + (lift - prevLift) * 0.6;
    prevLift = L;
    moveWorld(model, P, 'pelvis', 0, L, 0);
    // руки на полу (по фазам опоры)
    for (const ph of phases) {
      for (const s of ['l', 'r']) {
        const pl = ph.plant[s];
        let w = ramp(t, ...ph.from) * (1 - ramp(t, ...ph.to));
        if (w <= 0 && !wPrev[ph.from[0] + s]) continue;
        const S = worldAt(model, P, `upperarm_${s}`);
        const arm = S.distanceTo(worldAt(model, P, `lowerarm_${s}`)) + worldAt(model, P, `lowerarm_${s}`).distanceTo(worldAt(model, P, `hand_${s}`));
        w *= 1 - ramp(S.distanceTo(pl.p) / arm, 0.98, 1.12);      // рука выпрямилась — ладонь отрывается
        // отрыв плавный (~0.25 с): прямая рука ещё тянется к опоре, кисть уходит с пола вслед за телом
        const key = ph.from[0] + s;
        if (wPrev[key] !== undefined && tPrev !== null) w = Math.max(w, wPrev[key] - (t - tPrev) / 0.25);
        wPrev[key] = w;
        let target = pl.p;
        if (ph.slide) {
          const k = 1 - ease(ramp(t, ...ph.slide.at));
          target = pl.p.clone().add(new THREE.Vector3(...ph.slide.off(pl.side)).multiplyScalar(k));
        }
        armIK(model, P, s, target, ph.pole(pl.side), w);
        palmDown(model, P, s, ph.fingers(pl.side), w);
        if (ph.twitch && ph.twitch.s === s) {
          const [a, b] = ph.twitch.at, bump = (t0, t1) => { const u = ramp(t, t0, t1); return Math.sin(Math.PI * u) ** 2; };
          const mid = a + (b - a) * 0.15;
          liftFingers(model, P, s, ['index_01', 'middle_01'], 24 * bump(a, b - 0.1) * w);
          liftFingers(model, P, s, ['ring_01', 'pinky_01'], 13 * bump(mid, b) * w);
        }
      }
    }
    tPrev = t;
  };
}

/** Приподнять пальцы кисти (поворот у основания, кончики — вверх от пола) на deg градусов. */
function liftFingers(model, P, s, names, deg) {
  if (Math.abs(deg) < 0.01) return;
  for (const nm of names) {
    const bone = `${nm}_${s}`;
    if (!P[bone]) continue;
    const at = (n) => worldAt(model, P, n);
    const b0 = at(bone), tip = at(bone.replace('_01_', '_03_'));
    const f = tip.clone().sub(b0).normalize();
    const n = new THREE.Vector3(0, -1, 0);                // ладонь смотрит в пол
    const ax = n.clone().cross(f).normalize();             // поворот вокруг этой оси поднимает кончик вверх
    turnWorld(model, P, bone, ax, deg);
  }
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
  turnWorld(model, sit, 'pelvis', 'x', 50);   // откинут назад, опирается на ладони позади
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
  // корпус откидывается назад, пока ладони не достают до пола позади (плечо ≈ 83% длины руки над полом)
  const lowestOf = makeGrounder(model);
  {
    const armLen = worldAt(model, sit, 'upperarm_l').distanceTo(worldAt(model, sit, 'lowerarm_l'))
      + worldAt(model, sit, 'lowerarm_l').distanceTo(worldAt(model, sit, 'hand_l'));
    for (let i = 0; i < 20; i++) {
      const lift = 0.004 - lowestOf(sit);
      const h = Math.max(worldAt(model, sit, 'upperarm_l').y, worldAt(model, sit, 'upperarm_r').y) + lift - 0.035;
      if (h < 0.83 * armLen) break;
      turnWorld(model, sit, 'spine_01', 'x', -3); turnWorld(model, sit, 'Head', 'x', 1.5);
    }
  }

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
  // руки опускаются вдоль тела — к точкам у таза, где лягут ладонями на пол (дальше их держит IK)
  const plant = {};
  const pel = worldAt(model, lying, 'pelvis');
  for (const s of ['l', 'r']) {
    const side = Math.sign(worldAt(model, lying, `upperarm_${s}`).x - pel.x) || (s === 'l' ? 1 : -1);
    // точка опоры — у бедра; выбрана по позе «сел»: чуть снаружи и впереди плеча, рука почти прямая (≈92% длины)
    const lift = 0.004 - lowestOf(sit);
    const S = worldAt(model, sit, `upperarm_${s}`).add(new THREE.Vector3(0, lift, 0));
    const E = worldAt(model, sit, `lowerarm_${s}`), H = worldAt(model, sit, `hand_${s}`);
    const arm = E.distanceTo(worldAt(model, sit, `upperarm_${s}`)) + H.distanceTo(E);
    const h = S.y - 0.035, dx = 0.16, r = 0.92 * arm;
    const dz = Math.sqrt(Math.max(r * r - h * h - dx * dx, 0.0025));
    plant[s] = { p: new THREE.Vector3(S.x + side * dx, 0.035, S.z + dz), side };
    for (const P of [L3]) {
      const S = worldAt(model, P, `upperarm_${s}`);
      aim(model, P, `upperarm_${s}`, `lowerarm_${s}`, plant[s].p.clone().sub(S).add(new THREE.Vector3(side * 0.12, 0.25, 0)).toArray());
    }
  }
  // подготовка: подбородок к груди, колени чуть подтянуты, локти упираются
  const prep = clonePose(L3);
  turnWorld(model, prep, 'Head', 'z', -36);
  turnWorld(model, prep, 'Head', 'x', 18); turnWorld(model, prep, 'spine_03', 'x', 6);
  for (const s of ['l', 'r']) { turnWorld(model, prep, `thigh_${s}`, 'x', -22); turnWorld(model, prep, `calf_${s}`, 'x', 38); }

  // давит на ладони: верх тела подаётся вперёд, таз остаётся на полу (ладони держит IK)
  const press = clonePose(sit);
  turnWorld(model, press, 'spine_01', 'x', 20); turnWorld(model, press, 'spine_02', 'x', 6); turnWorld(model, press, 'Head', 'x', 8);
  moveWorld(model, press, 'pelvis', 0, 0, 0.05);
  // ---- вес: наклон вперёд над стопами и толчок руками ----
  // таз не поворачиваем (иначе ноги уходят назад и тело подбрасывает) — вперёд наклоняется только спина
  const push = blendPose(press, kneel, 0.5);
  turnWorld(model, push, 'spine_01', 'x', 10); turnWorld(model, push, 'spine_02', 'x', 12); turnWorld(model, push, 'spine_03', 'x', 6);
  for (const s of ['l', 'r']) {
    const side = worldAt(model, push, `upperarm_${s}`).x > worldAt(model, push, 'pelvis').x ? 1 : -1;
    aim(model, push, `upperarm_${s}`, `lowerarm_${s}`, [0.25 * side, -0.85, 0.3]);
    aim(model, push, `lowerarm_${s}`, `hand_${s}`, [0.05 * side, -0.6, 0.8]);
  }
  // выпрямляется с «перелётом»: грудь вверх-назад, потом оседает (колени мягко сгибаются) и встаёт
  const rise = clonePose(up);
  turnWorld(model, rise, 'spine_02', 'x', -5); turnWorld(model, rise, 'spine_03', 'x', -5); turnWorld(model, rise, 'Head', 'x', -4);
  moveWorld(model, rise, 'pelvis', 0, -0.03, 0);
  const settle = clonePose(up);
  for (const s of ['l', 'r']) { turnWorld(model, settle, `thigh_${s}`, 'x', -9); turnWorld(model, settle, `calf_${s}`, 'x', 17); turnWorld(model, settle, `foot_${s}`, 'x', -8); }
  moveWorld(model, settle, 'pelvis', 0, -0.045, 0);
  turnWorld(model, settle, 'spine_02', 'x', 4); turnWorld(model, settle, 'Head', 'x', 5);

  const keys = [
    { t: 0.0, pose: lying },
    { t: 1.0, pose: L1 },        // вдох
    { t: 1.8, pose: L2 },        // выдох, голова набок
    { t: 2.6, pose: L3 },        // вдох, рука шевельнулась
    { t: 3.3, pose: prep },      // подбородок к груди, колени подтянуты
    { t: 4.15, pose: sit },      // сел, упёрся ладонями в пол
    { t: 4.55, pose: press },    // давит на ладони, верх тела подаётся вперёд
    { t: 5.1, pose: push },      // вес над стопами, ладони отрываются
    { t: 5.65, pose: kneel },    // на колене
    { t: 6.45, pose: rise },     // выпрямился, грудь вверх
    { t: 7.0, pose: settle },    // осел
    { t: 7.65, pose: up },       // стоит
  ];
  // каждая опорная поза — нижней точкой на полу: сплайн не проваливается и потом не «подбрасывает» тело
  for (const k of keys) { k.pose = clonePose(k.pose); moveWorld(model, k.pose, 'pelvis', 0, 0.004 - lowestOf(k.pose), 0); }
  return buildClip('WakeUp', keys, { Head: 0.14, neck_01: 0.08, spine_03: 0.03, clavicle_l: 0.06, clavicle_r: 0.06, upperarm_l: 0.1, upperarm_r: 0.1,
    lowerarm_l: 0.16, lowerarm_r: 0.16, hand_l: 0.2, hand_r: 0.2 }, postProcess(model, [
    // ладони у таза: кладёт, пока приходит в себя, и держится, пока садится
    { plant, from: [2.25, 2.75], to: [5.05, 5.35], fingers: (side) => [side * 0.45, 0, 0.9], pole: (side) => [side * 0.7, 0.2, -0.7],
      // нащупывает опору: ладонь касается пола чуть снаружи-сзади и проводит по нему к месту упора
      slide: { at: [2.72, 3.2], off: (side) => [side * 0.07, 0, -0.09] },
      // пальцы правой руки шевелятся, когда ладонь легла: приподнялись и снова прижались к полу
      twitch: { s: 'r', at: [3.2, 3.85] } },
  ]));
}
