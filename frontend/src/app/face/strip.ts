// @ts-nocheck -- shader code and per-frame maths moved over from a sketch; engine.ts is its typed face.
/* Primnox's face: a Möbius strip of polished metal, one thin line of light set into it.
 *
 * The shape and the way it moves are the owner's sketch (branch `labs`, labs/memory-strip,
 * 2026-10-05). It was drawn there as glowing threads and dust; the owner found that it looked
 * like every other AI hologram (2026-12-16), so here it is an object: it has thickness and
 * rounded edges, brushed grain, studio lamps to reflect and its own shadow. Nothing glows but
 * the line, and the line is what carries a mood. Other differences from the sketch:
 *   - the page shows through round it, in dark and light;
 *   - its tint is the app's accent;
 *   - the sketch's floating labels are gone: they told made-up stories about the person;
 *   - moods come from what Primnox is doing (moods.ts), not from a tour. */
import * as THREE from 'three';
import { addMoods } from './moods';

/** Throws where the browser has no WebGL. */
export function makeStrip(canvas) {
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, premultipliedAlpha: true, powerPreference: 'high-performance' });
renderer.setClearColor(0x000000, 0);
renderer.outputEncoding = THREE.sRGBEncoding;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;

const TAU = Math.PI * 2, FOUR_PI = TAU * 2;
const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 50);
const strip = new THREE.Group();
scene.add(strip);
const BASE_TILT = 0.3;
/* "Now" sits at u = 1.2; going back in time means going backwards round the loop. */
const NOW = 1.2, LANES = [0, 0.24, 0.48, 0.72, 0.94];
const C = { peri: [0.545, 0.576, 0.878], hi: [0.753, 0.753, 0.988], peach: [0.988, 0.706, 0.58], gold: [0.95, 0.78, 0.48], white: [1, 0.95, 0.92] };
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));

const U = {
  uTime: { value: 0 }, uW: { value: 0.012 }, uPhi: { value: 0.6 }, uScale: { value: 0.42 }, uReveal: { value: 0 }, uNow: { value: NOW },
  uExpand: { value: 0 }, uTarget: { value: new THREE.Vector2(NOW - 0.42 * TAU, LANES[2]) }, uLock: { value: 0 }, uSearch: { value: 0 }, uBreath: { value: 1 },
  uK: { value: 1 }, uKnot: { value: 0 }, uGlitch: { value: 0 }, uGhost: { value: 0 }, uTopic: { value: 0 }, uFray: { value: 0 }, uBraid: { value: 0 }, uRipple: { value: 0 },
  uGold: { value: 0 }, uDim: { value: 0 }, uGrow: { value: 0.35 }, uDraw: { value: 1 }, uAlpha: { value: 1 }, uCutU: { value: 0 }, uCut: { value: 0 },
  uFlipU: { value: 0 }, uFlip: { value: 0 }, uFlipShow: { value: 0 }, uPulse: { value: 0 }, uFuture: { value: 0 },
  uThin: { value: 1 }, uThick: { value: 0.05 }, uLine: { value: new THREE.Color(0xc0c0fc) }, uMetal: { value: new THREE.Color(0xb9bce0) },
};

const COMMON = `
  uniform float uTime, uW, uPhi, uScale, uReveal, uNow, uExpand, uLock, uSearch, uBreath, uThin, uThick;
  uniform float uK, uKnot, uGlitch, uGhost, uTopic, uFray, uBraid, uRipple, uGold, uDim, uGrow, uDraw, uAlpha;
  uniform float uCutU, uCut, uFlipU, uFlip, uFlipShow, uPulse, uFuture;
  uniform vec2 uTarget;
  uniform vec3 uLine, uMetal;
  const float TAU = 6.28318530718;
  float hash(float n) { return fract(sin(n) * 43758.5453); }
  float wrapPi(float x) { return x - TAU * floor((x + 3.14159265) / TAU); }
  float backDist(float u) { return fract((uNow - u) / TAU); }
`;
/* Where a point of the ribbon is: u round the loop, q and n its place and direction on the
   ribbon's own edge-on outline (a flat bar with rounded corners). */
const SHAPE = `
  attribute float aU; attribute vec2 aQ; attribute vec2 aN;
  varying float vU; varying float vX; varying float vFlat;
  vec3 ribbonAt(float u, vec2 q, vec2 n) {
    float near = exp(-pow(wrapPi(u - uFlipU), 2.0) * 10.0) * uFlipShow;
    float a = 0.5 * uK * u + uPhi + near * sin(uFlip * 3.14159265) * 1.5707963;
    float t = uThick;
    float w = max(uW, t) * (1.0 + uRipple * 0.16 * sin(3.0 * u - uTime * 7.0));
    // Unsure: it wavers, slowly, like something held in a hand that isn't steady.
    w *= 1.0 + uFray * (0.14 * sin(u * 4.0 + uTime * 1.7) + 0.07 * sin(u * 7.0 - uTime * 2.6));
    float pinch = 1.0 - uCut * exp(-pow(wrapPi(u - uCutU), 2.0) * 60.0);
    w = max(w * pinch, t * pinch); t *= pinch;
    float b = t * mix(1.0, 0.42, uExpand);
    vec2 s = q * vec2(max(w - b, 0.0), max(t - b, 0.0)) + n * b;
    vec3 R = vec3(cos(u), 0.0, sin(u)), Y = vec3(0.0, 1.0, 0.0), T = vec3(-sin(u), 0.0, cos(u));
    vec3 A = cos(a) * R + sin(a) * Y;
    vec3 N = cross(T, A);
    vec3 c = R * (1.0 + uKnot * 0.22 * cos(3.0 * u)) + Y * uKnot * 0.32 * sin(3.0 * u);
    float band = floor(u * 5.0) + floor(uTime * 13.0) * 7.0;
    c += uGlitch * 0.045 * vec3(hash(band) - 0.5, hash(band + 1.3) - 0.5, hash(band + 2.7) - 0.5) * step(0.55, hash(band + 5.1));
    return uScale * (c + A * s.x + N * s.y);
  }
`;
const PLACE = `
    vec3 rp = ribbonAt(aU, aQ, aN);
    vU = aU; vX = aQ.x; vFlat = abs(aN.y);
`;
const NORMAL = `
    /* Its true direction, from its own shape: a guess from the outline alone shaded the twist wrongly. */
    vec3 along = ribbonAt(aU + 0.004, aQ, aN) - ribbonAt(aU - 0.004, aQ, aN);
    vec2 tn = vec2(-aN.y, aN.x);
    float fa = 0.5 * uK * aU + uPhi + exp(-pow(wrapPi(aU - uFlipU), 2.0) * 10.0) * uFlipShow * sin(uFlip * 3.14159265) * 1.5707963;
    vec3 fA = cos(fa) * vec3(cos(aU), 0.0, sin(aU)) + vec3(0.0, sin(fa), 0.0);
    vec3 fN = cross(vec3(-sin(aU), 0.0, cos(aU)), fA);
    vec3 rn = normalize(cross(fA * tn.x + fN * tn.y, along));
    if (dot(rn, fA * aN.x + fN * aN.y) < 0.0) rn = -rn;
    vec3 objectNormal = rn;
`;
/* Parts that are not there: not yet drawn, or cut. */
const GAPS = `
    if (vU > uDraw * TAU + 0.001) discard;
    if (uCut > 0.93 && abs(wrapPi(vU - uCutU)) < 0.05) discard;
`;

const geometry = (() => {
  const q = [], n = [];
  const push = (x, y, a, b) => { q.push([x, y]); n.push([a, b]); };
  const corner = (x, y, from) => { for (let i = 1; i < 5; i++) { const t = from + (i / 5) * (Math.PI / 2); push(x, y, Math.cos(t), Math.sin(t)); } };
  for (let i = 0; i <= 12; i++) push(1 - i / 6, 1, 0, 1);
  corner(-1, 1, Math.PI / 2);
  push(-1, 1, -1, 0); push(-1, -1, -1, 0);
  corner(-1, -1, Math.PI);
  for (let i = 0; i <= 12; i++) push(-1 + i / 6, -1, 0, -1);
  corner(1, -1, Math.PI * 1.5);
  push(1, -1, 1, 0); push(1, 1, 1, 0);
  corner(1, 1, 0);
  const m = q.length, NU = 360, aU = [], aQ = [], aN = [], idx = [];
  for (let i = 0; i <= NU; i++) for (let j = 0; j < m; j++) { aU.push((i / NU) * TAU); aQ.push(...q[j]); aN.push(...n[j]); }
  for (let i = 0; i < NU; i++) for (let j = 0; j < m; j++) { const a = i * m + j, b = i * m + ((j + 1) % m), c = a + m, d = b + m; idx.push(a, c, b, b, c, d); }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(new Float32Array(aU.length * 3), 3));
  g.setAttribute('aU', new THREE.Float32BufferAttribute(aU, 1));
  g.setAttribute('aQ', new THREE.Float32BufferAttribute(aQ, 2));
  g.setAttribute('aN', new THREE.Float32BufferAttribute(aN, 2));
  g.setIndex(idx);
  return g;
})();

function metal(uniforms) {
  const m = new THREE.MeshPhysicalMaterial({ color: 0xffffff, metalness: 1, roughness: 0.27, clearcoat: 0.45, clearcoatRoughness: 0.16, envMapIntensity: 1, side: THREE.DoubleSide, transparent: true });
  m.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, uniforms);
    s.vertexShader = s.vertexShader
      .replace('#include <common>', '#include <common>\n' + COMMON + SHAPE)
      .replace('#include <beginnormal_vertex>', PLACE + NORMAL)
      .replace('#include <begin_vertex>', 'vec3 transformed = rp;');
    s.fragmentShader = s.fragmentShader
      .replace('#include <common>', '#include <common>\n' + COMMON + `
        varying float vU; varying float vX; varying float vFlat;
        float grain(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); float n = i.x * 157.0 + i.y * 113.0;
          return mix(mix(hash(n), hash(n + 157.0), f.x), mix(hash(n + 113.0), hash(n + 270.0), f.x), f.y); }
        vec3 topicOf(float x) { float l = floor((x * 0.5 + 0.5) * 4.999); if (l < 1.0) return vec3(0.3, 0.34, 0.9); if (l < 2.0) return vec3(0.12, 0.62, 0.42); if (l < 3.0) return vec3(0.85, 0.85, 0.92); if (l < 4.0) return vec3(0.85, 0.24, 0.42); return vec3(0.92, 0.55, 0.12); }
        /* How close to the line set into the middle; while tools run it is three that cross. Half
           turns in the sines, because once round the loop left is right. */
        float inlay() {
          float half_ = mix(0.15, 0.035, uThin);
          if (uBraid < 0.02) return smoothstep(half_, half_ * 0.45, abs(vX));
          float d = 1.0;
          for (int i = 0; i < 3; i++) d = min(d, abs(vX - uBraid * 0.5 * sin(vU * 4.5 + uTime * 2.4 * (i == 1 ? -1.0 : 1.0) + float(i) * 2.1)));
          return smoothstep(half_, half_ * 0.45, d);
        }`)
      .replace('#include <clipping_planes_fragment>', GAPS)
      .replace('#include <color_fragment>', `
        float face_ = smoothstep(0.9, 1.0, vFlat);
        float line_ = inlay() * face_ * smoothstep(0.03, 0.2, uExpand);
        // At rest it is too thin for a line: the ring itself carries the light.
        line_ = max(line_, (1.0 - smoothstep(0.03, 0.2, uExpand)) * 0.5);
        vec3 tint = mix(uMetal, vec3(1.0, 0.72, 0.34), uGold);
        tint = mix(tint, topicOf(vX), uTopic * face_);
        tint *= mix(1.0, 0.42, uDim) * (1.0 - 0.55 * uGhost) * mix(1.0, 0.22, uFuture * step(0.5, backDist(vU)));
        diffuseColor.rgb = tint * (1.0 - 0.9 * line_);
        // Incognito is smoked glass: the same shape with nothing held in it.
        diffuseColor.a *= clamp(uAlpha, 0.0, 1.0) * mix(1.0, 0.34 + 0.4 * (1.0 - face_), uGhost);`)
      .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
        /* Brushed along its length: streaks a hair wide that run with the loop. */
        float streak = grain(vec2(vX * 130.0, vU * 2.2)) * 0.6 + grain(vec2(vX * 310.0, vU * 5.0)) * 0.4;
        // Finer than a pixel it only shimmers, so it fades before that.
        float brushed = face_ * uThin * (1.0 - smoothstep(0.25, 0.8, fwidth(vX) * 130.0));
        roughnessFactor = clamp(roughnessFactor + (streak - 0.5) * 0.16 * brushed + uFray * 0.25 + (1.0 - uThin) * 0.1, 0.05, 1.0);`)
      .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
        { vec3 gx = normalize(dFdx(vX) * cross(dFdy(-vViewPosition), normal) + dFdy(vX) * cross(normal, dFdx(-vViewPosition)) + 1e-6);
          normal = normalize(normal + gx * (streak - 0.5) * 0.085 * brushed); }`)
      .replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>
        {
          float run = fract(vU / TAU * 3.0 - uPulse * 2.0);
          float pulse = pow(run, 9.0) * 1.6 + 0.16;
          vec3 light = mix(uLine, vec3(1.0, 0.78, 0.42), uGold);
          light = mix(light, topicOf(vX), uTopic * 0.6);
          float e = (1.0 - uGhost) * line_ * pulse * uBreath * mix(1.0, 0.45, uDim) * (1.0 + 1.4 * uSearch);
          // Looking back through what it knows: a bright edge that travels round.
          float sweep = exp(-pow(backDist(vU) - (uReveal - 0.06), 2.0) * 1400.0) * (1.0 - smoothstep(1.0, 1.1, uReveal)) * uSearch * face_;
          // And the place it was after.
          float k = floor((vU - uTarget.x) / TAU + 0.5); float du = vU - uTarget.x - k * TAU;
          float x = mod(abs(k), 2.0) > 0.5 ? -vX : vX;
          float spot = exp(-(du * du * 90.0 + pow(x - uTarget.y, 2.0) * 14.0)) * clamp(uLock, 0.0, 1.0) * face_;
          totalEmissiveRadiance += light * (e * 2.6 + sweep * 2.2) + vec3(1.0, 0.62, 0.42) * spot * 2.4;
        }`);
  };
  return m;
}
const depth = (uniforms) => {
  const m = new THREE.MeshDepthMaterial({ depthPacking: THREE.RGBADepthPacking, side: THREE.DoubleSide });
  m.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, uniforms);
    s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\n' + COMMON + SHAPE).replace('#include <begin_vertex>', PLACE + '\n vec3 transformed = rp;');
    s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\n' + COMMON + '\n varying float vU; varying float vX; varying float vFlat;').replace('#include <clipping_planes_fragment>', GAPS);
  };
  return m;
};
const ribbon = (uniforms, parent) => {
  const mesh = new THREE.Mesh(geometry, metal(uniforms));
  mesh.customDepthMaterial = depth(uniforms);
  mesh.castShadow = mesh.receiveShadow = true;
  mesh.frustumCulled = false;
  parent.add(mesh);
  return mesh;
};
ribbon(U, strip);

/* A second one, for the backup's copy that drifts away. */
const U2 = Object.assign({}, U, {
  uScale: { value: 0.4 }, uGlitch: { value: 0 }, uAlpha: { value: 0 }, uExpand: { value: 0 }, uW: { value: 0.03 }, uGhost: { value: 0 },
  uCut: { value: 0 }, uLock: { value: 0 }, uTopic: { value: 0 }, uBraid: { value: 0 }, uFray: { value: 0 }, uKnot: { value: 0 }, uK: { value: 1 }, uFlipShow: { value: 0 }, uFlip: { value: 0 }, uDraw: { value: 1 },
});
const copyGroup = new THREE.Group();
copyGroup.visible = false;
scene.add(copyGroup);
ribbon(U2, copyGroup).castShadow = false;

/* ── the studio ── */
/* Metal is only what it reflects. This is the room it stands in: long soft lamps and black
   flags in the dark one; in the light one, white walls, with the flags doing the drawing. */
function studio(light) {
  const room = new THREE.Scene();
  const card = (w, h, x, y, z, v, tint = [1, 1, 1]) => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(tint[0] * v, tint[1] * v, tint[2] * v), side: THREE.DoubleSide }));
    m.position.set(x, y, z);
    m.lookAt(0, 0, 0);
    room.add(m);
  };
  /* Walls that go from lit above to dark below: one even grey all round makes metal look like card. */
  const ball = new THREE.SphereGeometry(12, 32, 24), at = ball.attributes.position, shade = [];
  for (let i = 0; i < at.count; i++) {
    const up = clamp(at.getY(i) / 24 + 0.5, 0, 1);
    const v = light ? 0.05 + 0.95 * up * up : 0.018;
    shade.push(v, v, v * 1.05);
  }
  ball.setAttribute('color', new THREE.Float32BufferAttribute(shade, 3));
  room.add(new THREE.Mesh(ball, new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.BackSide })));
  if (light) {
    card(9, 1.6, 0, 6, 1.4, 5);
    card(1.2, 8, -7, 1.4, 2.4, 4.5);
    card(2.4, 8, 6.5, 0.6, 3.5, 0.015);
    card(6, 2.2, -3, 1.2, -8, 0.02);
    card(1, 6, 3, 2, -8, 3.5);
    card(10, 2.4, 0, -4, 6, 0.02);
  } else {
    card(9, 1.5, 0, 6, 1.2, 9, [1, 0.98, 0.95]);
    card(1.1, 8, -7, 1.4, 2.4, 6, [0.86, 0.9, 1]);
    card(7, 0.7, 2, 1.6, -8, 7, [0.9, 0.92, 1]);
    card(1.4, 4, 7.5, -0.5, 3, 2.2, [1, 0.86, 0.74]);
    card(10, 3, 0, -6, 3, 0.16);
  }
  const maker = new THREE.PMREMGenerator(renderer);
  const env = maker.fromScene(room, 0.025).texture;
  maker.dispose();
  room.traverse((o) => { o.geometry?.dispose(); o.material?.dispose(); });
  return env;
}
const rooms = {};
const key = new THREE.DirectionalLight(0xffffff, 1.6);
key.position.set(1.6, 5, 2.4);
key.castShadow = true;
key.shadow.mapSize.set(1024, 1024);
Object.assign(key.shadow.camera, { left: -1.9, right: 1.9, top: 1.9, bottom: -1.9, near: 1, far: 10 });
key.shadow.bias = -0.0006;
key.shadow.normalBias = 0.02;
key.shadow.radius = 5;
scene.add(key);
/* In the light it hovers over the page and dims it a little there: soft, as under a lamp as
   wide as the room. A sharp shadow looked like a second ring, and ran off the picture. */
const under = new THREE.Mesh(
  new THREE.PlaneGeometry(1, 1),
  new THREE.ShaderMaterial({
    uniforms: { uO: { value: 0 }, uH: { value: 1 } },
    vertexShader: 'varying vec2 vUv; void main() { vUv = uv * 2.0 - 1.0; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: 'uniform float uO, uH; varying vec2 vUv; void main() { float d = length(vUv); float a = smoothstep(0.0, 0.2, gl_FragCoord.y / uH) * exp(-pow((d - 0.5) / 0.26, 2.0)) * (1.0 - smoothstep(0.7, 1.0, d)); gl_FragColor = vec4(vec3(0.02, 0.02, 0.06) * a * uO, a * uO); }',
    transparent: true, depthWrite: false, premultipliedAlpha: true, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor,
  }),
);
under.rotation.x = -Math.PI / 2;
under.position.y = -0.46;
under.renderOrder = -1;
scene.add(under);

/* Soft dot texture for every sprite. */
const DOT = (() => {
  const c = document.createElement('canvas'); c.width = c.height = 64;
  const g = c.getContext('2d'), gr = g.createRadialGradient(32, 32, 0, 32, 32, 32);
  gr.addColorStop(0, 'rgba(255,255,255,1)'); gr.addColorStop(0.22, 'rgba(255,255,255,.75)'); gr.addColorStop(1, 'rgba(255,255,255,0)');
  g.fillStyle = gr; g.fillRect(0, 0, 64, 64);
  return new THREE.CanvasTexture(c);
})();

/* Immediate-mode overlays: every frame each active behaviour draws its lines and dots into these pools. */
function pool(kind, cap, size) {
  const g = new THREE.BufferGeometry();
  const pos = new THREE.BufferAttribute(new Float32Array(cap * 3), 3).setUsage(THREE.DynamicDrawUsage);
  const col = new THREE.BufferAttribute(new Float32Array(cap * 4), 4).setUsage(THREE.DynamicDrawUsage);
  g.setAttribute('position', pos); g.setAttribute('color', col);
  const common = { vertexColors: true, transparent: true, depthTest: true, depthWrite: false, toneMapped: false };
  const obj = kind === 'line' ? new THREE.LineSegments(g, new THREE.LineBasicMaterial(common)) : new THREE.Points(g, new THREE.PointsMaterial(Object.assign({ size, map: DOT }, common, { depthTest: false })));
  obj.frustumCulled = false; obj.renderOrder = 5; scene.add(obj);
  let n = 0;
  const put = (x, y, z, c, a) => { if (n >= cap) return; const i = n * 3; pos.array[i] = x; pos.array[i + 1] = y; pos.array[i + 2] = z; const j = n * 4; col.array[j] = c[0]; col.array[j + 1] = c[1]; col.array[j + 2] = c[2]; col.array[j + 3] = Math.min(1, a * (S.ink ? 1 : 0.85)); n++; };
  return {
    reset() { n = 0; },
    dot(p, c, a) { if (a > 0.003) put(p.x, p.y, p.z, c, a); },
    seg(p, q, c, a, c2 = c, a2 = a) { if (a < 0.003 && a2 < 0.003) return; if (n + 2 > cap) return; put(p.x, p.y, p.z, c, a); put(q.x, q.y, q.z, c2, a2); },
    commit() { g.setDrawRange(0, n); pos.updateRange.count = n * 3; col.updateRange.count = n * 4; pos.needsUpdate = col.needsUpdate = true; },
  };
}
const LN = pool('line', 30000), DS = pool('dot', 900, 0.04), DM = pool('dot', 240, 0.1), DL = pool('dot', 40, 0.2);

/* Lock-on ring, billboarded at the found memory. */
const ring = new THREE.Group(), arcs = new THREE.Group();
const ringMat = new THREE.LineBasicMaterial({ color: 0xfcb494, transparent: true, opacity: 0, toneMapped: false, depthTest: false, depthWrite: false });
const beadMat = new THREE.PointsMaterial({ size: 0.12, map: DOT, color: 0xfcb494, transparent: true, opacity: 0, toneMapped: false, depthTest: false, depthWrite: false });
{
  const circle = (r, a0, a1, n) => { const pts = []; for (let i = 0; i <= n; i++) { const a = a0 + ((a1 - a0) * i) / n; pts.push(new THREE.Vector3(Math.cos(a) * r, Math.sin(a) * r, 0)); } return new THREE.BufferGeometry().setFromPoints(pts); };
  for (let q = 0; q < 4; q++) arcs.add(new THREE.Line(circle(1, q * (TAU / 4) + 0.22, (q + 1) * (TAU / 4) - 0.22, 24), ringMat));
  ring.add(arcs, new THREE.Line(circle(0.52, 0, TAU, 48), ringMat), new THREE.Points(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3()]), beadMat));
  for (let q = 0; q < 4; q++) {
    const a = q * (TAU / 4);
    ring.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(Math.cos(a) * 1.18, Math.sin(a) * 1.18, 0), new THREE.Vector3(Math.cos(a) * 1.42, Math.sin(a) * 1.42, 0)]), ringMat));
  }
  ring.renderOrder = 10; scene.add(ring);
}

let camZ = 3.9, reach = 1.75;
/** `zoom` above 1 fills more of the box: the small one beside a reply has no room to waste. */
function resize(w, h, dpr, zoom = 1) {
  renderer.setPixelRatio(Math.min(2, dpr || 1));
  renderer.setSize(w, h, false);
  under.material.uniforms.uH.value = canvas.height;
  /* Small, it is drawn stouter and plainer: fine grain and a hair-thin line only shimmer there. */
  U.uThin.value = clamp((h - 40) / 130, 0, 1);
  camera.aspect = w / Math.max(1, h);
  camZ = (4.5 * Math.max(1, 1.2 / camera.aspect)) / zoom;
  camera.updateProjectionMatrix();
  // The ring round it stays inside the picture.
  reach = Math.min(1.75, Math.tan((15 * Math.PI) / 180) * camZ * camera.aspect * 0.8);
}

/** The app's accent, as [r, g, b] from 0 to 1. */
function colours(main, light, deep, ink) {
  // Steel first, the accent second: full tint made a toy of it.
  const steel = ink ? [0.74, 0.75, 0.8] : [0.8, 0.81, 0.86];
  U.uMetal.value.setRGB(...[0, 1, 2].map((i) => steel[i] * 0.6 + light[i] * 0.4)).convertSRGBToLinear();
  U.uLine.value.setRGB(...(ink ? main : light)).convertSRGBToLinear();
  C.peri = ink ? deep : main;
  C.hi = ink ? deep : light;
  C.peach = ink ? [0.78, 0.4, 0.26] : [0.988, 0.706, 0.58];
  S.ink = ink;
  const k = ink ? 'light' : 'dark';
  scene.environment = rooms[k] ??= studio(ink);
  renderer.toneMappingExposure = ink ? 1 : 1.05;
  key.intensity = ink ? 1.1 : 1.5;
}

/* ── parameters, tweens and a clock-based event queue ── */
const DEF = { e: 0, r: 0, search: 0, lock: 0, k: 1, knot: 0, glitch: 0, ghost: 0, topic: 0, fray: 0, braid: 0, ripple: 0, heat: 0, gold: 0, dim: 0, grow: 0.35,
  draw: 1, alpha: 1, cut: 0, flipShow: 0, speed: 1, future: 0, face: 0, lean: 0, boundary: 0, local: 0, cube: 0, months: 0, yaw: 0.12, size: 1, invert: 0, spark: 0 };
const P = Object.assign({ flip: 0 }, DEF);
const tweens = {};
let events = [], clock = 0;
const easeInOut = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
const easeOut = (t) => 1 - Math.pow(1 - t, 3);
const easeBack = (t) => { const c = 1.9; return 1 + (c + 1) * Math.pow(t - 1, 3) + c * Math.pow(t - 1, 2); };
const go = (k, to, dur = 0.8, ease = easeInOut) => { tweens[k] = { from: P[k], to, t0: clock, dur, ease }; };
const put = (k, v) => { delete tweens[k]; P[k] = v; };
const later = (dt, fn) => { events.push({ t: clock + dt, fn }); };
function stepTimeline() {
  events.sort((a, b) => a.t - b.t);
  while (events.length && events[0].t <= clock) events.shift().fn();
  for (const k in tweens) {
    const tw = tweens[k], p = Math.min(1, (clock - tw.t0) / tw.dur);
    P[k] = tw.from + (tw.to - tw.from) * tw.ease(p);
    if (p >= 1) delete tweens[k];
  }
}
const pose = (over = {}) => { for (const k in DEF) go(k, k in over ? over[k] : DEF[k], 0.9); };

const S = {
  mode: null, age: 0, yaw: 0.4, phi: 0.6, phiRate: 0.05, phiLock: null, pulse: 0, flow: 0, poke: 0,
  target: U.uTarget.value, cutU: 0, flipU: 0, ov: {}, ovT: {}, glints: [], flashes: [], debris: [], beads: [], knots: [], ends: [], cal: [], bg: [],
  look: { x: 0, y: 0, tx: 0, ty: 0 }, pointer: null, searching: false, grown: 0.2, rate: 0.5, tmGoal: 0.3,
};

/* ── geometry helpers ── */
const V = () => new THREE.Vector3();
const tA = V(), tB = V(), tC = V(), tD = V(), tE = V(), RIGHT = V(), UPV = V();
function mobiusCPU(u, v, out, uni = U) {
  const a = 0.5 * uni.uK.value * u + uni.uPhi.value, w = uni.uW.value, kn = uni.uKnot.value, s = uni.uScale.value;
  const r = 1 + w * v * Math.cos(a) + kn * 0.22 * Math.cos(3 * u);
  return out.set(s * r * Math.cos(u), s * (w * v * Math.sin(a) + kn * 0.32 * Math.sin(3 * u)), s * r * Math.sin(u));
}
const stripPoint = (u, v, out = V()) => mobiusCPU(u, v, out).applyMatrix4(strip.matrixWorld);
const uBack = (d) => NOW - d * TAU;
function anchor(kind, out) {
  let best = -1e9, bu = 0;
  for (let i = 0; i < 36; i++) {
    const u = (i / 36) * TAU; stripPoint(u, 0, tA);
    const s = kind === 'right' ? tA.x : kind === 'front' ? -tA.distanceTo(camera.position) : tA.y;
    if (s > best) { best = s; bu = u; }
  }
  out.u = bu;
  return stripPoint(bu, 0, out);
}
function nearestTo(p, out) {
  let best = 1e9, bu = 0;
  for (let i = 0; i < 48; i++) { const u = (i / 48) * TAU; const d = stripPoint(u, 0, tA).distanceToSquared(p); if (d < best) { best = d; bu = u; } }
  return stripPoint(bu, 0, out);
}
function billCircle(c, r, col, a, n = 40, a0 = 0, a1 = TAU) {
  for (let i = 0; i < n; i++) {
    const p = a0 + ((a1 - a0) * i) / n, q = a0 + ((a1 - a0) * (i + 1)) / n;
    tA.copy(c).addScaledVector(RIGHT, Math.cos(p) * r).addScaledVector(UPV, Math.sin(p) * r);
    tB.copy(c).addScaledVector(RIGHT, Math.cos(q) * r).addScaledVector(UPV, Math.sin(q) * r);
    LN.seg(tA, tB, col, a);
  }
}
const bez = (p0, c, p1, t, out) => { const u = 1 - t; return out.set(u * u * p0.x + 2 * u * t * c.x + t * t * p1.x, u * u * p0.y + 2 * u * t * c.y + t * t * p1.y, u * u * p0.z + 2 * u * t * c.z + t * t * p1.z); };
const TC = V(), TP = V(), TQ = V(), G1 = V(), G2 = V(), G3 = V(), G4 = V();
function tether(p0, p1, o) {
  const a = o.a; if (a < 0.01) return;
  if (o.ctrl) TC.copy(o.ctrl); else { TC.copy(p0).add(p1).multiplyScalar(0.5); TC.y += (o.bend ?? 0.25) * p0.distanceTo(p1); }
  const colAt = (t) => (o.gate != null && t > o.gate ? o.colB : o.colA);
  for (let i = 0; i < 40; i++) { bez(p0, TC, p1, i / 40, TP); bez(p0, TC, p1, (i + 1) / 40, TQ); LN.seg(TP, TQ, colAt(i / 40), 0.32 * a); }
  const n = o.count ?? 12;
  for (let j = 0; j < n; j++) {
    let t = (((j / n + o.phase) % 1) + 1) % 1; if (o.back) t = 1 - t;
    bez(p0, TC, p1, t, TP); DM.dot(TP, colAt(t), a * Math.sin(t * Math.PI) * 0.9);
  }
  if (o.gate != null && o.gateOut) {
    const g = bez(p0, TC, p1, o.gate, o.gateOut), s = 0.075;
    const pts = [G1.copy(g).addScaledVector(UPV, s), G2.copy(g).addScaledVector(RIGHT, s), G3.copy(g).addScaledVector(UPV, -s), G4.copy(g).addScaledVector(RIGHT, -s)];
    for (let i = 0; i < 4; i++) LN.seg(pts[i], pts[(i + 1) % 4], C.peach, 0.9 * a);
  }
}

/* ── sound (off until you turn it on) ── */
let AC = null, NOISE = null, soundOn = false;
function ac() {
  if (!AC) {
    AC = new (window.AudioContext || window.webkitAudioContext)();
    const b = AC.createBuffer(1, AC.sampleRate, AC.sampleRate), d = b.getChannelData(0);
    for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    NOISE = b;
  }
  return AC;
}
const env = (g, t, att, peak, dec) => { g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(peak, t + att); g.gain.exponentialRampToValueAtTime(0.0001, t + att + dec); };
function tone(f, f2, dur, peak, type = 'sine') { const a = ac(), t = a.currentTime, o = a.createOscillator(), g = a.createGain(); o.type = type; o.frequency.setValueAtTime(f, t); if (f2) o.frequency.exponentialRampToValueAtTime(f2, t + dur); env(g, t, 0.005, peak, dur); o.connect(g).connect(a.destination); o.start(t); o.stop(t + dur + 0.05); }
function hiss(f1, f2, dur, peak, q = 4, type = 'bandpass') { const a = ac(), t = a.currentTime, s = a.createBufferSource(), f = a.createBiquadFilter(), g = a.createGain(); s.buffer = NOISE; f.type = type; f.Q.value = q; f.frequency.setValueAtTime(f1, t); f.frequency.exponentialRampToValueAtTime(f2, t + dur); env(g, t, dur * 0.3, peak, dur * 0.7); s.connect(f).connect(g).connect(a.destination); s.start(t); s.stop(t + dur + 0.05); }
const SFX = {
  unfold: () => hiss(400, 3200, 0.9, 0.05), collapse: () => hiss(3200, 400, 0.8, 0.04), flip: () => hiss(900, 2600, 0.4, 0.035),
  lock: () => { tone(150, 60, 0.45, 0.16); tone(1800, 1200, 0.05, 0.03, 'triangle'); }, tick: () => tone(2200 + Math.random() * 900, null, 0.03, 0.01, 'triangle'),
  glint: () => tone(2600, 3400, 0.12, 0.01), pop: () => tone(700, 1300, 0.09, 0.04), cut: () => hiss(5000, 1500, 0.3, 0.05, 1, 'highpass'),
  glitch: () => { tone(90, 70, 0.25, 0.04, 'square'); hiss(2000, 800, 0.2, 0.03, 2); },
};
const sfx = (k) => { if (!soundOn || !SFX[k]) return; try { SFX[k](); } catch (e) {} };

/* ── shared effects ── */
const flashPlane = (col = C.hi) => S.flashes.push({ plane: true, t: 0, dur: 0.95, col });
const flashAt = (pos, col = C.peach) => S.flashes.push({ plane: false, pos: pos.clone(), t: 0, dur: 0.7, col });
function debrisAt(u) {
  for (let i = 0; i < 130; i++) {
    const p = stripPoint(u + (Math.random() - 0.5) * 0.14, Math.random() * 2 - 1);
    const v = new THREE.Vector3(Math.random() - 0.5, Math.random() - 0.3, Math.random() - 0.5).normalize().multiplyScalar(0.15 + Math.random() * 0.5);
    S.debris.push({ p, v, life: 1 });
  }
}

/** Where an idea sits on the loop (and how far it has been pulled off it). */
const beadPos = (b, o) => { stripPoint(uBack(b.d), b.v, o); o.y += b.pulled * 0.7; return o; };

/* ── overlays drawn every frame ── */
const CUBE = new THREE.Vector3(1.95, 0.1, 0.2), WEB_FAR = new THREE.Vector3(3.6, 1.5, -0.7), CLOUD_FAR = new THREE.Vector3(4.2, 0.55, -0.4);
const AR = V(), GATE = V(), WEB_END = V(), CUR = V(), CUR_A = V();
function drawOverlays(dt) {
  const ov = S.ov, t = clock;
  for (const k of ['sandbox', 'web', 'cloud', 'bg', 'copy', 'beads', 'cal', 'loose', 'curious', 'knot']) ov[k] = (ov[k] || 0) + ((S.ovT[k] || 0) - (ov[k] || 0)) * Math.min(1, dt * 4);

  if (P.boundary > 0.01) {
    const solid = P.local, n = 128, R = reach;
    for (let i = 0; i < n; i++) {
      if (solid < 0.5 && i % 4 > 1) continue;
      tA.set(Math.cos((i / n) * TAU) * R, 0, Math.sin((i / n) * TAU) * R).applyMatrix4(strip.matrixWorld);
      tB.set(Math.cos(((i + 1) / n) * TAU) * R, 0, Math.sin(((i + 1) / n) * TAU) * R).applyMatrix4(strip.matrixWorld);
      LN.seg(tA, tB, C.peri, P.boundary * (0.3 + 0.45 * solid));
      if (solid > 0.01) { tA.multiplyScalar(0.985); tB.multiplyScalar(0.985); LN.seg(tA, tB, C.hi, solid * 0.25 * (0.75 + 0.25 * Math.sin(t * 2 + i * 0.2))); }
    }
  }
  if (P.cube > 0.01) {
    const a = P.cube, h = 0.22, ry = t * 0.35, rx = 0.45;
    const corner = (i, out) => {
      const x = i & 1 ? h : -h, y = i & 2 ? h : -h, z = i & 4 ? h : -h;
      const x1 = x * Math.cos(ry) + z * Math.sin(ry), z1 = -x * Math.sin(ry) + z * Math.cos(ry);
      const y2 = y * Math.cos(rx) - z1 * Math.sin(rx), z2 = y * Math.sin(rx) + z1 * Math.cos(rx);
      return out.set(CUBE.x + x1, CUBE.y + y2, CUBE.z + z2);
    };
    for (const [i, j] of [[0, 1], [2, 3], [4, 5], [6, 7], [0, 2], [1, 3], [4, 6], [5, 7], [0, 4], [1, 5], [2, 6], [3, 7]]) LN.seg(corner(i, tA), corner(j, tB), C.hi, 0.75 * a);
    for (let i = 0; i < 22; i++) { const g = t * 1.6 + i * 0.9; tC.set(CUBE.x + Math.cos(g) * 0.12, CUBE.y + Math.sin(t * 2 + i) * 0.1, CUBE.z + Math.sin(g) * 0.12); DS.dot(tC, i % 5 ? C.hi : C.peach, a * 0.9); }
    tether(anchor('right', AR), CUBE, { a: a * ov.sandbox, colA: C.hi, bend: 0.12, phase: t * 0.5, count: 9 });
  }
  if (ov.web > 0.01) {
    S.webT = (S.webT || 0) + dt;
    const p = (S.webT % 3.4) / 3.4;
    const ext = p < 0.35 ? easeInOut(p / 0.35) : p < 0.5 ? 1 : p < 0.85 ? 1 - easeInOut((p - 0.5) / 0.35) : 0;
    const back = p >= 0.5 && p < 0.85;
    anchor('right', AR); WEB_END.copy(AR).lerp(WEB_FAR, ext);
    tether(AR, WEB_END, { a: ov.web * Math.min(1, ext * 4), colA: back ? C.peach : C.hi, bend: 0.12, phase: (t * 0.9) % 1, back, count: 10 });
  }
  if (ov.cloud > 0.01) {
    anchor('right', AR);
    tether(AR, CLOUD_FAR, { a: ov.cloud, colA: C.peach, colB: C.hi, gate: S.gate ? 0.36 : null, gateOut: GATE, bend: 0.08, phase: t * 0.32, count: 18 });
  }
  if (ov.bg > 0.01) {
    for (let i = 0; i < S.bg.length; i++) {
      const b = S.bg[i];
      b.th += dt * 0.35;
      tC.set(Math.cos(b.th) * 1.95, 0.5 * Math.sin(b.th * 0.8 + i), Math.sin(b.th) * 0.9 - 0.2);
      if (b.merge < 0) { b.prog += dt * b.rate; if (b.prog >= 1) { b.prog = 1; b.merge = 0; } }
      else {
        b.merge += dt / 0.8;
        tC.lerp(stripPoint(b.th, 0, tD), easeInOut(Math.min(1, b.merge)));
        if (b.merge >= 1) { flashAt(tC, C.hi); sfx('pop'); b.merge = -1; b.prog = 0; b.th += Math.PI * 0.7; }
      }
      b.pos.copy(tC);
      const sc = b.merge > 0 ? 1 - 0.7 * b.merge : 1;
      billCircle(b.pos, 0.11 * sc, C.hi, 0.55 * ov.bg, 36);
      billCircle(b.pos, 0.145 * sc, C.peach, 0.95 * ov.bg, 32, Math.PI / 2, Math.PI / 2 - b.prog * TAU);
      tC.copy(b.pos).addScaledVector(RIGHT, Math.cos(t * 4 + i) * 0.11 * sc).addScaledVector(UPV, Math.sin(t * 4 + i) * 0.11 * sc); DS.dot(tC, C.white, ov.bg);
    }
  }
  if (ov.copy > 0.01) {
    S.copyT = (S.copyT || 0) + dt;
    const p = (S.copyT % 4.2) / 4.2, e = easeInOut(p);
    copyGroup.visible = true;
    copyGroup.position.set(2.3 * e, 1.25 * e, -1.2 * e);
    copyGroup.rotation.copy(strip.rotation);
    U2.uScale.value = U.uScale.value * (1 - 0.7 * e); U2.uW.value = U.uW.value;
    U2.uGlitch.value = 0.1 + 0.9 * e;
    U2.uAlpha.value = ov.copy * 0.9 * (p < 0.6 ? 1 : 1 - (p - 0.6) / 0.4);
  } else { copyGroup.visible = false; }
  if (ov.beads > 0.01) {
    S.beads.forEach((b, i) => {
      if (b.pulled) b.pulled = Math.min(1, b.pulled + dt * 1.2);
      b.a += (1 - b.a) * Math.min(1, dt * 3);
      const p = beadPos(b, tC), a = ov.beads * b.a * (1 - b.pulled);
      DM.dot(p, b.col, a); DL.dot(p, b.col, a * 0.2);
    });
    for (const [i, j] of S.knots) {
      const bi = S.beads[i], bj = S.beads[j]; if (!bi || !bj || bi.pulled || bj.pulled) continue;
      beadPos(bi, tD); beadPos(bj, tE);
      tether(tD, tE, { a: ov.beads, colA: C.peach, ctrl: tC.copy(tD).add(tE).multiplyScalar(0.2), phase: t * 0.25 + i * 0.3, count: 8 });
    }
  }
  if (ov.cal > 0.01) {
    S.cal.forEach((c) => {
      stripPoint(uBack(c.d), c.v, tC);
      if (c.f) { billCircle(tC, 0.045, C.hi, 0.6 * ov.cal, 20); DS.dot(tC, C.hi, 0.4 * ov.cal); }
      else { DM.dot(tC, C.hi, ov.cal); DL.dot(tC, C.hi, ov.cal * 0.15); }
    });
    stripPoint(NOW, 0, tC); DM.dot(tC, C.peach, ov.cal); DL.dot(tC, C.peach, ov.cal * 0.35);
  }
  if (ov.loose > 0.01) {
    S.ends.forEach((e, i) => {
      e.len += (e.tlen - e.len) * Math.min(1, dt * 3);
      stripPoint(e.u, 1.0, tC);
      const n = 18, sway = (s) => Math.sin(t * 1.2 + e.ph + s * 2) * 0.06 * s;
      for (let k = 0; k < n; k++) {
        const s0 = k / n, s1 = (k + 1) / n;
        tA.set(tC.x + sway(s0), tC.y - e.len * s0, tC.z + sway(s0) * 0.5);
        tB.set(tC.x + sway(s1), tC.y - e.len * s1, tC.z + sway(s1) * 0.5);
        LN.seg(tA, tB, C.hi, 0.5 * ov.loose * (1 - s0 * 0.4));
      }
      if (e.len > 0.05) DM.dot(tB, C.hi, 0.7 * ov.loose);
      if (e.tied) DS.dot(tC, C.gold, ov.loose);
      e.tip = e.tip || V(); e.tip.copy(tB);
    });
  }
  if (ov.curious > 0.01) {
    if (S.pointer) { tA.set(S.pointer[0], S.pointer[1], 0.5).unproject(camera).sub(camera.position).normalize(); CUR.copy(camera.position).addScaledVector(tA, camZ * 0.85); }
    else CUR.set(Math.cos(t * 0.5) * 1.6, 0.6 + 0.3 * Math.sin(t * 0.7), 0.4);
    nearestTo(CUR, CUR_A);
    tB.copy(CUR_A).lerp(CUR, 0.82);
    tE.copy(tB);
    tether(CUR_A, tE, { a: ov.curious, colA: C.hi, bend: 0.06, phase: t * 0.6, count: 8 });
    DM.dot(tE, C.peach, ov.curious);
  }
  if (ov.knot > 0.01) { stripPoint(NOW, 0, tC); DM.dot(tC, C.gold, ov.knot); billCircle(tC, 0.06, C.gold, 0.8 * ov.knot, 24); }

  S.glints = S.glints.filter((g) => (g.t += dt) < 1.3);
  for (const g of S.glints) { const a = Math.sin((g.t / 1.3) * Math.PI); stripPoint(g.u, 0, tC); DS.dot(tC, C.white, a * 0.9); DM.dot(tC, C.peach, a * 0.3); }
  S.debris = S.debris.filter((d) => (d.life -= dt / 1.4) > 0);
  for (const d of S.debris) { d.p.addScaledVector(d.v, dt); d.v.multiplyScalar(1 - dt * 1.5); DS.dot(d.p, d.life > 0.5 ? C.hi : C.peach, d.life * 0.9); }
  S.flashes = S.flashes.filter((f) => (f.t += dt) < f.dur);
  for (const f of S.flashes) {
    const p = f.t / f.dur, a = (1 - p) * 0.85;
    if (f.plane) {
      const R = U.uScale.value * (1.02 + 0.65 * easeOut(p));
      for (let i = 0; i < 96; i++) {
        tA.set(Math.cos((i / 96) * TAU) * R, 0, Math.sin((i / 96) * TAU) * R).applyMatrix4(strip.matrixWorld);
        tB.set(Math.cos(((i + 1) / 96) * TAU) * R, 0, Math.sin(((i + 1) / 96) * TAU) * R).applyMatrix4(strip.matrixWorld);
        LN.seg(tA, tB, f.col, a);
      }
    } else billCircle(f.pos, 0.04 + 0.26 * easeOut(p), f.col, a, 32);
  }
  if (P.spark > 0.01) { stripPoint(P.draw * TAU, 0, tC); DL.dot(tC, C.peach, P.spark); DM.dot(tC, C.white, P.spark); }
}

/* ── moods ── */
const M = addMoods({ S, P, C, LANES, NOW, TAU, go, put, later, pose, flashPlane, flashAt, debrisAt, sfx, stripPoint, uBack, easeBack, easeOut, V });
let mood = null;
function setMood(key) {
  const m = M[key];
  if (!m || mood === key) return;
  mood = key;
  S.age = 0;
  events = [];
  S.ovT = {}; S.phiRate = m.turn ?? 0.05; S.phiLock = null; S.searching = false;
  S.target.set(uBack(0.42), LANES[2]);
  S.glints = []; S.beads = []; S.knots = []; S.ends = []; S.cal = []; S.bg = [];
  pose(m.pose);
  // Not part of a pose: a cell caught half turned over would stay that way.
  go('flip', 0, 0.6);
  if (m.enter) m.enter();
  whereabouts();
}
/* Where the model runs, over whatever mood it is in: a closed ring when nothing leaves the
   device, and while a cloud model works, a strand going out to it. The gate on that strand is
   the Privacy Mirror, so it is drawn only where the mirror is on. */
let where = null;
const TALKS = new Set(['thinking', 'writing']);
function whereabouts() {
  if (mood === 'local' || mood === 'cloud' || mood === 'backup') { S.gate = true; return; }
  go('boundary', where === 'local' ? 0.8 : 0, 0.9);
  go('local', where === 'local' ? 1 : 0, 0.9);
  S.ovT.cloud = where && where !== 'local' && TALKS.has(mood) ? 0.8 : 0;
  S.gate = where === 'masked';
}

/* ── frame ── */
function step(dt) {
  clock += dt;
  S.age += dt;
  stepTimeline();
  if (M[mood]?.tick) M[mood].tick(dt, S.age);
  S.poke *= Math.exp(-dt * 6);
  S.yaw += dt * (P.lock > 0.5 ? Math.min(P.yaw, 0.035) : P.yaw);
  if (S.phiLock != null) {
    const d = S.phiLock - S.phi, k = Math.round(d / Math.PI);
    S.phi += (d - k * Math.PI) * Math.min(1, dt * 2);
  } else S.phi += dt * S.phiRate;
  S.pulse += dt * (0.06 + 0.28 * P.search) * P.speed + dt * S.poke * 0.8;
  S.flow += dt * (1 + 2.5 * P.search) * Math.max(0.2, Math.abs(P.speed));
  S.look.x += (S.look.tx - S.look.x) * Math.min(1, dt * 3);
  S.look.y += (S.look.ty - S.look.y) * Math.min(1, dt * 3);
}

function draw(dt) {
  const grow = mood === 'growing' ? P.grow : S.grown;
  // Folded up it is a ring of wire; open, a ribbon.
  U.uExpand.value = clamp(P.e, 0, 1);
  U.uThick.value = (0.034 + 0.016 * clamp(P.e, 0, 1) + 0.01 * grow) * (1 + 0.7 * (1 - U.uThin.value));
  U.uW.value = 0.02 + 0.4 * Math.max(0, P.e) * (1 + 0.15 * (1 - U.uThin.value));
  U.uScale.value = (0.46 + 0.5 * P.e) * P.size;
  U.uReveal.value = P.r; U.uSearch.value = P.search; U.uLock.value = P.lock; U.uTime.value = clock;
  U.uBreath.value = (0.85 + 0.15 * Math.sin(clock * (P.dim > 0.5 ? 0.6 : 1.3))) * (1 + 1.2 * S.poke);
  U.uK.value = P.k; U.uKnot.value = P.knot; U.uGlitch.value = P.glitch; U.uGhost.value = P.ghost; U.uTopic.value = P.topic; U.uFray.value = P.fray;
  U.uBraid.value = P.braid; U.uRipple.value = P.ripple; U.uGold.value = P.gold; U.uDim.value = P.dim; U.uGrow.value = grow;
  U.uDraw.value = P.draw; U.uAlpha.value = P.alpha; U.uCut.value = P.cut; U.uCutU.value = S.cutU; U.uFlip.value = P.flip;
  U.uFlipU.value = S.flipU; U.uFlipShow.value = P.flipShow; U.uFuture.value = P.future; U.uPhi.value = S.phi; U.uPulse.value = S.pulse;

  strip.rotation.set(BASE_TILT + P.invert * Math.PI, S.yaw, -0.12);
  const lean = 1 + 2 * P.lean;
  camera.position.set(S.look.x * 0.5 * lean, 1.15 + (3.3 - 1.15) * P.face + S.look.y * 0.35 * lean, camZ * (1 - 0.35 * P.face));
  camera.lookAt(0, -0.04, 0);
  strip.updateMatrixWorld(true);
  camera.updateMatrixWorld(true);
  const me = camera.matrixWorld.elements;
  RIGHT.set(me[0], me[1], me[2]);
  UPV.set(me[4], me[5], me[6]);

  LN.reset(); DS.reset(); DM.reset(); DL.reset();
  drawOverlays(dt);
  LN.commit(); DS.commit(); DM.commit(); DL.commit();

  stripPoint(S.target.x, S.target.y, tE);
  ring.position.copy(tE);
  ring.quaternion.copy(camera.quaternion);
  const lk = Math.max(0, P.lock);
  ring.scale.setScalar((2.6 - 1.6 * lk) * 0.15);
  ringMat.opacity = Math.min(1, lk) * 0.95;
  beadMat.opacity = Math.min(1, lk) * (0.85 + 0.15 * Math.sin(clock * 3));
  arcs.rotation.z = clock * 0.9;
  under.material.uniforms.uO.value = S.ink ? 0.2 * clamp(P.alpha, 0, 1) * P.draw * (1 - 0.8 * P.ghost) : 0;
  under.scale.setScalar(U.uScale.value * 3.2);
  renderer.render(scene, camera);
}

/** No graphics card: the processor draws every pixel, and the rest of the app needs it too. */
const bySoftware = () => {
  const gl = renderer.getContext();
  const info = gl.getExtension('WEBGL_debug_renderer_info');
  return /swiftshader|llvmpipe|softpipe|basic render|software/i.test(String(info ? gl.getParameter(info.UNMASKED_RENDERER_WEBGL) : ''));
};

return {
  resize,
  bySoftware,
  /** Without the shadow it throws on itself: half the work. */
  plain() { renderer.shadowMap.enabled = false; key.castShadow = false; },
  colours,
  setMood,
  /** Straight to how a mood settles, with no movement: for people who asked for less of it. */
  settle() { for (let i = 0; i < 90; i++) step(0.05); },
  frame(dt) { step(dt); draw(dt); },
  look(x, y) { S.look.tx = x; S.look.ty = y; S.pointer = x || y ? [x * 2, -y * 2] : null; },
  poke(strength = 1) { S.poke = Math.max(S.poke, strength); if (strength >= 1) sfx('pop'); },
  /** How fast words are arriving, 0 to 1. */
  rate(v) { S.rate = v; },
  time(d) { S.tmGoal = d; },
  /** Where the person's own chats sit on the loop, for the time machine. */
  where(w) { where = w; whereabouts(); },
  /** How many of its strands it has, 0 to 1. */
  grown(v) { S.grown = v; },
  marks(ds) { S.marks = ds.map((d, i) => ({ d, v: ((i * 0.618) % 1) * 1.3 - 0.65 })); },
  flash() { flashPlane(); sfx('lock'); },
  sound(on) { soundOn = on; if (on) { try { ac().resume(); } catch { /* no sound device */ } } },
  dispose() { geometry.dispose(); Object.values(rooms).forEach((t) => t.dispose()); renderer.dispose(); renderer.forceContextLoss(); },
};
}
