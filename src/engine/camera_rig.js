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
    this._apply(0);
  }

  update(target, dt) {
    this.focus.lerp(target, Math.min(this.cfg.follow * dt, 1));
    this._apply(dt);
  }

  /**
   * clip(x, y, z) → true, если в точке воздух (камера не лезет в скалы пещеры);
   * groundAt(x, z) → высота пола под камерой. Задаёт main.js из локаций.
   */
  setWorld(clip, groundAt) {
    this.clip = clip;
    this.groundAt = groundAt;
  }

  _apply(dt) {
    const v = this.cfg;
    const cp = Math.cos(this.pitch), sp = Math.sin(this.pitch);
    const sy = Math.sin(this.yaw), cy = Math.cos(this.yaw);
    // Куда смотрит камера (yaw 0 — в −Z) и вектор «вправо».
    const fwd = new THREE.Vector3(-sy * cp, -sp, -cy * cp);
    const right = new THREE.Vector3(cy, 0, -sy);

    const pivot = this.focus.clone();
    pivot.y += v.lookHeight;
    pivot.addScaledVector(right, v.shoulder);

    let dist = this.distance;
    if (this.clip) {
      // от головы к камере: где начинается камень — дальше камере нельзя
      let free = dist;
      const p = new THREE.Vector3();
      for (let d = 0.25; d <= dist + 0.3; d += 0.1) {
        p.copy(pivot).addScaledVector(fwd, -d);
        if (!this.clip(p.x, p.y, p.z)) { free = Math.max(0.35, d - 0.35); break; }
      }
      // к стене — сразу, от стены — плавно
      this.room = free < (this.room ?? dist) || !dt ? free : Math.min(free, this.room + 3 * dt);
      dist = Math.min(dist, this.room);
    }
    const pos = pivot.clone().addScaledVector(fwd, -dist);
    const gy = this.groundAt ? this.groundAt(pos.x, pos.z) : 0;
    if (pos.y < gy + 0.25) pos.y = gy + 0.25; // не проваливаться под пол, когда смотрим вверх
    this.camera.position.copy(pos);
    this.camera.lookAt(pos.clone().add(fwd));
  }

  resize(aspect) {
    this.camera.aspect = aspect;
    this.camera.updateProjectionMatrix();
  }
}
