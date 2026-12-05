"""Этап 5: уровни детализации.

Рельеф: Terrain_Main (сетка 501×501, шаг 2 м) режется на тайлы 100×100 м (10×10). У каждого тайла
LOD0 (шаг 2 м), LOD1 (4 м), LOD2 (10 м) — это прореживание той же сетки, поэтому высоты на общих
вершинах совпадают, а «юбки» (полоса граней вниз по краю тайла) закрывают щели между соседями
разного LOD. Тайлы целиком за пределами игровой зоны (+запас) не имеют LOD0 — туда не подойти.
UV рельефа — плоская проекция на весь участок (0..1), под запечённую текстуру альбедо.

Наборы (камни, натёки, растения): LOD1/LOD2 — упрощение Decimate (collapse) с сохранением материалов.
Мелочь (трава, цветы, кувшинки, грибы, камыш) LOD не имеет — движок просто не рисует её дальше радиуса.
Результат — коллекции `00_Terrain_Tiles` и `Kit_LOD_Source` (исключены из рендера и слоя вида).
"""
import bpy, bmesh
import numpy as np
import layout as L

TILE = 100.0
STEP = 2.0
N = 501
X0 = -500.0
LODS = (1, 2, 5)                 # шаг прореживания сетки: 2 м, 4 м, 10 м
SKIRT = (1.5, 4.0, 10.0)         # минимальная глубина юбки, м (на крутых краях — больше, см. skirt_depth)
LOD0_REACH = L.PLAY_HALF + 60    # дальше LOD0 не нужен

# категория набора → (LOD1 ratio, LOD2 ratio) или None (без LOD)
KIT_LOD = {
    'Tree': (0.45, 0.16), 'Bush': (0.5, 0.25), 'Log': (0.5, None), 'Rock': (0.45, 0.18), 'Cave': (0.5, None),
}


def coll(name, parent=None, exclude=True):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(c)
    if exclude:
        def find(lc):
            if lc.collection == c: return lc
            for ch in lc.children:
                r = find(ch)
                if r: return r
        lc = find(bpy.context.view_layer.layer_collection)
        if lc: lc.exclude = True
        c.hide_render = True
    return c


# ---------------------------------------------------------------- рельеф
def terrain_arrays():
    me = bpy.data.objects['Terrain_Main'].data
    nv = len(me.vertices)
    assert nv == N * N, nv
    co = np.zeros(nv * 3, np.float32); me.vertices.foreach_get('co', co); co = co.reshape(N, N, 3)
    col = np.zeros(nv * 4, np.float32); me.attributes['Col'].data.foreach_get('color', col)
    mask = np.zeros(nv * 4, np.float32); me.attributes['Mask'].data.foreach_get('color', mask)
    # какие клетки (квады) существуют: дыры у входов в пещеру
    lt = np.zeros(len(me.polygons), np.int64); me.polygons.foreach_get('loop_start', lt)
    lv = np.zeros(len(me.loops), np.int64); me.loops.foreach_get('vertex_index', lv)
    first = np.minimum.reduceat(lv, lt)
    cells = np.zeros((N - 1, N - 1), bool)
    cells[first // N, first % N] = True
    return co, col.reshape(N, N, 4), mask.reshape(N, N, 4), cells


def tile_mesh(name, co, col, mask, cells, ti, tj, s, skirt):
    """Тайл (ti — по Y, tj — по X), шаг прореживания s. Вершины — узлы сетки с индексом кратным s."""
    n_cells = int(TILE / STEP)
    r0, c0 = ti * n_cells, tj * n_cells
    rows = np.arange(r0, r0 + n_cells + 1, s); cols = np.arange(c0, c0 + n_cells + 1, s)
    R, C = np.meshgrid(rows, cols, indexing='ij')
    P = co[R, C].reshape(-1, 3)
    K = len(cols)
    faces = []
    for a in range(len(rows) - 1):
        for b in range(len(cols) - 1):
            blk = cells[rows[a]:rows[a + 1], cols[b]:cols[b + 1]]
            if blk.mean() < 0.5: continue          # грубая клетка остаётся, если под ней ≥ половины мелких
            i0 = a * K + b
            faces.append((i0, i0 + 1, i0 + K + 1, i0 + K))
    verts = [tuple(p) for p in P]
    vcol = list(col[R, C].reshape(-1, 4)); vmask = list(mask[R, C].reshape(-1, 4))
    # юбка: по периметру тайла — копия кромки ниже на skirt
    ring = ([(0, b) for b in range(K)] + [(a, K - 1) for a in range(1, len(rows))] +
            [(len(rows) - 1, b) for b in range(K - 2, -1, -1)] + [(a, 0) for a in range(len(rows) - 2, 0, -1)])
    base = len(verts)
    for (a, b) in ring:
        p = P[a * K + b]; verts.append((p[0], p[1], p[2] - skirt))
        vcol.append(vcol[a * K + b]); vmask.append(vmask[a * K + b])
    nr = len(ring)
    for k in range(nr):
        a0, b0 = ring[k]; a1, b1 = ring[(k + 1) % nr]
        top0, top1 = a0 * K + b0, a1 * K + b1
        faces.append((top1, top0, base + k, base + (k + 1) % nr))   # нормаль наружу тайла
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.validate(clean_customdata=False)
    # плоская UV на весь участок: (x+500)/1000
    uv = me.uv_layers.new(name='UVMap')
    lv = np.zeros(len(me.loops), np.int64); me.loops.foreach_get('vertex_index', lv)
    V = np.array(verts, np.float32)
    uvs = np.stack([(V[lv, 0] - X0) / 1000.0, (V[lv, 1] - X0) / 1000.0], 1).astype(np.float32)
    uv.data.foreach_set('uv', uvs.ravel())
    for nm, arr in (('Col', vcol), ('Mask', vmask)):
        a = me.color_attributes.new(nm, 'FLOAT_COLOR', 'POINT')
        a.data.foreach_set('color', np.array(arr, np.float32).ravel())
    me.shade_smooth()
    me.materials.append(bpy.data.materials['M_Terrain'])
    return me, len(faces)


def edge_profiles(Hh, ti, tj):
    """Высоты по 4 краям тайла (полная сетка) — общие с соседями."""
    n = int(TILE / STEP); r0, c0 = ti * n, tj * n
    return [Hh[r0, c0:c0 + n + 1], Hh[r0 + n, c0:c0 + n + 1], Hh[r0:r0 + n + 1, c0], Hh[r0:r0 + n + 1, c0 + n]]


def lod_profile(prof, s):
    idx = np.arange(0, len(prof), s)
    return np.interp(np.arange(len(prof)), idx, prof[idx])


def skirt_depth(Hh, ti, tj, li):
    """Юбка тайла на уровне li: перекрывает перепад с соседом на соседнем уровне LOD (li±1) с запасом.
    Соседние тайлы не расходятся больше чем на один уровень: при тайле 100 м и порогах 180/420 м скачок 0→2 невозможен."""
    need = 0.0
    for prof in edge_profiles(Hh, ti, tj):
        me = lod_profile(prof, LODS[li])
        for lj in (li - 1, li + 1):
            if 0 <= lj < len(LODS):
                need = max(need, float(np.max(np.abs(me - lod_profile(prof, LODS[lj])))))
    return round(max(SKIRT[li], need * 1.2 + 0.5), 2)


def terrain_tiles():
    co, col, mask, cells = terrain_arrays()
    Hh = co[:, :, 2]
    C = coll('00_Terrain_Tiles')
    for ob in list(C.objects): bpy.data.objects.remove(ob)
    nt = int(1000 / TILE)
    stats = {0: 0, 1: 0, 2: 0}; tiles = []
    for ti in range(nt):
        for tj in range(nt):
            x0, y0 = X0 + tj * TILE, X0 + ti * TILE
            near = max(abs(x0 + TILE / 2) - TILE / 2, abs(y0 + TILE / 2) - TILE / 2) < LOD0_REACH
            entry = {'i': ti, 'j': tj, 'x0': x0, 'y0': y0, 'lods': []}
            for li, s in enumerate(LODS):
                if li == 0 and not near: continue
                sk = skirt_depth(Hh, ti, tj, li)
                nm = f'Terrain_T{ti:02d}_{tj:02d}_LOD{li}'
                me, nf = tile_mesh(nm, co, col, mask, cells, ti, tj, s, sk)
                ob = bpy.data.objects.new(nm, me); C.objects.link(ob)
                ob['lod'] = li; ob['tile'] = (ti, tj); ob['skirt'] = sk
                stats[li] += nf * 2; entry['lods'].append(li)
            tiles.append(entry)
    print('terrain tiles: %d, triangles LOD0 %d, LOD1 %d, LOD2 %d' % (len(tiles), stats[0], stats[1], stats[2]))
    return tiles, stats


# ---------------------------------------------------------------- наборы
def kit_category(name):
    for k in KIT_LOD:
        if name.startswith(k) or name.startswith('KIT_' + k): return k
    return None


def kit_sources():
    """Все исходные меши наборов: (объект, категория)."""
    out = []
    for c in bpy.data.collections:
        if not (c.name.startswith('Kit_Veg_') or c.name in ('Kit_Rocks_Source', 'Kit_Cave_Source')): continue
        for ob in c.objects:
            if ob.type == 'MESH': out.append((ob, kit_category(ob.name)))
    return out


def decimated(src, ratio, name, C):
    me = src.data.copy(); me.name = name
    ob = bpy.data.objects.new(name, me); C.objects.link(ob)
    bm = bmesh.new(); bm.from_mesh(me)
    target = max(8, int(len(bm.faces) * ratio))
    bm.free()
    # модификатор Decimate надёжнее bmesh-аналогов; применяем через depsgraph
    md = ob.modifiers.new('Dec', 'DECIMATE'); md.decimate_type = 'COLLAPSE'; md.ratio = ratio
    md.use_collapse_triangulate = True
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    new = bpy.data.meshes.new_from_object(ev); new.name = name
    ob.modifiers.clear(); old = ob.data; ob.data = new; bpy.data.meshes.remove(old)
    return ob, len(new.polygons), target


def kit_lods():
    C = coll('Kit_LOD_Source')
    for ob in list(C.objects): bpy.data.objects.remove(ob)
    # на время упрощения коллекция должна быть в слое вида (иначе depsgraph не считает модификатор)
    lc = [l for l in bpy.context.view_layer.layer_collection.children if l.collection == C][0]
    lc.exclude = False
    made = {}
    for src, cat in kit_sources():
        if cat is None or KIT_LOD.get(cat) is None: continue
        r1, r2 = KIT_LOD[cat]
        lods = [src.name]
        for k, r in ((1, r1), (2, r2)):
            if r is None: continue
            ob, nf, _ = decimated(src, r, f'{src.name}_LOD{k}', C)
            ob['lod'] = k; ob['kit_source'] = src.name
            lods.append(ob.name)
        made[src.name] = lods
    lc.exclude = True
    print('kit LODs:', len(made), 'kits')
    return made


def build():
    tiles, tstats = terrain_tiles()
    kits = kit_lods()
    bpy.context.scene['ev_terrain_tiles'] = len(tiles)
    return tiles, kits
