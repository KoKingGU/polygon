// Логика персонажа без движка. На вход — кнопки и время кадра, на выход — положение,
// поворот и какую анимацию играть (имена из CONFIG.player.animations: idle, jog, roll…).
// Движок только рисует то, что здесь посчитано.
//
// Состояния:
//   move   — стоит / бег / спринт / присед; в бою — стойка с мечом
//   roll   — кувырок (пробел)
//   attack — удары комбо (ЛКМ)
//   dead   — смерть (K), потом возрождение на старте

import { resolveCircle } from './collision.js?v=release-29%20%28260f5ba%29';

const moveToward = (from, to, step) =>
  Math.abs(to - from) <= step ? to : from + Math.sign(to - from) * step;
const clamp = (v, a, b) => Math.min(Math.max(v, a), b);

/** Поворот угла a к b по кратчайшему пути на долю t. */
function lerpAngle(a, b, t) {
  let d = (b - a) % (Math.PI * 2);
  if (d > Math.PI) d -= Math.PI * 2;
  if (d < -Math.PI) d += Math.PI * 2;
  return a + d * t;
}

/** Значение кривой root motion в момент t (линейно между ключами). */
function sampleCurve(c, t) {
  const n = c.t.length;
  if (t <= c.t[0]) return [c.x[0], c.z[0]];
  if (t >= c.t[n - 1]) return [c.x[n - 1], c.z[n - 1]];
  let i = 1;
  while (c.t[i] < t) i++;
  const k = (t - c.t[i - 1]) / (c.t[i] - c.t[i - 1]);
  return [c.x[i - 1] + (c.x[i] - c.x[i - 1]) * k, c.z[i - 1] + (c.z[i] - c.z[i - 1]) * k];
}

export class PlayerLogic {
  /**
   * @param cfg         CONFIG.player
   * @param spawn       [x, y, z]
   * @param animLengths { idle: 2.1, roll: 0.9, … } — длины анимаций, с
   * @param rootMotion  { roll: { t:[], x:[], z:[] } } — движение из анимаций с root motion
   *                    (сколько метров скелет проехал к моменту t; z — вперёд, x — влево)
   */
  constructor(cfg, spawn, animLengths, rootMotion = {}) {
    this.cfg = cfg;
    this.rootMotion = rootMotion;
    this.spawn = spawn;
    this.len = (name) => animLengths[name] ?? 1;
    this.has = (name) => name in animLengths; // есть ли такая анимация в модели
    this.anim = { name: 'idle', speed: 1, restart: false };
    this.respawn();
  }

  respawn() {
    const [x, y, z] = this.spawn;
    this.pos = { x, y, z };
    this.vel = { x: 0, z: 0 };
    this.vy = 0;           // скорость по вертикали (спуск со ступеньки), м/с
    this.facing = (this.cfg.startFacingDeg * Math.PI) / 180; // 0 — смотрит в +Z
    this.state = 'move';
    this.t = 0;            // время в текущем состоянии, с
    this.crouched = false;
    this.armed = false;    // меч в руках
    this.calmTime = 0;     // сколько секунд нет повода для боя
    this.idleTime = 0;     // сколько секунд стоит без дела
    this.oneShot = null;   // разовая анимация поверх движения: lookAround, sprintEnter, swordExit
    this.wasSprinting = false;
    this.swing = 0;         // номер удара в комбо (-1 — удар на бегу)
    this.phase = 'swing';   // swing — замах, rec — возврат в стойку
    this.swingNext = false;
    this.hitDone = false;
    this.target = null;     // враг, на которого наведён текущий удар (мягкое наведение)
    this.pull = 0;          // на сколько метров подтянуться к цели до попадания
    this.clock = 0;         // общее время, с
    this.bufAttack = 0;     // запомненное нажатие удара: сколько секунд ещё действует
    this.bufRoll = 0;       // то же для кувырка
    this.rollNo = 1;        // 1 — обычный кувырок, 2 — второй подряд
    this.rollAnim = 'roll'; // roll или roll2 (копия для второго — чтобы плавно перейти из первого)
    this.rollStart = 0;     // с какой секунды анимации начат кувырок
    this.rollSpeed = 1;     // скорость анимации кувырка
    this.rollLockUntil = 0; // до этого момента кувырок нельзя (после второго подряд)
    this._play('idle', 1, true);
  }

  /**
   * @param dt     время кадра, с
   * @param input  { move:{x,y}, cameraYaw, sprint, crouchToggle, roll, attack, die, aimAtCamera }
   * @param world  { boxes, enemies:[{x,z,radius}] }
   * @returns      { hits: [враги, по которым попал удар в этом кадре] }
   */
  update(dt, input, world) {
    const c = this.cfg;
    const out = { hits: [] };
    this.anim.restart = false;
    this.t += dt;
    this.clock += dt;
    this.world = world; // для наведения на цель при ударе

    // Запоминание нажатий: удар или кувырок, нажатые чуть раньше, чем их можно сделать,
    // срабатывают, как только станет можно (в течение inputBuffer секунд).
    this.bufAttack = input.attack ? c.inputBuffer : Math.max(0, this.bufAttack - dt);
    this.bufRoll = input.roll ? c.inputBuffer : Math.max(0, this.bufRoll - dt);

    // Экранное направление → мировое (поворот на угол камеры вокруг вертикали).
    const cos = Math.cos(input.cameraYaw), sin = Math.sin(input.cameraYaw);
    const m = input.move;
    const dir = { x: m.x * cos + m.y * sin, z: -m.x * sin + m.y * cos };
    const moving = dir.x * dir.x + dir.z * dir.z > 0.001;

    // ---------- смерть ----------
    if (this.state === 'dead') {
      this._push(0, dt);
      this._collide(dt, world);
      if (this.t >= this.len('death') + c.respawnAfter) this.respawn();
      return out;
    }
    if (input.die) {
      this._enter('dead', 'death');
      return out;
    }

    // ---------- бой: рядом враг или недавно били ----------
    const near = (world.enemies ?? []).some((e) => Math.hypot(e.x - this.pos.x, e.z - this.pos.z) < c.combatRange);
    if (near || this.state === 'attack') this.calmTime = 0;
    else this.calmTime += dt;
    if (near) this.armed = true; // меч в руках (анимации доставания нет)

    // ---------- переходы ----------
    // Окно отмены: конец кувырка или удара (после попадания) — можно сразу бежать, бить, кувыркаться.
    const canCancel = this._inCancelWindow();

    // Кувырок: обычный; второй подряд — из конца рывка первого; третьего подряд нет.
    let rollNo = 0;
    if (this.bufRoll > 0) {
      if (this.state === 'roll') {
        if (this.rollNo === 1 && canCancel) rollNo = 2;
        else if (this.rollNo === 2) this.bufRoll = 0;     // во время второго — не запоминаем
      } else if (this.clock < this.rollLockUntil) {
        this.bufRoll = 0;                                  // сразу после второго — третьего нет
      } else if (this.state !== 'attack' || canCancel) {
        rollNo = 1;
      }
    }
    const attackOk = this.bufAttack > 0 && (this.state !== 'roll' || canCancel);

    if (canCancel && moving && !rollNo && !attackOk) {
      this._enter('move', null); // побежал — анимация обрывается, дальше обычное движение
    }
    if (rollNo) {
      this.bufRoll = 0;
      this._startRoll(rollNo, dir, moving);
    } else if (attackOk) {
      let used = true;
      if (this.state === 'roll') {
        this._startSwing(0, dir, moving, input); // удар из конца кувырка
      } else if (this.state === 'attack' && this.phase === 'swing' && canCancel) {
        this._startSwing(0, dir, moving, input); // хвост удара C / удара на бегу — новое комбо
      } else if (this.state !== 'attack') {
        const running = input.sprint && moving && this.has('sprintAttack');
        this._startSwing(running ? -1 : 0, dir, moving, input);
      } else if (this.phase === 'rec' && this.swing >= 0 && this.swing + 1 < c.combo.length) {
        this._startSwing(this.swing + 1, dir, moving, input); // кликнул во время возврата — комбо продолжается
      } else if (this.phase === 'swing' && this._swingK() >= this._swingCfg().next) {
        this.swingNext = true; // клик во время замаха — следующий удар сразу после него
      } else {
        used = false; // пока рано — нажатие подождёт (inputBuffer)
      }
      if (used) this.bufAttack = 0;
    }
    if (input.crouchToggle && this.state === 'move') this.crouched = !this.crouched;

    // ---------- состояния ----------
    if (this.state === 'roll') {
      const L = this.len(this.rollAnim);
      const k = (this.rollStart + this.t * this.rollSpeed) / L; // доля анимации
      const r = c.roll;
      if (!this._rootMotion(this.rollAnim, dt, r.scale, this.rollStart, this.rollSpeed)) {
        // Анимация на месте: скорость по синусу 0 → пик → 0, площадь под кривой = distance.
        let v = 0;
        if (k >= r.from && k <= r.to) {
          const peak = (r.distance * Math.PI) / (2 * (r.to - r.from) * L);
          v = peak * Math.sin((Math.PI * (k - r.from)) / (r.to - r.from));
        }
        this._setLocalVel(0, v * this.rollSpeed);
      }
      if (k >= 1) this._enter('move', null);
    } else if (this.state === 'attack') {
      const s = this.swing < 0 ? c.sprintAttack : c.combo[this.swing];
      if (this.phase === 'rec') {
        if (!this._rootMotion(s.rec, dt, c.attackScale)) this._push(0, dt);
        if (this.t >= this.len(s.rec)) this._enter('move', null);
      } else {
        const sp = s.speed ?? 1;
        const k = this._swingK();
        if (!this._rootMotion(s.anim, dt, c.attackScale, 0, sp)) {
          this._push(k >= s.lunge[0] && k <= s.lunge[1] ? s.lunge[2] : 0, dt);
        }
        if (this.target && !this.hitDone) {
          // Наведение: до попадания доворачиваемся к цели и подтягиваемся (плавно, по синусу).
          const e = this.target, tg = c.targeting;
          this.facing = lerpAngle(this.facing, Math.atan2(e.x - this.pos.x, e.z - this.pos.z), Math.min(tg.turnSpeed * dt, 1));
          if (this.pull > 0 && k < s.hitAt) {
            const dur = (s.hitAt * this.len(s.anim)) / sp;
            const v = ((this.pull * Math.PI) / (2 * dur)) * Math.sin((Math.PI * k) / s.hitAt);
            this.vel.x += Math.sin(this.facing) * v;
            this.vel.z += Math.cos(this.facing) * v;
          }
        }
        if (s.step) {
          // Дополнительный шаг вперёд: плавно (синус), всего step[2] метров за долю [step[0], step[1]].
          const [from, to, meters] = s.step;
          if (k >= from && k <= to) {
            const dur = ((to - from) * this.len(s.anim)) / sp;
            const v = ((meters * Math.PI) / (2 * dur)) * Math.sin((Math.PI * (k - from)) / (to - from));
            this.vel.x += Math.sin(this.facing) * v;
            this.vel.z += Math.cos(this.facing) * v;
          }
        }
        if (!this.hitDone && k >= s.hitAt) {
          this.hitDone = true;
          out.hits = this._hitTargets(world.enemies ?? []);
        }
        const canChain = this.swing >= 0 && this.swing + 1 < c.combo.length;
        if (k >= 1) {
          if (this.swingNext && canChain) this._startSwing(this.swing + 1, dir, moving, input);
          else if (s.rec && this.has(s.rec)) { this.phase = 'rec'; this.t = 0; this._play(s.rec, 1, true); }
          else this._enter('move', null);
        }
      }
    } else {
      this._moveState(dt, dir, moving, input);
    }

    this._collide(dt, world);
    return out;
  }

  // Ходьба / бег / спринт / присед / стойка.
  _moveState(dt, dir, moving, input) {
    const c = this.cfg;
    const sprint = input.sprint && moving;
    if (sprint) this.crouched = false;
    const speed = this.crouched ? c.crouchSpeed : sprint ? c.sprintSpeed : c.jogSpeed;
    const k = Math.min(Math.hypot(input.move.x, input.move.y), 1);
    const step = c.acceleration * dt;
    this.vel.x = moveToward(this.vel.x, dir.x * speed * k, step);
    this.vel.z = moveToward(this.vel.z, dir.z * speed * k, step);
    if (moving) {
      this.facing = lerpAngle(this.facing, Math.atan2(dir.x, dir.z), Math.min(c.turnSpeed * dt, 1));
    }

    // Разовая анимация (оглядывается / начало спринта / убирает меч) — пока не кончится.
    if (this.oneShot) {
      const o = this.oneShot;
      o.t += dt;
      const cancelled = (o.name !== 'sprintEnter' && (moving || this.crouched))
        || (o.name === 'sprintEnter' && !sprint);
      if (cancelled) {
        this.oneShot = null;
      } else if (o.t >= this.len(o.name)) {
        if (o.name === 'swordExit') this.armed = false;
        this.oneShot = null;
      } else {
        return;
      }
    }

    // Спринт: сначала Sprint_Enter, потом Sprint.
    if (sprint && !this.wasSprinting && this.has('sprintEnter')) {
      this.wasSprinting = true;
      this._oneShot('sprintEnter');
      return;
    }
    this.wasSprinting = sprint;

    const v = Math.hypot(this.vel.x, this.vel.z);
    if (moving || v > 0.3) {
      this.idleTime = 0;
      if (this.crouched) this._play('crouchMove', this._animRate('crouchMove', v));
      else if (sprint) this._play('sprint', this._animRate('sprint', v));
      else this._play('jog', this._animRate('jog', v));
      return;
    }

    // Стоит.
    if (this.crouched) {
      this._play('crouchIdle', 1);
    } else if (this.armed) {
      // Бой кончился — убираем меч, иначе стойка с мечом.
      if (this.calmTime < c.combatCooldown) this._play('swordIdle', 1);
      else if (this.has('swordExit')) this._oneShot('swordExit');
      else { this.armed = false; this._play('idle', 1); }
    } else {
      this.idleTime += dt;
      if (this.idleTime < c.lookAroundAfter || !this.has('lookAround')) {
        this._play('idle', 1);
      } else if (c.animations.lookAround?.loop === false) {
        this.idleTime = 0; // разовая анимация — проиграть и снова стоять
        this._oneShot('lookAround');
      } else {
        this._play('lookAround', 1); // зацикленная — пока не сдвинется
      }
    }
  }

  /** n = 1 — обычный кувырок, n = 2 — второй подряд: быстрее и сразу с переката (roll.chain). */
  _startRoll(n, dir, moving) {
    const r = this.cfg.roll;
    this.rollAnim = n === 2 && this.has('roll2') ? 'roll2' : 'roll';
    const L = this.len(this.rollAnim);
    this.crouched = false;
    if (moving) this.facing = Math.atan2(dir.x, dir.z);
    this.rollNo = n;
    this.rollStart = n === 2 ? r.chain.startAt * L : 0;
    this.rollSpeed = n === 2 ? r.chain.speed : 1;
    if (n === 2) this.rollLockUntil = this.clock + (L - this.rollStart) / this.rollSpeed;
    this._enter('roll', null);
    this._play(this.rollAnim, this.rollSpeed, true, this.rollStart);
  }

  _startSwing(i, dir, moving, input) {
    this.crouched = false;
    this.armed = true;
    // Куда хочет бить игрок: туда, куда зажато направление, иначе — куда смотрит камера.
    let aim;
    if (moving) aim = { x: dir.x, z: dir.z };
    else if (input.aimAtCamera) aim = { x: -Math.sin(input.cameraYaw), z: -Math.cos(input.cameraYaw) };
    else aim = { x: Math.sin(this.facing), z: Math.cos(this.facing) };
    this.facing = Math.atan2(aim.x, aim.z);
    this.swing = i;
    this.swingId = (this.swingId ?? 0) + 1; // номер взмаха — чтобы звук/след знали, что начался новый
    this.phase = 'swing';
    this.swingNext = false;
    this.hitDone = false;
    // Мягкое наведение (как в Kingdoms of Amalur): ближайший враг в этом направлении —
    // герой разворачивается к нему и подтягивается, чтобы удар достал.
    this.target = this._pickTarget(aim);
    this.pull = 0;
    if (this.target) {
      const e = this.target;
      this.facing = Math.atan2(e.x - this.pos.x, e.z - this.pos.z);
      this.pull = this._pullTo(e);
    }
    this._enter('attack', null);
    this._play(this._swingCfg().anim, this._swingCfg().speed ?? 1, true);
  }

  /** Враг для мягкого наведения: в радиусе range и в конусе angleDeg вокруг aim; ближе к центру конуса — лучше. */
  _pickTarget(aim) {
    const t = this.cfg.targeting;
    if (!t) return null;
    const al = Math.hypot(aim.x, aim.z) || 1;
    let best = null, bestScore = Infinity;
    for (const e of this.world?.enemies ?? []) {
      const dx = e.x - this.pos.x, dz = e.z - this.pos.z, d = Math.hypot(dx, dz);
      if (d > t.range) continue;
      const ang = d < 0.01 ? 0 : Math.acos(clamp((dx * aim.x + dz * aim.z) / (d * al), -1, 1));
      if (ang > (t.angleDeg * Math.PI) / 180) continue;
      const score = ang / Math.PI + d / t.range; // и направление, и расстояние
      if (score < bestScore) { best = e; bestScore = score; }
    }
    return best;
  }

  /**
   * Сколько метров подтянуться к цели до попадания: чтобы к моменту hitAt герой стоял на
   * расстоянии idealDist от врага. Учитывает, сколько удар и так проедет сам (root motion, step).
   */
  _pullTo(e) {
    const t = this.cfg.targeting, s = this._swingCfg();
    const d = Math.hypot(e.x - this.pos.x, e.z - this.pos.z);
    let own = 0;
    const rm = this.rootMotion[s.anim];
    if (rm) own += sampleCurve(rm, s.hitAt * this.len(s.anim))[1] * this.cfg.attackScale;
    if (s.step && s.step[1] <= s.hitAt) own += s.step[2];
    return clamp(d - t.idealDist - own, 0, t.maxPull);
  }

  /** Доля замаха текущего удара (с учётом его скорости speed). */
  _swingK() {
    const s = this._swingCfg();
    return (this.t * (s.speed ?? 1)) / this.len(s.anim);
  }

  /**
   * Сколько секунд от момента попадания текущего удара (минус — ещё до него).
   * null — сейчас не бьёт. Нужно для следа клинка и свиста.
   */
  slashTime() {
    if (this.state !== 'attack') return null;
    const s = this._swingCfg(), len = this.len(s.anim) / (s.speed ?? 1), tHit = s.hitAt * len;
    return this.phase === 'swing' ? this.t - tHit : (len - tHit) + this.t;
  }

  _swingCfg() {
    return this.swing < 0 ? this.cfg.sprintAttack : this.cfg.combo[this.swing];
  }

  /** Враги перед героем в секторе удара. */
  _hitTargets(enemies) {
    const c = this.cfg;
    const fx = Math.sin(this.facing), fz = Math.cos(this.facing);
    const half = (c.hitAngleDeg * Math.PI) / 360;
    return enemies.filter((e) => {
      const dx = e.x - this.pos.x, dz = e.z - this.pos.z;
      const d = Math.hypot(dx, dz);
      if (d > c.hitRange + (e.radius ?? 0)) return false;
      if (d < 0.01) return true;
      return Math.acos(clamp((dx * fx + dz * fz) / d, -1, 1)) <= half;
    });
  }

  _enter(state, anim) {
    if (state !== 'attack') this.target = null;
    this.state = state;
    this.t = 0;
    this.oneShot = null;
    this.idleTime = 0;
    if (anim) this._play(anim, 1, true);
  }

  _oneShot(name) {
    this.oneShot = { name, t: 0 };
    this._play(name, 1, true);
  }

  _play(name, speed, restart = false, startAt = 0) {
    this.anim.name = name;
    this.anim.speed = speed;
    if (restart) {
      this.anim.restart = true;
      this.anim.startAt = startAt; // с какой секунды анимации начать
    }
  }

  /** Скорость анимации под скорость движения — чтобы ноги не скользили. */
  _animRate(name, v) {
    const base = this.cfg.animations[name]?.speed;
    return base ? clamp(v / base, 0.3, 3) : 1;
  }

  /** Можно ли сейчас прервать кувырок или удар (см. cancelAt / recCancelAt в конфиге). */
  _inCancelWindow() {
    const c = this.cfg;
    if (this.state === 'roll') {
      const k = (this.rollStart + this.t * this.rollSpeed) / this.len(this.rollAnim);
      return c.roll.cancelAt != null && k >= c.roll.cancelAt;
    }
    if (this.state !== 'attack') return false;
    const s = this._swingCfg();
    if (this.phase === 'rec') {
      return s.recCancelAt != null && this.t / this.len(s.rec) >= s.recCancelAt;
    }
    // замах: только после попадания и после cancelAt
    return this.hitDone && s.cancelAt != null && this._swingK() >= s.cancelAt;
  }

  /**
   * Root motion: герой едет ровно так, как скелет в анимации name к моменту this.t (× scale).
   * false — у анимации нет root motion.
   */
  _rootMotion(name, dt, scale = 1, start = 0, speed = 1) {
    const rm = this.rootMotion[name];
    if (!rm) return false;
    // время анимации: с какой секунды начали (start) и с какой скоростью играет (speed)
    const [x1, z1] = sampleCurve(rm, start + this.t * speed);
    const [x0, z0] = sampleCurve(rm, start + Math.max(0, this.t - dt) * speed);
    this._setLocalVel(((x1 - x0) * scale) / dt, ((z1 - z0) * scale) / dt);
    return true;
  }

  /** Скорость в осях персонажа: z — вперёд, x — влево. */
  _setLocalVel(x, z) {
    const s = Math.sin(this.facing), co = Math.cos(this.facing);
    this.vel.x = x * co + z * s;
    this.vel.z = -x * s + z * co;
  }

  /** Движение вперёд по взгляду (кувырок, рывок удара) или торможение (speed = 0). */
  _push(speed, dt) {
    const step = this.cfg.acceleration * 2 * dt;
    this.vel.x = moveToward(this.vel.x, Math.sin(this.facing) * speed, step);
    this.vel.z = moveToward(this.vel.z, Math.cos(this.facing) * speed, step);
  }

  _collide(dt, world) {
    this.pos.x += this.vel.x * dt;
    this.pos.z += this.vel.z * dt;
    resolveCircle(this.pos, this.cfg.radius, world.boxes ?? []);
    // Высота под ногами: низкие предметы (круглый камень, блоки, мелкие камни) — как ступеньки.
    // groundHeight(x, z, maxY) даёт движок; выше maxY (ступенька выше stepHeight) — не учитывается.
    const c = this.cfg, gh = world.groundHeight;
    const g = gh ? gh(this.pos.x, this.pos.z, this.pos.y + (c.stepHeight ?? 0.45)) : 0;
    if (g >= this.pos.y) { // вверх — быстро, но не рывком
      this.pos.y = Math.min(g, this.pos.y + (c.stepUpSpeed ?? 4) * dt);
      this.vy = 0;
    } else {               // вниз — падение с ускорением
      this.vy = (this.vy ?? 0) - (c.gravity ?? 20) * dt;
      this.pos.y = Math.max(g, this.pos.y + this.vy * dt);
      if (this.pos.y === g) this.vy = 0;
    }
  }
}
