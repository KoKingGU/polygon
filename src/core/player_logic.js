// Логика персонажа без движка: движение, поворот, комбо ударов, выбор анимации.
// На вход — направление с клавиатуры и время кадра, на выход — положение, поворот
// и какую анимацию играть. Движок только рисует то, что здесь посчитано.

import { resolveCircle } from './collision.js';

const moveToward = (from, to, step) =>
  Math.abs(to - from) <= step ? to : from + Math.sign(to - from) * step;

/** Поворот угла a к b по кратчайшему пути на долю t. */
function lerpAngle(a, b, t) {
  let d = (b - a) % (Math.PI * 2);
  if (d > Math.PI) d -= Math.PI * 2;
  if (d < -Math.PI) d += Math.PI * 2;
  return a + d * t;
}

export class PlayerLogic {
  /**
   * @param cfg       CONFIG.player
   * @param spawn     [x, y, z]
   * @param animLengths { Attack1: 0.87, ... } — длины анимаций ударов, с
   */
  constructor(cfg, spawn, animLengths) {
    this.cfg = cfg;
    this.pos = { x: spawn[0], y: spawn[1], z: spawn[2] };
    this.vel = { x: 0, z: 0 };
    this.facing = (cfg.startFacingDeg * Math.PI) / 180; // 0 — смотрит в +Z
    this.animLengths = animLengths;
    this.swing = -1;     // номер текущего удара (−1 — не бьёт)
    this.swingT = 0;
    this.swingNext = false;
    // Что играть: { name, speed, restart } — restart=true, когда удар начинается заново.
    this.anim = { name: 'Idle', speed: 1, restart: false };
  }

  /**
   * @param dt        время кадра, с
   * @param move      { x, y } с клавиатуры (экранные оси)
   * @param cameraYaw поворот камеры, рад (направления — относительно камеры)
   * @param walk      идти шагом
   * @param attack    удар нажат в этом кадре
   * @param aimAtCamera удар без направления — туда, куда смотрит камера (вид из-за плеча)
   * @param boxes     препятствия (collision.js)
   */
  update(dt, { move, cameraYaw, walk, attack, aimAtCamera = false }, boxes) {
    this.aimYaw = aimAtCamera ? cameraYaw + Math.PI : null;
    const c = this.cfg;
    // Экранное направление → мировое (поворот на угол камеры вокруг вертикали).
    const cos = Math.cos(cameraYaw), sin = Math.sin(cameraYaw);
    const dir = { x: move.x * cos + move.y * sin, z: -move.x * sin + move.y * cos };
    const moving = dir.x * dir.x + dir.z * dir.z > 0.001;

    this.anim.restart = false;
    this._updateAttack(dt, attack, dir, moving);

    let tx = 0, tz = 0;
    if (this.swing >= 0) {
      const [from, to, speed] = c.combo[this.swing].lunge;
      if (this.swingT >= from && this.swingT <= to) {
        tx = Math.sin(this.facing) * speed;
        tz = Math.cos(this.facing) * speed;
      }
    } else {
      const speed = walk ? c.walkSpeed : c.runSpeed;
      tx = dir.x * speed;
      tz = dir.z * speed;
    }
    const step = c.acceleration * dt;
    this.vel.x = moveToward(this.vel.x, tx, step);
    this.vel.z = moveToward(this.vel.z, tz, step);
    this.pos.x += this.vel.x * dt;
    this.pos.z += this.vel.z * dt;
    resolveCircle(this.pos, c.radius, boxes);

    if (this.swing >= 0) return;
    if (moving) {
      this.facing = lerpAngle(this.facing, Math.atan2(dir.x, dir.z), Math.min(c.turnSpeed * dt, 1));
    }
    const v = Math.hypot(this.vel.x, this.vel.z);
    if (v > 3.5) this._setAnim('Run', Math.min(Math.max(v / c.runAnimSpeed, 0.7), 1.6));
    else if (v > 0.3) this._setAnim('Walk', Math.min(Math.max(v / c.walkAnimSpeed, 0.6), 2.0));
    else this._setAnim('Idle', 1);
  }

  _updateAttack(dt, attack, dir, moving) {
    if (this.swing < 0) {
      if (attack) this._startSwing(0, dir, moving);
      return;
    }
    this.swingT += dt;
    if (attack) this.swingNext = true;
    const combo = this.cfg.combo;
    if (this.swingNext && this.swing + 1 < combo.length && this.swingT >= combo[this.swing].next) {
      this._startSwing(this.swing + 1, dir, moving);
    } else if (this.swingT >= (this.animLengths[combo[this.swing].anim] ?? 0.8)) {
      this.swing = -1;
    }
  }

  _startSwing(i, dir, moving) {
    if (moving) this.facing = Math.atan2(dir.x, dir.z); // бьём туда, куда зажато направление
    else if (this.aimYaw !== null) this.facing = this.aimYaw; // иначе — куда смотрит камера
    this.swing = i;
    this.swingT = 0;
    this.swingNext = false;
    this.anim = { name: this.cfg.combo[i].anim, speed: 1, restart: true };
  }

  _setAnim(name, speed) {
    this.anim.name = name;
    this.anim.speed = speed;
  }
}
