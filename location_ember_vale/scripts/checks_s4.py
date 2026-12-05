"""Автопроверки этапа 4: всё из этапа 3 (постройки, детали, тропы, пещера, видимость) + растительность:
стволы на тропах и в воде, висящие/утонувшие инстансы, деревья на боевых площадках, кроны на линиях обзора,
треугольники с учётом инстансов.  Запуск: python checks_s4.py <blend> <отчёт.md>"""
import os, sys, math, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import checks_s3 as K
import layout as L

TREES = ('Tree_',)


def pts(ob):
    me = ob.data; n = len(me.vertices)
    P = np.empty(n * 3, np.float32); me.vertices.foreach_get('co', P); P = P.reshape(-1, 3).astype(float)
    S = np.empty(n * 3, np.float32); me.attributes['scl'].data.foreach_get('vector', S)
    return P, S.reshape(-1, 3)


def main():
    blend, out = sys.argv[1], sys.argv[2]
    sys.argv = [sys.argv[0], blend, out]
    K.main()                                                     # отчёт этапа 3 по той же сцене
    base = open(out).read().replace('# Этап 3 — автопроверки', '# Этап 4 — автопроверки')
    R, issues = [], []
    ok = K.ok
    veg = [o for o in bpy.data.collections['40_Vegetation'].objects if o.type == 'MESH' and 'scl' in o.data.attributes]
    R.append('\n## 7. Растительность')
    river_s = L.polyline_arclen(L.RIVER)
    for o in sorted(veg, key=lambda o: o.name):
        kit = o.get('kit', o.name); P, S = pts(o)
        g = K.H(P[:, 0], P[:, 1])
        flo = (P[:, 2] > g + 0.08).sum()
        deep = (P[:, 2] < g - 1.0).sum() if not kit.startswith(('Tree', 'Log')) else 0
        on_path = 0
        lim = 1.0 if kit.startswith(TREES) else (0.3 if kit.startswith(('Bush', 'Log', 'Fern')) else -0.3)
        for nm, pp, w in L.PATHS:
            d, _ = L.polyline_nearest(P[:, 0], P[:, 1], pp); on_path += int((d < w / 2 + lim).sum())
        wet = 0
        if not kit.startswith(('Reed', 'LilyPad')):
            dr, s = L.polyline_nearest(P[:, 0], P[:, 1], L.RIVER)
            hw = np.interp(s, river_s, L.RIVER[:, 3]); wl = np.interp(s, river_s, L.RIVER[:, 2])
            wet = int(((dr < hw) & (g < wl + 0.1)).sum() + ((g < L.LAKE_LEVEL + 0.05) & (L.ellipse_e(P[:, 0], P[:, 1], L.ZONES['lake']) < 1.4)).sum())
        arena = 0
        if kit.startswith(TREES + ('Bush', 'Log')):
            for (ax, ay, r, nm) in L.ARENAS: arena += int((np.hypot(P[:, 0] - ax, P[:, 1] - ay) < r).sum())
        if kit.startswith('LilyPad') or o.name.startswith('Cave_'): flo = deep = 0
        good = flo == 0 and on_path == 0 and wet == 0 and arena == 0 and deep == 0
        R.append(f'- {ok(good)} `{o.name}`: {len(P)} шт.; висят {flo}, утонули {deep}, на тропе {on_path}, в воде {wet}, на площадке боя {arena}')
        if not good: issues.append(f'{o.name}: висят {flo}/тропа {on_path}/вода {wet}/арена {arena}')
    # кроны на линиях обзора: шар кроны против луча «глаза → вершина арки»
    from s4_vegetation import sightlines
    crowns = []
    for o in veg:
        kit = o.get('kit', '')
        if not kit.startswith(TREES): continue
        P, S = pts(o); hh = {'Tree_TealPine': 17, 'Tree_GoldBirch': 11, 'Tree_Willow': 9}.get(kit, 13); cr = {'Tree_TealPine': 3.4, 'Tree_GoldBirch': 2.6}.get(kit, 4.6)
        for p, s in zip(P, S[:, 0]): crowns.append((p[0], p[1], p[2] + hh * 0.65 * s, cr * s))
    C = np.array(crowns); blocked = 0; segs = sightlines()
    for a, b in segs:
        d = b - a; ln = np.linalg.norm(d); u = d / ln
        t = np.clip((C[:, :3] - a) @ u, 0, ln); q = a + np.outer(t, u)
        if (np.linalg.norm(C[:, :3] - q, axis=1) < C[:, 3] * 0.8).any(): blocked += 1
    R.append(f'- {ok(blocked == 0)} линий обзора на арку/водопад, перекрытых кронами: {blocked} из {len(segs)}')
    if blocked: issues.append(f'кроны перекрывают {blocked} линий обзора')
    # треугольники
    dg = bpy.context.evaluated_depsgraph_get(); tri = {}
    for oi in dg.object_instances:
        ob = oi.object
        if ob.type != 'MESH' or ob.name.endswith('_COL'): continue
        holder = (oi.parent if oi.is_instance and oi.parent else ob).original
        cn = holder.users_collection[0].name if holder.users_collection else '?'
        if cn.startswith('Kit_') or cn == '70_Collision': continue
        tri[cn] = tri.get(cn, 0) + sum(len(p.vertices) - 2 for p in ob.data.polygons)
    R.append('\n## 8. Треугольники с учётом инстансов (до LOD/отсечения этапа 5)')
    for k in sorted(tri): R.append(f'- {k}: {tri[k]:,}')
    R.append(f'- **всего: {sum(tri.values()):,}**; трава и цветы на этапе 5 — только в радиусе ~60 м от игрока, деревья — LOD/импостеры')
    head, rest = base.split('\n', 1)
    status = '**Замечаний нет.**' if ('**Замечаний нет.**' in base and not issues) else '**Замечания:**\n' + '\n'.join('- ' + i for i in issues)
    rest = rest.replace('**Замечаний нет.**', status) if '**Замечаний нет.**' in rest else rest.replace('**Замечания:**', status, 1)
    open(out, 'w').write(head + '\n' + rest + '\n'.join(R) + '\n')
    print('\n'.join(R)); print(status)


if __name__ == '__main__':
    main()
