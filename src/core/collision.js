// Столкновения на плоскости пола (XZ): персонаж — круг, препятствия — прямоугольники,
// круги и выпуклые многоугольники (точная форма камня, колонны, ствола). Чистая математика, без движка.

/** Прямоугольник по осям мира: центр (x, z), полуразмеры (hx, hz). */
export function makeBox(x, z, width, depth) {
  return { x, z, hx: width / 2, hz: depth / 2 };
}

/** Круг: центр (x, z), радиус r. */
export function makeCircle(x, z, r) {
  return { kind: 'circle', x, z, r };
}

/** Выпуклый многоугольник по точкам [[x, z], ...] (берётся их выпуклая оболочка). null — если точек мало. */
export function makePolygon(points) {
  const pts = convexHull(points);
  if (pts.length < 3) return null;
  let x = 0, z = 0;
  for (const p of pts) { x += p[0]; z += p[1]; }
  x /= pts.length; z /= pts.length;
  let br = 0;
  for (const p of pts) br = Math.max(br, Math.hypot(p[0] - x, p[1] - z));
  return { kind: 'poly', pts, x, z, br };
}

/** Выпуклая оболочка точек на плоскости (против часовой стрелки при взгляде сверху на x→, z→). */
export function convexHull(points) {
  const p = points.map((q) => [q[0], q[1]]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  if (p.length < 3) return p;
  const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
  const lo = [], hi = [];
  for (const q of p) { while (lo.length >= 2 && cross(lo[lo.length - 2], lo[lo.length - 1], q) <= 0) lo.pop(); lo.push(q); }
  for (let i = p.length - 1; i >= 0; i--) { const q = p[i]; while (hi.length >= 2 && cross(hi[hi.length - 2], hi[hi.length - 1], q) <= 0) hi.pop(); hi.push(q); }
  lo.pop(); hi.pop();
  return lo.concat(hi);
}

/**
 * Выталкивает круг (pos.x, pos.z, r) из всех препятствий. Меняет pos.
 * kind 'custom' — препятствие со своей проверкой: b.resolve(pos, r) (например, стены по карте местности).
 */
export function resolveCircle(pos, r, obstacles) {
  for (const b of obstacles) {
    if (b.kind === 'custom') b.resolve(pos, r);
    else if (b.kind === 'grid') pushFromGrid(pos, r, b);
    else if (b.kind === 'circle') pushFromCircle(pos, r, b);
    else if (b.kind === 'poly') pushFromPolygon(pos, r, b);
    else pushFromBox(pos, r, b);
  }
}

/** Вытолкнуть круг из прямоугольника { x, z, hx, hz } — для своих проверок ('custom'). */
export function pushOutOfBox(pos, r, b) { pushFromBox(pos, r, b); }

function pushFromBox(pos, r, b) {
  const cx = Math.max(b.x - b.hx, Math.min(pos.x, b.x + b.hx));
  const cz = Math.max(b.z - b.hz, Math.min(pos.z, b.z + b.hz));
  const dx = pos.x - cx;
  const dz = pos.z - cz;
  const d2 = dx * dx + dz * dz;
  if (d2 >= r * r) return;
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

/** Сетка проходимости (пещера): walk[j * nx + i] = 0 — клетка-стена размером cell × cell. */
export function makeGridObstacle(x0, z0, cell, nx, nz, walk) {
  return { kind: 'grid', x0, z0, cell, nx, nz, walk };
}

function pushFromGrid(pos, r, g) {
  const h = g.cell / 2;
  const i0 = Math.floor((pos.x - r - g.x0) / g.cell), i1 = Math.ceil((pos.x + r - g.x0) / g.cell);
  const j0 = Math.floor((pos.z - r - g.z0) / g.cell), j1 = Math.ceil((pos.z + r - g.z0) / g.cell);
  if (i1 < 0 || j1 < 0 || i0 >= g.nx || j0 >= g.nz) return; // вне участка
  for (let j = Math.max(0, j0); j <= Math.min(g.nz - 1, j1); j++) {
    for (let i = Math.max(0, i0); i <= Math.min(g.nx - 1, i1); i++) {
      if (g.walk[j * g.nx + i]) continue;
      pushFromBox(pos, r, { x: g.x0 + i * g.cell, z: g.z0 + j * g.cell, hx: h, hz: h });
    }
  }
}

function pushFromCircle(pos, r, c) {
  const dx = pos.x - c.x, dz = pos.z - c.z, d2 = dx * dx + dz * dz, R = r + c.r;
  if (d2 >= R * R) return;
  const d = Math.sqrt(d2) || 1e-6;
  pos.x = c.x + ((d2 > 1e-12 ? dx : 1) / d) * R;
  pos.z = c.z + ((d2 > 1e-12 ? dz : 0) / d) * R;
}

function pushFromPolygon(pos, r, g) {
  const ddx = pos.x - g.x, ddz = pos.z - g.z;
  if (ddx * ddx + ddz * ddz >= (g.br + r) ** 2) return; // далеко — не проверяем
  const P = g.pts, n = P.length;
  let inside = true, best = Infinity, bx = 0, bz = 0;          // ближайшая точка на границе
  let minPen = Infinity, nx = 0, nz = 0;                        // для случая «центр внутри»
  for (let i = 0; i < n; i++) {
    const a = P[i], b = P[(i + 1) % n];
    const ex = b[0] - a[0], ez = b[1] - a[1], len = Math.hypot(ex, ez) || 1e-6;
    // наружная нормаль ребра (оболочка идёт против часовой → наружу справа)
    const ox = ez / len, oz = -ex / len;
    const side = (pos.x - a[0]) * ox + (pos.z - a[1]) * oz;
    if (side > 0) inside = false;
    if (-side < minPen) { minPen = -side; nx = ox; nz = oz; }
    let t = ((pos.x - a[0]) * ex + (pos.z - a[1]) * ez) / (len * len);
    t = Math.max(0, Math.min(1, t));
    const qx = a[0] + ex * t, qz = a[1] + ez * t, d2 = (pos.x - qx) ** 2 + (pos.z - qz) ** 2;
    if (d2 < best) { best = d2; bx = qx; bz = qz; }
  }
  if (inside) { // центр внутри — выталкиваем через ближайшее ребро
    pos.x += nx * (minPen + r);
    pos.z += nz * (minPen + r);
    return;
  }
  if (best >= r * r) return;
  const d = Math.sqrt(best) || 1e-6;
  pos.x = bx + ((pos.x - bx) / d) * r;
  pos.z = bz + ((pos.z - bz) / d) * r;
}
