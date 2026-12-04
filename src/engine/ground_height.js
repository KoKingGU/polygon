// Three.js: высота земли под персонажем — по настоящей форме низких предметов
// (круглый камень, блоки, мелкие камни). Луч сверху вниз; ищем самую высокую точку не выше maxY.

import * as THREE from 'three';

/** meshes — меши, на которые можно встать. Возвращает groundHeight(x, z, maxY) → высота, м (0 — земля). */
export function createGroundHeight(meshes) {
  const items = meshes.map((m) => {
    m.updateMatrixWorld(true);
    m.geometry.computeBoundingSphere();
    const s = m.geometry.boundingSphere.clone().applyMatrix4(m.matrixWorld);
    return { m, x: s.center.x, z: s.center.z, r: s.radius };
  });
  const ray = new THREE.Raycaster();
  const origin = new THREE.Vector3(), down = new THREE.Vector3(0, -1, 0), hits = [];
  return (x, z, maxY) => {
    let y = 0;
    for (const it of items) {
      if ((x - it.x) ** 2 + (z - it.z) ** 2 > it.r * it.r) continue; // далеко — не проверяем
      origin.set(x, maxY, z);
      ray.set(origin, down);
      ray.far = maxY + 1;
      hits.length = 0;
      it.m.raycast(ray, hits);
      for (const h of hits) if (h.point.y > y) y = h.point.y;
    }
    return y;
  };
}
