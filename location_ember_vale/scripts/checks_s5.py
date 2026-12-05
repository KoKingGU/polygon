"""Этап 5 — автопроверки экспорта и оптимизации.
Запуск: python checks_s5.py [blend] [export_dir] [report.md]
"""
import os, sys, json, struct, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import bpy

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
BUDGET_TRIS = 1_500_000      # верхняя оценка без отсечения по пирамиде видимости
BUDGET_CALLS = 450


def read_glb(path):
    with open(path, 'rb') as f: data = f.read()
    magic, ver, length = struct.unpack_from('<III', data, 0)
    assert magic == 0x46546C67, path
    clen, ctype = struct.unpack_from('<II', data, 12)
    return json.loads(data[20:20 + clen])


def glb_mesh_stats(J):
    """{имя узла: (треугольники, примитивов, есть COLOR_0 у всех, материалы)}"""
    out = {}
    acc = J.get('accessors', [])
    for nd in J.get('nodes', []):
        if 'mesh' not in nd: continue
        m = J['meshes'][nd['mesh']]
        t, col = 0, True
        mats = []
        for p in m['primitives']:
            if 'indices' in p: t += acc[p['indices']]['count'] // 3
            else: t += acc[p['attributes']['POSITION']]['count'] // 3
            col &= 'COLOR_0' in p['attributes']
            mats.append(p.get('material'))
        out[nd['name']] = (t, len(m['primitives']), col, mats)
    return out


def main():
    a = sys.argv[1:]
    blend = a[0] if a else os.path.join(ROOT, 'blender', 'ember_vale_stage5.blend')
    exp = a[1] if len(a) > 1 else os.path.join(ROOT, 'export')
    rep = a[2] if len(a) > 2 else os.path.join(ROOT, 'reports', 'stage5_checks.md')
    lines, issues = [], []
    ok = lambda c: '✅' if c else '❌'
    W = lines.append

    lvl = json.load(open(os.path.join(exp, 'ember_vale_level.json'), encoding='utf-8'))
    # ------------------------------------------------ 1. файлы
    W('## 1. Файлы экспорта')
    total = 0
    for k, f in lvl['files'].items():
        p = os.path.join(exp, f); e = os.path.exists(p); s = os.path.getsize(p) if e else 0; total += s
        W(f'- {ok(e)} `{f}` — {s / 1e6:.2f} МБ')
        if not e: issues.append(f'нет файла {f}')
    p = os.path.join(exp, 'ember_vale_level.json'); total += os.path.getsize(p)
    W(f'- `ember_vale_level.json` — {os.path.getsize(p) / 1e3:.0f} КБ')
    W(f'- **всего: {total / 1e6:.1f} МБ**')

    G = {k: read_glb(os.path.join(exp, lvl['files'][k])) for k in ('terrain', 'static', 'cave', 'kits', 'collision')}
    S = {k: glb_mesh_stats(v) for k, v in G.items()}

    # ------------------------------------------------ 2. согласованность
    W('\n## 2. Согласованность')
    missing = [t['lods'][l]['name'] for t in lvl['terrain']['tiles'].values() for l in t['lods'] if t['lods'][l]['name'] not in S['terrain']]
    W(f'- {ok(not missing)} тайлов рельефа: {len(lvl["terrain"]["tiles"])}, мешей LOD в GLB: {len(S["terrain"])}, не найдено: {len(missing)}')
    if missing: issues.append(f'тайлы без меша: {missing[:4]}')
    kits = lvl['instances']['kits']
    miss_k = [n for e in kits for n in e['lods'] if n not in S['kits']]
    W(f'- {ok(not miss_k)} наборов с экземплярами: {len(kits)}, уровней LOD: {sum(len(e["lods"]) for e in kits)}, не найдено в kits.glb: {len(miss_k)}')
    if miss_k: issues.append(f'нет мешей наборов: {miss_k[:4]}')
    F = np.fromfile(os.path.join(exp, lvl['instances']['file']), np.float32)
    n_inst = len(F) // 10
    W(f'- {ok(n_inst == lvl["instances"]["total"])} экземпляров в .bin: {n_inst:,} (в JSON: {lvl["instances"]["total"]:,})'.replace(',', ' '))
    if n_inst != lvl['instances']['total']: issues.append('число экземпляров не совпадает')
    A = F.reshape(-1, 10)
    qn = np.linalg.norm(A[:, 3:7], axis=1)
    bad_q = int(np.sum(np.abs(qn - 1) > 1e-3)); bad_s = int(np.sum(A[:, 7:10] <= 0))
    W(f'- {ok(bad_q == 0 and bad_s == 0)} кватернионы нормированы, масштабы > 0 (ошибок: {bad_q + bad_s})')
    nocol = [n for k in ('static', 'cave', 'kits') for n, s in S[k].items() if not s[2] and not n.startswith('Water_')]
    W(f'- {ok(not nocol)} у всех мешей (кроме воды) есть цвет в вершинах COLOR_0; без него: {len(nocol)} {nocol[:5]}')
    if nocol: issues.append(f'нет COLOR_0: {nocol[:5]}')
    col_mats = sum(1 for s in S['collision'].values() for m in s[3] if m is not None)
    W(f'- {ok(col_mats == 0)} коллизии без материалов; объектов: {len(G["collision"]["nodes"])}, '
      f'проходимых (extras.walkable): {sum(1 for n in G["collision"]["nodes"] if n.get("extras", {}).get("walkable"))}')

    # ------------------------------------------------ 3. рельеф: швы LOD и растяжение текстуры
    bpy.ops.wm.open_mainfile(filepath=blend)
    import s5_lod as LD
    co, _, _, cells = LD.terrain_arrays()
    Hh = co[:, :, 2]
    n_cells = int(LD.TILE / LD.STEP)
    skirts = {}
    for o in bpy.data.collections['00_Terrain_Tiles'].objects:
        ti, tj = o['tile']; skirts[(ti, tj, int(o['lod']))] = float(o['skirt'])
    worst, worst_at = 0.0, None
    for ti in range(10):
        for tj in range(10):
            for edge in ('E', 'N'):
                if edge == 'E' and tj == 9 or edge == 'N' and ti == 9: continue
                nb = (ti, tj + 1) if edge == 'E' else (ti + 1, tj)
                if edge == 'E': prof = Hh[ti * n_cells: (ti + 1) * n_cells + 1, (tj + 1) * n_cells]
                else: prof = Hh[(ti + 1) * n_cells, tj * n_cells: (tj + 1) * n_cells + 1]
                for la in range(3):
                    for lb in (la - 1, la, la + 1):           # соседи отличаются не больше чем на уровень
                        if not 0 <= lb < 3 or (ti, tj, la) not in skirts or (nb[0], nb[1], lb) not in skirts: continue
                        d = LD.lod_profile(prof, LD.LODS[la]) - LD.lod_profile(prof, LD.LODS[lb])
                        r = max(np.max(np.clip(d, 0, None)) / skirts[(ti, tj, la)],
                                np.max(np.clip(-d, 0, None)) / skirts[(nb[0], nb[1], lb)])
                        if r > worst: worst, worst_at = r, (ti, tj, edge, la, lb)
    sk = np.array(list(skirts.values()))
    W('\n## 3. Рельеф: тайлы, швы, текстура')
    W(f'- тайлов 10×10 по 100 м; LOD0 шаг 2 м (только в игровой зоне + 60 м), LOD1 4 м, LOD2 10 м')
    W(f'- юбки по краям тайлов: подобраны по перепаду с соседним уровнем LOD, {sk.min():.1f}–{sk.max():.1f} м (медиана {np.median(sk):.1f} м)')
    W(f'- {ok(worst <= 1.0)} перепад между краями соседних тайлов разного LOD ≤ глубины юбки: худший случай {worst * 100:.0f}% глубины юбки')
    if worst > 1: issues.append(f'юбки малы: {worst:.2f}')
    gx, gy = np.gradient(Hh, LD.STEP)
    slope = np.hypot(gx, gy)
    stretch = np.sqrt(1 + slope ** 2)
    play = (np.abs(co[:, :, 0]) < 330) & (np.abs(co[:, :, 1]) < 330)
    W(f'- текстура альбедо 4096² на 1000 м: 0.24 м/пиксель по горизонтали; растяжение плоской проекции на склонах '
      f'(игровая зона): ≤×1.5 — {np.mean(stretch[play] <= 1.5) * 100:.0f}% площади, ×1.5–3 — '
      f'{np.mean((stretch[play] > 1.5) & (stretch[play] <= 3)) * 100:.0f}%, >×3 (почти отвесно, под скалами-инстансами) — '
      f'{np.mean(stretch[play] > 3) * 100:.1f}%')

    # ------------------------------------------------ 4. запекание
    W('\n## 4. Запекание цвета')
    black, n_b = [], 0
    for me in bpy.data.meshes:
        a = me.color_attributes.get('BakedCol')
        if not a or not len(me.polygons): continue
        n_b += 1
        c = np.zeros(len(a.data) * 4, np.float32); a.data.foreach_get('color', c); c = c.reshape(-1, 4)
        if c[:, :3].max() < 0.02 or c[:, :3].min() > 0.98: black.append(me.name)   # чёрный или белый = не запеклось
    glow = [n for n in black if any(k in n.lower() for k in ('glow', 'rune', 'core', 'crystal'))]
    real_black = [n for n in black if n not in glow]
    W(f'- {ok(not real_black)} мешей с запечённым цветом: {n_b}; чёрных/белых (не запеклось): {len(real_black)} {real_black[:5]}; '
      f'чисто светящихся (цвет — в emissive): {len(glow)}')
    if real_black: issues.append(f'чёрные после запекания: {real_black[:5]}')

    # ------------------------------------------------ 5. бюджет кадра с точек обзора
    W('\n## 5. Бюджет кадра (оценка сверху: всё в радиусе, без отсечения по пирамиде видимости)')
    shots = json.load(open(os.path.join(ROOT, 'viewer', 'shots.json')))
    tile_t = {(k): t for k, t in lvl['terrain']['tiles'].items()}
    d1, d2 = lvl['terrain']['lod_distances']
    static_t = sum(s[0] for k in ('static', 'cave') for s in S[k].values())
    static_calls = sum(s[1] for k in ('static', 'cave') for s in S[k].values())
    rules = lvl['instances']['rules']
    W('| точка | рельеф | экземпляры | статика+пещера | всего тр. | вызовов (≈) |')
    W('|---|---:|---:|---:|---:|---:|')
    worst_t, worst_c = 0, 0
    for name, sh in shots.items():
        c = np.array(sh['camera'])
        tt = 0; tcalls = 0
        for t in tile_t.values():
            ls = sorted(int(x) for x in t['lods'])
            cy = np.mean(c[1])
            d = math.hypot(t['center'][0] - c[0], t['center'][1] - c[2])
            want = 0 if d < d1 else 1 if d < d2 else 2
            l = max(want, ls[0]); tt += t['lods'][str(l)]['triangles'] if str(l) in t['lods'] else t['lods'][l]['triangles']; tcalls += 1
        it, icalls = 0, 0
        for e in kits:
            r = rules[e['category']]
            B = A[e['offset']:e['offset'] + e['count']]
            dd = np.linalg.norm(B[:, :3] - c, axis=1)
            vis = dd <= r['cull']
            lod_d = r['lod'][:len(e['lods']) - 1]
            lvl_i = np.searchsorted(np.array(lod_d), dd[vis]) if lod_d else np.zeros(int(vis.sum()), int)
            for L in range(len(e['lods'])):
                n = int(np.sum(lvl_i == L))
                if n:
                    st = S['kits'][e['lods'][L]]
                    it += n * st[0]; icalls += st[1]
        tot = tt + it + static_t; calls = tcalls + icalls + static_calls
        worst_t = max(worst_t, tot); worst_c = max(worst_c, calls)
        W(f'| {name} | {tt:,} | {it:,} | {static_t:,} | **{tot:,}** | {calls} |'.replace(',', ' '))
    W(f'\n- {ok(worst_t <= BUDGET_TRIS)} худшая точка: {worst_t:,} тр. (цель ≤ {BUDGET_TRIS:,}); '
      f'в движке пирамида видимости отсекает ещё ~половину'.replace(',', ' '))
    W(f'- {ok(worst_c <= BUDGET_CALLS)} вызовов отрисовки ≤ {BUDGET_CALLS}: худшая точка ≈ {worst_c} '
      f'(без теней; экземпляры — по одному вызову на вариант×LOD×материал)')
    if worst_t > BUDGET_TRIS: issues.append('превышен бюджет треугольников')
    if worst_c > BUDGET_CALLS: issues.append('превышен бюджет вызовов')
    W(f'- для сравнения, этап 4 (всё в полной детализации): 2 483 918 тр.')

    # ------------------------------------------------ 6. атмосфера
    W('\n## 6. Свет и атмосфера (level.json)')
    sun = lvl['sun']; fog = lvl['fog']
    W(f'- солнце: высота {sun["elevation_deg"]}°, азимут {sun["azimuth_deg"]}° (юго-запад), цвет {sun["color"]}, тень {sun["shadow"]["area"]} м / {sun["shadow"]["map"]}²')
    W(f'- туман: {fog["color"]}, дальность {fog["distance"]} м, спад по высоте {fog["height_falloff"]} м, максимум {fog["max"]}; формула общая с рендером')
    W(f'- точечных источников: {len(lvl["lights"])} (в кадре одновременно — {lvl["point_light_budget"]} ближайших), маркеров: {len(lvl["markers"])}')

    head = ['# Этап 5 — автопроверки (оптимизация и экспорт)', '',
            '**Замечаний нет.**' if not issues else '**Замечания:**\n' + '\n'.join('- ❌ ' + i for i in issues), '']
    with open(rep, 'w', encoding='utf-8') as f: f.write('\n'.join(head + lines) + '\n')
    print('\n'.join(head + lines))


if __name__ == '__main__':
    main()
