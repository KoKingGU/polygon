"""Этап 5: свет и атмосфера.

- Солнце: тёплый предвечерний свет с юго-запада (≈40° над горизонтом) — длинные тени, «сказочный» контровой свет
  на пути игрока к северу; цвет и направление пишутся в level JSON, чтобы Three.js светил так же.
- Небо: стилизованное (градиент горизонт→зенит, нарисованные облака, ореол солнца) — его же рендерим
  в equirect-картинку для фона в движке.
- Туман: по дальности и с ослаблением по высоте (низины и долина в дымке, вершины чище), считается
  в компоновщике из проходов Mist + Position — дёшево для Cycles и повторяется формулой в шейдере движка.
- Свечение (bloom) фонарей, рун и кристаллов.
Все числа — в ATMO, оттуда же их берёт экспорт.
"""
import math
import bpy
from mathutils import Vector

ATMO = {
    'sun_elevation_deg': 40.0,
    'sun_azimuth_deg': 228.0,            # откуда светит, от севера по часовой: 228° — юго-запад
    'sun_color': (1.0, 0.86, 0.66),      # линейный
    'sun_strength': 4.6,                 # Вт/м² Cycles; в Three.js → intensity ≈ 3.2 (см. export)
    'sun_angle_deg': 1.6,                # мягкость теней
    'sky_zenith': '#3f78c9', 'sky_mid': '#8fbfe8', 'sky_horizon': '#f2dfbf', 'sky_ground': '#c9cdbf',
    'sky_strength': 1.0,
    'cloud_color': '#fffaf0', 'cloud_shadow': '#c9cde0',
    'fog_color': '#bfd0e2',              # дымка — светло-голубая с тёплым подтоном у солнца
    'fog_sun_color': '#f4dcb4',
    'fog_distance': 650.0,               # м: на этой дальности туман ≈63% (1 - e^-1) у земли
    'fog_height0': 0.0,                  # м: ниже — полная плотность
    'fog_height_falloff': 140.0,         # м: каждые 140 м выше плотность падает в e раз
    'fog_max': 0.82,
    'bloom_threshold': 1.2, 'bloom_strength': 0.35, 'bloom_size': 0.55,
    'mist_depth': 4000.0,
}


def srgb(h):
    h = h.lstrip('#'); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


def sun_dir():
    """Единичный вектор НА солнце (мир Blender, Z вверх)."""
    el, az = math.radians(ATMO['sun_elevation_deg']), math.radians(ATMO['sun_azimuth_deg'])
    return Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)))


# ---------------------------------------------------------------- солнце
def sun():
    ob = bpy.data.objects.get('Light_Sun')
    if ob is None:
        ld = bpy.data.lights.new('Light_Sun', 'SUN'); ob = bpy.data.objects.new('Light_Sun', ld)
        bpy.data.collections['90_Lighting'].objects.link(ob)
    d = sun_dir()
    ob.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
    ob.data.energy = ATMO['sun_strength']; ob.data.color = ATMO['sun_color']
    ob.data.angle = math.radians(ATMO['sun_angle_deg'])
    return ob


# ---------------------------------------------------------------- небо
def sky():
    w = bpy.context.scene.world
    nt = w.node_tree; nt.nodes.clear()
    N = nt.nodes.new; Lk = nt.links.new

    def math_(op, a, b=None, v=None):
        m = N('ShaderNodeMath'); m.operation = op
        for k, x in enumerate((a, b)):
            if x is None: continue
            if isinstance(x, (int, float)): m.inputs[k].default_value = x
            else: Lk(x, m.inputs[k])
        if v is not None: m.inputs[1].default_value = v
        return m.outputs[0]

    def mix(f, a, b):
        m = N('ShaderNodeMix'); m.data_type = 'RGBA'; m.clamp_factor = True
        if isinstance(f, (int, float)): m.inputs[0].default_value = f
        else: Lk(f, m.inputs[0])
        for sock, x in ((m.inputs[6], a), (m.inputs[7], b)):
            if isinstance(x, tuple): sock.default_value = (*x, 1)
            else: Lk(x, sock)
        return m.outputs[2]

    tc = N('ShaderNodeTexCoord')
    nrm = N('ShaderNodeVectorMath'); nrm.operation = 'NORMALIZE'; Lk(tc.outputs['Generated'], nrm.inputs[0])
    D = nrm.outputs[0]
    sep = N('ShaderNodeSeparateXYZ'); Lk(D, sep.inputs[0]); z = sep.outputs['Z']

    # градиент: земля | горизонт → середина → зенит
    up = math_('POWER', math_('MAXIMUM', z, 0.0), 0.55)
    c_low = mix(math_('MINIMUM', math_('MULTIPLY', up, 3.2), 1.0), srgb(ATMO['sky_horizon']), srgb(ATMO['sky_mid']))
    col = mix(math_('POWER', up, 1.4), c_low, srgb(ATMO['sky_zenith']))
    col = mix(math_('MINIMUM', math_('MULTIPLY', math_('MAXIMUM', math_('MULTIPLY', z, -1.0), 0.0), 6.0), 1.0),
              col, srgb(ATMO['sky_ground']))

    # облака: проекция на «купол» uv = xy / (z + 0.15), мягкие кучевые пятна, у горизонта тают
    den = math_('ADD', math_('MAXIMUM', z, 0.0), 0.15)
    sxy = N('ShaderNodeCombineXYZ')
    Lk(math_('DIVIDE', sep.outputs['X'], den), sxy.inputs[0]); Lk(math_('DIVIDE', sep.outputs['Y'], den), sxy.inputs[1])
    sxy.inputs[2].default_value = 0.37
    nz = N('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 0.9; nz.inputs['Detail'].default_value = 5.0
    nz.inputs['Roughness'].default_value = 0.55; Lk(sxy.outputs[0], nz.inputs['Vector'])
    cov = N('ShaderNodeMapRange'); cov.inputs['From Min'].default_value = 0.52; cov.inputs['From Max'].default_value = 0.68
    Lk(nz.outputs['Fac'], cov.inputs['Value'])
    fade = N('ShaderNodeMapRange'); fade.inputs['From Min'].default_value = 0.02; fade.inputs['From Max'].default_value = 0.22
    Lk(z, fade.inputs['Value'])
    cloud = math_('MULTIPLY', cov.outputs['Result'], fade.outputs['Result'])
    shade = N('ShaderNodeMapRange'); shade.inputs['From Min'].default_value = 0.5; shade.inputs['From Max'].default_value = 0.8
    Lk(nz.outputs['Fac'], shade.inputs['Value'])
    ccol = mix(shade.outputs['Result'], srgb(ATMO['cloud_shadow']), srgb(ATMO['cloud_color']))
    col = mix(math_('MULTIPLY', cloud, 0.9), col, ccol)

    # ореол и диск солнца
    sd = sun_dir()
    dot = N('ShaderNodeVectorMath'); dot.operation = 'DOT_PRODUCT'; Lk(D, dot.inputs[0]); dot.inputs[1].default_value = sd
    glow = math_('MULTIPLY', math_('POWER', math_('MAXIMUM', dot.outputs['Value'], 0.0), 24.0), 0.55)
    disc = math_('MULTIPLY', math_('GREATER_THAN', dot.outputs['Value'], math.cos(math.radians(1.4))), 30.0)
    add = N('ShaderNodeMix'); add.data_type = 'RGBA'; add.blend_type = 'ADD'; add.inputs[0].default_value = 1.0
    Lk(col, add.inputs[6]); sunc = N('ShaderNodeRGB'); sunc.outputs[0].default_value = (*srgb('#ffe2b0'), 1)
    sc_ = N('ShaderNodeMix'); sc_.data_type = 'RGBA'; sc_.blend_type = 'MULTIPLY'; sc_.inputs[0].default_value = 1.0
    Lk(sunc.outputs[0], sc_.inputs[6])
    gsum = math_('ADD', glow, disc)
    gcomb = N('ShaderNodeCombineXYZ')
    for k in range(3): Lk(gsum, gcomb.inputs[k])
    Lk(gcomb.outputs[0], sc_.inputs[7]); Lk(sc_.outputs[2], add.inputs[7])

    bg = N('ShaderNodeBackground'); Lk(add.outputs[2], bg.inputs['Color'])
    bg.inputs['Strength'].default_value = ATMO['sky_strength']
    out = N('ShaderNodeOutputWorld'); Lk(bg.outputs[0], out.inputs['Surface'])
    w.name = 'World_EmberVale'
    return w


# ---------------------------------------------------------------- туман и свечение (компоновщик)
def compositor(sc):
    vl = sc.view_layers[0]
    vl.use_pass_mist = True; vl.use_pass_position = True
    w = sc.world; w.mist_settings.start = 0.0; w.mist_settings.depth = ATMO['mist_depth']
    w.mist_settings.falloff = 'LINEAR'
    ng = bpy.data.node_groups.get('Comp_EmberVale_Atmosphere')
    if ng: bpy.data.node_groups.remove(ng)
    ng = bpy.data.node_groups.new('Comp_EmberVale_Atmosphere', 'CompositorNodeTree')
    ng.interface.new_socket('Image', in_out='OUTPUT', socket_type='NodeSocketColor')
    sc.compositing_node_group = ng
    N = ng.nodes.new; Lk = ng.links.new
    rl = N('CompositorNodeRLayers'); rl.scene = sc

    def m(op, a, b=None):
        n = N('ShaderNodeMath'); n.operation = op
        for k, x in enumerate((a, b)):
            if x is None: continue
            if isinstance(x, (int, float)): n.inputs[k].default_value = x
            else: Lk(x, n.inputs[k])
        return n.outputs[0]

    mist = rl.outputs['Mist']
    dist = m('MULTIPLY', mist, ATMO['mist_depth'])
    f_d = m('SUBTRACT', 1.0, m('EXPONENT', m('DIVIDE', dist, -ATMO['fog_distance'])))
    sep = N('ShaderNodeSeparateXYZ'); Lk(rl.outputs['Position'], sep.inputs[0])
    hz = m('MAXIMUM', m('SUBTRACT', sep.outputs['Z'], ATMO['fog_height0']), 0.0)
    f_h = m('EXPONENT', m('DIVIDE', hz, -ATMO['fog_height_falloff']))
    not_sky = m('LESS_THAN', mist, 0.999)
    fog = m('MULTIPLY', m('MULTIPLY', m('MULTIPLY', f_d, f_h), not_sky), ATMO['fog_max'])

    mx = N('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.clamp_factor = True
    Lk(fog, mx.inputs[0]); Lk(rl.outputs['Image'], mx.inputs[6]); mx.inputs[7].default_value = (*srgb(ATMO['fog_color']), 1)

    gl = N('CompositorNodeGlare'); Lk(mx.outputs[2], gl.inputs['Image'])
    gl.inputs['Type'].default_value = 'Bloom'
    gl.inputs['Threshold'].default_value = ATMO['bloom_threshold']
    gl.inputs['Strength'].default_value = ATMO['bloom_strength']
    gl.inputs['Size'].default_value = ATMO['bloom_size']
    out = N('NodeGroupOutput'); Lk(gl.outputs['Image'], out.inputs[0])
    return ng


def lanterns():
    """Фонари днём — лёгкий акцент, в пещере — основной свет. Подкручиваем только наружные."""
    for ob in bpy.data.objects:
        if ob.type != 'LIGHT': continue
        if ob.name.startswith('Light_PathLantern'): ob.data.energy = 90; ob.data.shadow_soft_size = 0.15
        ob.data.use_shadow = not ob.name.startswith(('Light_StairLamp', 'Light_Cave_Crystals', 'Light_Secret_BehindWaterfall'))


def build():
    sc = bpy.context.scene
    sun(); sky(); compositor(sc); lanterns()
    print('atmosphere: sun el %.0f° az %.0f°, fog %.0f m / h %.0f m' % (ATMO['sun_elevation_deg'], ATMO['sun_azimuth_deg'],
                                                                     ATMO['fog_distance'], ATMO['fog_height_falloff']))
