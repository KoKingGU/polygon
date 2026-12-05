// Анимация пробуждения: готовая анимация LayToIdle (Quaternius, «встать из положения лёжа»), замедленная
// так, чтобы чувствовалась тяжесть: в начале он едва приходит в себя, толчок и подъём — медленнее
// оригинала, в конце — почти обычная скорость. Кадры пересчитываются плавной кривой (Катмулл-Ром),
// чтобы замедление не давало рывков между ключами. Если какая-то часть тела уходит под пол —
// тело приподнимается ровно настолько, чтобы нижняя точка была на полу.
//
// (Прежняя анимация, собранная из поз вручную, — в истории git, коммит df3513e.)

import * as THREE from 'three';

const FPS = 30;

/**
 * Скорость оригинала в зависимости от его времени u (1 — как есть, 0.5 — вдвое медленнее).
 * Начало (лежит, шевелится) — медленнее всего, толчок и подъём — вдвое, в конце — быстрее.
 */
function rate(u, dur) {
  const k = u / dur;
  const sm = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
  return 0.3 + 0.2 * sm(0.05, 0.3, k) + 0.18 * sm(0.7, 1.0, k);
}

/**
 * @param clips  { имя: AnimationClip } — нужна LayToIdle
 * @param model  модель (для проверки, не уходит ли тело под пол)
 * @returns AnimationClip 'WakeUp'
 */
export function makeWakeUpClip(clips, model) {
  const src = clips.LayToIdle;
  const D = src.duration;
  // новое время для каждого момента оригинала: t(u) = ∫ du / rate(u)
  const steps = 2000, U = [0], Tn = [0];
  for (let i = 1; i <= steps; i++) {
    const u0 = D * (i - 1) / steps, u1 = D * i / steps;
    U.push(u1); Tn.push(Tn[i - 1] + (u1 - u0) / rate((u0 + u1) / 2, D));
  }
  const total = Tn[steps];
  const uAt = (t) => {   // обратно: время оригинала для нового времени t
    let lo = 0, hi = steps;
    while (hi - lo > 1) { const m = (lo + hi) >> 1; if (Tn[m] <= t) lo = m; else hi = m; }
    const f = (t - Tn[lo]) / Math.max(1e-9, Tn[hi] - Tn[lo]);
    return U[lo] + (U[hi] - U[lo]) * f;
  };
  const n = Math.round(total * FPS) + 1;
  const times = Array.from({ length: n }, (_, i) => Math.min(total, i / FPS));

  // каждая дорожка — плавно по ключам оригинала
  const tracks = src.tracks.map((tr) => {
    const size = tr.getValueSize(), kt = tr.times, kv = tr.values, K = kt.length;
    const isQ = tr.name.endsWith('.quaternion');
    // кватернионы — в одной «половине», чтобы не крутились длинным путём
    const V = new Float32Array(kv);
    if (isQ) for (let k = 1; k < K; k++) {
      let d = 0; for (let c = 0; c < 4; c++) d += V[(k - 1) * 4 + c] * V[k * 4 + c];
      if (d < 0) for (let c = 0; c < 4; c++) V[k * 4 + c] = -V[k * 4 + c];
    }
    const val = (k, c) => V[Math.min(K - 1, Math.max(0, k)) * size + c];
    const out = new Float32Array(n * size);
    times.forEach((t, f) => {
      const u = uAt(t);
      let k = 0; while (k < K - 2 && u > kt[k + 1]) k++;
      const s = K > 1 ? Math.min(1, Math.max(0, (u - kt[k]) / (kt[k + 1] - kt[k]))) : 0;
      for (let c = 0; c < size; c++) {
        const p0 = val(k - 1, c), p1 = val(k, c), p2 = val(k + 1, c), p3 = val(k + 2, c);
        out[f * size + c] = 0.5 * ((2 * p1) + (-p0 + p2) * s + (2 * p0 - 5 * p1 + 4 * p2 - p3) * s * s + (-p0 + 3 * p1 - 3 * p2 + p3) * s * s * s);
      }
      if (isQ) {
        const o = f * 4, l = Math.hypot(out[o], out[o + 1], out[o + 2], out[o + 3]) || 1;
        for (let c = 0; c < 4; c++) out[o + c] /= l;
      }
    });
    return new tr.constructor(tr.name, times, out);
  });
  const clip = new THREE.AnimationClip('WakeUp', total, tracks);
  if (model) keepAboveFloor(clip, model);
  return clip;
}

/** Если в каком-то кадре тело уходит под пол — приподнять таз в этом кадре (плавно по соседним). */
function keepAboveFloor(clip, model) {
  const pelvisTrack = clip.tracks.find((t) => t.name === 'pelvis.position');
  if (!pelvisTrack) return;
  const meshes = [];
  model.traverse((o) => { if (o.isSkinnedMesh) meshes.push(o); });
  const lists = meshes.map((m) => { const keep = []; for (let i = 0; i < m.geometry.attributes.position.count; i += 2) keep.push(i); return keep; });
  const mixer = new THREE.AnimationMixer(model), action = mixer.clipAction(clip);
  action.play();
  const v = new THREE.Vector3(), pelvis = model.getObjectByName('pelvis');
  const T = pelvisTrack.times, lift = new Float32Array(T.length);
  for (let f = 0; f < T.length; f++) {
    action.time = T[f]; mixer.update(0); model.updateMatrixWorld(true);
    let minY = Infinity;
    meshes.forEach((m, k) => { for (const i of lists[k]) { m.getVertexPosition(i, v); v.applyMatrix4(m.matrixWorld); if (v.y < minY) minY = v.y; } });
    lift[f] = Math.max(0, -minY);
  }
  action.stop(); mixer.uncacheClip(clip);
  // сгладить (не дёргать) и перевести подъём из мира в пространство родителя таза
  const sm = lift.map((_, f) => Math.max(...[-2, -1, 0, 1, 2].map((d) => lift[Math.min(T.length - 1, Math.max(0, f + d))])));
  const s = new THREE.Vector3(), q = new THREE.Quaternion();
  pelvis.parent.getWorldScale(s); pelvis.parent.getWorldQuaternion(q);
  const up = new THREE.Vector3(0, 1, 0).applyQuaternion(q.invert()).divide(s);   // «вверх» в осях родителя таза
  const Pv = pelvisTrack.values;
  for (let f = 0; f < T.length; f++) for (let c = 0; c < 3; c++) Pv[f * 3 + c] += sm[f] * up.getComponent(c);
  clip.userData = { maxLift: Math.max(...lift) };
}
