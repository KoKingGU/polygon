// Three.js: Долина Тлеющего Света в стиле нашего мира. В выгрузке цвет запечён в вершины и одну
// картинку рельефа, отдельных масок (трава, тропа, скала) нет — поэтому слои выбираются шейдером:
//   • рельеф: запечённый цвет — основа; поверх — рисунок наших текстур по цвету и наклону:
//     трава (зелёное), земля (тропы, песок — бурое), камень (крутые склоны), с рельефом карт нормалей;
//   • камни, скалы, пещера, постройки (цвет в вершинах): серое — наш камень, бурое тёмное — кора
//     и дерево, яркое (кроны, трава) — рисунок листвы; текстуры кладутся по мировым осям (без развёртки);
//   • листва и трава наборов качаются от ветра (чем выше от корня, тем сильнее).
// Текстуры — из наших локаций (assets/textures/ruins, cave, forest).

import * as THREE from 'three';
import { DITHER_GLSL, BAND } from './vale_trees.js?v=release-36%20%2804904e4%29';

const TEX = {
  grass: 'assets/textures/ruins/grass_color.jpg', grassN: 'assets/textures/ruins/grass_normal.jpg',
  dirt: 'assets/textures/ruins/dirt_color.jpg', dirtN: 'assets/textures/ruins/dirt_normal.jpg',
  rock: 'assets/textures/cave/rock_color.jpg', rockN: 'assets/textures/cave/rock_normal.jpg',
  stone: 'assets/textures/ruins/stone_color.jpg', stoneN: 'assets/textures/ruins/stone_normal.jpg',
  bark: 'assets/textures/forest/bark_color.jpg', barkN: 'assets/textures/forest/bark_normal.jpg',
  leaves: 'assets/textures/forest/leaves_green.png',
};

/** Средняя яркость картинки (для нормирования рисунка: в среднем цвет не меняется). */
function meanLum(img, useAlpha = false) {
  const c = document.createElement('canvas'); c.width = c.height = 64;
  const g = c.getContext('2d'); g.drawImage(img, 0, 0, 64, 64);
  const d = g.getImageData(0, 0, 64, 64).data;
  let s = 0;
  for (let i = 0; i < d.length; i += 4) {
    const l = (0.2126 * d[i] + 0.7152 * d[i + 1] + 0.0722 * d[i + 2]) / 255, a = d[i + 3] / 255;
    s += useAlpha ? l * a + 0.55 * (1 - a) : l;
  }
  return s / (d.length / 4);
}

export async function loadValeStyle(renderer, bust) {
  const loader = new THREE.TextureLoader();
  const T = {};
  await Promise.all(Object.entries(TEX).map(async ([k, f]) => {
    const t = await loader.loadAsync(bust(f));
    t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.colorSpace = THREE.NoColorSpace;                 // берём только рисунок (яркость) и рельеф
    t.anisotropy = renderer.capabilities.getMaxAnisotropy();
    T[k] = t;
    if (!k.endsWith('N')) T[k + 'Mean'] = meanLum(t.image, k === 'leaves');
  }));
  const shaders = [];
  const uTime = { value: 0 };
  const common = (sh) => {
    Object.assign(sh.uniforms, {
      uTime,
      tGrass: { value: T.grass }, tGrassN: { value: T.grassN }, tDirt: { value: T.dirt }, tDirtN: { value: T.dirtN },
      tRock: { value: T.rock }, tRockN: { value: T.rockN }, tStone: { value: T.stone }, tStoneN: { value: T.stoneN },
      tBark: { value: T.bark }, tBarkN: { value: T.barkN }, tLeaves: { value: T.leaves },
      uMean: { value: new THREE.Vector4(T.grassMean, T.dirtMean, T.rockMean, T.stoneMean) },
      uMean2: { value: new THREE.Vector2(T.barkMean, T.leavesMean) },
    });
    shaders.push(sh);
  };

  // ---------- общие куски шейдеров ----------
  const VERT_PARS = `
    varying vec3 vWPos; varying vec3 vWNrm; uniform float uTime;`;
  const VERT_POS = `
    {
      vec4 wp = vec4( transformed, 1.0 );
      #ifdef USE_INSTANCING
        wp = instanceMatrix * wp;
      #endif
      vWPos = ( modelMatrix * wp ).xyz;
      vWNrm = normalize( ( vec4( transformedNormal, 0.0 ) * viewMatrix ).xyz );
    }`;
  const FRAG_PARS = `
    varying vec3 vWPos; varying vec3 vWNrm; uniform float uTime;
    uniform sampler2D tGrass, tGrassN, tDirt, tDirtN, tRock, tRockN, tStone, tStoneN, tBark, tBarkN, tLeaves;
    uniform vec4 uMean; uniform vec2 uMean2;
    float vLum( vec3 c ) { return dot( c, vec3( 0.2126, 0.7152, 0.0722 ) ); }
    vec3 triW( vec3 n ) { vec3 w = pow( abs( n ), vec3( 4.0 ) ); return w / ( w.x + w.y + w.z ); }
    // рисунок (яркость, в среднем 1) по мировым осям
    float triL( sampler2D t, vec3 p, vec3 w, float s, float mean ) {
      return ( vLum( texture2D( t, p.zy * s ).rgb ) * w.x + vLum( texture2D( t, p.xz * s ).rgb ) * w.y
             + vLum( texture2D( t, p.xy * s ).rgb ) * w.z ) / mean;
    }
    // нормаль из карты по мировым осям (whiteout), мировые координаты
    vec3 triN( sampler2D t, vec3 p, vec3 n, vec3 w, float s ) {
      vec3 tx = texture2D( t, p.zy * s ).xyz * 2.0 - 1.0, ty = texture2D( t, p.xz * s ).xyz * 2.0 - 1.0, tz = texture2D( t, p.xy * s ).xyz * 2.0 - 1.0;
      tx = vec3( tx.xy + n.zy, abs( tx.z ) * n.x ); ty = vec3( ty.xy + n.xz, abs( ty.z ) * n.y ); tz = vec3( tz.xy + n.xy, abs( tz.z ) * n.z );
      return normalize( tx.zyx * w.x + ty.xzy * w.y + tz.xyz * w.z );
    }
    float hash2( vec2 p ) { return fract( sin( dot( p, vec2( 127.1, 311.7 ) ) ) * 43758.5453 ); }
    float vnoise( vec2 p ) { vec2 i = floor( p ), f = fract( p ); f = f * f * ( 3.0 - 2.0 * f );
      return mix( mix( hash2( i ), hash2( i + vec2( 1, 0 ) ), f.x ), mix( hash2( i + vec2( 0, 1 ) ), hash2( i + vec2( 1, 1 ) ), f.x ), f.y ); }`;

  /** Рельеф: запечённый цвет × рисунок травы / земли / камня, рельеф — их карты нормалей. */
  function terrain(mat) {
    mat.onBeforeCompile = (sh) => {
      common(sh);
      sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>' + VERT_PARS)
        .replace('#include <project_vertex>', '#include <project_vertex>' + VERT_POS);
      sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>' + FRAG_PARS)
        .replace('#include <color_fragment>', `#include <color_fragment>
          vec3 tn = normalize( vWNrm ), tw = triW( tn );
          vec3 base = diffuseColor.rgb;
          float green = base.g - ( base.r + base.b ) * 0.5;
          float wGrass = smoothstep( -0.005, 0.035, green );
          float wRock = 1.0 - smoothstep( 0.55, 0.78, tn.y );
          // две выборки разного масштаба — повтор плитки не бросается в глаза
          float lg = mix( vLum( texture2D( tGrass, vWPos.xz * 0.22 ).rgb ), vLum( texture2D( tGrass, vWPos.xz * 0.061 + 0.3 ).rgb ), 0.35 ) / uMean.x;
          float ld = mix( vLum( texture2D( tDirt, vWPos.xz * 0.2 ).rgb ), vLum( texture2D( tDirt, vWPos.xz * 0.057 + 0.7 ).rgb ), 0.35 ) / uMean.y;
          float lr = triL( tRock, vWPos, tw, 0.11, uMean.z );
          float det = mix( mix( ld, lg, wGrass ), lr, wRock );
          float patchy = mix( 0.88, 1.12, vnoise( vWPos.xz * 0.045 ) );            // крупные пятна светлее/темнее
          // вдали мелкий рисунок рябит — плавно убираем (остаётся запечённый цвет и пятна)
          float tFar = 1.0 - smoothstep( 70.0, 160.0, length( vWPos - cameraPosition ) );
          diffuseColor.rgb = base * mix( 1.0, det, mix( 0.75, 0.95, wRock ) * tFar ) * mix( 1.0, patchy, 1.0 - wRock );`)
        .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
          {
            vec3 nG = normalize( vec3( 0.0, 1.0, 0.0 ) + ( texture2D( tGrassN, vWPos.xz * 0.22 ).xzy * 2.0 - 1.0 ) * vec3( 1.0, 0.0, 1.0 ) * 0.9 );
            vec3 nD = normalize( vec3( 0.0, 1.0, 0.0 ) + ( texture2D( tDirtN, vWPos.xz * 0.2 ).xzy * 2.0 - 1.0 ) * vec3( 1.0, 0.0, 1.0 ) * 0.9 );
            vec3 flatN = normalize( mix( nD, nG, wGrass ) );
            // наклон рельефа + рисунок: поворачиваем «плоскую» нормаль к нормали склона
            vec3 slopeN = normalize( tn + ( flatN - vec3( 0.0, 1.0, 0.0 ) ) );
            vec3 rockN = triN( tRockN, vWPos, tn, tw, 0.11 );
            vec3 nW = normalize( mix( tn, mix( slopeN, rockN, wRock ), tFar ) );
            normal = normalize( ( viewMatrix * vec4( nW, 0.0 ) ).xyz ) * faceDirection;
          }`);
    };
    mat.customProgramCacheKey = () => 'vale-terrain';
    mat.needsUpdate = true;
  }

  /**
   * Предметы с цветом в вершинах: серое — камень (rockTex: 'rock' — пещерный, 'stone' — светлый камень руин),
   * тёмное бурое — кора/дерево, яркое — листва. wind — качаться от ветра (наборы растений).
   */
  function painted(mat, { rockTex = 'stone', wind = false, strength = 1, leaf = true, trunkOnly = false, near = 110 } = {}) {
    const rockT = rockTex === 'rock' ? 'tRock' : 'tStone', rockM = rockTex === 'rock' ? 'uMean.z' : 'uMean.w';
    mat.onBeforeCompile = (sh) => {
      common(sh);
      sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>' + VERT_PARS)
        .replace('#include <project_vertex>', '#include <project_vertex>' + VERT_POS);
      if (wind) {
        sh.vertexShader = sh.vertexShader.replace('#include <begin_vertex>', `#include <begin_vertex>
          {
            #ifdef USE_COLOR
              vec3 vc = color.rgb;
            #else
              vec3 vc = vec3( 0.5 );
            #endif
            float sat = max( vc.r, max( vc.g, vc.b ) ) - min( vc.r, min( vc.g, vc.b ) );
            float leafy = smoothstep( 0.12, 0.3, sat );
            vec3 org = vec3( 0.0 );
            #ifdef USE_INSTANCING
              org = instanceMatrix[ 3 ].xyz;
            #endif
            float h = max( transformed.y, 0.0 );
            float ph = uTime * 1.7 + org.x * 0.21 + org.z * 0.17;
            float sway = ( sin( ph ) * 0.6 + sin( ph * 2.3 + 1.7 ) * 0.25 ) * leafy * min( h * 0.06, 0.35 ) * h * 0.08;
            transformed.x += sway; transformed.z += sway * 0.6;
          }`);
      }
      sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>' + FRAG_PARS + DITHER_GLSL)
        .replace('#include <color_fragment>', `#include <color_fragment>
          vec3 pn = normalize( vWNrm ), pw = triW( pn );
          vec3 base = diffuseColor.rgb;
          float mx = max( base.r, max( base.g, base.b ) ), mn = min( base.r, min( base.g, base.b ) );
          // насыщенность — относительная и в гамме экрана: бледные стены не путаются с листвой
          vec3 bs = sqrt( max( base, vec3( 0.0 ) ) );
          float smx = max( bs.r, max( bs.g, bs.b ) ), smn = min( bs.r, min( bs.g, bs.b ) );
          float sat = ( smx - smn ) / max( smx, 1e-3 ), lum = vLum( base );
          float brown = ( base.r >= base.g && base.g >= base.b && mx < 0.2 ) ? 1.0 : 0.0;   // тёмное бурое — кора
          float wLeaf = ${leaf ? '1.0' : '0.0'} * smoothstep( 0.38, 0.6, sat ) * smoothstep( 0.04, 0.12, mx ) * ( 1.0 - brown );
          ${trunkOnly ? `if ( sat > 0.49 && mx > 0.08 && brown < 0.5 && valeIgn( gl_FragCoord.xy ) >= smoothstep( ${(near - BAND).toFixed(1)}, ${near.toFixed(1)}, length( vWPos - cameraPosition ) ) ) discard;   // крону дают пучки листьев; у границы — плавно` : ''}
          float wWood = ( 1.0 - wLeaf ) * smoothstep( 0.03, 0.08, base.r - base.b ) * ( 1.0 - smoothstep( 0.25, 0.45, lum ) );
          float wStone = max( 0.0, 1.0 - wLeaf - wWood );
          float lS = triL( ${rockT}, vWPos, pw, 0.16, ${rockM} );
          float lW = triL( tBark, vWPos, pw, 0.35, uMean2.x );
          vec4 lf = texture2D( tLeaves, vWPos.xz * 1.7 + vWPos.y * 0.3 ) * pw.y + texture2D( tLeaves, vWPos.zy * 1.7 ) * pw.x + texture2D( tLeaves, vWPos.xy * 1.7 ) * pw.z;
          float lL = mix( 0.55, vLum( lf.rgb ), lf.a ) / uMean2.y;
          float det = lS * wStone + lW * wWood + lL * wLeaf;
          float pFar = 1.0 - smoothstep( 45.0, 110.0, length( vWPos - cameraPosition ) );   // вдали — без мелкого рисунка
          diffuseColor.rgb = base * mix( 1.0, det, ${strength.toFixed(2)} * ( wStone * 0.85 + wWood * 0.8 + wLeaf * 0.25 ) * pFar );`)
        .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
          {
            vec3 nS = triN( ${rockTex === 'rock' ? 'tRockN' : 'tStoneN'}, vWPos, pn, pw, 0.16 );
            vec3 nW2 = triN( tBarkN, vWPos, pn, pw, 0.35 );
            vec3 nW = normalize( mix( pn, nS, wStone * ${strength.toFixed(2)} * pFar ) + ( nW2 - pn ) * wWood * pFar );
            normal = normalize( ( viewMatrix * vec4( nW, 0.0 ) ).xyz ) * faceDirection;
          }`);
    };
    mat.customProgramCacheKey = () => `vale-painted-${rockTex}-${wind ? 1 : 0}-${strength}-${leaf ? 1 : 0}-${trunkOnly ? near : 0}`;
    mat.needsUpdate = true;
  }

  return { terrain, painted, update: (dt) => { uTime.value += dt; } };
}
