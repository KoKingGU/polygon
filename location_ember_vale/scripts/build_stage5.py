"""Этап 5: свет и атмосфера, LOD, запекание. Открывает сцену этапа 4, сохраняет ember_vale_stage5.blend.
Запуск: python build_stage5.py [--no-bake]
"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
SRC = os.path.join(ROOT, 'blender', 'ember_vale_stage4.blend')
DST = os.path.join(ROOT, 'blender', 'ember_vale_stage5.blend')
EXPORT = os.path.join(ROOT, 'export')


def main():
    bpy.ops.wm.open_mainfile(filepath=SRC)
    import s5_atmosphere, s5_lod, s5_bake
    t = time.time(); s5_atmosphere.build(); print('  atmosphere', round(time.time() - t), 's')
    t = time.time(); s5_lod.build(); print('  lod', round(time.time() - t), 's')
    if '--no-bake' not in sys.argv:
        t = time.time(); s5_bake.build(EXPORT, '--rebake-terrain' in sys.argv); print('  bake', round(time.time() - t), 's')
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=DST, compress=True)
    print('saved', DST)


if __name__ == '__main__':
    main()
