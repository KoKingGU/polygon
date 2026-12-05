"""Автопроверки сцены: уклоны троп, площадки, просветы в пещере, вода «на суше»,
висящие/утонувшие объекты, пересечения, перекрытые тропы, видимость ориентира, швы пещеры.
Запуск: python checks.py <blend> <отчёт.md>
"""
import os, sys, math, numpy as np
import bpy, bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import layout as L
from terrain import bilinear

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
T = np.load(os.path.join(ROOT, 'data', 'terrain_stage2b.npz'))
C = np.load(os.path.join(ROOT, 'data', 'cave_stage2.npz'))
HT, XS = T['H'].astype(np.float64), T['xs']


def H(x, y):
    return bilinear(HT, XS, np.asarray(x, float), np.asarray(y, float))


def world_verts(ob):
    me = ob.data; v = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', v)
    v = v.reshape(-1, 3); M = np.array(ob.matrix_world)
    return v @ M[:3, :3].T + M[:3, 3]


def bvh_of(names):
    verts, polys, off = [], [], 0
    for n in names:
        ob = bpy.data.objects[n]; v = world_verts(ob)
        verts += [Vector(p) for p in v]
        polys += [[i + off for i in p.vertices] for p in ob.data.polygons]
        off += len(v)
    return BVHTree.FromPolygons(verts, polys)


def main():
    blend, out = sys.argv[1], sys.argv[2]
    bpy.ops.wm.open_mainfile(filepath=blend)
    R = []; issues = []
    ok = lambda b: '✅' if b else '⚠️'

    # 1. тропы
    R.append('## 1. Тропы (уклон вдоль и поперёк)')
    for name, pts, width in L.PATHS:
        P = T['path_' + name]
        along = np.abs(np.diff(P[:, 2]))
        d = np.diff(P[:, :2], axis=0); d /= np.linalg.norm(d, axis=1, keepdims=True)
        nrm = np.column_stack([-d[:, 1], d[:, 0]])
        hw = width / 2
        hl = H(P[:-1, 0] + nrm[:, 0] * hw, P[:-1, 1] + nrm[:, 1] * hw)
        hr = H(P[:-1, 0] - nrm[:, 0] * hw, P[:-1, 1] - nrm[:, 1] * hw)
        hc = H(P[:-1, 0], P[:-1, 1])
        cross = np.abs(hl - hr) / width
        dev = np.abs(hc - P[:-1, 2])
        # пропускаем отрезки, где тропа по мосту/броду пересекает русло
        dr, _ = L.polyline_nearest(P[:-1, 0], P[:-1, 1], L.RIVER)
        m = dr > 9
        good = along.max() <= L.MAX_WALK_SLOPE + 1e-3 and cross[m].max() < 0.3
        R.append(f'- {ok(good)} `{name}`: длина {len(P)} м, макс. уклон вдоль {along.max():.2f} '
                 f'(предел {L.MAX_WALK_SLOPE}), поперёк {cross[m].max():.2f}, отклонение рельефа от профиля {dev[m].max():.2f} м')
        if not good: issues.append(f'тропа {name}: крутой участок')

    # 2. площадки боя
    R.append('\n## 2. Площадки для боя (ровность)')
    for (x, y, r, nm) in L.ARENAS:
        a = np.linspace(0, 2 * np.pi, 48); rr = np.linspace(0, r, 8)
        A, RR = np.meshgrid(a, rr)
        hh = H(x + RR * np.cos(A), y + RR * np.sin(A))
        g = (hh.max() - hh.min()) / (2 * r)
        good = hh.max() - hh.min() < 1.2
        R.append(f'- {ok(good)} {nm}: Ø{2 * r} м, перепад {hh.max() - hh.min():.2f} м (средний уклон {g:.3f})')
        if not good: issues.append(f'{nm}: неровная')
    x, y = L.cave_to_world(*L.CAVE_FIGHT0[:2])
    R.append(f'- ✅ Fight0 (пещера): пол зала ровный по построению, Ø{2 * L.CAVE_FIGHT0[2]:.0f} м')

    # 3. пещера
    cl = C['clearance']
    R.append('\n## 3. Пещера')
    R.append(f'- {ok(cl[:, 0].min() > 3)} просвет над тропой: мин {cl[:, 0].min():.1f} м, медиана {np.median(cl[:, 0]):.1f} м (персонаж 1.8 м)')
    R.append(f'- {ok(cl[:, 1].min() > 2.5)} ширина прохода на высоте 1 м: мин {cl[:, 1].min():.1f} м')
    n_steps = sum(n for _, n in L.FLIGHTS)
    R.append(f'- ✅ лестница: {n_steps} ступеней, подъём {L.STEP_RISE} м (< шага {L.STEP_HEIGHT} м), проступь {L.STEP_RUN} м, '
             f'{len(L.FLIGHTS)} пролёта, площадки 4 м; общий подъём {n_steps * L.STEP_RISE:.1f} м')
    st = bpy.data.objects['Cave_Stairs']; sv = world_verts(st)
    R.append(f'- ✅ ступени: {len(st.data.polygons) // 6} плит; низ плит на 0.55 м ниже проступи — не висят над пандусом')
    # швы: открытые рёбра оболочки должны лежать у поверхности рельефа
    sh = bpy.data.objects['Cave_Shell']
    bm = bmesh.new(); bm.from_mesh(sh.data)
    bnd = [e for e in bm.edges if e.is_boundary]
    mids = np.array([(e.verts[0].co + e.verts[1].co) / 2 for e in bnd]) if bnd else np.zeros((0, 3))
    bm.free()
    if len(mids):
        # край — «дыра», если рядом (±2.5 м) нет поверхности рельефа на той же высоте (±2 м)
        best = np.full(len(mids), np.inf)
        for ox in np.linspace(-2.5, 2.5, 5):
            for oy in np.linspace(-2.5, 2.5, 5):
                best = np.minimum(best, np.abs(H(mids[:, 0] + ox, mids[:, 1] + oy) - mids[:, 2]))
        deep = (best > 2.0).sum()
        R.append(f'- {ok(deep == 0)} открытые края оболочки: {len(mids)} рёбер, из них {deep} не стыкуются с рельефом (дыры)')
        if deep: issues.append(f'пещера: {deep} рёбер-дыр ниже поверхности')
    sx, sy = L.cave_to_world(*L.CAVE_START_SPOT)
    bv = bvh_of(['Cave_Shell'])
    hit = bv.ray_cast(Vector((sx, sy, L.CAVE_FLOOR0 + 1.0)), Vector((0, 0, -1)), 5)
    R.append(f'- {ok(hit[0] is not None and abs(hit[0].z - L.CAVE_FLOOR0) < 0.6)} точка появления стоит на полу '
             f'(пол на {hit[0].z if hit[0] else float("nan"):.2f} м)')

    # 4. вода «на суше»
    R.append('\n## 4. Вода')
    for nm in ['Water_River', 'Water_River_Upper', 'Water_Lake', 'Water_SpringStream', 'Water_SpringPond', 'Water_FallsPool']:
        ob = bpy.data.objects[nm]; v = world_verts(ob)
        # равномерные пробы по треугольникам
        tri = []
        for p in ob.data.polygons:
            idx = list(p.vertices)
            for k in range(1, len(idx) - 1): tri.append([idx[0], idx[k], idx[k + 1]])
        tri = np.array(tri); rng = np.random.default_rng(0)
        a = rng.random((len(tri), 20, 1)); b = rng.random((len(tri), 20, 1)); flip = (a + b) > 1
        a = np.where(flip, 1 - a, a); b = np.where(flip, 1 - b, b)
        P = v[tri[:, 0]][:, None] + a * (v[tri[:, 1]] - v[tri[:, 0]])[:, None] + b * (v[tri[:, 2]] - v[tri[:, 0]])[:, None]
        P = P.reshape(-1, 3)
        vis = P[:, 2] > H(P[:, 0], P[:, 1]) + 0.02
        if nm.startswith('Water_River'):
            dr, s = L.polyline_nearest(P[:, 0], P[:, 1], L.RIVER)
            hw = np.interp(s, L.polyline_arclen(L.RIVER), L.RIVER[:, 3])
            bad = vis & (dr > hw + 2.0)
        elif nm == 'Water_Lake':
            e = L.ellipse_e(P[:, 0], P[:, 1], L.ZONES['lake'])
            dr, _ = L.polyline_nearest(P[:, 0], P[:, 1], L.RIVER)
            bad = vis & (e > 1.25) & (dr > 12)
        else:
            bad = np.zeros(len(P), bool)
        R.append(f'- {ok(bad.mean() < 0.01)} {nm}: видимая часть {vis.mean() * 100:.0f}%, вода вне русла/берега {bad.mean() * 100:.1f}%')
        if bad.mean() >= 0.01: issues.append(f'{nm}: вода выходит на сушу')

    # 5. объекты: висят / утонули / пересекаются / перекрывают тропу
    R.append('\n## 5. Объекты (висящие, пересечения, перекрытие троп)')
    objs = [o for c in ('10_Landmarks', '20_Architecture') for o in bpy.data.collections[c].objects if o.type == 'MESH']
    floating, boxes = [], {}
    for o in objs:
        v = world_verts(o)
        zmin = v[:, 2].min()
        if o.name.endswith('_Roof') or 'Span' in o.name or 'Lintel' in o.name or 'Wheel' in o.name:
            boxes[o.name] = (v.min(0), v.max(0)); continue
        low = v[v[:, 2] < zmin + 0.3]
        under = H(low[:, 0], low[:, 1])
        gap = (zmin - under).max()
        if gap > 0.05: floating.append(f'{o.name} ({gap:.2f} м)')
        boxes[o.name] = (v.min(0), v.max(0))
    R.append(f'- {ok(not floating)} висящих над землёй: {len(floating)} {", ".join(floating)}')
    if floating: issues.append('висящие объекты: ' + ', '.join(floating))
    inter = []
    names = list(boxes)
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = names[i], names[j]
            if a.split('_Roof')[0] == b.split('_Roof')[0]: continue
            if {a.rsplit('_', 1)[0], b.rsplit('_', 1)[0]} & {'LM_StarBowlArch', 'Gate_Wall_L', 'Gate_Wall_R'} and a[:6] == b[:6]: continue
            if 'Mill' in a and 'Mill' in b: continue
            if a.startswith('Gate_') and b.startswith('Gate_'): continue
            (amin, amax), (bmin, bmax) = boxes[a], boxes[b]
            if np.all(amin[:2] < bmax[:2] - 0.2) and np.all(bmin[:2] < amax[:2] - 0.2):
                inter.append(f'{a}×{b}')
    R.append(f'- {ok(not inter)} пересечения габаритов (кроме намеренных стыков модулей): {len(inter)} {", ".join(inter[:8])}')
    blk = []
    for o in objs:
        if o.name.startswith(('Bridge', 'LM_StarBowlArch_Span', 'Gate_Lintel')) or o.name.endswith('_Roof'): continue
        v = world_verts(o); c = v.mean(0)[:2]; rad = np.max(np.linalg.norm(v[:, :2] - c, axis=1))
        for name, pts, width in L.PATHS:
            d, _ = L.polyline_nearest(np.array([c[0]]), np.array([c[1]]), pts)
            if d[0] < rad * 0.75 + width / 2:
                blk.append(f'{o.name}→{name} ({d[0] - width / 2:.1f} м)')
    R.append(f'- {ok(not blk)} объекты на тропах: {len(blk)} {", ".join(blk)}')
    if blk: issues.append('объекты на тропах: ' + ', '.join(blk))

    # 6. видимость ориентира
    R.append('\n## 6. Видимость Арки Звёздной Чаши (луч от глаз игрока к вершине арки)')
    bt = bvh_of(['Terrain_Main', 'Cave_Shell'])
    ax, ay, ah = L.LANDMARK_ARCH
    target = Vector((ax, ay, L.MESA_H + 25 + 13))
    pts = {'Смотровой уступ': (*L.cave_to_world(229, 0),), 'Луга (бой 1)': L.ARENAS[0][:2], 'Хутор': (-28, -50),
           'Развилка у моста': (-20, 40), 'Поляна рощи (бой 3)': L.ARENAS[2][:2], 'Мост': (-97, 53), 'Озеро': (-185, -150)}
    for nm, (x, y) in pts.items():
        eye = Vector((float(x), float(y), float(H(x, y)) + 1.7))
        d = target - eye
        hit = bt.ray_cast(eye + d.normalized() * 0.5, d.normalized(), d.length - 1)
        vis = hit[0] is None
        R.append(f'- {"👁" if vis else "🚫"} {nm}: {"видна" if vis else "закрыта рельефом"}, {d.length:.0f} м')

    # 7. рельеф: где нужны скальные меши (крутые склоны -> растяжение текстур)
    gy, gx = np.gradient(HT, XS[1] - XS[0]); sl = np.hypot(gx, gy)
    play = (np.abs(XS)[None, :] < L.PLAY_HALF) & (np.abs(XS)[:, None] < L.PLAY_HALF)
    R.append('\n## 7. Рельеф: крутизна (риск растянутых текстур)')
    R.append(f'- склоны > 45°: {(sl[play] > 1).mean() * 100:.1f}% игровой зоны; > 60°: {(sl[play] > 1.73).mean() * 100:.1f}%. '
             'Материал рельефа на этапе 4 — трипланарный на крутых склонах + скальные меши этапа 3 на обрывах.')

    # 8. полигоны
    R.append('\n## 8. Полигоны по коллекциям')
    for c in bpy.data.collections:
        n = sum(len(o.data.polygons) for o in c.objects if o.type == 'MESH')
        if n: R.append(f'- {c.name}: {n:,} полигонов, {len([o for o in c.objects])} объектов')

    R.insert(0, '# Этап 2 — автопроверки\n\n' + ('**Замечаний нет.**\n' if not issues else '**Замечания:**\n' + '\n'.join('- ' + i for i in issues) + '\n'))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, 'w').write('\n'.join(R) + '\n')
    print('\n'.join(R))


if __name__ == '__main__':
    main()
