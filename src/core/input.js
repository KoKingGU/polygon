// Ввод с клавиатуры и мыши → действия игры. Использует e.code (физические клавиши),
// поэтому WASD работает и на русской раскладке.
// Движок не нужен — только браузер.

const BINDINGS = {
  forward: ['KeyW', 'ArrowUp'],
  back: ['KeyS', 'ArrowDown'],
  left: ['KeyA', 'ArrowLeft'],
  right: ['KeyD', 'ArrowRight'],
  sprint: ['ShiftLeft', 'ShiftRight'],
  crouch: ['KeyC'],          // переключатель: нажал — сел, ещё раз — встал
  roll: ['Space'],
  attack: ['Mouse0', 'KeyJ'],
  die: ['KeyK'],             // для проверки анимации смерти
  debug: ['F3'],
};

export class Input {
  constructor(target = window) {
    this.down = new Set();
    this.pressed = new Set(); // нажато в этом кадре
    target.addEventListener('keydown', (e) => {
      if (Object.values(BINDINGS).some((codes) => codes.includes(e.code))) e.preventDefault();
      if (!e.repeat) this._press(e.code);
    });
    target.addEventListener('keyup', (e) => this.down.delete(e.code));
    target.addEventListener('mouseup', (e) => this.down.delete('Mouse' + e.button));
    target.addEventListener('blur', () => this.down.clear());
    target.addEventListener('contextmenu', (e) => e.preventDefault());

    // Мышь крутит камеру. Клик по игре захватывает курсор (Esc — отпустить);
    // без захвата камеру можно крутить, зажав правую кнопку.
    this.mouse = { dx: 0, dy: 0, wheel: 0 };
    this.lockTarget = null;
    target.addEventListener('mousedown', (e) => {
      if (e.button === 0 && this.lockTarget && !document.pointerLockElement) {
        this.lockTarget.requestPointerLock?.()?.catch?.(() => {});
        return; // первый клик только захватывает курсор, а не бьёт
      }
      this._press('Mouse' + e.button);
    });
    target.addEventListener('mousemove', (e) => {
      if (document.pointerLockElement || this.down.has('Mouse2')) {
        this.mouse.dx += e.movementX;
        this.mouse.dy += e.movementY;
      }
    });
    target.addEventListener('wheel', (e) => { this.mouse.wheel += Math.sign(e.deltaY); }, { passive: true });
  }

  /** Элемент (canvas), который захватывает курсор по клику. */
  setPointerLockTarget(el) {
    this.lockTarget = el;
  }

  /** Сколько сдвинулась мышь с прошлого кадра. */
  mouseDelta() {
    return this.mouse;
  }

  _press(code) {
    this.down.add(code);
    this.pressed.add(code);
  }

  held(action) {
    return BINDINGS[action].some((c) => this.down.has(c));
  }

  justPressed(action) {
    return BINDINGS[action].some((c) => this.pressed.has(c));
  }

  /** Направление движения: x — вправо, y — «вниз по экрану» (назад). Длина ≤ 1. */
  moveVector() {
    let x = (this.held('right') ? 1 : 0) - (this.held('left') ? 1 : 0);
    let y = (this.held('back') ? 1 : 0) - (this.held('forward') ? 1 : 0);
    const len = Math.hypot(x, y);
    if (len > 1) { x /= len; y /= len; }
    return { x, y };
  }

  /** Вызывать в конце каждого кадра. */
  endFrame() {
    this.pressed.clear();
    this.mouse.dx = this.mouse.dy = this.mouse.wheel = 0;
  }
}
