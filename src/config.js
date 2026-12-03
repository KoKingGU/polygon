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
    model: 'assets/characters/ual/Character.glb', // модель + анимации Quaternius (UAL)
    scale: 1,
    radius: 0.35,       // радиус для столкновений, м
    jogSpeed: 4.5,      // WASD
    sprintSpeed: 7.5,   // WASD + Shift
    crouchSpeed: 1.6,   // присев (C — переключатель)
    acceleration: 30,
    turnSpeed: 12,
    startFacingDeg: 180, // 180 — спиной к камере
    lookAroundAfter: 8,  // через сколько секунд без дела оглядываться, с
    respawnAfter: 3,     // через сколько секунд после смерти встать на старте, с

    // Кувырок (пробел): рывок вперёд в долях длины анимации [от, до] и скорость, м/с.
    roll: { from: 0.05, to: 0.8, speed: 6.5 },

    // Бой: враг ближе combatRange — достаём меч; после боя (врага нет рядом
    // и не бьём combatCooldown секунд) — убираем, когда герой остановится.
    combatRange: 6,
    combatCooldown: 3,
    // Удар: попадание в момент hitAt (доля анимации), дальность и ширина сектора.
    hitRange: 1.8,
    hitAngleDeg: 70,

    // Комбо на ЛКМ. Для каждого удара: анимация (имя из animations ниже),
    // с какой доли анимации можно нажать следующий удар, рывок [от, до, скорость] и момент попадания.
    combo: [
      { anim: 'attack1', next: 0.45, lunge: [0.1, 0.4, 3], hitAt: 0.4 },
      { anim: 'attack2', next: 0.45, lunge: [0.1, 0.4, 3], hitAt: 0.4 },
      { anim: 'attack3', next: 2, lunge: [0.1, 0.45, 4], hitAt: 0.45 },
    ],

    // Какие анимации из файла модели что играют. Слева — что делает герой, справа — имя в файле.
    // loop: false — проиграть один раз.
    animations: {
      idle:        { clip: 'Idle' },
      lookAround:  { clip: 'Idle_LookAround', loop: false },
      jog:         { clip: 'Jog_Fwd', speed: 4.5 },     // speed — под какую скорость сделана анимация, м/с
      sprintEnter: { clip: 'Sprint_Enter', loop: false },
      sprint:      { clip: 'Sprint', speed: 7.5 },
      crouchIdle:  { clip: 'Crouch_Idle' },
      crouchMove:  { clip: 'Crouch_Fwd', speed: 1.6 },
      roll:        { clip: 'Roll', loop: false },
      death:       { clip: 'Death02', loop: false },
      swordIdle:   { clip: 'Sword_Idle' },
      swordExit:   { clip: 'Sword_Exit', loop: false },
      attack1:     { clip: 'Sword_Attack', loop: false },
      attack2:     { clip: 'Sword_Attack', loop: false },
      attack3:     { clip: 'Sword_Attack', loop: false },
    },
    // Меч в правой руке (виден в бою). Кость ищется по имени.
    sword: { bone: /hand.*r|right.*hand/i, length: 0.9 },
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
