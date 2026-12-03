// Столкновения на плоскости пола (XZ): персонаж — круг, препятствия — прямоугольники.
// Чистая математика, без движка.

/** Прямоугольник препятствия: центр (x, z), полуразмеры (hx, hz). */
export function makeBox(x, z, width, depth) {
  return { x, z, hx: width / 2, hz: depth / 2 };
}

/** Выталкивает круг (pos.x, pos.z, r) из всех прямоугольников. Меняет pos. */
export function resolveCircle(pos, r, boxes) {
  for (const b of boxes) {
    const cx = Math.max(b.x - b.hx, Math.min(pos.x, b.x + b.hx));
    const cz = Math.max(b.z - b.hz, Math.min(pos.z, b.z + b.hz));
    const dx = pos.x - cx;
    const dz = pos.z - cz;
    const d2 = dx * dx + dz * dz;
    if (d2 >= r * r) continue;
    if (d2 > 1e-8) {
      const d = Math.sqrt(d2);
      pos.x = cx + (dx / d) * r;
      pos.z = cz + (dz / d) * r;
    } else {
      // Центр внутри прямоугольника — выталкиваем к ближайшей стороне.
      const ox = b.hx - Math.abs(pos.x - b.x) + r;
      const oz = b.hz - Math.abs(pos.z - b.z) + r;
      if (ox < oz) pos.x += Math.sign(pos.x - b.x || 1) * ox;
      else pos.z += Math.sign(pos.z - b.z || 1) * oz;
    }
  }
}
