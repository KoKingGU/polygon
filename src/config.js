// Все настройки игры в одном месте. Здесь только числа — без кода движка,
// поэтому этот файл переносится в любой другой движок как есть.

export const CONFIG = {
  // Камера из-за плеча, как в Spellbreak: мышь крутит камеру, колесо — ближе/дальше.
  camera: {
    distance: 3.2,      // расстояние от камеры до точки за плечом, м
    minDistance: 3,
    maxDistance: 5.5,
    pitchDeg: 14,       // начальный наклон вниз от горизонта
    minPitchDeg: -20,   // насколько можно смотреть вверх
    maxPitchDeg: 60,    // и вниз
    lookHeight: 1.5,    // высота точки, на которую смотрим (плечи), м
    shoulder: 0,     // сдвиг вправо: герой чуть левее центра экрана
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
    stepHeight: 0.45,   // на что можно шагнуть (камень, ступенька), м; выше — препятствие
    stepUpSpeed: 4,     // как быстро поднимается на ступеньку, м/с
    gravity: 20,        // как быстро опускается со ступеньки вниз, м/с²
    jogSpeed: 4.5,      // WASD
    sprintSpeed: 7.5,   // WASD + Shift
    crouchSpeed: 1.8,   // присев (C — переключатель)
    acceleration: 30,
    turnSpeed: 12,
    startFacingDeg: 180, // 180 — спиной к камере
    lookAroundAfter: 8,  // через сколько секунд без дела сменить позу (lookAround), с
    respawnAfter: 3,     // через сколько секунд после смерти встать на старте, с

    // Кувырок (пробел). Анимация Roll_RM с root motion: скелет сам едет вперёд (~5 м),
    // и герой движется ровно так же. scale — во сколько раз дальше/ближе (1 — как в анимации).
    // from / to / distance — только для анимации без root motion (на месте): тогда движение
    // добавляет игра, плавно, в доле анимации [from, to], на distance метров.
    // cancelAt — с какой доли анимации кувырок можно прервать (бег, удар): герой уже не едет, а встаёт.
    // chain — второй кувырок подряд (пробел в конце рывка первого): тот же кувырок, но speed раз
    // быстрее и сразу с нырка (startAt — с какой доли анимации, пропуская присед перед прыжком).
    // Третьего подряд нет: следующий — только когда второй закончится.
    roll: { scale: 1, cancelAt: 0.63, chain: { speed: 1.3, startAt: 0.2 }, from: 0.12, to: 0.68, distance: 4.5 },
    // Запоминание нажатий: удар или кувырок, нажатые до 0.2 с раньше, чем их можно сделать,
    // срабатывают сами, как только станет можно.
    inputBuffer: 0.2,

    // Бой: враг ближе combatRange — достаём меч; после боя (врага нет рядом
    // и не бьём combatCooldown секунд) — убираем, когда герой остановится.
    combatRange: 6,
    combatCooldown: 3,
    // Удар: попадание в момент hitAt (доля анимации), дальность и ширина сектора.
    hitRange: 1.8,
    hitAngleDeg: 70,

    // Комбо на ЛКМ: удары по очереди, пока кликаешь. Для каждого удара:
    //   anim — замах (имя из animations ниже), rec — возврат в стойку, если дальше не кликнули;
    //   next — с какой доли замаха клик уже засчитывается в следующий удар;
    //   hitAt — момент попадания (доля замаха);
    //   speed — скорость анимации удара (1 — как в файле, 1.3 — на 30% быстрее; движение тоже быстрее);
    //   step — дополнительный шаг вперёд поверх анимации [от, до (доли замаха), метры];
    //   lunge — рывок [от, до (доли замаха), скорость м/с] — только для анимаций без root motion
    //   (у *_RM герой движется ровно как скелет в анимации).
    // attackScale — во сколько раз дальше/ближе движение в ударах с root motion (1 — как в анимации).
    // Окна отмены — с какой доли анимации удар можно прервать бегом (WASD), кувырком или новым ударом.
    // До попадания (hitAt) удар не прерывается никогда:
    //   cancelAt — для самого удара (у C и удара на бегу длинный хвост после взмаха);
    //   recCancelAt — для возврата в стойку (клик во время возврата и так сразу даёт следующий удар).
    combo: [
      { anim: 'attack1', rec: 'attack1Rec', next: 0.3, lunge: [0.0, 0.8, 2.5], hitAt: 0.9, recCancelAt: 0.3 },
      { anim: 'attack2', rec: 'attack2Rec', next: 0.3, lunge: [0.0, 0.8, 2.5], hitAt: 0.9, recCancelAt: 0.4, step: [0.05, 0.8, 0.45] },
      { anim: 'attack3', next: 2, lunge: [0.05, 0.3, 4], hitAt: 0.33, cancelAt: 0.5, speed: 1.3 },
    ],
    attackScale: 1,
    // Мягкое наведение, как в Kingdoms of Amalur: при ударе герой сам разворачивается к ближайшему
    // врагу в направлении WASD (или камеры, если WASD не зажат) и подтягивается к нему.
    //   range — дальше скольких метров враг не учитывается;
    //   angleDeg — насколько враг может быть в стороне от направления (градусы в каждую сторону);
    //   idealDist — на каком расстоянии от центра врага герой стоит в момент попадания, м;
    //   maxPull — сильнее скольких метров не подтягивать; turnSpeed — как быстро доворачиваться.
    targeting: { range: 6, angleDeg: 270, idealDist: 1.2, maxPull: 0.7, turnSpeed: 18 },
    // Удар на бегу (ЛКМ во время спринта) — отдельная анимация.
    sprintAttack: { anim: 'sprintAttack', lunge: [0.0, 0.3, 6], hitAt: 0.27, cancelAt: 0.57 },

    // Какие анимации из файла модели что играют. Слева — что делает герой, справа — имя в файле.
    // loop: false — проиграть один раз. Файл собирается tools/pack_character.py
    // по списку assets/characters/ual/animations.txt.
    animations: {
      idle:         { clip: 'Idle_Loop' },
      lookAround:   { clip: 'Idle_FoldArms_Loop' },       // долго стоит без дела — скрестил руки
      jog:          { clip: 'Jog_Fwd_Loop', speed: 5.9 }, // speed — с какой скоростью ноги идут по земле в анимации, м/с
      sprint:       { clip: 'Sprint_Loop', speed: 9.0 },
      crouchIdle:   { clip: 'Crouch_Idle_Loop' },
      crouchMove:   { clip: 'Crouch_Fwd_Loop', speed: 1.0 },
      roll:         { clip: 'Roll_RM', loop: false, rootMotion: true },
      roll2:        { clip: 'Roll_RM', loop: false, rootMotion: true }, // второй кувырок подряд
      death:        { clip: 'Death01', loop: false },
      swordIdle:    { clip: 'Sword_Idle' },
      attack1:      { clip: 'Sword_Regular_A_RM', loop: false, rootMotion: true },
      attack1Rec:   { clip: 'Sword_Regular_A_Rec_RM', loop: false, rootMotion: true },
      attack2:      { clip: 'Sword_Regular_B_RM', loop: false, rootMotion: true },
      attack2Rec:   { clip: 'Sword_Regular_B_Rec_RM', loop: false, rootMotion: true },
      attack3:      { clip: 'Sword_Regular_C_RM', loop: false, rootMotion: true },
      sprintAttack: { clip: 'Sword_Attack_RM', loop: false, rootMotion: true },
      // В бесплатных наборах нет: Sprint_Enter, Sword_Exit, Idle_LookAround, Death02.
      // Если добавишь (платная версия) — впиши сюда, логика их уже умеет:
      // sprintEnter: { clip: 'Sprint_Enter', loop: false },
      // swordExit:   { clip: 'Sword_Exit', loop: false },
    },
    // Меч в правой руке (виден в бою). Кость ищется по имени.
    rootBone: 'root', // кость, которая едет в анимациях с root motion
    // Модель меча — src/engine/sword.js (изогнутый клинок); length — только для простого запасного меча.
    // trail — след за клинком: виден от before с до попадания до after с после; life — как быстро тает, с.
    // sparks — сколько искр при попадании.
    sword: {
      bone: /^hand_r$/, length: 0.9, offset: [0, 0, 0], rotationDeg: [0, 0, 0],
      trail: { before: 0.2, after: 0.06, life: 0.2, color: '#6ff0de', opacity: 0.9 },
      sparks: 18,
    },
  },

  // Солнце: откуда светит (направление НА солнце) и тени.
  // Звуки. volume — общая громкость (0 — без звука, 1 — громко). Файлы делает tools/sword/sounds.py.
  // Звук включается после первого клика или клавиши (так требует браузер).
  audio: {
    volume: 0.7,
    sounds: {
      swing1: 'assets/sounds/sword/swing1.wav',   // свист: 1-й удар комбо
      swing2: 'assets/sounds/sword/swing2.wav',   // 2-й
      swing3: 'assets/sounds/sword/swing3.wav',   // 3-й и удар на бегу
      hit: 'assets/sounds/sword/hit.wav',         // клинок попал по манекену
      draw: 'assets/sounds/sword/draw.wav',       // достал меч
      sheathe: 'assets/sounds/sword/sheathe.wav', // убрал меч
    },
  },

  sun: {
    direction: [0.696, 0.707, -0.123],
    shadows: true,
    shadowArea: 40,     // половина стороны квадрата с тенями вокруг игрока, м
  },

  // Графика. Для слабого ноутбука: pixelRatio 1 и без сглаживания.
  // Можно переопределить в адресе: ?quality=high или ?quality=low
  // bloom — свечение вокруг ярких мест. Включено только на high (?quality=high): на ноутбуке автора
  // оно роняло FPS с 60 до 30–40. Без свечения кадр рисуется напрямую, быстрее.
  graphics: {
    low:  { pixelRatio: 0.75, antialias: false, shadowMap: 512, bloom: false },
    normal: { pixelRatio: 1, antialias: false, shadowMap: 4096, bloom: true },
    high: { pixelRatio: 2, antialias: true, shadowMap: 4096, bloom: true },
    // strength — сила свечения, radius — насколько широко расплывается,
    // threshold — с какой яркости начинает светиться (меньше — светится больше мест);
    // resolution — в каком разрешении считать свечение (0.25 — четверть экрана, быстрее; 0.5 — половина).
    bloom: { strength: 0.5, radius: 0.6, threshold: 0.8, resolution: 0.35 },
    // цветокоррекция (как в фэнтези-играх): насыщенность, контраст, тёплые света/холодные тени, затемнение краёв.
    // На low выключена. Чтобы убрать совсем — grade: null.
    grade: { saturation: 1.16, contrast: 1.06, warmth: 0.035, vignette: 0.3 },
  },
};
