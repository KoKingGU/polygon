"""Этап 5: запекание процедурных материалов для движка.

- Рельеф → текстура альбедо 4096² на весь участок 1000×1000 м (≈0.25 м на пиксель), UV — плоская
  проекция (такая же у тайлов LOD, поэтому стыков нет). Освещение не запекается — свет в движке живой.
- Всё остальное (наборы камней/растений и их LOD, постройки, ориентиры, детали, пещера, дальний фон)
  → цвет в вершинах `BakedCol` (по углам граней, т.е. без размытия на гранях low-poly).
Свечение (руны, фонари, кристаллы, грибы) не запекается в цвет — экспорт переносит его в emissive.
"""
import os
import bpy
import numpy as np

TERRAIN_RES = 4096
BAKE_COLLECTIONS = ('10_Landmarks', '20_Architecture', '50_Props', 'Kit_Rocks_Source', 'Kit_Cave_Source', 'Kit_LOD_Source')
BAKE_EXTRA = ('Cave_Shell', 'Cave_Stairs', 'Terrain_FarRing_Backdrop')


def _layer_coll(c, lc=None):
    lc = lc or bpy.context.view_layer.layer_collection
    if lc.collection == c: return lc
    for ch in lc.children:
        r = _layer_coll(c, ch)
        if r: return r


def _bake_setup(samples):
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'
    sc.cycles.samples = samples; sc.cycles.use_denoising = False
    sc.render.bake.use_pass_direct = False; sc.render.bake.use_pass_indirect = False
    sc.render.bake.use_pass_color = True
    return sc


def terrain_texture(out_dir):
    """Альбедо рельефа в картинку. UV Terrain_Main — та же плоская проекция, что у тайлов."""
    sc = _bake_setup(4)
    ob = bpy.data.objects['Terrain_Main']; me = ob.data
    uv = me.uv_layers.get('UVMap') or me.uv_layers.new(name='UVMap')
    co = np.zeros(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    lv = np.zeros(len(me.loops), np.int64); me.loops.foreach_get('vertex_index', lv)
    uv.data.foreach_set('uv', np.stack([(co[lv, 0] + 500) / 1000, (co[lv, 1] + 500) / 1000], 1).astype(np.float32).ravel())
    img = bpy.data.images.get('T_Terrain_Albedo') or bpy.data.images.new('T_Terrain_Albedo', TERRAIN_RES, TERRAIN_RES)
    img.colorspace_settings.name = 'sRGB'
    mat = bpy.data.materials['M_Terrain']; nt = mat.node_tree
    tn = nt.nodes.get('BAKE_TARGET') or nt.nodes.new('ShaderNodeTexImage')
    tn.name = 'BAKE_TARGET'; tn.image = img; nt.nodes.active = tn
    for o in bpy.context.selected_objects: o.select_set(False)
    ob.hide_set(False); ob.select_set(True); bpy.context.view_layer.objects.active = ob
    sc.render.bake.margin = 4; sc.render.bake.target = 'IMAGE_TEXTURES'
    bpy.ops.object.bake(type='DIFFUSE', pass_filter={'COLOR'}, use_clear=True, margin=4)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, 'terrain_albedo.png')
    img.filepath_raw = path; img.file_format = 'PNG'; img.save()
    nt.nodes.remove(tn)
    print('  залито пустых пикселей:', fill_texture_holes(path))
    print('terrain albedo baked →', path)
    return path


def fill_texture_holes(path):
    """Пиксели без запекания (вырезы рельефа — ущелье, входы в пещеру) остаются чёрными; при фильтрации
    в движке они «текут» на соседние видимые грани. Заливаем их цветом ближайшего запечённого пикселя."""
    from PIL import Image
    from scipy import ndimage
    im = np.asarray(Image.open(path).convert('RGB')).copy()
    empty = im.max(axis=2) < 4
    if not empty.any(): return 0
    _, (iy, ix) = ndimage.distance_transform_edt(empty, return_indices=True)
    im[empty] = im[iy[empty], ix[empty]]
    Image.fromarray(im).save(path)
    return int(empty.sum())


def vertex_colors():
    sc = _bake_setup(2)
    obs, seen = [], set()
    restore, restore_r = [], []
    for cn in BAKE_COLLECTIONS:
        c = bpy.data.collections.get(cn)
        if not c: continue
        lc = _layer_coll(c)
        if lc and lc.exclude: lc.exclude = False; restore.append(lc)
        if c.hide_render: c.hide_render = False; restore_r.append(c)
        for ob in c.all_objects:
            if ob.type == 'MESH' and ob.data.name not in seen:
                obs.append(ob); seen.add(ob.data.name)
    for c in bpy.data.collections:
        if c.name.startswith('Kit_Veg_'):
            lc = _layer_coll(c)
            if lc and lc.exclude: lc.exclude = False; restore.append(lc)
            if c.hide_render: c.hide_render = False; restore_r.append(c)
            for ob in c.objects:
                if ob.type == 'MESH' and ob.data.name not in seen: obs.append(ob); seen.add(ob.data.name)
    for n in BAKE_EXTRA:
        ob = bpy.data.objects.get(n)
        if ob and ob.data.name not in seen: obs.append(ob); seen.add(ob.data.name)
    obs = [o for o in obs if len(o.data.polygons) and o.data.materials]
    # меш, общий у сотен объектов (скалы, натёки), Blender в цвет вершин не запекает — молча оставляет белым.
    # Запекаем во временную копию и переносим цвет обратно.
    shared = []
    for ob in obs:
        if ob.data.users > 1:
            orig = ob.data; tmp = orig.copy(); tmp.name = orig.name + '__bake'
            ob.data = tmp; shared.append((ob, orig, tmp))
    for ob in obs:
        me = ob.data
        a = me.color_attributes.get('BakedCol') or me.color_attributes.new('BakedCol', 'BYTE_COLOR', 'CORNER')
        me.color_attributes.active_color = a
    restore_v, restore_ov = [], []
    for c in bpy.data.collections:                    # и все родительские коллекции — иначе «not enabled for rendering»
        if c.hide_render: c.hide_render = False; restore_r.append(c)
        if c.hide_viewport: c.hide_viewport = False; restore_v.append(c)   # скрытые в окне — не выделяются, bake их молча пропускает
    for ob in obs:
        if ob.hide_viewport: ob.hide_viewport = False; restore_ov.append(ob)
    bpy.context.view_layer.update()
    sc.render.bake.target = 'VERTEX_COLORS'
    done = 0
    for k in range(0, len(obs), 40):                  # пачками: один вызов bake на 40 объектов
        batch = obs[k:k + 40]
        for o in bpy.context.selected_objects: o.select_set(False)
        for o in batch:
            o.hide_set(False); o.hide_render = False; o.select_set(True)
        bpy.context.view_layer.objects.active = batch[0]
        missed = [o.name for o in batch if not o.select_get()]
        assert not missed, f'не выделяются для запекания: {missed[:5]}'
        bpy.ops.object.bake(type='DIFFUSE', pass_filter={'COLOR'}, use_clear=True)
        done += len(batch)
    for ob, orig, tmp in shared:
        src = tmp.color_attributes['BakedCol']
        c = np.zeros(len(src.data) * 4, np.float32); src.data.foreach_get('color', c)
        dst = orig.color_attributes.get('BakedCol') or orig.color_attributes.new('BakedCol', 'BYTE_COLOR', 'CORNER')
        dst.data.foreach_set('color', c); orig.color_attributes.active_color = dst
        ob.data = orig; bpy.data.meshes.remove(tmp)
    for lc in restore: lc.exclude = True
    for c in restore_r: c.hide_render = True
    for c in restore_v: c.hide_viewport = True
    for o in restore_ov: o.hide_viewport = True
    print('vertex colours baked:', done, 'meshes, из них общих (через копию):', len(shared))
    return done


def build(out_dir, rebake_terrain=False):
    path = os.path.join(out_dir, 'textures', 'terrain_albedo.png')
    if rebake_terrain or not os.path.exists(path):
        path = terrain_texture(os.path.join(out_dir, 'textures'))
    else:
        print('terrain albedo: уже запечена →', path, '(--rebake-terrain чтобы пересчитать)')
    n = vertex_colors()
    return path, n
