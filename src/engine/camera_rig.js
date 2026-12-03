// Three.js: камера сверху под углом, плавно следует за целью. Числа — в CONFIG.camera.

import * as THREE from 'three';

export class CameraRig {
  constructor(cfg, aspect) {
    this.cfg = cfg;
    this.camera = new THREE.PerspectiveCamera(cfg.fovDeg, aspect, 0.5, 300);
    this.focus = new THREE.Vector3();
    this.yaw = (cfg.yawDeg * Math.PI) / 180;
    const p = (cfg.pitchDeg * Math.PI) / 180;
    // Смещение камеры от точки, на которую она смотрит.
    this.offset = new THREE.Vector3(0, Math.sin(p) * cfg.distance, Math.cos(p) * cfg.distance)
      .applyAxisAngle(new THREE.Vector3(0, 1, 0), this.yaw);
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
    const look = this.focus.clone();
    look.y += this.cfg.lookHeight;
    this.camera.position.copy(look).add(this.offset);
    this.camera.lookAt(look);
  }

  resize(aspect) {
    this.camera.aspect = aspect;
    this.camera.updateProjectionMatrix();
  }
}
