// Все настройки игры в одном месте. Здесь только числа — без кода движка,
// поэтому этот файл переносится в любой другой движок как есть.

export const CONFIG = {
  // Камера из-за плеча, как в Spellbreak: мышь крутит камеру, колесо — ближе/дальше.
  camera: {
    distance: 4.2,      // расстояние от камеры до точки за плечом, м
    minDistance: 2.2,
    maxDistance: 8,
    pitchDeg: 14,       // начальный наклон вниз от горизонта
    minPitchDeg: -20,   // насколько можно смотреть вверх
    maxPitchDeg: 60,    // и вниз
    lookHeight: 1.5,    // высота точки, на которую смотрим (плечи), м
    shoulder: 0.55,     // сдвиг вправо: герой чуть левее центра экрана
    fovDeg: 60,
    follow: 14,         // скорость догоняния (больше — жёстче)
    yawDeg: 0,          // начальный поворот (0 — смотрим «на север», в −Z)
    mouseSensitivity: 0.0025, // рад на пиксель
  },

  // Персонаж.
  player: {
    model: 'assets/characters/knight/KnightCharacter.glb',
    scale: 1.08,
    radius: 0.35,       // радиус для столкновений, м
    runSpeed: 5.5,
    walkSpeed: 2.2,     // с зажатым Shift
    acceleration: 40,
    turnSpeed: 14,
    startFacingDeg: 180, // 180 — спиной к камере
    shield: true,
    // Скорости, под которые сделаны анимации (чтобы ноги не скользили).
    runAnimSpeed: 5.5,
    walkAnimSpeed: 1.8,
    // Комбо: анимация, с какого момента можно нажать следующий удар (с), рывок [от, до, скорость].
    combo: [
      { anim: 'Attack1', next: 0.38, lunge: [0.12, 0.38, 5.0] },
      { anim: 'Attack2', next: 0.44, lunge: [0.20, 0.40, 2.0] },
      { anim: 'Attack3', next: 99, lunge: [0.10, 0.33, 4.5] },
    ],
  },

  // Солнце: откуда светит (направление НА солнце) и тени.
  sun: {
    direction: [0.696, 0.707, -0.123],
    shadows: true,
    shadowArea: 20,     // половина стороны квадрата с тенями вокруг игрока, м
  },

  // Графика. Для слабого ноутбука: pixelRatio 1 и без сглаживания.
  // Можно переопределить в адресе: ?quality=high или ?quality=low
  graphics: {
    low:  { pixelRatio: 0.75, antialias: false, shadowMap: 512 },
    normal: { pixelRatio: 1, antialias: false, shadowMap: 1024 },
    high: { pixelRatio: 2, antialias: true, shadowMap: 2048 },
  },
};
