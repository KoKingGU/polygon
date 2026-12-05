# Долина Тлеющего Света — новая стартовая локация

Новая локация, сделанная с нуля по концептам: Пещера Тихой Реки (старт) → Ущелье Лестниц → Арка Рассвета →
долина (луга, хутор, река с водопадом, озеро, багряная роща, меса с Аркой Звёздной Чаши) → Перевальные ворота.
Старые файлы игры (`src/`, `assets/`, `data/level.json`) не изменялись.

## Папки

| Папка | Что внутри |
|---|---|
| `plan/` | схема зон, план и разрез пещеры, концепты |
| `scripts/` | генераторы (весь мир строится кодом, данные раскладки — в `layout.py`) |
| `data/` | промежуточные данные: карта высот, сетка пещеры (`*.npz`) |
| `blender/` | сцена Blender текущего этапа |
| `renders/stageN/` | рендеры для проверки этапа |
| `reports/` | отчёты автопроверок |

## Как пересобрать (Blender 5.x как модуль `bpy` или `blender -b -P`)

```
cd scripts
python terrain.py        # карта высот, тропы, реки  -> data/terrain_stage2.npz
python cave.py           # пещера (SDF + marching cubes), стыковка с рельефом -> data/cave_stage2.npz
python build_blend.py    # сцена -> blender/ember_vale_stage2.blend
python checks.py ../blender/ember_vale_stage2.blend ../reports/stage2_checks.md
python render_views.py ../blender/ember_vale_stage2.blend ../renders/stage2   # вид сверху + кадры
# этап 3 — крупные объекты и ориентиры поверх сцены этапа 2
python build_stage3.py   # скалы (s3_rocks), постройки (s3_architecture), ориентиры (s3_landmarks), пещера (s3_cave)
python checks_s3.py ../blender/ember_vale_stage3.blend ../reports/stage3_checks.md
python render_views.py ../blender/ember_vale_stage3.blend ../renders/stage3
# этап 4 — растительность, детали, материалы поверх сцены этапа 3
python build_stage4.py   # материалы (s4_materials), растения (s4_vegetation), детали и тайники (s4_props)
python checks_s4.py ../blender/ember_vale_stage4.blend ../reports/stage4_checks.md
python render_views.py ../blender/ember_vale_stage4.blend ../renders/stage4
# этап 5 — свет и атмосфера, LOD, запекание, экспорт для Three.js
python build_stage5.py   # небо/солнце/туман (s5_atmosphere), тайлы и LOD (s5_lod), запекание (s5_bake; --rebake-terrain)
python export_stage5.py  # -> export/ (GLB, экземпляры, высоты, небо, ember_vale_level.json)
python checks_s5.py      # -> reports/stage5_checks.md
python render_views.py ../blender/ember_vale_stage5.blend ../renders/stage5
python render_views.py --dump-shots ../viewer/shots.json
# проверка экспорта в браузере (из корня репозитория):
#   python3 -m http.server 8123  →  http://localhost:8123/location_ember_vale/viewer/index.html
#   node location_ember_vale/scripts/viewer_shots.mjs   # скриншоты -> renders/stage5_threejs/
```

### Параметры этапа 3
- Высота Арки Звёздной Чаши — `LANDMARK_ARCH[2]` в `layout.py` (сейчас 38 м); опоры, свод и парящая Чаша пересчитываются от неё.
- Скалы и натёки — инстансы небольшого набора (`Kit_Rocks_Source`, `Kit_Cave_Source`), у каждого типа своя выпуклая коллизия.
- Парящие объекты помечены суффиксом `_Float` (свойство `float_anim` — подсказка движку для анимации).

Зависимости: `numpy`, `scipy`, `scikit-image`, `Pillow`, `bpy` (pip-пакет Blender 5.3).

### Этап 5: что отдаётся движку (`export/`)
Координаты Three.js: X — восток, Y — вверх, −Z — север. Описание всех файлов — в начале `scripts/export_stage5.py`.

| Файл | Что | Как использовать |
|---|---|---|
| `ember_vale_level.json` | солнце, небо, туман, фонари, маркеры, тайлы, наборы, правила LOD | точка входа |
| `ember_vale_terrain.glb` | 100 тайлов 100×100 м: `Terrain_Tii_jj_LOD0/1/2`, юбки по краям | `THREE.LOD` на тайл, дистанции `terrain.lod_distances` |
| `ember_vale_static.glb` | ориентиры, постройки, детали, вода, дальний фон | как есть; вода — `material.userData.engine_hint = 'water'` |
| `ember_vale_cave.glb` | оболочка пещеры, ступени, подземная река | как есть |
| `ember_vale_kits.glb` | меши наборов и их LOD1/LOD2 в начале координат | геометрия для `InstancedMesh` |
| `ember_vale_instances.bin` | 10 float32 на экземпляр: позиция, кватернион, масштаб; по клеткам 64 м | раскладка по `instances.kits[]` |
| `ember_vale_collision.glb` | коробки и выпуклые оболочки `*_COL`; `extras.walkable` | физика |
| `ember_vale_heights.bin` | высоты 501×501, шаг 2 м | земля под ногами без рейкастов |
| `sky_equirect.jpg` | небо | `scene.background` |

- Цвет всех объектов, кроме рельефа, запечён в вершины (`COLOR_0`), а рельефа — в текстуру 4096² (`terrain_albedo`, плоская проекция).
  Материалы с одинаковыми свойствами слиты, поэтому у набора на каждый уровень LOD приходится один вызов отрисовки.
- Туман: `f = max · (1 − e^(−d/distance)) · e^(−max(y − height0, 0)/height_falloff)`. Формула та же, что в рендере Blender;
  в `viewer/viewer.js` показано, как подменить `ShaderChunk.fog_*`.
- Трава и цветы видны только в радиусе 60 м; деревья: LOD0 до 70 м, LOD1 до 240 м, дальше LOD2; камни: 90/320 м
  (`instances.rules`). Точечных фонарей 38, одновременно светят 8 ближайших.
- `viewer/` — отдельная страница проверки экспорта (не часть игры), использует Three.js из `vendor/`.

## Координаты

Blender: X — восток, Y — север, Z — вверх, 1 единица = 1 м. В glTF/Three.js север станет −Z (как «вперёд» в игре).
Персонаж: рост 1.8 м, радиус 0.35 м, шаг 0.45 м, бег 4.5 м/с (из `src/config.js`).

### Этап 4: как устроены растения и материалы
- Растения — облака точек `Veg_*` (коллекция `40_Vegetation`) с атрибутами `inst` (номер варианта), `rot`, `scl`
  и модификатором Geometry Nodes `GN_Scatter_<вид>`, который ставит инстансы из `Kit_Veg_<вид>`. В движке это
  прямо ложится в `InstancedMesh` (по одному на вариант).
- Рельеф: атрибуты вершин `Col` (цвет почвы зоны, линейный) и `Mask` (R — тропа, G — скала, B — песок/ил, A — снег);
  шейдер смешивает слои шумом в мировых координатах — без UV и без растяжения на обрывах.
- Коллизии стволов — одна сетка `Veg_TreeTrunks_COL`; проходимые детали (брод, причал) помечены свойством `walkable`.
