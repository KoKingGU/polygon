// Three.js: камера из-за плеча (CONFIG.camera). Мышь крутит камеру по кругу и вверх-вниз,
// колесо — дальше/ближе.
// Поворот камеры (yaw) логика использует, чтобы W вёл «от камеры».

import * as THREE from 'three';

const DEG = Math.PI / 180;
const clamp = (v, a, b) => Math.min(Math.max(v, a), b);

export class CameraRig {
  constructor(cfg, aspect) {
    this.cfg = cfg;
    this.camera = new THREE.PerspectiveCamera(60, aspect, 0.1, 400);
    this.focus = new THREE.Vector3();
    this.yaw = cfg.yawDeg * DEG;
    this.pitch = cfg.pitchDeg * DEG;
    this.distance = cfg.distance;
    this.camera.fov = cfg.fovDeg;
    this.camera.updateProjectionMatrix();
  }

  /** Мышь: dx, dy — пиксели, wheel — прокрутка колеса. */
  rotate(dx, dy, wheel) {
    const s = this.cfg.mouseSensitivity;
    const c = this.cfg;
    this.yaw -= dx * s;
    this.pitch = clamp(this.pitch + dy * s, c.minPitchDeg * DEG, c.maxPitchDeg * DEG);
    if (wheel) this.distance = clamp(this.distance * (wheel > 0 ? 1.12 : 1 / 1.12), c.minDistance, c.maxDistance);
  }

  snapTo(target) {
    this.focus.copy(target);
    this._apply();
  }

  update(target, dt) {
    this.focus.lerp(target, Math.min(this.cfg.follow * dt, 1));
    this._apply();
  }

  _apply() {
    const v = this.cfg;
    const cp = Math.cos(this.pitch), sp = Math.sin(this.pitch);
    const sy = Math.sin(this.yaw), cy = Math.cos(this.yaw);
    // Куда смотрит камера (yaw 0 — в −Z) и вектор «вправо».
    const fwd = new THREE.Vector3(-sy * cp, -sp, -cy * cp);
    const right = new THREE.Vector3(cy, 0, -sy);

    const pivot = this.focus.clone();
    pivot.y += v.lookHeight;
    pivot.addScaledVector(right, v.shoulder);

    const pos = pivot.clone().addScaledVector(fwd, -this.distance);
    if (pos.y < 0.25) pos.y = 0.25; // не проваливаться под пол, когда смотрим вверх
    this.camera.position.copy(pos);
    this.camera.lookAt(pos.clone().add(fwd));
  }

  resize(aspect) {
    this.camera.aspect = aspect;
    this.camera.updateProjectionMatrix();
  }
}
