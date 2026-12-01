// Section 2, 0:39-1:25: out of the clouds at dawn, low over a young ocean, across the shore and the plains,
// down into the tall grass, where one unremarkable animal walks.
import * as THREE from 'three';
import { rng, ramp, smooth, NOISE, puffTexture } from './lib.js';

export const DUR = 46;
const SUN_DIR = new THREE.Vector3(0.35, 0.07, -1).normalize();

// the land: ocean in front (z > -1500), gentle plains after the shore, far mountains; same formula in GLSL
const land = z => smooth(Math.min(1, Math.max(0, (-1350 - z) / 300)));
export function height(x, z) {
  const l = land(z);
  return l * (6 + 4 * Math.sin(x * 0.013) * Math.sin(z * 0.011) + 3 * Math.sin(x * 0.031 + z * 0.017)) - (1 - l) * 25;
}
const HEIGHT_GLSL = `
float landM(float z){ float x=clamp((-1350.-z)/300.,0.,1.); return x*x*(3.-2.*x); }
float hgt(vec2 q){ float l=landM(q.y);
  float h=l*(6.+4.*sin(q.x*.013)*sin(q.y*.011)+3.*sin(q.x*.031+q.y*.017))-(1.-l)*25.;
  float far=clamp((-3300.-q.y)/1500.,0.,1.);
  h+=far*far*(520.*fbm(vec3(q*.0013,1.))-80.);
  h+=l*6.*fbm(vec3(q*.01,4.))*(1.-far);
  return h; }`;

const SKY_GLSL = `
uniform vec3 uSun;
vec3 sky(vec3 d){
  float e=d.y;
  vec3 zen=vec3(.30,.40,.55), hor=vec3(.86,.72,.60), low=vec3(.55,.52,.50);
  vec3 c=mix(hor,zen,smoothstep(0.,.45,e));
  c=mix(c,low,smoothstep(0.,-.2,e));
  float s=max(dot(d,uSun),0.);
  c+=vec3(1.,.78,.55)*(pow(s,8.)*.35+pow(s,64.)*.6)+vec3(1.,.95,.85)*smoothstep(.9994,.9997,s)*2.;
  return c; }`;

export function build() {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(52, 16 / 9, 0.05, 12000);
  const R = rng(11);
  const U = { uSun: { value: SUN_DIR }, uTime: { value: 0 } };

  // sky dome
  scene.add(new THREE.Mesh(new THREE.SphereGeometry(9000, 64, 32), new THREE.ShaderMaterial({
    uniforms: U, side: THREE.BackSide, depthWrite: false,
    vertexShader: `varying vec3 vD; void main(){ vD=normalize(position); gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`,
    fragmentShader: SKY_GLSL + `varying vec3 vD; void main(){ gl_FragColor=vec4(sky(normalize(vD)),1.); }`
  })));

  // terrain
  const tgeo = new THREE.PlaneGeometry(9000, 9000, 700, 700); tgeo.rotateX(-Math.PI / 2); tgeo.translate(0, 0, -3500);
  scene.add(new THREE.Mesh(tgeo, new THREE.ShaderMaterial({
    uniforms: U,
    vertexShader: NOISE + HEIGHT_GLSL + `varying vec3 vW;
      void main(){ vec3 p=position; p.y=hgt(p.xz); vW=(modelMatrix*vec4(p,1.)).xyz; gl_Position=projectionMatrix*viewMatrix*vec4(vW,1.); }`,
    fragmentShader: NOISE + HEIGHT_GLSL + SKY_GLSL + `varying vec3 vW;
      void main(){
        vec2 q=vW.xz; float e=2.;
        vec3 n=normalize(vec3(hgt(q-vec2(e,0.))-hgt(q+vec2(e,0.)),2.*e,hgt(q-vec2(0.,e))-hgt(q+vec2(0.,e))));
        float v=fbm(vec3(q*.02,2.)), v2=fbm(vec3(q*.15,7.));
        vec3 grass=mix(vec3(.36,.36,.20),vec3(.55,.47,.28),v)*(.8+.4*v2);
        vec3 sand=vec3(.62,.56,.45)*(.9+.2*v2);
        vec3 rock=mix(vec3(.38,.36,.34),vec3(.5,.47,.44),v2);
        float y=vW.y;
        vec3 c=mix(sand,grass,smoothstep(1.5,5.,y));
        c=mix(c,rock,smoothstep(.75,.55,n.y)+smoothstep(120.,260.,y));
        c=mix(c,vec3(.88,.88,.9),smoothstep(380.,460.,y+40.*v));
        c=mix(c,c*.55,smoothstep(.9,.6,fbm(vec3(q*.004,9.))));    // cloud shadows on the land
        float d=max(dot(n,uSun),0.);
        c*= .35+.95*d;
        float dist=length(vW-cameraPosition);
        float fog=1.-exp(-dist*.00028);
        c=mix(c,sky(normalize(vW-cameraPosition))*.95,fog);
        gl_FragColor=vec4(c,1.); }`
  })));

  // ocean
  const ogeo = new THREE.PlaneGeometry(9000, 6000, 1, 1); ogeo.rotateX(-Math.PI / 2); ogeo.translate(0, 0, 1000);
  scene.add(new THREE.Mesh(ogeo, new THREE.ShaderMaterial({
    uniforms: U,
    vertexShader: `varying vec3 vW; void main(){ vW=(modelMatrix*vec4(position,1.)).xyz; gl_Position=projectionMatrix*viewMatrix*vec4(vW,1.); }`,
    fragmentShader: NOISE + SKY_GLSL + `varying vec3 vW; uniform float uTime;
      void main(){
        vec2 q=vW.xz;
        float a=fbm3(vec3(q*.03,uTime*.25)), b=fbm3(vec3(q*.11+7.,uTime*.4));
        vec3 n=normalize(vec3((a-.5)*.5+(b-.5)*.25,1.,(fbm3(vec3(q*.03+3.,uTime*.25))-.5)*.5));
        vec3 V=normalize(cameraPosition-vW);
        float fr=.04+.96*pow(1.-max(dot(n,V),0.),5.);
        vec3 refl=sky(reflect(-V,n));
        vec3 c=mix(vec3(.05,.10,.13),refl,fr);
        float foam=smoothstep(-1380.,-1330.,-q.y)*0.;
        float dist=length(vW-cameraPosition);
        c=mix(c,sky(-V*vec3(1.,-1.,1.))*.95,1.-exp(-dist*.00025));
        gl_FragColor=vec4(c,1.); }`
  })));

  // the cloud layer at the start of the descent
  const puff = puffTexture(5);
  const clouds = [];
  for (let i = 0; i < 700; i++) {
    const m = new THREE.SpriteMaterial({ map: puff, transparent: true, depthWrite: false, opacity: 0.0 });
    const s = new THREE.Sprite(m);
    const y = 480 + R() * 360;
    s.position.set((R() - .5) * 2600, y, 300 - R() * 2600);
    const k = 180 + R() * 320; s.scale.set(k * 1.6, k, 1);
    const lit = 0.75 + 0.25 * R();
    m.color.setRGB(0.97 * lit, 0.9 * lit, 0.84 * lit);
    scene.add(s); clouds.push(s);
  }
  // birds far over the plains
  const birds = new THREE.InstancedMesh(new THREE.PlaneGeometry(1.4, 0.35), new THREE.MeshBasicMaterial({ color: 0x24231f, side: THREE.DoubleSide }), 60);
  const birdBase = [];
  for (let i = 0; i < 60; i++) birdBase.push([(R() - .5) * 120 + 40, 40 + R() * 25, -2750 - R() * 120, R() * 6]);
  scene.add(birds);

  // tall grass around the end of the flight: thin blades that sway
  const N = 220000;
  const blade = new THREE.BufferGeometry();
  blade.setAttribute('position', new THREE.BufferAttribute(new Float32Array([-0.03, 0, 0, 0.03, 0, 0, 0, 1, 0]), 3));
  const grass = new THREE.InstancedMesh(blade, new THREE.ShaderMaterial({
    uniforms: U, side: THREE.DoubleSide,
    vertexShader: `varying float vY; varying vec3 vC; uniform float uTime; attribute vec3 iCol;
      void main(){ vec3 p=position; vY=p.y; vC=iCol;
        vec4 w=instanceMatrix*vec4(p,1.);
        float sway=sin(uTime*1.3+w.x*.15+w.z*.1)*.35+sin(uTime*2.7+w.x*.6)*.1;
        w.x+=sway*p.y*p.y; w.z+=sway*.4*p.y*p.y;
        gl_Position=projectionMatrix*viewMatrix*w; }`,
    fragmentShader: `varying float vY; varying vec3 vC; void main(){ gl_FragColor=vec4(vC*(.35+.75*vY),1.); }`
  }), N);
  const icol = new Float32Array(N * 3), mtx = new THREE.Matrix4(), q = new THREE.Quaternion();
  for (let i = 0; i < N; i++) {
    const x = (R() - .5) * 220, z = -2420 - R() * 360;
    const hgt = 0.6 + R() * 1.6;
    q.setFromEuler(new THREE.Euler((R() - .5) * 0.5, R() * 6.28, (R() - .5) * 0.5));
    mtx.compose(new THREE.Vector3(x, height(x, z), z), q, new THREE.Vector3(1 + R(), hgt, 1));
    grass.setMatrixAt(i, mtx);
    const v = R(); icol.set([0.46 + 0.22 * v, 0.42 + 0.12 * v, 0.24 + 0.04 * v], i * 3);
  }
  grass.geometry.setAttribute('iCol', new THREE.InstancedBufferAttribute(icol, 3));
  scene.add(grass);

  // the walker: an early human, simple and dark against the dawn, with a spear
  const body = new THREE.MeshBasicMaterial({ color: 0x1d1a17 });
  const walker = new THREE.Group();
  const part = (geo, x, y, z, parent = walker) => { const m = new THREE.Mesh(geo, body); m.position.set(x, y, z); parent.add(m); return m; };
  part(new THREE.CylinderGeometry(0.17, 0.14, 0.62, 10), 0, 1.22, 0);
  part(new THREE.SphereGeometry(0.12, 12, 8), 0, 1.65, 0);
  part(new THREE.CylinderGeometry(0.2, 0.16, 0.18, 10), 0, 1.42, 0);       // fur over the shoulders
  const limb = (x, y, len, r) => {
    const g = new THREE.Group(); g.position.set(x, y, 0); walker.add(g);
    part(new THREE.CylinderGeometry(r, r * 0.8, len, 8), 0, -len / 2, 0, g); return g;
  };
  const legL = limb(-0.08, 0.92, 0.9, 0.07), legR = limb(0.08, 0.92, 0.9, 0.07);
  const armL = limb(-0.22, 1.48, 0.62, 0.05), armR = limb(0.22, 1.48, 0.62, 0.05);
  const spear = part(new THREE.CylinderGeometry(0.015, 0.015, 2.4, 6), 0, -0.5, 0.05, armR); spear.rotation.x = 0.25;
  const WALK0 = new THREE.Vector3(-6, 0, -2660);
  scene.add(walker);

  const path = new THREE.CatmullRomCurve3([
    new THREE.Vector3(0, 800, 260), new THREE.Vector3(0, 600, -120), new THREE.Vector3(0, 240, -520), new THREE.Vector3(0, 55, -950),
    new THREE.Vector3(0, 24, -1320), new THREE.Vector3(5, 32, -1700), new THREE.Vector3(8, 24, -2150), new THREE.Vector3(6, 7, -2520),
    new THREE.Vector3(2, 3.2, -2628)
  ], false, 'centripetal');
  const KEYS = [[0, 0], [9, 0.22], [20, 0.52], [30, 0.78], [40, 0.95], [46, 1]];
  const progress = t => {
    for (let i = 1; i < KEYS.length; i++) if (t <= KEYS[i][0]) {
      const [t0, s0] = KEYS[i - 1], [t1, s1] = KEYS[i], x = (t - t0) / (t1 - t0);
      return s0 + (s1 - s0) * (x * 0.6 + x * x * (3 - 2 * x) * 0.4);
    }
    return 1;
  };

  function update(t) {
    U.uTime.value = t;
    const s = progress(t);
    camera.position.copy(path.getPointAt(s));
    const ahead = path.getPointAt(Math.min(1, s + 0.03));
    // look down through the clouds at first, then ahead, then at the walker
    const tgt = ahead.clone().add(new THREE.Vector3(0, -60 * (1 - smooth(ramp(t, 4, 14))), 0));
    const w = smooth(ramp(t, 34, 42));
    const wp = walker.position.clone().add(new THREE.Vector3(0, 1.3, 0));
    camera.lookAt(tgt.lerp(wp, w));
    // clouds: dense around the camera at first, then left behind above
    for (const c of clouds) c.material.opacity = 0.9;
    // the walker walks slowly across
    const wx = WALK0.x + t * 0.55;
    walker.position.set(wx, height(wx, WALK0.z), WALK0.z);
    walker.rotation.y = Math.PI / 2;
    const ph = t * 3.4;
    legL.rotation.x = Math.sin(ph) * 0.45; legR.rotation.x = -Math.sin(ph) * 0.45;
    armL.rotation.x = -Math.sin(ph) * 0.35; armR.rotation.x = Math.sin(ph) * 0.15 - 0.2;
    for (let i = 0; i < birdBase.length; i++) {
      const [x, y, z, p] = birdBase[i];
      const m = new THREE.Matrix4().compose(new THREE.Vector3(x + t * 6 - 140, y + Math.sin(t + p) * 2, z),
        new THREE.Quaternion().setFromEuler(new THREE.Euler(0, 0, Math.sin(t * 9 + p) * 0.5)), new THREE.Vector3(1, 1, 1));
      birds.setMatrixAt(i, m);
    }
    birds.instanceMatrix.needsUpdate = true;
  }
  return { scene, camera, update };
}
