// Three.js: эффекты удара — светящийся след за клинком и искры со вспышкой при попадании.

import * as THREE from 'three';

/**
 * След клинка: лента между двумя точками клинка (ближе к гарде и острие) за последние
 * доли секунды. Между кадрами — плавная кривая, поэтому дуга ровная даже при низком FPS.
 */
export class BladeTrail {
  constructor(cfg = {}) {
    this.life = cfg.life ?? 0.2;   // сколько секунд живёт точка следа
    this.sub = 6;                   // промежуточных точек между кадрами
    this.max = 48;                  // сколько кадров помнить
    this.samples = [];              // новые — в начале
    const nv = ((this.max - 1) * this.sub + 1) * 2;
    this.pos = new Float32Array(nv * 3);
    this.age = new Float32Array(nv);
    this.side = new Float32Array(nv);
    const idx = [];
    for (let i = 0; i < nv / 2 - 1; i++) { const a = i * 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(this.pos, 3).setUsage(THREE.DynamicDrawUsage));
    g.setAttribute('aAge', new THREE.BufferAttribute(this.age, 1).setUsage(THREE.DynamicDrawUsage));
    g.setAttribute('aSide', new THREE.BufferAttribute(this.side, 1).setUsage(THREE.DynamicDrawUsage));
    g.setIndex(idx);
    g.setDrawRange(0, 0);
    this.geo = g;
    const c = new THREE.Color(cfg.color ?? '#7ff0e0');
    this.mesh = new THREE.Mesh(g, new THREE.ShaderMaterial({
      uniforms: { uColor: { value: new THREE.Vector3(c.r, c.g, c.b) }, uOpacity: { value: cfg.opacity ?? 0.85 } },
      vertexShader: `attribute float aAge; attribute float aSide; varying float vAge; varying float vSide;
        void main(){ vAge = aAge; vSide = aSide; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
      fragmentShader: `uniform vec3 uColor; uniform float uOpacity; varying float vAge; varying float vSide;
        void main(){
          float fade = pow( clamp( 1.0 - vAge, 0.0, 1.0 ), 1.7 );           // старое — тает
          float across = smoothstep( 0.0, 0.55, vSide );                     // к гарде — прозрачнее
          float core = smoothstep( 0.6, 1.0, vSide ) * ( 1.0 - vAge );       // у острия — белое ядро
          vec3 col = mix( uColor, vec3( 1.0 ), core * 0.75 );
          gl_FragColor = vec4( col, fade * across * uOpacity );
        }`,
      transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending,
    }));
    this.mesh.frustumCulled = false;
    this.mesh.renderOrder = 5;
  }

  /** active — идёт взмах (добавлять точки); base, tip — точки клинка в мире. */
  update(dt, active, base, tip) {
    for (const s of this.samples) s.age += dt;
    if (active) this.samples.unshift({ b: base.clone(), t: tip.clone(), age: 0 });
    while (this.samples.length && this.samples[this.samples.length - 1].age > this.life) this.samples.pop();
    if (this.samples.length > this.max) this.samples.length = this.max;
    const S = this.samples, n = S.length;
    if (n < 2) { this.geo.setDrawRange(0, 0); return; }
    let v = 0;
    const B = new THREE.Vector3(), T = new THREE.Vector3();
    const put = (b, t, age) => {
      const a = Math.min(1, age / this.life);
      this.pos.set([b.x, b.y, b.z, t.x, t.y, t.z], v * 3);
      this.age[v] = a; this.age[v + 1] = a;
      this.side[v] = 0; this.side[v + 1] = 1;
      v += 2;
    };
    for (let i = 0; i < n - 1; i++) {
      const p0 = S[Math.max(0, i - 1)], p1 = S[i], p2 = S[i + 1], p3 = S[Math.min(n - 1, i + 2)];
      for (let j = 0; j < this.sub; j++) {
        const k = j / this.sub;
        catmull(B, p0.b, p1.b, p2.b, p3.b, k);
        catmull(T, p0.t, p1.t, p2.t, p3.t, k);
        put(B, T, p1.age + (p2.age - p1.age) * k);
      }
    }
    put(S[n - 1].b, S[n - 1].t, S[n - 1].age);
    for (const k of ['position', 'aAge', 'aSide']) this.geo.attributes[k].needsUpdate = true;
    this.geo.setDrawRange(0, (v / 2 - 1) * 6);
  }
}

function catmull(out, p0, p1, p2, p3, t) {
  const t2 = t * t, t3 = t2 * t;
  for (const c of ['x', 'y', 'z']) {
    out[c] = 0.5 * ((2 * p1[c]) + (-p0[c] + p2[c]) * t + (2 * p0[c] - 5 * p1[c] + 4 * p2[c] - p3[c]) * t2 + (-p0[c] + 3 * p1[c] - 3 * p2[c] + p3[c]) * t3);
  }
  return out;
}

/**
 * Искры при попадании: раскалённые точки с коротким хвостом разлетаются и падают,
 * плюс короткая вспышка в месте удара.
 */
export class HitSparks {
  constructor(renderer, max = 160) {
    this.renderer = renderer;
    this.max = max;
    this.list = [];
    this.pos = new Float32Array(max * 3); this.size = new Float32Array(max); this.alpha = new Float32Array(max); this.col = new Float32Array(max * 3);
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(this.pos, 3).setUsage(THREE.DynamicDrawUsage));
    g.setAttribute('aSize', new THREE.BufferAttribute(this.size, 1).setUsage(THREE.DynamicDrawUsage));
    g.setAttribute('aAlpha', new THREE.BufferAttribute(this.alpha, 1).setUsage(THREE.DynamicDrawUsage));
    g.setAttribute('aColor', new THREE.BufferAttribute(this.col, 3).setUsage(THREE.DynamicDrawUsage));
    this.mat = new THREE.ShaderMaterial({
      uniforms: { uScale: { value: 1 } },
      vertexShader: `attribute float aSize; attribute float aAlpha; attribute vec3 aColor; uniform float uScale;
        varying float vA; varying vec3 vC;
        void main(){ vec4 mv = modelViewMatrix * vec4(position, 1.0); gl_Position = projectionMatrix * mv;
          gl_PointSize = max( 1.5, aSize * uScale / -mv.z ); vA = aAlpha; vC = aColor; }`,
      fragmentShader: `varying float vA; varying vec3 vC;
        void main(){ float d = length( gl_PointCoord - 0.5 ) * 2.0; float a = exp( -d * d * 4.0 ) * vA;
          if ( a < 0.01 ) discard; gl_FragColor = vec4( vC, a ); }`,
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    this.points = new THREE.Points(g, this.mat);
    this.points.frustumCulled = false;
    this.geo = g;
    // хвосты искр — тонкие линии от искры назад по скорости
    this.lpos = new Float32Array(max * 6); this.lcol = new Float32Array(max * 6);
    const lg = new THREE.BufferGeometry();
    lg.setAttribute('position', new THREE.BufferAttribute(this.lpos, 3).setUsage(THREE.DynamicDrawUsage));
    lg.setAttribute('color', new THREE.BufferAttribute(this.lcol, 3).setUsage(THREE.DynamicDrawUsage));
    this.lines = new THREE.LineSegments(lg, new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false }));
    this.lines.frustumCulled = false;
    this.lgeo = lg;
    this.object = new THREE.Group();
    this.object.add(this.points, this.lines);
    this.object.renderOrder = 6;
  }

  /** Взрыв искр в точке at; dir — куда в основном летят (от цели к герою). */
  burst(at, dir, count = 18) {
    const r = Math.random;
    this.list.push({ x: at.x, y: at.y, z: at.z, vx: 0, vy: 0, vz: 0, life: 0.12, max: 0.12, size: 0.75, flash: true });
    for (let i = 0; i < count; i++) {
      const sp = 1.6 + r() * 2.8;
      const rx = r() * 2 - 1, ry = r() * 2 - 1, rz = r() * 2 - 1;
      const life = 0.2 + r() * 0.3;
      this.list.push({
        x: at.x, y: at.y, z: at.z,
        vx: (dir.x * 0.8 + rx * 0.7) * sp, vy: (0.35 + ry * 0.55) * sp, vz: (dir.z * 0.8 + rz * 0.7) * sp,
        life, max: life, size: 0.018 + r() * 0.02, flash: false,
      });
    }
    if (this.list.length > this.max) this.list.splice(0, this.list.length - this.max);
  }

  update(dt) {
    const v = new THREE.Vector2(); this.renderer.getDrawingBufferSize(v);
    this.mat.uniforms.uScale.value = v.y * 0.866; // высота кадра / (2·tg(fov/2)) при fov 60°
    this.list = this.list.filter((p) => (p.life -= dt) > 0);
    let i = 0;
    for (const p of this.list) {
      const k = p.life / p.max; // 1 — только что, 0 — гаснет
      if (!p.flash) {
        p.vy -= 9.8 * dt;
        const drag = Math.exp(-2.2 * dt); p.vx *= drag; p.vy *= drag; p.vz *= drag;
        p.x += p.vx * dt; p.y += p.vy * dt; p.z += p.vz * dt;
        if (p.y < 0.02) { p.y = 0.02; p.vy *= -0.3; p.vx *= 0.5; p.vz *= 0.5; }
      }
      // цвет: бело-жёлтый → оранжевый → тёмно-красный
      const cr = 1, cg = 0.3 + 0.55 * k, cb = 0.05 + 0.3 * k * k;
      this.pos.set([p.x, p.y, p.z], i * 3);
      this.size[i] = p.flash ? p.size * (1.4 - k * 0.6) : p.size;
      this.alpha[i] = p.flash ? k * 0.9 : Math.min(1, k * 1.8);
      this.col.set(p.flash ? [1, 0.85, 0.6] : [cr, cg, cb], i * 3);
      const tail = p.flash ? 0 : 0.035;
      this.lpos.set([p.x, p.y, p.z, p.x - p.vx * tail, p.y - p.vy * tail, p.z - p.vz * tail], i * 6);
      const a = p.flash ? 0 : Math.min(1, k * 1.8);
      this.lcol.set([cr * a, cg * a, cb * a, cr * a * 0.2, cg * a * 0.2, cb * a * 0.2], i * 6);
      i++;
    }
    this.geo.setDrawRange(0, i);
    this.lgeo.setDrawRange(0, i * 2);
    for (const k of ['position', 'aSize', 'aAlpha', 'aColor']) this.geo.attributes[k].needsUpdate = true;
    this.lgeo.attributes.position.needsUpdate = true; this.lgeo.attributes.color.needsUpdate = true;
  }
}
