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
```

Зависимости: `numpy`, `scipy`, `scikit-image`, `Pillow`, `bpy` (pip-пакет Blender 5.3).

## Координаты

Blender: X — восток, Y — север, Z — вверх, 1 единица = 1 м. В glTF/Three.js север станет −Z (как «вперёд» в игре).
Персонаж: рост 1.8 м, радиус 0.35 м, шаг 0.45 м, бег 4.5 м/с (из `src/config.js`).
