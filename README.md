# Polygon

Пустая карта-полигон в браузере: пол в клетку до горизонта, камера из-за плеча (как в Spellbreak) и стартовый персонаж —
паладин (Hawtor Studio, CC BY 4.0) с анимациями Quaternius и мечом, и тренировочный манекен для ударов. Основа, на которую можно добавлять что угодно.

Движок — **Three.js** (лежит в `vendor/`, ~700 КБ). Ничего не надо устанавливать и собирать:
игра открывается сразу и идёт даже на старых ноутбуках.

**Играть:** https://kokinggu.github.io/polygon/

![Полигон](docs/preview.png)

## Управление

- **Клик по игре** — захватить мышь (Esc — отпустить). Без захвата камеру можно крутить, зажав правую кнопку.
- **Мышь** — камера, **колесо** — ближе/дальше.
- **WASD** — бег (работает и на русской раскладке), **Shift** — спринт.
- **C** — присесть / встать (переключатель). Держать Ctrl нельзя: Ctrl+W в браузере закрывает вкладку.
- **Пробел** — кувырок вперёд (в сторону зажатого направления).
- **ЛКМ** (или J) — удар. Кликай дальше — комбо из трёх ударов. На спринте — отдельный удар с разбега.
- **K** — смерть (для проверки), через 3 секунды герой встаёт на старте.
- **F3** — счётчик FPS.

Конец кувырка и ударов можно прервать: бегом (WASD), кувырком или новым ударом. До момента попадания удар не прерывается.
С какого момента можно прерывать — `cancelAt` / `recCancelAt` в `src/config.js`.
Пробел в конце рывка кувырка — второй кувырок подряд (быстрее, сразу с нырка); третьего подряд нет.
Удар или пробел, нажатые чуть раньше времени (до 0,2 с), запоминаются и срабатывают сами (`inputBuffer`).

Подойди к манекену ближе 6 м — герой достаёт меч и встаёт в стойку. По манекену можно бить: он качается и краснеет.
Отойди и постой 3 секунды — герой убирает меч.

Если тормозит — открой с `?quality=low` в конце адреса, если всё летает — `?quality=high`.

## Как устроено

```
index.html              страница игры
data/level.json         КАРТА: пол, точка появления, объекты       ← без движка
src/config.js           НАСТРОЙКИ: камера, скорости, комбо, графика ← без движка
src/core/               ЛОГИКА без движка:
  input.js                клавиатура и мышь → действия
  player_logic.js         бег, спринт, присед, кувырок, комбо, бой, смерть — какую анимацию играть
  collision.js            столкновения (круг игрока и прямоугольники)
src/engine/             ОТРИСОВКА на Three.js:
  world.js                свет, тени, пол, объекты из level.json
  character.js            модель, анимации, меч в руке
  camera_rig.js           камера из-за плеча
src/main.js             игровой цикл: логика → отрисовка
assets/                 модели (.glb); персонаж — assets/characters/ual/
tools/pack_character.py собирает Character.glb из наборов Quaternius
vendor/three/           сам Three.js (r170)
```

## Как добавить объект

Открой `data/level.json` и допиши строку в `objects`. `pos` — точка на полу под центром объекта, размеры в метрах.

```json
{ "id": "wall", "type": "box", "pos": [5, 0, -3], "size": [6, 2, 0.5], "color": "#7a6a55" },
{ "id": "barrel", "type": "cylinder", "pos": [3, 0, 2], "size": [0.8, 1, 0.8], "color": "#6b4a2e" },
{ "id": "tree", "type": "model", "src": "assets/props/tree.glb", "pos": [-4, 0, 3], "scale": 1, "rotY": 45, "collide": [1, 1] }
```

- `type`: `box` (коробка), `cylinder` (цилиндр), `model` (своя модель `.glb` из Blender и т. п.).
- `rotY` — поворот в градусах. `collide: false` — сквозь объект можно пройти;
  для моделей `collide: [ширина, глубина]` — размер препятствия.
- Столб из примера (`pillar`, `pillar-base`) можно удалить.
- Манекен для ударов: `{ "type": "dummy", "pos": [5, 0, -10] }` — сколько угодно.

Камера (расстояние, наклон, сдвиг к плечу, чувствительность мыши), скорости, кувырок, комбо, дистанция боя — в `src/config.js`.
Цвета пола — в `floor`, неба и тумана — в `sky` в `level.json`.

## Персонаж и анимации

**Персонаж:** [Stylized Paladin](https://www.fab.com/listings/a3cea968-df2c-41bb-829a-6c0bfd295392) — Hawtor Studio,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Переведён в glb, текстуры уменьшены, анимации пересчитаны
под его скелет (`tools/paladin`, подробности — `assets/characters/paladin/ATTRIBUTION.txt`).
Запасной персонаж — манекен Quaternius (см. `model` в `src/config.js`).


Модель и анимации — бесплатные наборы Quaternius **Universal Animation Library 1 и 2** (CC0).
Из двух файлов по ~8 МБ собран один `assets/characters/ual/Character.glb` (~1,4 МБ) — только нужные анимации.

Какая анимация что делает — таблица `animations` в `src/config.js` (слева действие, справа имя из файла):

| Действие | Анимация | Когда |
|---|---|---|
| idle | Idle_Loop | стоит |
| lookAround | Idle_FoldArms_Loop | стоит без дела дольше 8 с |
| jog / sprint | Jog_Fwd_Loop / Sprint_Loop | WASD / + Shift |
| crouchIdle / crouchMove | Crouch_Idle_Loop / Crouch_Fwd_Loop | после C |
| roll / roll2 | Roll_RM (root motion) | пробел / второй подряд (×1.3, с нырка) |
| swordIdle | Sword_Idle | враг ближе 6 м |
| attack1 → 2 → 3 | Sword_Regular_A → B → C (root motion) | ЛКМ, комбо |
| attack1Rec / attack2Rec | Sword_Regular_A_Rec / B_Rec (root motion) | возврат в стойку, если не кликнул дальше |
| sprintAttack | Sword_Attack (root motion) | ЛКМ на спринте |
| death | Death01 | K |

В бесплатных версиях нет **Sprint_Enter, Sword_Exit, Idle_LookAround, Death02** — их заменяют похожие
(или просто нет перехода). Логика их уже умеет: если появятся (платная версия), впиши их в `animations`
(строки для sprintEnter и swordExit там закомментированы) и добавь в сборку.

**Root motion.** Анимации, где скелет сам едет вперёд (`*_RM`, лежат в отдельных `UAL*_Standard_RM.glb`),
подключаются с `rootMotion: true`: игра вынимает из них движение корневой кости и двигает героя ровно так же
(с учётом стен). Сейчас так сделаны кувырок и все удары.

**Добавить анимацию:** впиши имя в `assets/characters/ual/animations.txt` и пересобери файл:

```bash
python3 tools/pack_character.py assets/characters/ual/Character.glb UAL1_Standard.glb \
  assets/characters/ual/animations.txt UAL1_Standard.glb UAL1_Standard_RM.glb UAL2_Standard.glb UAL2_Standard_RM.glb
```

(файлы .glb — из архивов Quaternius, папка Unreal-Godot.)

## Если захочешь другой движок

Карта, настройки и логика написаны без Three.js, поэтому переезд — это переписать только `src/engine/` и `src/main.js`:

- `data/level.json` — обычный JSON, читается любым движком (Godot, Unity, Babylon.js, PlayCanvas).
- `assets/*.glb` — стандартный формат, его открывают все движки и Blender.
- `src/config.js` и `src/core/` — на другом JS-движке (Babylon.js, PlayCanvas) берутся как есть;
  для Godot или Unity — переносятся почти строчка в строчку (простая математика без движка).

## Публикация (как в Storangel)

Всё делает GitHub Actions:

- **push в `main`** → проверка (синтаксис JS и `level.json`), выкладка на GitHub Pages, тег `release-N`
  (откат: Actions → Deploy to GitHub Pages → Run workflow → указать тег).
- **Pull Request** → тестовая версия по ссылке `/preview/pr-N/`, ссылка приходит комментарием в PR.
- Номер версии — в левом нижнем углу игры. Старые файлы из кэша браузера не подхватываются (`.github/scripts/stamp_version.py`).

Один раз: **Settings → Pages → Source: GitHub Actions**.

## Запуск на своём компьютере

Нужен любой простой веб-сервер (просто открыть `index.html` двойным кликом нельзя — браузер не даст загрузить модели):

```bash
python3 -m http.server 8000
# открыть http://localhost:8000
```
