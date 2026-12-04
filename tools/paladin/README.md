# Сборка Paladin.glb из FBX

`build.html` переводит `Stylized_Paladin.fbx` (скелет Rigify) в `assets/characters/paladin/Paladin.glb`:

1. запекает модель в позе покоя, в метрах (рост 1,8 м), один скелет из 75 костей `DEF-*` + `root`;
2. склеивает 30 деталей в 5 мешей (по материалу) и одинаковые вершины;
3. пересчитывает все анимации из `assets/characters/ual/Character.glb` (Quaternius UAL) под скелет паладина —
   таблица костей `MAP`, поправка A-позы → T-позы (`A`), root motion через кость `root`;
4. сохраняет glb с теми же именами анимаций, что у манекена, — `config.js` их не меняет.

Запуск (нужны Chrome и Python):

```
папка/
  build.html            ← этот файл
  in.fbx                ← Stylized_Paladin.fbx
  src.glb               ← assets/characters/ual/Character.glb
  Textures/             ← уменьшенные текстуры (броня 2048, тело и волосы 1024, глаза 256;
                          прозрачность волос вписана в Hair_Color.png)
  three/                ← three.module.min.js и addons (FBXLoader, GLTFLoader, GLTFExporter, BufferGeometryUtils)
python3 -m http.server 8790   и открыть http://localhost:8790/build.html — результат в window.out (base64)
```

Потом `tools/pack_character.py` выкидывает неподвижные дорожки анимаций.
