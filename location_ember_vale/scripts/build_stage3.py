"""Этап 3: крупные объекты и ориентиры поверх сцены этапа 2.
Запуск: python build_stage3.py  -> blender/ember_vale_stage3.blend"""
import os, sys, time
import bpy
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
bpy.ops.wm.open_mainfile(filepath=os.path.join(ROOT, 'blender', 'ember_vale_stage2.blend'))
from s3_common import *
import s3_rocks, s3_architecture, s3_landmarks, s3_cave
import layout as L

t0 = time.time()
# черновые заглушки этапа 2 заменяются детальными объектами
remove_objects(['LM_StarBowlArch', 'Hamlet_', 'Bridge_Deck', 'Gate_'])
for m in list(bpy.data.meshes):
    if m.users == 0: bpy.data.meshes.remove(m)
mats = M()
s3_rocks.build(mats)
s3_architecture.build(mats)
s3_landmarks.build(mats)
s3_cave.build(mats, s3_rocks.KIT)
# источники наборов — вне сцены рендера, но в файле (для инстансов/экспорта)
for cn in ('Kit_Rocks_Source', 'Kit_Cave_Source'):
    c = bpy.data.collections.get(cn)
    if c:
        c.hide_render = True; c.hide_viewport = True
        lc = bpy.context.view_layer.layer_collection.children.get(cn)
        if lc: lc.exclude = True
mk = bpy.data.objects.get('Exit_PassGate')
if mk: mk.location = (*L.GATE_STRUCT, h1(*L.GATE_STRUCT))
tris = {}
for ob in bpy.context.scene.objects:
    if ob.type == 'MESH' and not ob.name.endswith('_COL') and not ob.hide_render:
        cn = ob.users_collection[0].name
        tris[cn] = tris.get(cn, 0) + poly_tris(ob)
print('triangles by collection:', tris)
out = os.path.join(ROOT, 'blender', 'ember_vale_stage3.blend')
bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
print(f'saved {out} in {time.time() - t0:.0f}s')
