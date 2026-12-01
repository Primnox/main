// Shared pieces for the film's sections: seeded random numbers, GLSL noise, star/particle points, easing.
import * as THREE from 'three';

export function rng(seed) { let s = seed; return () => (s = (s * 16807) % 2147483647) / 2147483647; }
export const ramp = (t, a, b) => Math.min(1, Math.max(0, (t - a) / (b - a)));
export const smooth = x => x * x * (3 - 2 * x);

export const NOISE = `
float h31(vec3 p){ return fract(sin(dot(p,vec3(127.1,311.7,74.7)))*43758.5453); }
float n3(vec3 p){ vec3 i=floor(p), f=fract(p); f=f*f*(3.-2.*f);
  return mix(mix(mix(h31(i),h31(i+vec3(1,0,0)),f.x),mix(h31(i+vec3(0,1,0)),h31(i+vec3(1,1,0)),f.x),f.y),
             mix(mix(h31(i+vec3(0,0,1)),h31(i+vec3(1,0,1)),f.x),mix(h31(i+vec3(0,1,1)),h31(i+vec3(1,1,1)),f.x),f.y),f.z); }
float fbm(vec3 p){ float a=.5,s=0.; for(int i=0;i<6;i++){ s+=a*n3(p); p=p*2.03+vec3(1.7,9.2,3.1); a*=.5; } return s; }
float fbm3(vec3 p){ float a=.5,s=0.; for(int i=0;i<3;i++){ s+=a*n3(p); p=p*2.03+vec3(1.7,9.2,3.1); a*=.5; } return s; }
`;

// glowing points: per-point size and colour; uFade fades the whole cloud
export function points(n, fn, blending = THREE.AdditiveBlending) {
  const pos = new Float32Array(n * 3), col = new Float32Array(n * 3), size = new Float32Array(n);
  for (let i = 0; i < n; i++) { const o = fn(i); pos.set(o.p, i * 3); col.set(o.c, i * 3); size[i] = o.s; }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  geo.setAttribute('color', new THREE.BufferAttribute(col, 3));
  geo.setAttribute('size', new THREE.BufferAttribute(size, 1));
  const mat = new THREE.ShaderMaterial({
    uniforms: { uFade: { value: 1 }, uScale: { value: 400 } },
    vertexShader: `attribute float size; attribute vec3 color; varying vec3 vC; uniform float uScale;
      void main(){ vC=color; vec4 mv=modelViewMatrix*vec4(position,1.); gl_Position=projectionMatrix*mv;
      gl_PointSize=clamp(size*uScale/(-mv.z), 1.0, 64.0); }`,
    fragmentShader: `varying vec3 vC; uniform float uFade;
      void main(){ float d=length(gl_PointCoord-.5); float a=smoothstep(.5,.0,d); a*=a;
      ${blending === THREE.MultiplyBlending ? 'gl_FragColor=vec4(mix(vec3(1.),vC,a*uFade),1.);' : 'gl_FragColor=vec4(vC*a*uFade,1.);'} }`,
    blending, depthWrite: false, depthTest: blending !== THREE.AdditiveBlending ? true : true, transparent: true,
    premultipliedAlpha: blending === THREE.MultiplyBlending
  });
  return new THREE.Points(geo, mat);
}

// a soft cloud puff texture drawn once
export function puffTexture(seed = 3) {
  const c = document.createElement('canvas'); c.width = c.height = 256;
  const g = c.getContext('2d'); const R = rng(seed);
  for (let i = 0; i < 70; i++) {
    const x = 128 + (R() - .5) * 150, y = 128 + (R() - .5) * 90, r = 20 + R() * 55;
    const gr = g.createRadialGradient(x, y, 0, x, y, r);
    gr.addColorStop(0, 'rgba(255,255,255,0.22)'); gr.addColorStop(1, 'rgba(255,255,255,0)');
    g.fillStyle = gr; g.beginPath(); g.arc(x, y, r, 0, Math.PI * 2); g.fill();
  }
  const t = new THREE.CanvasTexture(c); return t;
}
