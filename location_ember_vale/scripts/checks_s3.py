"""Автопроверки этапа 3: висящие/утонувшие объекты, перекрытие троп и пещерного маршрута, пересечения
архитектуры со скалами, видимость ориентиров с учётом скал и построек, полигоны.
Рельеф, тропы, площадки и вода не менялись с этапа 2 (см. reports/stage2_checks.md).
Запуск: python checks_s3.py <blend> <отчёт.md>
"""
import os, sys, math, numpy as np
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import layout as L
from terrain import bilinear

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
T = np.load(os.path.join(ROOT, 'data', 'terrain_stage2b.npz'))
C = np.load(os.path.join(ROOT, 'data', 'cave_stage2.npz'))
HT, XS = T['H'].astype(np.float64), T['xs']
H = lambda x, y: bilinear(HT, XS, np.asarray(x, float), np.asarray(y, float))
ok = lambda b: '✅' if b else '⚠️'


def world_verts(ob):
    me = ob.data; v = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', v)
    v = v.reshape(-1, 3).astype(np.float64); M = np.array(ob.matrix_world)
    return v @ M[:3, :3].T + M[:3, 3]


def bvh_of(objs):
    verts, polys, off = [], [], 0
    for ob in objs:
        v = world_verts(ob)
        verts.extend(map(Vector, v))
        polys.extend([[i + off for i in p.vertices] for p in ob.data.polygons])
        off += len(v)
    return BVHTree.FromPolygons(verts, polys)


def objs_in(*cn):
    return [o for c in cn for o in bpy.data.collections[c].all_objects if o.type == 'MESH' and not o.hide_render]


def main():
    blend, out = sys.argv[1], sys.argv[2]
    bpy.ops.wm.open_mainfile(filepath=blend)
    R, issues = [], []
    rocks = objs_in('30_Rocks'); arch = objs_in('20_Architecture'); lms = objs_in('10_Landmarks'); props = objs_in('50_Props')
    cave = [o for o in objs_in('01_Cave') if o.name.startswith(('Cave_Stalac', 'Cave_Stalag', 'Cave_Column', 'Cave_Fallen'))]

    # 1. висящие / утонувшие на поверхности
    R.append('## 1. Висящие над землёй объекты')
    R.append('Намеренно парящие (`*_Float`: Звёздная Чаша, рунные камни) и дальнее Древо не проверяются.')
    flo = []; deep = []
    skip = ('_Float', 'Wheel', 'Banners', 'LM_GiantTree', 'Runes', 'StarInlay', 'Bridge_')
    for o in rocks + arch + lms:
        if any(s in o.name for s in skip): continue
        v = world_verts(o)
        g = H(v[:, 0], v[:, 1])
        below = (v[:, 2] < g - 0.02).any()
        gap = float((v[:, 2] - g).min())
        if not below and gap > 0.05: flo.append(f'{o.name} ({gap:.2f} м)')
    R.append(f'- {ok(not flo)} касаются земли/заглублены: {len(rocks) + len(arch) + len(lms) - len(flo)}; висят: {len(flo)} {", ".join(flo[:12])}')
    if flo: issues.append(f'висят {len(flo)} объектов: ' + ', '.join(flo[:6]))
    # мост: устои в берегах, свод не в воде
    b = bpy.data.objects['Bridge_StoneArch']; v = world_verts(b)
    A_, B_ = np.array(L.BRIDGE[0], float), np.array(L.BRIDGE[1], float); dd = (B_ - A_) / np.linalg.norm(B_ - A_)
    ends_ok = True
    for e in (A_ - dd * 4, B_ + dd * 4):          # устои: торец свода уходит в берег
        sel = v[np.linalg.norm(v[:, :2] - e, axis=1) < 3.0]
        ends_ok &= bool(len(sel)) and bool((sel[:, 2] < H(sel[:, 0], sel[:, 1])).any())
    R.append(f'- {ok(ends_ok)} мост: концы настила опираются на берега')

    # 2. тропы свободны: вертикальные лучи по сетке поперёк тропы (шаг 1 м), с высоты 3.0 м вниз до 0.3 м над землёй
    R.append('\n## 2. Тропы свободны (лучи сверху по коридору тропы, высота 0.3–3.0 м)')
    obst = [o for o in rocks + arch + lms + props
            if not o.name.startswith(('Bridge_', 'LM_Observatory_ArenaFloor', 'LM_Observatory_StarInlay'))
            and '_Float' not in o.name and 'GiantTree' not in o.name and not o.get('walkable')]
    pmap = []
    for k, o in enumerate(obst): pmap += [k] * len(o.data.polygons)
    bo = bvh_of(obst)
    blk = {}
    for name, pts, w in L.PATHS:
        P = L.resample(pts, 1.0)[0]
        t = np.gradient(P, axis=0); t /= np.linalg.norm(t, axis=1, keepdims=True); nrm = np.column_stack([-t[:, 1], t[:, 0]])
        for off in np.linspace(-w / 2 + 0.2, w / 2 - 0.2, 5):
            Q = P + nrm * off; g = H(Q[:, 0], Q[:, 1])
            for (x, y), gz in zip(Q, g):
                hres = bo.ray_cast(Vector((x, y, gz + 3.0)), Vector((0, 0, -1)), 2.7)
                if hres[0] is not None:
                    blk.setdefault(obst[pmap[hres[2]]].name, set()).add(name)
    R.append(f'- {ok(not blk)} препятствий на тропах: {len(blk)} ' + ', '.join(f'{k}→{"/".join(v)}' for k, v in list(blk.items())[:12]))
    if blk: issues.append('на тропах: ' + ', '.join(list(blk)[:8]))
    def clear_width(obname, cx, cy, z):
        b = bvh_of([bpy.data.objects[obname]])
        l = b.ray_cast(Vector((cx, cy, z)), Vector((-1, 0, 0)), 50); r = b.ray_cast(Vector((cx, cy, z)), Vector((1, 0, 0)), 50)
        return (r[3] if r[0] else 50) + (l[3] if l[0] else 50)
    ax, ay, _ = L.LANDMARK_ARCH
    wa = clear_width('LM_StarBowlArch', ax, ay, float(H([ax], [ay])[0]) + 1.5)
    R.append(f'- {ok(wa > 6)} проём арки на высоте 1.5 м: {wa:.1f} м (тропа 4.5 м)')
    gxx, gyy = L.GATE_STRUCT; road = float(H([gxx], [gyy])[0])
    wg = min(clear_width('Gate_PassFortress', gxx, gyy + dy, road + 1.5) for dy in (-2.5, 0, 2.5))
    R.append(f'- {ok(wg > 4.5)} проход ворот на высоте 1.5 м: {wg:.1f} м')
    if wg <= 4.5: issues.append('ворота: узкий проход')

    # 3. пещера: натёки не перекрывают маршрут
    R.append('\n## 3. Пещера: убранство и маршрут')
    route = C['route']; kd = KDTree(len(route))
    for i, r in enumerate(route): kd.insert((r[0], r[1], 0), i)
    kd.balance()
    bad = []; mn = 99.0
    for o in cave:
        v = world_verts(o)
        for p in v[::2]:
            _, i, d = kd.find((p[0], p[1], 0))
            if d < 1.8:
                dz = p[2] - route[i][2]
                if 0.25 < dz < 3.6: bad.append(o.name); break
                if dz >= 0.25: mn = min(mn, dz)
    R.append(f'- {ok(not bad)} натёки/глыбы в коридоре маршрута (±1.8 м, высота 0.25–3.6 м): {len(set(bad))} {", ".join(sorted(set(bad))[:10])}')
    R.append(f'- просвет до ближайшего сталактита над маршрутом: {mn:.1f} м')
    if bad: issues.append('пещера: натёки на маршруте ' + ', '.join(sorted(set(bad))[:5]))
    shell = bpy.data.objects['Cave_Shell']; bs = bvh_of([shell])
    hang = []
    for o in cave:
        if not o.name.startswith('Cave_Stalactite'): continue
        top = Vector(o.location); hit = bs.find_nearest(top)
        # основание сосульки должно быть в своде: отрезок от основания к кончику пересекает оболочку
        tip = Vector(world_verts(o)[:, 2].argmin() and world_verts(o)[world_verts(o)[:, 2].argmin()])
        h = bs.ray_cast(tip, Vector((0, 0, 1)), (top - tip).length + 0.5)
        if h[0] is None: hang.append(o.name)
    R.append(f'- {ok(not hang)} сталактиты «растут» из свода: {sum(o.name.startswith("Cave_Stalactite") for o in cave) - len(hang)}, без опоры: {len(hang)}')
    if hang: issues.append(f'{len(hang)} сталактитов без опоры')
    cnt = {k: sum(o.name.startswith(k) for o in cave) for k in ('Cave_Stalactite', 'Cave_Stalagmite', 'Cave_Column', 'Cave_FallenBlock')}
    R.append('- ' + ', '.join(f'{k}: {v}' for k, v in cnt.items()))

    # 4. пересечения построек со скалами и между собой
    R.append('\n## 4. Пересечения построек')
    def box(o):
        v = world_verts(o); return v.min(0), v.max(0)
    bx = {o.name: box(o) for o in arch if not o.name.startswith('Gate_Banners')}
    rx = {o.name: box(o) for o in rocks}
    inter = []
    names = list(bx)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if ('Mill' in a and 'Mill' in b) or (a.startswith('Gate') and b.startswith('Gate')): continue
            (amin, amax), (bmin, bmax) = bx[a], bx[b]
            if np.all(amin[:2] < bmax[:2] - 0.3) and np.all(bmin[:2] < amax[:2] - 0.3): inter.append(f'{a}×{b}')
        for b, (bmin, bmax) in rx.items():
            amin, amax = bx[a]
            if np.all(amin < bmax - 0.5) and np.all(bmin < amax - 0.5) and not a.startswith('Gate_PassFortress'):
                inter.append(f'{a}×{b}')
    R.append(f'- {ok(not inter)} пересечения габаритов: {len(inter)} {", ".join(inter[:10])}')
    if inter: issues.append('пересечения: ' + ', '.join(inter[:6]))

    # 5. видимость ориентиров (рельеф + пещера + скалы + постройки)
    R.append('\n## 5. Видимость ориентиров с высоты глаз (рельеф, скалы, постройки)')
    occ = bvh_of([bpy.data.objects['Terrain_Main'], shell] + rocks + arch)
    bowl = bpy.data.objects['LM_StarBowl_Core_Float']; tb = bowl.matrix_world @ Vector(np.mean([v.co for v in bowl.data.vertices], 0))
    tree = bpy.data.objects['LM_GiantTree_Crown']; tv = world_verts(tree); tt = Vector(tv[tv[:, 2].argmax()])
    fall = Vector(((L.WATERFALL[0][0] + L.WATERFALL[1][0]) / 2, (L.WATERFALL[0][1] + L.WATERFALL[1][1]) / 2, 33))
    pts = {'Смотровой уступ': L.cave_to_world(229, 0), 'Луга (бой 1)': L.ARENAS[0][:2], 'Хутор': (-28, -50),
           'Развилка у моста': (-20, 40), 'Поляна рощи (бой 3)': L.ARENAS[2][:2], 'Мост': (-97, 53), 'Озеро': (-185, -150),
           'Арена обсерватории': L.ARENAS[3][:2], 'За воротами (перевал)': (46, 345)}
    for nm, (x, y) in pts.items():
        eye = Vector((float(x), float(y), float(H([x], [y])[0]) + 1.7))
        res = []
        for tn, tgt in (('Чаша', tb), ('Древо', tt)):
            d = tgt - eye; h = occ.ray_cast(eye + d.normalized() * 0.5, d.normalized(), d.length - 3)
            res.append(f'{tn} {"👁" if h[0] is None else "🚫"}')
        R.append(f'- {nm}: ' + ', '.join(res))
    for nm, (x, y) in (('кадр 08 (каньон)', (-188, 136)), ('кадр 11 (у чаши водопада)', (-226, 190))):
        eye = Vector((x, y, float(H([x], [y])[0]) + 1.7)); d = fall - eye
        h = occ.ray_cast(eye + d.normalized() * 0.5, d.normalized(), d.length - 3)
        R.append(f'- {ok(h[0] is None)} водопад виден: {nm}')
        if h[0] is not None: issues.append(f'водопад закрыт: {nm}')

    # 6. полигоны
    R.append('\n## 6. Полигоны (треугольники, видимые в рендере)')
    tot = 0; uniq = set(); uniq_t = 0
    for c in bpy.data.collections:
        obs = [o for o in c.objects if o.type == 'MESH' and not o.hide_render]
        if not obs: continue
        n = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in obs); tot += n
        for o in obs:
            if o.data.name not in uniq:
                uniq.add(o.data.name); uniq_t += sum(len(p.vertices) - 2 for p in o.data.polygons)
        R.append(f'- {c.name}: {n:,} тр., объектов {len(obs)}, уникальных сеток {len({o.data.name for o in obs})}')
    R.append(f'- **всего в кадре (до LOD и отсечения): {tot:,} тр.; уникальной геометрии {uniq_t:,} тр.** '
             '(скалы и натёки — инстансы одного набора; рельеф и пещера получат LOD/тайлы на этапе 5)')
    ncol = len([o for o in bpy.data.collections['70_Collision'].objects])
    R.append(f'- коллизий: {ncol} простых мешей (коробки/выпуклые оболочки) в `70_Collision`')

    R.insert(0, '# Этап 3 — автопроверки\n\n' + ('**Замечаний нет.**\n' if not issues else '**Замечания:**\n' + '\n'.join('- ' + i for i in issues) + '\n'))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, 'w').write('\n'.join(R) + '\n'); print('\n'.join(R))


if __name__ == '__main__':
    main()
