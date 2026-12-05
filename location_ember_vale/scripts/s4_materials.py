"""Этап 4: материалы. Рельеф получает цвет зон + маски слоёв в атрибутах вершин (их же прочитает движок:
Col — цвет почвы/травы зоны, Mask — R тропа, G скала, B песок/ил, A снег), шейдер смешивает слои шумом
в мировых координатах (без UV — нет растяжения на обрывах). Вода, водопад, камень пещеры, фоновые горы."""
import math, numpy as np
import bpy
from s3_common import *
import layout as L
from layout import smoothstep

TD = np.load(os.path.join(ROOT, 'data', 'terrain_stage2b.npz'))


# ------------------------------------------------------------------ узлы
class NT:
    """Мини-обёртка для сборки шейдеров."""
    def __init__(self, name):
        m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
        m.use_nodes = True; self.m = m; self.nt = m.node_tree; self.nt.nodes.clear()
        self.out = self.node('ShaderNodeOutputMaterial'); self.bsdf = self.node('ShaderNodeBsdfPrincipled')
        self.link(self.bsdf.outputs[0], self.out.inputs[0])
        self.pos = self.node('ShaderNodeNewGeometry')

    def node(self, t, **kw):
        n = self.nt.nodes.new(t)
        for k, v in kw.items():
            if k in n.inputs: n.inputs[k].default_value = v
            else: setattr(n, k, v)
        return n

    def link(self, a, b): self.nt.links.new(a, b)

    def val(self, x):
        if isinstance(x, (int, float)):
            n = self.node('ShaderNodeValue'); n.outputs[0].default_value = x; return n.outputs[0]
        return x

    def noise(self, scale, detail=4, rough=0.55, vec=None, dim='3D'):
        n = self.node('ShaderNodeTexNoise', noise_dimensions=dim)
        n.inputs['Scale'].default_value = scale; n.inputs['Detail'].default_value = detail; n.inputs['Roughness'].default_value = rough
        self.link(vec if vec is not None else self.pos.outputs['Position'], n.inputs['Vector'])
        return n.outputs['Fac']

    def voronoi(self, scale, out='Distance'):
        n = self.node('ShaderNodeTexVoronoi'); n.inputs['Scale'].default_value = scale
        self.link(self.pos.outputs['Position'], n.inputs['Vector']); return n.outputs[out]

    def math(self, op, a, b=None, clamp=False):
        n = self.node('ShaderNodeMath', operation=op); n.use_clamp = clamp
        self.link(self.val(a), n.inputs[0])
        if b is not None: self.link(self.val(b), n.inputs[1])
        return n.outputs[0]

    def mrange(self, v, a, b, c=0.0, d=1.0, smooth=True):
        n = self.node('ShaderNodeMapRange', interpolation_type='SMOOTHSTEP' if smooth else 'LINEAR')
        n.inputs['From Min'].default_value = a; n.inputs['From Max'].default_value = b
        n.inputs['To Min'].default_value = c; n.inputs['To Max'].default_value = d
        self.link(v, n.inputs['Value']); return n.outputs['Result']

    def mix(self, f, a, b, mode='MIX'):
        n = self.node('ShaderNodeMix', data_type='RGBA', blend_type=mode)
        self.link(self.val(f) if not isinstance(f, (int, float)) else self.val(f), n.inputs['Factor'])
        for sock, v in (('A', a), ('B', b)):
            if isinstance(v, (list, tuple)): n.inputs[sock].default_value = v
            else: self.link(v, n.inputs[sock])
        return n.outputs['Result']

    def rgb(self, h):
        n = self.node('ShaderNodeRGB'); n.outputs[0].default_value = hexc(h); return n.outputs[0]

    def attr(self, name, out='Color'):
        n = self.node('ShaderNodeAttribute', attribute_name=name); return n.outputs[out]

    def sep(self, v):
        n = self.node('ShaderNodeSeparateColor'); self.link(v, n.inputs[0]); return n.outputs

    def bump(self, h, strength=0.3, dist=0.2):
        n = self.node('ShaderNodeBump'); n.inputs['Strength'].default_value = strength; n.inputs['Distance'].default_value = dist
        self.link(h, n.inputs['Height']); self.link(n.outputs['Normal'], self.bsdf.inputs['Normal'])


# ------------------------------------------------------------------ рельеф
def terrain_layers():
    H = TD['H'].astype(np.float64); xs = TD['xs']
    m = {k[2:]: TD[k].astype(np.float64) for k in TD.files if k.startswith('m_')}
    X, Y = np.meshgrid(xs, xs)
    gy, gx = np.gradient(H, xs[1] - xs[0]); sl = np.hypot(gx, gy)
    macro = L.fbm(X, Y, scale=90, octaves=4, seed=401)          # -1..1, крупные пятна оттенка
    c = np.zeros(H.shape + (3,))
    def put(col, w):
        nonlocal c; w = np.clip(w, 0, 1)[..., None]; c = c * (1 - w) + np.array(col) * w
    # трава: сочная зелень с тёплыми/холодными пятнами
    c[:] = np.array((0.42, 0.62, 0.20))
    put((0.60, 0.68, 0.22), smoothstep(0.0, 0.6, macro) * 0.8)
    put((0.27, 0.52, 0.24), smoothstep(-0.1, -0.6, macro) * 0.8)
    put((0.92, 0.58, 0.20), m['meadows'] * (0.85 + 0.15 * smoothstep(-0.4, 0.4, macro)))   # рыжие луга
    put((0.78, 0.44, 0.17), m['meadows'] * smoothstep(0.1, 0.6, macro) * 0.6)
    put((0.62, 0.26, 0.16), m['grove'] * 0.92)                                              # опад багряной рощи
    put((0.72, 0.36, 0.18), m['grove'] * smoothstep(0.0, 0.6, macro) * 0.5)
    put((0.20, 0.38, 0.20), m['wildwood'])                                                   # тёмный лесной мох
    put((0.50, 0.56, 0.30), m['highlands'] * 0.8)
    put((0.78, 0.68, 0.42), m['mesa'] * 0.9)
    put((0.55, 0.62, 0.26), m['hamlet'] * 0.6)
    put((0.46, 0.47, 0.42), np.maximum(m['massif'], m['ring']) * smoothstep(0.3, 0.9, sl) * 0.6)
    col = c
    path = np.clip(m['path'], 0, 1)
    rock = smoothstep(0.62, 1.05, sl) * (1 - path)
    rock = np.maximum(rock, smoothstep(160, 230, H) * 0.7)                                 # высокогорье — камень
    sand = np.clip(np.maximum(m['riverbank'] * 0.85, m['shore']), 0, 1) * (1 - rock)
    sand = np.maximum(sand, (H < -0.3).astype(float))                                        # дно озера — ил
    snow = smoothstep(205, 245, H) * smoothstep(1.5, 0.8, sl)
    mask = np.stack([path, rock, sand, snow], -1)
    col = np.where(col > 0.04045, ((col + 0.055) / 1.055) ** 2.4, col / 12.92)   # sRGB -> линейный
    return col, mask


def terrain(mats):
    ob = bpy.data.objects['Terrain_Main']; me = ob.data
    col, mask = terrain_layers()
    # сетка этапа 2: вершины в порядке meshgrid (Y — строки, X — столбцы)
    for nm, arr in (('Col', np.concatenate([col.reshape(-1, 3), np.ones((col.size // 3, 1))], 1)), ('Mask', mask.reshape(-1, 4))):
        if nm in me.color_attributes: me.color_attributes.remove(me.color_attributes[nm])
        a = me.color_attributes.new(nm, 'FLOAT_COLOR', 'POINT')
        a.data.foreach_set('color', np.asarray(arr, np.float32).ravel())   # линейные значения
    me.polygons.foreach_set('use_smooth', np.ones(len(me.polygons), bool))
    n = NT('M_Terrain')
    P = n.pos.outputs['Position']
    base = n.attr('Col')
    mk = n.sep(n.attr('Mask'))
    # 1) трава/почва зоны: средний и мелкий шум, «мазки» травы
    v1 = n.mrange(n.noise(0.06, 3), 0.3, 0.7, 0.86, 1.12)
    v2 = n.mrange(n.noise(0.9, 2), 0.35, 0.65, 0.93, 1.07)
    g = n.mix(1.0, base, v1, 'MULTIPLY'); g = n.mix(1.0, g, v2, 'MULTIPLY')
    tint = n.mrange(n.noise(0.025, 2), 0.45, 0.7)
    g = n.mix(n.math('MULTIPLY', tint, 0.25), g, n.rgb('#e7c75a'), 'MIX')               # солнечные проплешины
    # 2) песок/ил
    sand = n.mix(n.mrange(n.noise(1.6, 3), 0.3, 0.7), n.rgb('#cdb383'), n.rgb('#a8916a'))
    fs = n.mrange(n.math('ADD', mk[2], n.math('SUBTRACT', n.noise(0.35, 3), 0.5)), 0.35, 0.6)
    g = n.mix(fs, g, sand)
    # 3) тропа: утоптанная земля с камешками, рваный край
    vor = n.voronoi(2.2)
    dirt = n.mix(n.mrange(vor, 0.05, 0.25), n.rgb('#9c7b57'), n.rgb('#c49a68'))
    fp = n.mrange(n.math('ADD', mk[0], n.math('MULTIPLY', n.math('SUBTRACT', n.noise(0.5, 3), 0.5), 0.8)), 0.45, 0.62)
    g = n.mix(fp, g, dirt)
    # 4) скала: слоистая (полосы по высоте), пятна лишайника
    zz = n.node('ShaderNodeSeparateXYZ'); n.link(P, zz.inputs[0])
    # слоистость: шум, сжатый по горизонтали, — неровные пласты вместо правильных полос
    sq = n.node('ShaderNodeVectorMath', operation='MULTIPLY'); sq.inputs[1].default_value = (0.04, 0.04, 0.35)
    n.link(P, sq.inputs[0])
    strata = n.mrange(n.noise(1.0, 3, vec=sq.outputs[0]), 0.3, 0.7, 0.9, 1.07)
    rockc = n.mix(n.mrange(n.noise(0.05, 3), 0.3, 0.7), n.rgb('#7f766c'), n.rgb('#b4a592'))
    rockc = n.mix(n.math('MULTIPLY', n.mrange(n.noise(0.012, 2), 0.45, 0.65), 0.5), rockc, n.rgb('#9a8f9e'))   # холодные пятна
    rockc = n.mix(1.0, rockc, strata, 'MULTIPLY')
    lich = n.mrange(n.noise(0.4, 3), 0.6, 0.72)
    rockc = n.mix(n.math('MULTIPLY', lich, 0.6), rockc, n.rgb('#9aa84a'))
    fr = n.mrange(n.math('ADD', mk[1], n.math('MULTIPLY', n.math('SUBTRACT', n.noise(0.22, 4), 0.5), 0.9)), 0.42, 0.6)
    g = n.mix(fr, g, rockc)
    # 5) снег на пологих вершинах
    fsn = n.mrange(n.math('ADD', n.attr('Mask', 'Alpha'), n.math('MULTIPLY', n.math('SUBTRACT', n.noise(0.1, 3), 0.5), 0.6)), 0.4, 0.55)
    g = n.mix(fsn, g, n.rgb('#f3f6fb'))
    n.link(g, n.bsdf.inputs['Base Color'])
    n.link(n.mrange(fr, 0, 1, 0.92, 0.75, False), n.bsdf.inputs['Roughness'])
    n.bump(n.math('ADD', n.math('MULTIPLY', n.noise(0.3, 2), fr), n.math('MULTIPLY', vor, fp)), 0.25, 0.3)
    me.materials.clear(); me.materials.append(n.m)


def far_ring():
    ob = bpy.data.objects['Terrain_FarRing_Backdrop']; me = ob.data
    v = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', v); v = v.reshape(-1, 3)
    z = v[:, 2]; r = np.hypot(v[:, 0], v[:, 1])
    c = np.zeros((len(v), 4)); c[:, 3] = 1
    forest = np.array((0.10, 0.26, 0.20)); rock = np.array((0.42, 0.40, 0.42)); snow = np.array((0.92, 0.94, 0.98))
    t1 = smoothstep(150, 260, z)[:, None]; t2 = smoothstep(300, 360, z)[:, None]
    c[:, :3] = forest * (1 - t1) + rock * t1; c[:, :3] = c[:, :3] * (1 - t2) + snow * t2
    c[:, :3] = c[:, :3] ** 2.2
    if 'Col' in me.color_attributes: me.color_attributes.remove(me.color_attributes['Col'])
    a = me.color_attributes.new('Col', 'FLOAT_COLOR', 'POINT'); a.data.foreach_set('color', c.astype(np.float32).ravel())
    n = NT('M_Backdrop_Mountains')
    g = n.mix(1.0, n.attr('Col'), n.mrange(n.noise(0.01, 4), 0.3, 0.7, 0.8, 1.15), 'MULTIPLY')
    n.link(g, n.bsdf.inputs['Base Color']); n.bsdf.inputs['Roughness'].default_value = 0.95
    me.materials.clear(); me.materials.append(n.m)


def water():
    n = NT('M_Water')
    # глубже — темнее бирюза; лёгкая рябь бампом
    rip = n.noise(0.7, 3, vec=None)
    n.link(n.mix(n.mrange(n.noise(0.05, 2), 0.3, 0.7), n.rgb('#0f5a63'), n.rgb('#1b7f86')), n.bsdf.inputs['Base Color'])
    n.bsdf.inputs['Roughness'].default_value = 0.04
    n.bsdf.inputs['Coat Weight'].default_value = 0.6
    n.bump(rip, 0.12, 0.1)
    for ob in bpy.data.collections['60_Water'].objects:
        if ob.type == 'MESH' and ob.name != 'Water_Waterfall':
            ob.data.materials.clear(); ob.data.materials.append(n.m)
    f = NT('M_Waterfall')
    P = f.pos.outputs['Position']
    # вытянутые вниз струи: шум со сжатым Z
    sc = f.node('ShaderNodeVectorMath', operation='MULTIPLY'); sc.inputs[1].default_value = (1.6, 1.6, 0.08)
    f.link(P, sc.inputs[0])
    streak = f.mrange(f.noise(2.0, 4, vec=sc.outputs[0]), 0.35, 0.7)
    f.link(f.mix(streak, f.rgb('#7fd3e0'), f.rgb('#f4fbff')), f.bsdf.inputs['Base Color'])
    f.bsdf.inputs['Emission Color'].default_value = hexc('#cdefff'); f.link(f.math('MULTIPLY', streak, 0.6), f.bsdf.inputs['Emission Strength'])
    f.bsdf.inputs['Roughness'].default_value = 0.25
    w = bpy.data.objects['Water_Waterfall']; w.data.materials.clear(); w.data.materials.append(f.m)


def cave():
    n = NT('M_Cave_WetRock')
    P = n.pos.outputs['Position']
    nz = n.node('ShaderNodeSeparateXYZ'); n.link(n.pos.outputs['Normal'], nz.inputs[0])
    base = n.mix(n.mrange(n.noise(0.25, 5), 0.3, 0.7), n.rgb('#3b4452'), n.rgb('#66707c'))
    floor = n.mrange(nz.outputs['Z'], 0.55, 0.85)
    base = n.mix(n.math('MULTIPLY', floor, 0.8), base, n.rgb('#7d7062'))            # тёплый пол из глины
    moss = n.math('MULTIPLY', n.mrange(n.noise(0.5, 3), 0.55, 0.68), n.mrange(nz.outputs['Z'], 0.2, 0.6))
    base = n.mix(n.math('MULTIPLY', moss, 0.7), base, n.rgb('#3f6b4a'))
    mineral = n.mrange(n.voronoi(0.9, 'Distance'), 0.0, 0.08)
    base = n.mix(n.math('MULTIPLY', n.math('SUBTRACT', 1, mineral), 0.25), base, n.rgb('#5fd6c0'))  # прожилки
    n.link(base, n.bsdf.inputs['Base Color'])
    # мокрые потёки: гладкие места на стенах и у воды
    zz = n.node('ShaderNodeSeparateXYZ'); n.link(P, zz.inputs[0])
    wet = n.math('MAXIMUM', n.mrange(zz.outputs['Z'], L.CAVE_WATER + 0.9, L.CAVE_WATER + 0.15), n.math('MULTIPLY', n.mrange(n.noise(0.6, 3), 0.6, 0.72), 0.6))
    n.link(n.mrange(wet, 0, 1, 0.72, 0.18, False), n.bsdf.inputs['Roughness'])
    n.bump(n.noise(0.7, 6), 0.45, 0.4)
    for nm in ('Cave_Shell',):
        o = bpy.data.objects[nm]; o.data.materials.clear(); o.data.materials.append(n.m)
    s = NT('M_Cave_StairStone')
    s.link(s.mix(s.mrange(s.noise(0.8, 4), 0.3, 0.7), s.rgb('#8a7b66'), s.rgb('#b3a184')), s.bsdf.inputs['Base Color'])
    s.bsdf.inputs['Roughness'].default_value = 0.6; s.bump(s.noise(2.0, 4), 0.25, 0.1)
    o = bpy.data.objects['Cave_Stairs']; o.data.materials.clear(); o.data.materials.append(s.m)
    # натёки — тот же мокрый камень, чуть светлее (материал набора M_Rock_Cave)
    rc = bpy.data.materials.get('M_Rock_Cave')
    if rc:
        for ob in bpy.data.objects:
            if ob.type == 'MESH' and ob.name.startswith(('KIT_Cave_', 'Cave_Stalac', 'Cave_Stalag', 'Cave_Column')):
                for sl in ob.material_slots:
                    if sl.material == rc: sl.material = n.m
        for me in bpy.data.meshes:
            if me.name.startswith('KIT_Cave_'):
                me.materials.clear(); me.materials.append(n.m)


def lantern_glow():
    for m in bpy.data.materials:
        if m.name == 'M_LanternGlow' and m.node_tree:
            b = m.node_tree.nodes.get('Principled BSDF')
            if b: b.inputs['Emission Strength'].default_value = 18


def build(mats):
    terrain(mats); far_ring(); water(); cave(); lantern_glow()
    print('materials: terrain layers, backdrop, water, waterfall, cave')
