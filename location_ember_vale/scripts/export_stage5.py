"""Этап 5: экспорт Ember Vale для Three.js (glTF 2.0 / GLB + бинарные таблицы + JSON).

Запуск: python export_stage5.py [blend] [папка]   (по умолчанию blender/ember_vale_stage5.blend → export/)

Что получается (координаты Three.js: X — восток, Y — вверх, −Z — север; 1 = 1 м):
  ember_vale_terrain.glb    тайлы рельефа 100×100 м, у каждого LOD0/LOD1/LOD2 (имена Terrain_Tii_jj_LODk),
                            один материал с запечённой текстурой альбедо (UV — плоская проекция)
  ember_vale_static.glb     ориентиры, постройки, детали, вода, дальний фон (цвет в вершинах COLOR_0)
  ember_vale_cave.glb       оболочка пещеры и ступени
  ember_vale_kits.glb       исходные меши наборов (камни, натёки, растения) и их LOD1/LOD2, в начале координат
  ember_vale_collision.glb  простые коллизии (коробки/выпуклые оболочки), без материалов; extras.walkable
  ember_vale_instances.bin  расстановка наборов: на экземпляр 10 float32 — позиция xyz, кватернион xyzw, масштаб xyz;
                            внутри набора отсортировано по клеткам 64×64 м (таблица клеток — в JSON)
  ember_vale_heights.bin    высоты рельефа 501×501 float32 (шаг 2 м) — земля под ногами без рейкастов
  sky_equirect.jpg          небо для фона (то же, что в рендерах)
  ember_vale_level.json     всё остальное: солнце, небо, туман, свет фонарей, маркеры, LOD-дистанции, бюджеты
"""
import os, sys, json, math, time, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import bpy
from mathutils import Matrix, Vector

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
CHUNK = 64.0
B2T = Matrix.Rotation(-math.pi / 2, 4, 'X')        # Blender (Z вверх) → Three.js (Y вверх)
T2B = B2T.inverted()

# категории наборов → дальности LOD (м) и дальность отсечения; трава — только около игрока
LOD_RULES = {
    'tree':  {'lod': [70, 240], 'cull': 1400, 'shadow': True},
    'rock':  {'lod': [90, 320], 'cull': 1400, 'shadow': True},
    'bush':  {'lod': [45, 140], 'cull': 260, 'shadow': True},
    'log':   {'lod': [50], 'cull': 200, 'shadow': True},
    'cave':  {'lod': [45], 'cull': 160, 'shadow': False},
    'small': {'lod': [], 'cull': 90, 'shadow': False},
    'grass': {'lod': [], 'cull': 60, 'shadow': False, 'fade': 12},
}


def category(kit):
    k = kit.replace('KIT_', '')
    if k.startswith('Tree'): return 'tree'
    if k.startswith('Rock'): return 'rock'
    if k.startswith('Bush'): return 'bush'
    if k.startswith('Log'): return 'log'
    if k.startswith('Cave'): return 'cave'
    if k.startswith(('Grass', 'Flower')): return 'grass'
    return 'small'


def v3(p):
    """Точка Blender → Three.js."""
    return [round(float(p[0]), 3), round(float(p[2]), 3), round(float(-p[1]), 3)]


def hexcol(c):
    return '#%02x%02x%02x' % tuple(int(round(max(0, min(1, x)) * 255)) for x in c)


def lin2srgb(c):
    return tuple(12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055 for x in c)


# ---------------------------------------------------------------- подготовка
def include_all():
    def rec(lc):
        lc.exclude = False
        for ch in lc.children: rec(ch)
    rec(bpy.context.view_layer.layer_collection)
    for c in bpy.data.collections: c.hide_viewport = False
    for ob in bpy.data.objects:
        try: ob.hide_set(False)
        except RuntimeError: pass
        ob.hide_viewport = False


def find_input_value(sock, default):
    if not sock.is_linked: return sock.default_value
    n = sock.links[0].from_node
    if n.bl_idname == 'ShaderNodeRGB': return n.outputs[0].default_value
    if n.bl_idname == 'ShaderNodeValue': return n.outputs[0].default_value
    return default


def emission_of(mat):
    """(цвет, сила) свечения исходного процедурного материала или None."""
    if not mat or not mat.use_nodes: return None
    best = None
    for n in mat.node_tree.nodes:
        if n.bl_idname == 'ShaderNodeEmission':
            c = find_input_value(n.inputs['Color'], (1, 1, 1, 1)); s = find_input_value(n.inputs['Strength'], 1.0)
        elif n.bl_idname == 'ShaderNodeBsdfPrincipled':
            c = find_input_value(n.inputs['Emission Color'], (0, 0, 0, 1)); s = find_input_value(n.inputs['Emission Strength'], 0.0)
        else: continue
        if s > 0.01 and max(c[:3]) > 0.01 and (best is None or s > best[1]): best = (tuple(c[:3]), float(s))
    return best


def surface_of(mat):
    rough, metal = 0.85, 0.0
    if mat and mat.use_nodes:
        for n in mat.node_tree.nodes:
            if n.bl_idname == 'ShaderNodeBsdfPrincipled':
                rough = float(find_input_value(n.inputs['Roughness'], 0.8)); metal = float(find_input_value(n.inputs['Metallic'], 0.0))
                if isinstance(rough, float) and rough > 1: rough = 0.8
                break
    return min(max(rough, 0.05), 1.0), min(max(metal, 0.0), 1.0)


_EXPORT_MATS = {}


def export_material(src, kind='baked'):
    """Цвет уже в вершинах, поэтому материалы с одинаковыми свойствами (шероховатость, металл, свечение)
    сливаются в один — у набора остаётся 1 примитив = 1 вызов отрисовки на уровень LOD."""
    if kind == 'baked':
        rough, metal = surface_of(src); em = emission_of(src) if src else None
        key = ('baked', round(rough, 1), round(metal, 1),
               tuple(round(x, 2) for x in em[0]) + (round(min(em[1], 12.0), 1),) if em else None)
        name = 'M_Baked_R%02d' % round(rough * 10) + ('_Metal' if metal > 0.5 else '') + (('_Glow_' + src.name[2:]) if em else '')
    else:
        key = (src.name if src else 'None', kind); name = f'{src.name if src else "Default"}_{kind}'
    if key in _EXPORT_MATS: return _EXPORT_MATS[key]
    m = bpy.data.materials.new(name)
    m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial'); bs = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(bs.outputs[0], out.inputs[0])
    rough, metal = surface_of(src)
    if kind == 'baked': rough, metal = round(rough, 1), (1.0 if metal > 0.5 else 0.0)
    bs.inputs['Roughness'].default_value = rough; bs.inputs['Metallic'].default_value = metal
    if kind == 'baked':
        ca = nt.nodes.new('ShaderNodeVertexColor'); ca.layer_name = 'BakedCol'
        nt.links.new(ca.outputs['Color'], bs.inputs['Base Color'])
    elif kind == 'water':
        bs.inputs['Base Color'].default_value = (0.05, 0.32, 0.42, 1); bs.inputs['Roughness'].default_value = 0.08
        bs.inputs['Alpha'].default_value = 0.78; m.surface_render_method = 'BLENDED'
        m['engine_hint'] = 'water'
    elif kind == 'waterfall':
        bs.inputs['Base Color'].default_value = (0.75, 0.9, 0.95, 1); bs.inputs['Roughness'].default_value = 0.3
        bs.inputs['Alpha'].default_value = 0.85; m.surface_render_method = 'BLENDED'
        m['engine_hint'] = 'waterfall'
    elif kind == 'terrain':
        img = bpy.data.images.get('T_Terrain_Albedo')
        path = os.path.join(ROOT, 'export', 'textures', 'terrain_albedo.png')
        if img is None or not img.has_data: img = bpy.data.images.load(path, check_existing=True); img.name = 'T_Terrain_Albedo'
        tx = nt.nodes.new('ShaderNodeTexImage'); tx.image = img
        uv = nt.nodes.new('ShaderNodeUVMap'); uv.uv_map = 'UVMap'
        nt.links.new(uv.outputs[0], tx.inputs[0]); nt.links.new(tx.outputs['Color'], bs.inputs['Base Color'])
        bs.inputs['Roughness'].default_value = 0.95
        m['engine_hint'] = 'terrain'
    em = emission_of(src) if src else None
    if em:
        bs.inputs['Emission Color'].default_value = (*em[0], 1); bs.inputs['Emission Strength'].default_value = min(em[1], 12.0)
    _EXPORT_MATS[key] = m
    return m


def swap_materials(obs, kind_fn):
    seen = set()
    for ob in obs:
        me = ob.data
        if me.name in seen: continue
        seen.add(me.name)
        for i, m in enumerate(me.materials):
            me.materials[i] = export_material(m, kind_fn(ob, m))
        # слоты с одинаковым материалом — в один (иначе экспорт оставит лишние примитивы)
        first = {}
        remap = []
        for i, m in enumerate(me.materials):
            first.setdefault(m.name, i); remap.append(first[m.name])
        if len(first) < len(me.materials):
            mi = np.zeros(len(me.polygons), np.int32); me.polygons.foreach_get('material_index', mi)
            mi = np.array(remap, np.int32)[mi]
            keep = sorted(set(first.values())); new_idx = {o: k for k, o in enumerate(keep)}
            me.polygons.foreach_set('material_index', np.array([new_idx[x] for x in mi], np.int32))
            mats = [me.materials[i] for i in keep]
            me.materials.clear()
            for m in mats: me.materials.append(m)


def gltf(path, obs, materials=True, extras=True):
    for o in bpy.context.selected_objects: o.select_set(False)
    for o in obs: o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', use_selection=True, export_apply=True,
                              export_yup=True, export_extras=extras, export_cameras=False, export_lights=False,
                              export_animations=False, export_materials='EXPORT' if materials else 'NONE',
                              export_vertex_color='MATERIAL', export_image_format='JPEG', export_jpeg_quality=88,
                              export_normals=True, export_tangents=False, export_attributes=False)
    print('  →', os.path.basename(path), len(obs), 'objects', round(os.path.getsize(path) / 1e6, 2), 'MB')
    return os.path.getsize(path)


def tris(me):
    lt = np.zeros(len(me.polygons), np.int32); me.polygons.foreach_get('loop_total', lt)
    return int((lt - 2).sum())


# ---------------------------------------------------------------- части
def export_terrain(out):
    import s5_bake
    n = s5_bake.fill_texture_holes(os.path.join(ROOT, 'export', 'textures', 'terrain_albedo.png'))
    if n: print('  terrain albedo: залито пустых пикселей', n)
    img = bpy.data.images.get('T_Terrain_Albedo')
    if img: img.reload()
    obs = [o for o in bpy.data.collections['00_Terrain_Tiles'].objects]
    m = export_material(bpy.data.materials['M_Terrain'], 'terrain')
    seen = set()
    for o in obs:
        o.data.materials[0] = m
        for nm in ('Col', 'Mask'):                       # маски не нужны движку — уже в текстуре
            a = o.data.color_attributes.get(nm)
            if a: o.data.color_attributes.remove(a)
    size = gltf(os.path.join(out, 'ember_vale_terrain.glb'), obs)
    tiles = {}
    for o in obs:
        ti, tj = o['tile']; e = tiles.setdefault(f'{ti:02d}_{tj:02d}', {'lods': {}})
        x0, y0 = -500 + tj * 100, -500 + ti * 100
        e['center'] = [x0 + 50, -(y0 + 50)]                       # Three.js x, z
        e['lods'][int(o['lod'])] = {'name': o.name, 'triangles': tris(o.data)}
    return size, tiles


STATIC_COLLS = ('10_Landmarks', '20_Architecture', '50_Props', '60_Water')


def export_static(out):
    obs = [o for cn in STATIC_COLLS for o in bpy.data.collections[cn].all_objects if o.type == 'MESH' and len(o.data.polygons)]
    obs.append(bpy.data.objects['Terrain_FarRing_Backdrop'])
    obs = [o for o in obs if o.name != 'Water_CaveRiver']

    def kind(ob, m):
        if ob.name.startswith('Water_Waterfall'): return 'waterfall'
        if ob.name.startswith('Water_'): return 'water'
        return 'baked'
    swap_materials(obs, kind)
    for o in obs:
        if o.name.endswith('_Float'): o['float'] = True       # парящие — движок может их покачивать
    return gltf(os.path.join(out, 'ember_vale_static.glb'), obs), obs


def export_cave(out):
    obs = [bpy.data.objects[n] for n in ('Cave_Shell', 'Cave_Stairs', 'Water_CaveRiver')]
    swap_materials(obs, lambda ob, m: 'water' if ob.name.startswith('Water_') else 'baked')
    return gltf(os.path.join(out, 'ember_vale_cave.glb'), obs), obs


def kit_objects():
    kits = []
    for c in bpy.data.collections:
        if c.name.startswith('Kit_Veg_') or c.name in ('Kit_Rocks_Source', 'Kit_Cave_Source', 'Kit_LOD_Source'):
            kits += [o for o in c.objects if o.type == 'MESH']
    return kits


def export_kits(out):
    kits = kit_objects()
    swap_materials(kits, lambda ob, m: 'baked')
    saved = {}
    for o in kits:
        saved[o.name] = o.matrix_world.copy(); o.parent = None; o.matrix_world = Matrix.Identity(4)
    size = gltf(os.path.join(out, 'ember_vale_kits.glb'), kits)
    for o in kits: o.matrix_world = saved[o.name]
    return size, kits


def collect_instances():
    """{имя набора: [матрица Blender, ...]} — из Geometry Nodes растительности, камней и натёков."""
    kit_by_mesh = {}
    for c in bpy.data.collections:
        if c.name in ('Kit_Rocks_Source', 'Kit_Cave_Source') or c.name.startswith('Kit_Veg_'):
            for o in c.objects:
                if o.type == 'MESH': kit_by_mesh[o.data.name] = o.name
    inst = {}
    # реальные объекты, делящие меш с набором (скалы, натёки)
    for cn in ('30_Rocks', '01_Cave'):
        for o in bpy.data.collections[cn].objects:
            if o.type == 'MESH' and o.data.name in kit_by_mesh and o.name not in ('Cave_Shell', 'Cave_Stairs'):
                inst.setdefault(kit_by_mesh[o.data.name], []).append(o.matrix_world.copy())
    # экземпляры Geometry Nodes
    dg = bpy.context.evaluated_depsgraph_get()
    veg = {o.name for o in bpy.data.collections['40_Vegetation'].objects}
    for di in dg.object_instances:
        if not di.is_instance or di.parent is None: continue
        if di.parent.original.name not in veg: continue
        nm = di.object.original.name
        inst.setdefault(nm, []).append(di.matrix_world.copy())
    return inst


def export_instances(out):
    inst = collect_instances()
    lods = {}
    for o in bpy.data.collections['Kit_LOD_Source'].objects:
        lods.setdefault(o['kit_source'], {})[int(o['lod'])] = o.name
    table, blobs, off = [], [], 0
    for kit in sorted(inst):
        M = inst[kit]
        rows = []
        for mw in M:
            m3 = B2T @ mw @ T2B
            loc, q, s = m3.decompose()
            rows.append((loc.x, loc.y, loc.z, q.x, q.y, q.z, q.w, s.x, s.y, s.z))
        A = np.array(rows, np.float32)
        cx = np.floor(A[:, 0] / CHUNK).astype(int); cz = np.floor(A[:, 2] / CHUNK).astype(int)
        order = np.lexsort((cx, cz)); A, cx, cz = A[order], cx[order], cz[order]
        chunks = []
        key = np.stack([cx, cz], 1)
        if len(A):
            change = np.r_[True, np.any(key[1:] != key[:-1], 1)]
            starts = np.nonzero(change)[0]; ends = np.r_[starts[1:], len(A)]
            chunks = [[int(cx[a]), int(cz[a]), int(a), int(b - a)] for a, b in zip(starts, ends)]
        cat = category(kit)
        names = [kit] + [lods[kit][k] for k in sorted(lods.get(kit, {}))]
        table.append({'kit': kit, 'category': cat, 'lods': names, 'offset': off, 'count': len(A), 'chunks': chunks})
        blobs.append(A.tobytes()); off += len(A)
    path = os.path.join(out, 'ember_vale_instances.bin')
    with open(path, 'wb') as f:
        for b in blobs: f.write(b)
    print('  → ember_vale_instances.bin', off, 'instances', round(os.path.getsize(path) / 1e6, 2), 'MB')
    return table, off


def export_collision(out):
    obs = [o for o in bpy.data.collections['70_Collision'].all_objects if o.type == 'MESH']
    for o in obs:
        if o.name.endswith('_Walk_COL'): o['walkable'] = True
        if o.get('walkable') is None:
            src = bpy.data.objects.get(o.name[:-4]) if o.name.endswith('_COL') else None
            if src is not None and src.get('walkable'): o['walkable'] = True
    return gltf(os.path.join(out, 'ember_vale_collision.glb'), obs, materials=False), len(obs)


def export_heights(out):
    me = bpy.data.objects['Terrain_Main'].data
    co = np.zeros(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', co)
    H = co.reshape(501, 501, 3)[:, :, 2].astype(np.float32)        # [строка по Y Blender][столбец по X]
    # вырезы рельефа (ущелье, входы в пещеру): у узла нет ни одной соседней клетки → NaN («земли нет, смотри меши»)
    import s5_lod
    _, _, _, cells = s5_lod.terrain_arrays()
    has = np.zeros((501, 501), bool)
    for di in (0, 1):
        for dj in (0, 1):
            has[di:di + 500, dj:dj + 500] |= cells
    H[~has] = np.nan
    H.tofile(os.path.join(out, 'ember_vale_heights.bin'))
    return {'file': 'ember_vale_heights.bin', 'n': 501, 'step': 2.0, 'x0': -500.0, 'y0_blender': -500.0,
            'layout': 'float32 [row = Blender Y от −500 на север][col = X от −500 на восток]; Three.js z = −Y; NaN — вырез (ущелье/вход в пещеру)',
            'holes': int(np.isnan(H).sum())}


def render_sky(out):
    import s5_atmosphere as A
    sc = bpy.context.scene
    for c in sc.collection.children: c.hide_render = True
    cd = bpy.data.cameras.new('Cam_Sky'); cam = bpy.data.objects.new('Cam_Sky', cd); sc.collection.objects.link(cam)
    cd.type = 'PANO'; cd.panorama_type = 'EQUIRECTANGULAR'
    cam.location = (0, 0, 60); cam.rotation_euler = (math.pi / 2, 0, 0)      # центр картинки — север
    sc.camera = cam
    sc.render.engine = 'CYCLES'; sc.cycles.samples = 16; sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = 2048, 1024; sc.render.resolution_percentage = 100
    sc.render.use_compositing = False
    # линейная яркость неба в sRGB-кодировке (Standard, без тонмаппинга): движок сам применит AgX ко всему кадру,
    # и небо станет и фоном, и источником рассеянного света — как World в Blender
    sc.view_settings.view_transform = 'Standard'; sc.view_settings.look = 'None'; sc.view_settings.exposure = 0.0
    sc.render.image_settings.file_format = 'JPEG'; sc.render.image_settings.quality = 92
    sc.render.filepath = os.path.join(out, 'sky_equirect.jpg')
    bpy.ops.render.render(write_still=True)
    print('  → sky_equirect.jpg')


def level_json(out, files, tiles, kits_table, n_inst, static_obs, n_col, heights):
    import s5_atmosphere as A
    sc = bpy.context.scene
    sd = A.sun_dir()
    lights = []
    for o in bpy.data.collections['90_Lighting'].objects:
        if o.type != 'LIGHT' or o.data.type == 'SUN': continue
        d = o.data
        lights.append({'name': o.name, 'type': d.type.lower(), 'position': v3(o.matrix_world.translation),
                       'color': hexcol(lin2srgb(d.color)), 'watts': round(d.energy, 1),
                       # Вт Blender → кандела Three.js: I = P / (4π²) (облучённость E = I / d², как у Cycles)
                       'intensity': round(d.energy / (4 * math.pi ** 2), 3),
                       'distance': round(min(90.0, max(6.0, math.sqrt(d.energy / (4 * math.pi ** 2) / 0.004))), 1),
                       'zone': 'cave' if (o.name.startswith(('Light_Cave', 'Light_LightWell', 'Light_StairLamp'))) else 'outdoor'})
    markers = []
    for o in bpy.data.collections['80_Gameplay_Markers'].objects:
        e = {'name': o.name, 'position': v3(o.matrix_world.translation)}
        for k in o.keys():
            v = o[k]
            if isinstance(v, (int, float, str)): e[k] = v
            elif hasattr(v, 'to_list'): e[k] = v.to_list()
        if o.empty_display_size: e['radius'] = round(o.empty_display_size * max(o.scale), 2)
        markers.append(e)
    floats = [o.name for o in static_obs if o.get('float')]
    J = {
        'name': 'Ember Vale', 'version': 5, 'units': 'meters', 'up': '+Y', 'north': '-Z',
        'files': files,
        'sun': {'direction_to_sun': v3(sd), 'color': hexcol(lin2srgb(A.ATMO['sun_color'])), 'intensity': A.ATMO['sun_strength'],
                'blender_strength': A.ATMO['sun_strength'], 'elevation_deg': A.ATMO['sun_elevation_deg'],
                'azimuth_deg': A.ATMO['sun_azimuth_deg'], 'shadow': {'area': 160, 'map': 2048}},
        'ambient': {'environment_intensity': 1.0, 'cave_factor': 0.07,
                    'bounce': {'sky': '#a9c8e8', 'ground': '#b8996a', 'intensity': 0.9,
                               'note': 'HemisphereLight вместо отражённого света (в Cycles — 2 отскока): тени не проваливаются в черноту'},
                    'note': 'окружение = sky_equirect (линейная яркость неба, как World в Blender); под землёй гасится до cave_factor'},
        'sky': {'equirect': 'sky_equirect.jpg', 'zenith': A.ATMO['sky_zenith'], 'horizon': A.ATMO['sky_horizon']},
        'fog': {'color': A.ATMO['fog_color'], 'distance': A.ATMO['fog_distance'], 'height0': A.ATMO['fog_height0'],
                'height_falloff': A.ATMO['fog_height_falloff'], 'max': A.ATMO['fog_max'],
                'formula': 'f = max * (1 - exp(-d / distance)) * exp(-max(y - height0, 0) / height_falloff)'},
        'tone_mapping': {'type': 'AgX', 'exposure': 1.0},
        'point_light_budget': 8,
        'lights': lights,
        'markers': markers,
        'floating': floats,
        'terrain': {'tile_size': 100, 'lod_distances': [180, 420], 'tiles': tiles, 'heights': heights},
        'instances': {'file': 'ember_vale_instances.bin', 'stride_floats': 10,
                      'layout': 'px py pz qx qy qz qw sx sy sz', 'chunk': CHUNK, 'total': n_inst,
                      'rules': LOD_RULES, 'kits': kits_table},
        'collision': {'file': 'ember_vale_collision.glb', 'objects': n_col,
                      'note': 'Меши *_COL — коробки и выпуклые оболочки; extras.walkable = по ним можно ходить'},
    }
    with open(os.path.join(out, 'ember_vale_level.json'), 'w', encoding='utf-8') as f:
        json.dump(J, f, ensure_ascii=False, indent=1)
    print('  → ember_vale_level.json')
    return J


def main():
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    blend = a[0] if a else os.path.join(ROOT, 'blender', 'ember_vale_stage5.blend')
    out = a[1] if len(a) > 1 else os.path.join(ROOT, 'export')
    os.makedirs(out, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=blend)
    include_all()
    t = time.time()
    files = {}
    s, tiles = export_terrain(out); files['terrain'] = 'ember_vale_terrain.glb'
    s, static_obs = export_static(out); files['static'] = 'ember_vale_static.glb'
    s, _ = export_cave(out); files['cave'] = 'ember_vale_cave.glb'
    s, _ = export_kits(out); files['kits'] = 'ember_vale_kits.glb'
    table, n_inst = export_instances(out); files['instances'] = 'ember_vale_instances.bin'
    s, n_col = export_collision(out); files['collision'] = 'ember_vale_collision.glb'
    heights = export_heights(out); files['heights'] = 'ember_vale_heights.bin'
    files['sky'] = 'sky_equirect.jpg'
    level_json(out, files, tiles, table, n_inst, static_obs, n_col, heights)
    if '--no-sky' not in sys.argv: render_sky(out)
    print('export done in', round(time.time() - t), 's')


if __name__ == '__main__':
    main()
