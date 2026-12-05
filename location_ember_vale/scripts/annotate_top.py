"""Подписи на рендере сверху: зоны, тропы, площадки, тайники, пещера (контур), точки кадров.
Запуск: python annotate_top.py <00_top.png> <out.png>
"""
import os, sys, numpy as np
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import layout as L

FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
FB = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'


def main(src, dst):
    im = Image.open(src).convert('RGB'); W = im.size[0]; k = W / 1000.0
    P = lambda x, y: ((x + 500) * k, (500 - y) * k)
    d = ImageDraw.Draw(im, 'RGBA')
    f = ImageFont.truetype(FONT, 15); fb = ImageFont.truetype(FB if os.path.exists(FB) else FONT, 18)

    def label(x, y, t, font=f, fill=(255, 255, 255), bg=(0, 0, 0, 150), dx=8, dy=-10):
        px, py = P(x, y); bb = d.textbbox((px + dx, py + dy), t, font=font)
        d.rectangle([bb[0] - 3, bb[1] - 2, bb[2] + 3, bb[3] + 2], fill=bg); d.text((px + dx, py + dy), t, font=font, fill=fill)

    # игровая граница
    a = P(-L.PLAY_HALF, L.PLAY_HALF); b = P(L.PLAY_HALF, -L.PLAY_HALF)
    for i in range(0, int(b[0] - a[0]), 16):
        d.line([(a[0] + i, a[1]), (a[0] + i + 8, a[1])], fill=(255, 255, 255, 180), width=2)
        d.line([(a[0] + i, b[1]), (a[0] + i + 8, b[1])], fill=(255, 255, 255, 180), width=2)
        d.line([(a[0], a[1] + i), (a[0], a[1] + i + 8)], fill=(255, 255, 255, 180), width=2)
        d.line([(b[0], a[1] + i), (b[0], a[1] + i + 8)], fill=(255, 255, 255, 180), width=2)
    # контур пещеры (под землёй)
    for (U, V) in [(L.HALL[:, 0], L.HALL[:, 1] + L.HALL[:, 2]), (L.HALL[:, 0], L.HALL[:, 1] - L.HALL[:, 2])]:
        xs, ys = L.cave_to_world(U, V); d.line([P(x, y) for x, y in zip(xs, ys)], fill=(120, 230, 255, 230), width=3)
    xs, ys = L.cave_to_world(L.GROTTO[:, 1], L.GROTTO[:, 0]); d.line([P(x, y) for x, y in zip(xs, ys)], fill=(180, 140, 255, 230), width=4)
    xs, ys = L.cave_to_world(L.GORGE[:, 0], L.GORGE[:, 1]); d.line([P(x, y) for x, y in zip(xs, ys)], fill=(255, 210, 120, 230), width=4)
    # площадки и тайники
    for (x, y, r, nm) in L.ARENAS:
        px, py = P(x, y); rr = r * k; d.ellipse([px - rr, py - rr, px + rr, py + rr], outline=(255, 70, 50, 255), width=3)
    cx, cy = L.cave_to_world(*L.CAVE_FIGHT0[:2]); px, py = P(cx, cy); rr = L.CAVE_FIGHT0[2] * k
    d.ellipse([px - rr, py - rr, px + rr, py + rr], outline=(255, 70, 50, 255), width=3)
    for (x, y, nm) in L.SECRETS + [(*L.cave_to_world(56, 50), 'грот грибов')]:
        px, py = P(x, y); d.polygon([(px, py - 9), (px + 9, py), (px, py + 9), (px - 9, py)], fill=(170, 90, 255, 255), outline=(0, 0, 0))
    sx, sy = L.cave_to_world(*L.CAVE_START_SPOT); px, py = P(sx, sy)
    d.ellipse([px - 9, py - 9, px + 9, py + 9], fill=(255, 220, 60), outline=(0, 0, 0), width=2)

    zl = [(150, -215, 'РЫЖИЕ ЛУГА'), (150, 90, 'БАГРЯНАЯ РОЩА'), (255, 245, 'ОПУШКА ДИКОГО ЛЕСА'), (-235, 120, 'ВЫСОКОГОРЬЕ'),
          (-55, 175, 'МЕСА + АРКА'), (-205, -230, 'ОЗЕРО'), (-12, -25, 'ХУТОР'), (260, -280, 'МАССИВ НАД ПЕЩЕРОЙ'), (-20, 395, 'ВОРОТА')]
    for x, y, t in zl: label(x, y, t, font=fb, bg=(0, 0, 0, 120), dx=-40)
    label(sx, sy, 'СТАРТ (пещера)', dx=12, dy=-12, fill=(255, 230, 120))
    label(*L.cave_to_world(110, 40), 'зал (под землёй)', fill=(150, 235, 255))
    label(*L.cave_to_world(160, -40), 'ущелье лестниц', fill=(255, 215, 140))
    label(*L.WATERFALL[0][:2], 'водопад 43 м', dx=-130)
    for (x, y, r, nm) in L.ARENAS:
        label(x, y, 'бой ' + nm[5], dx=r * k + 4, fill=(255, 150, 130))
    # точки кадров
    # точки кадров (совпадают с render_views.py)
    shots = {
        '1': L.cave_to_world(6, 7), '2': L.cave_to_world(74, -3), '3': L.cave_to_world(103, -4), '4': L.cave_to_world(151.5, 3),
        '5': L.cave_to_world(229, 0), '6': (100, -192), '7': (-12, -80), '8': (-188, 136), '9': (-8, 172), '10': (90, 100), '11': (-226, 190),
        '12': (4, 176), '13': (46.5, 348), '14': (-66, 34), '15': (-181, -147), '16': (-185, -177), '17': (270, 168)}
    for n, (x, y) in shots.items():
        px, py = P(float(x), float(y)); d.ellipse([px - 11, py - 11, px + 11, py + 11], fill=(255, 255, 255, 230), outline=(0, 0, 0), width=2)
        d.text((px, py), n, font=f, fill=(0, 0, 0), anchor='mm')
    # легенда и масштаб
    d.rectangle([12, W - 120, 470, W - 12], fill=(0, 0, 0, 160))
    items = [((255, 70, 50), 'площадка боя (ровная)'), ((170, 90, 255), 'тайник'), ((120, 230, 255), 'контур пещеры под землёй'),
             ((255, 255, 255), 'номер кадра с высоты глаз')]
    for i, (c, t) in enumerate(items):
        d.rectangle([24, W - 108 + i * 24, 40, W - 92 + i * 24], fill=c); d.text((50, W - 110 + i * 24), t, font=f, fill=(255, 255, 255))
    x0 = W - 260; d.line([(x0, W - 30), (x0 + 100 * k, W - 30)], fill=(255, 255, 255), width=4)
    d.text((x0, W - 55), '100 м', font=f, fill=(255, 255, 255))
    d.text((W - 60, 20), 'С ↑', font=fb, fill=(255, 255, 255))
    im.save(dst)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
