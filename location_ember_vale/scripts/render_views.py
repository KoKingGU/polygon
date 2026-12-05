"""Рендеры для проверки этапа: вид сверху + кадры «из-за плеча» игрока.
Запуск: python render_views.py <blend> <папка_вывода> [имена кадров...]
"""
import os, sys, math, time, numpy as np
import bpy
from mathutils import Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import layout as L
from terrain import bilinear

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
T = np.load(os.path.join(ROOT, 'data', 'terrain_stage2b.npz'))
HT, XS = T['H'].astype(np.float64), T['xs']


def gz(x, y):
    return float(bilinear(HT, XS, np.array([x]), np.array([y]))[0])


def cw(u, v):
    x, y = L.cave_to_world(u, v); return float(x), float(y)


def cave_floor(u):
    return float(L.gorge_floor(u))


# имя: (позиция игрока x, y, z | None, цель x, y, z, экспозиция, сэмплы, фокусное)
def shots():
    s = {}
    p = cw(6, 7); t = cw(45, 4)
    s['01_cave_start'] = (*p, L.CAVE_FLOOR0, *t, 9.0, 1.0, 64, 20)
    p = cw(74, -3); t = cw(24, 2)
    s['02_cave_hall_lightwell'] = (*p, cave_floor(74), *t, 11.0, 1.0, 64, 20)
    p = cw(103, -4); t = cw(140, 0)
    s['03_cave_arch_to_gorge'] = (*p, cave_floor(103), *t, 13.0, 2.0, 64, 22)
    p = cw(151.5, 3); t = cw(186, 5)
    s['04_gorge_stairs'] = (*p, cave_floor(151.5), *t, 30.0, 1.6, 64, 20)
    p = cw(229, 0)
    s['05_overlook_reveal'] = (*p, None, -10, 120, 25, 0.0, 24, 22)
    s['06_meadows_to_mesa'] = (108, -188, None, -10, 214, 50, 0.0, 24, 24)
    s['07_hamlet_ford'] = (-12, -80, None, -50, -25, 6, 0.0, 24, 24)
    s['08_canyon_waterfall'] = (-188, 136, None, -251, 221, 30, 0.0, 24, 24)
    s['09_mesa_arena_gate'] = (-8, 172, None, 30, 300, 55, 0.0, 24, 24)
    s['10_grove_clearing'] = (90, 100, None, 140, 150, 24, 0.0, 24, 24)
    s['11_falls_close'] = (-226, 190, None, -252, 224, 32, 0.0, 24, 22)
    s['12_arch_starbowl'] = (4, 176, None, -10, 214, 60, 0.0, 24, 18)
    s['13_gate_pass'] = (46.5, 348, None, 48.6, 382, 58, 0.0, 24, 24)
    s['14_bridge_canyon'] = (-66, 34, None, -100, 55, 7, 0.0, 24, 24)
    s['15_lake_pier'] = (-184.6, -157.0, 7.4, -188, -195, 0.0, 0.0, 24, 20)
    s['16_sunken_shrine'] = (-185, -177, 0.75, -215, -240, 1.0, 0.0, 24, 30)
    s['17_hermit_hollow'] = (287.2, 170.3, None, 277, 178, 37.6, 0.0, 24, 22)
    return s


def setup(sc, w=1280, h=720, samples=24):
    sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'
    sc.cycles.samples = samples; sc.cycles.use_adaptive_sampling = True
    sc.cycles.use_denoising = True
    try: sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    except Exception: pass
    sc.cycles.max_bounces = 4; sc.cycles.diffuse_bounces = 2; sc.cycles.glossy_bounces = 2
    sc.cycles.transmission_bounces = 2; sc.cycles.volume_bounces = 0
    sc.render.resolution_x, sc.render.resolution_y = w, h; sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = 'PNG'
    sc.view_settings.view_transform = 'AgX'
    try: sc.view_settings.look = 'AgX - Punchy'
    except Exception: pass


def camera(sc):
    cam = bpy.data.objects.get('Cam_Review')
    if not cam:
        cd = bpy.data.cameras.new('Cam_Review'); cam = bpy.data.objects.new('Cam_Review', cd)
        sc.collection.objects.link(cam)
    sc.camera = cam; cam.data.clip_start = 0.1; cam.data.clip_end = 6000
    return cam


def look_at(ob, target):
    d = Vector(target) - ob.location
    ob.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()


def render_top(sc, out):
    setup(sc, 1400, 1400, 16)
    cam = camera(sc); cam.data.type = 'ORTHO'; cam.data.ortho_scale = 1000
    cam.location = (0, 0, 1200); cam.rotation_euler = (0, 0, 0)
    sc.view_settings.exposure = 0.0
    hide(['99_Scale_Reference'], True)
    sc.render.filepath = os.path.join(out, '00_top.png')
    t = time.time(); bpy.ops.render.render(write_still=True); print('top', round(time.time() - t), 's')
    hide(['99_Scale_Reference'], False)


def hide(colls, flag):
    for n in colls:
        c = bpy.data.collections.get(n)
        if c: c.hide_render = flag


def render_shot(sc, out, name, spec):
    px, py, pz, tx, ty, tz, expo, samples, lens = spec
    outdoor = pz is None or pz > gz(px, py) - 1.0     # в пещере рельеф над головой — не поднимаем камеру
    if pz is None: pz = gz(px, py)
    setup(sc, 1280, 720, samples)
    cam = camera(sc); cam.data.type = 'PERSP'; cam.data.lens = lens
    d = Vector((tx - px, ty - py, 0)).normalized(); right = Vector((d.y, -d.x, 0))
    cam.location = Vector((px, py, pz)) - d * 4.2 + right * 0.7 + Vector((0, 0, 2.05))
    if outdoor: cam.location.z = max(cam.location.z, gz(cam.location.x, cam.location.y) + 1.2)   # камера не уходит под рельеф
    look_at(cam, (tx, ty, tz))
    hum = bpy.data.objects['Ref_Human_1p8m']
    hum.location = (px, py, pz); hum.rotation_euler = (0, 0, math.atan2(d.y, d.x) - math.pi / 2)
    sc.view_settings.exposure = expo
    sc.render.filepath = os.path.join(out, name + '.png')
    t = time.time(); bpy.ops.render.render(write_still=True); print(name, round(time.time() - t), 's')


def shot_camera(spec):
    """Положение камеры и цель кадра (как в render_shot), в координатах Blender."""
    px, py, pz, tx, ty, tz, expo, samples, lens = spec
    outdoor = pz is None or pz > gz(px, py) - 1.0
    if pz is None: pz = gz(px, py)
    d = Vector((tx - px, ty - py, 0)).normalized(); right = Vector((d.y, -d.x, 0))
    loc = Vector((px, py, pz)) - d * 4.2 + right * 0.7 + Vector((0, 0, 2.05))
    if outdoor: loc.z = max(loc.z, gz(loc.x, loc.y) + 1.2)
    return loc, Vector((tx, ty, tz)), lens, Vector((px, py, pz))


def dump_shots(path):
    """Те же точки обзора для просмотрщика Three.js (координаты Three: x, z → y, −y → z)."""
    import json
    t3 = lambda v: [round(v.x, 2), round(v.z, 2), round(-v.y, 2)]
    J = {}
    for name, spec in shots().items():
        loc, tgt, lens, player = shot_camera(spec)
        J[name] = {'camera': t3(loc), 'target': t3(tgt), 'lens': lens, 'player': t3(player)}
    with open(path, 'w') as f: json.dump(J, f, indent=1)
    print('shots →', path)


def main():
    if sys.argv[1] == '--dump-shots':
        dump_shots(sys.argv[2]); return
    blend, out = sys.argv[1], sys.argv[2]
    only = sys.argv[3:]
    bpy.ops.wm.open_mainfile(filepath=blend)
    sc = bpy.context.scene
    os.makedirs(out, exist_ok=True)
    if not only or 'top' in only:
        render_top(sc, out)
    for name, spec in shots().items():
        if only and not any(name.startswith(o) for o in only): continue
        render_shot(sc, out, name, spec)


if __name__ == '__main__':
    main()
