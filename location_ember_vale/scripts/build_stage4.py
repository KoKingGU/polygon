"""Этап 4: растительность, детали, материалы поверх сцены этапа 3.
Запуск: python build_stage4.py  -> blender/ember_vale_stage4.blend"""
import os, sys, time
import bpy
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
bpy.ops.wm.open_mainfile(filepath=os.path.join(ROOT, 'blender', 'ember_vale_stage3.blend'))
from s3_common import *
import s4_materials, s4_vegetation, s4_props

t0 = time.time()
mats = M()
s4_materials.build(mats)
s4_vegetation.build(mats)
s4_props.build(mats)
for cn in ('Kit_Rocks_Source', 'Kit_Cave_Source', 'Kit_Vegetation_Source'):
    lc = bpy.context.view_layer.layer_collection.children.get(cn)
    if lc: lc.exclude = True
# сводка: треугольники с учётом инстансов
dg = bpy.context.evaluated_depsgraph_get()
tot = {}; inst = 0
for oi in dg.object_instances:
    ob = oi.object
    if ob.type != 'MESH' or ob.name.endswith('_COL'): continue
    src = oi.instance_object if oi.is_instance else ob
    holder = (oi.parent if oi.is_instance and oi.parent else ob).original
    cn = holder.users_collection[0].name if holder.users_collection else 'other'
    if cn.startswith('Kit_') or cn == '70_Collision': continue
    tot[cn] = tot.get(cn, 0) + sum(len(p.vertices) - 2 for p in ob.data.polygons)
    inst += oi.is_instance
print('triangles incl. instances:', {k: f'{v:,}' for k, v in tot.items()}, 'instances', inst)
out = os.path.join(ROOT, 'blender', 'ember_vale_stage4.blend')
bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
print(f'saved {out} in {time.time() - t0:.0f}s')
