// Section 3: night. A small group around a fire under a rock overhang; an elder speaks, the others listen.
// Built for ASCII: one strong warm light, deep darkness, shaded bodies, sparks and smoke rising.
import * as THREE from 'three';
import { rng, ramp, smooth, NOISE, points } from './lib.js';
import * as People from './people.js';

export const DUR = 30;

function person(R, skin, cloth, pose) {
  // a seated figure from smooth shaded shapes; pose: 0 listening, 1 speaking (arm raised), 2 child
  const g = new THREE.Group(), k = pose === 2 ? 0.7 : 1;
  const mS = new THREE.MeshStandardMaterial({ color: skin, roughness: 0.75 });
  const mC = new THREE.MeshStandardMaterial({ color: cloth, roughness: 0.95 });
  const add = (geo, m, x, y, z, rx = 0, ry = 0, rz = 0, sx = 1, sy = 1, sz = 1) => {
    const o = new THREE.Mesh(geo, m); o.position.set(x * k, y * k, z * k); o.rotation.set(rx, ry, rz); o.scale.set(sx * k, sy * k, sz * k); g.add(o); return o; };
  const cap = (r, l) => new THREE.CapsuleGeometry(r, l, 6, 14);
  add(cap(0.2, 0.42), mC, 0, 0.62, 0, -0.15, 0, 0, 1.15, 1, 0.85);        // torso in hide
  add(new THREE.SphereGeometry(0.235, 24, 18), mC, 0, 0.98, -0.02, 0, 0, 0, 1.5, 0.55, 1.2); // fur over shoulders
  const head = add(new THREE.SphereGeometry(0.13, 24, 18), mS, 0, 1.17, 0.05, 0, 0, 0, 0.9, 1.1, 1);
  add(new THREE.SphereGeometry(0.135, 20, 14), new THREE.MeshStandardMaterial({ color: 0x1b1612, roughness: 1 }), 0, 1.22, -0.02, 0, 0, 0, 1, 0.9, 1); // hair
  add(cap(0.09, 0.42), mC, -0.15, 0.25, 0.22, Math.PI / 2 - 0.2, 0.25, 0);   // thighs
  add(cap(0.09, 0.42), mC, 0.15, 0.25, 0.22, Math.PI / 2 - 0.2, -0.25, 0);
  add(cap(0.07, 0.36), mS, -0.2, 0.14, 0.5, 0.3, 0, 0);                      // shins
  add(cap(0.07, 0.36), mS, 0.2, 0.14, 0.5, 0.3, 0, 0);
  const armL = add(cap(0.06, 0.48), mS, -0.27, 0.66, 0.2, -1.0, 0, 0.35);
  const armR = add(cap(0.06, 0.48), mS, 0.27, 0.66, 0.2, -1.0, 0, -0.35);
  if (pose === 1) { armR.position.set(0.3 * k, 0.95 * k, 0.15 * k); armR.rotation.set(-2.1, 0, -0.5); }
  return { g, head, armR };
}

export async function build() {
  await People.load();
  console.error('ANIMS ' + People.animationNames().join(','));
  const scene = new THREE.Scene();
  scene.fog = new THREE.FogExp2(0x050608, 0.035);
  const camera = new THREE.PerspectiveCamera(42, 16 / 9, 0.05, 400);
  const R = rng(23);
  const U = { uTime: { value: 0 } };

  // ground and the rock overhang behind them
  const ground = new THREE.Mesh(new THREE.CircleGeometry(40, 96), new THREE.MeshStandardMaterial({ color: 0x5a4a3a, roughness: 1 }));
  ground.rotation.x = -Math.PI / 2; scene.add(ground);
  const rockMat = new THREE.ShaderMaterial({
    lights: true, uniforms: THREE.UniformsUtils.merge([THREE.UniformsLib.lights, { uTime: { value: 0 } }]),
    vertexShader: NOISE + `varying vec3 vN; varying vec3 vW;
      void main(){ vec3 p=position; float d=fbm(p*.6)*1.4+fbm(p*2.5)*.35; p+=normal*d; vW=(modelMatrix*vec4(p,1.)).xyz;
        vN=normalize(mat3(modelMatrix)*normal); gl_Position=projectionMatrix*viewMatrix*vec4(vW,1.); }`,
    fragmentShader: NOISE + `varying vec3 vN; varying vec3 vW;
      struct PointLight{ vec3 position; vec3 color; float distance; float decay; };
      uniform PointLight pointLights[NUM_POINT_LIGHTS];
      void main(){ vec3 n=normalize(vN+.6*(vec3(fbm(vW*3.),fbm(vW*3.+5.),fbm(vW*3.+9.))-.5));
        vec3 base=mix(vec3(.32,.27,.22),vec3(.46,.40,.33),fbm(vW*1.5));
        vec3 c=vec3(0.);
        for(int i=0;i<NUM_POINT_LIGHTS;i++){ vec3 L=pointLights[i].position-vW; float d=length(L);
          c+=base*pointLights[i].color*max(dot(n,L/d),0.)/(1.+d*d*.06); }
        gl_FragColor=vec4(c,1.); }`
  });
  const rock = new THREE.Mesh(new THREE.SphereGeometry(9, 96, 64, 0, Math.PI * 2, 0, Math.PI / 2), rockMat);
  rock.material.side = THREE.BackSide; rock.scale.set(1.3, 0.75, 1); rock.position.set(0, 0, -2); scene.add(rock);
  // stones ringing the fire, sticks
  for (let i = 0; i < 12; i++) {
    const a = i / 12 * 6.283, s = new THREE.Mesh(new THREE.DodecahedronGeometry(0.12 + R() * 0.06, 1), new THREE.MeshStandardMaterial({ color: 0x6d655c, roughness: 1 }));
    s.position.set(Math.cos(a) * 0.55, 0.06, Math.sin(a) * 0.55); s.rotation.set(R() * 3, R() * 3, 0); scene.add(s);
  }
  for (let i = 0; i < 7; i++) {
    const l = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.045, 0.8, 8), new THREE.MeshStandardMaterial({ color: 0x2e2118, roughness: 1 }));
    const a = i / 7 * 6.283; l.position.set(Math.cos(a) * 0.15, 0.18, Math.sin(a) * 0.15); l.rotation.set(Math.sin(a) * 0.9, 0, -Math.cos(a) * 0.9); scene.add(l);
  }

  // the fire: a flickering core light, a warm glow, flame tongues, embers, sparks and smoke
  const fireLight = new THREE.PointLight(0xff9a4a, 70, 0, 1.6); fireLight.position.set(0, 0.55, 0); scene.add(fireLight);
  const fill = new THREE.PointLight(0x5070a0, 0.6, 0, 1); fill.position.set(-6, 6, 8); scene.add(fill);   // faint night sky
  const flameMat = new THREE.ShaderMaterial({
    uniforms: U, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide,
    vertexShader: `varying vec2 vUv; void main(){ vUv=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`,
    fragmentShader: NOISE + `varying vec2 vUv; uniform float uTime;
      void main(){ vec2 p=vUv; float n=fbm(vec3(p.x*3.,p.y*2.-uTime*2.2,uTime*.4));
        float shape=smoothstep(.5,.0,abs(p.x-.5)*(1.2+p.y*2.2))*smoothstep(1.,.05,p.y+n*.55);
        float f=clamp(shape*1.6,0.,1.);
        vec3 c=mix(vec3(.9,.25,.05),vec3(1.,.85,.45),f*f);
        gl_FragColor=vec4(c*f*1.6,1.); }`
  });
  const flames = [];
  for (let i = 0; i < 5; i++) {
    const f = new THREE.Mesh(new THREE.PlaneGeometry(0.75, 1.25), flameMat);
    f.position.set((R() - .5) * 0.18, 0.62, (R() - .5) * 0.18); f.rotation.y = i * 0.63; scene.add(f); flames.push(f);
  }
  const sparkN = 260, sparkSeed = [];
  for (let i = 0; i < sparkN; i++) sparkSeed.push([R(), R(), R(), R()]);
  const sparks = points(sparkN, () => ({ p: [0, 0, 0], c: [1.0, 0.6, 0.25], s: 0.03 + R() * 0.04 }));
  scene.add(sparks);
  const smokeN = 300, smokeSeed = [];
  for (let i = 0; i < smokeN; i++) smokeSeed.push([R(), R(), R()]);
  const smoke = points(smokeN, () => ({ p: [0, 0, 0], c: [0.16, 0.14, 0.13], s: 0.9 + R() * 1.4 }));
  smoke.visible = false;   // (smoke reads as a solid column in ASCII: left out)
  scene.add(smoke);

  // the people: real rigged bodies, seated by bending hips and knees; an elder speaks, the others listen
  const ppl = [];
  const seat = (a, r, kind, skin) => {
    const p = People.person(skin);
    p.play('idle', 0.6 + R() * 0.3);
    p.kind = kind; p.ph = R() * 6;
    p.root.position.set(Math.cos(a) * r, 0, Math.sin(a) * r);
    p.root.lookAt(0, 0, 0);
    if (kind === 'child') p.root.scale.setScalar(0.7);
    scene.add(p.root); ppl.push(p); return p;
  };
  const elder = seat(-Math.PI / 2 - 0.25, 1.6, 'elder', 0x8a6a52);
  seat(-Math.PI / 2 + 0.75, 1.55, 'listen', 0x9a7458);
  seat(-Math.PI / 2 + 1.3, 1.35, 'child', 0xa07a5c);
  seat(Math.PI / 2 + 0.6, 1.65, 'listen', 0x7e5e48);
  seat(-Math.PI / 2 - 1.2, 1.55, 'listen', 0x94705a);
  const sitPose = (p, t) => {
    const B = p.bones, k = p.root.scale.x;
    // sitting cross-legged on the ground: hips down, thighs forward and out, knees bent, a slight lean to the fire
    B.Hips.position.y -= 46;
    B.LeftUpLeg.rotateX(-1.45); B.RightUpLeg.rotateX(-1.45);
    B.LeftUpLeg.rotateZ(-0.55); B.RightUpLeg.rotateZ(0.55);
    B.LeftLeg.rotateX(2.1); B.RightLeg.rotateX(2.1);
    B.Spine.rotateX(0.18);
    // forearms resting on the knees
    B.LeftArm.rotateX(-0.6); B.RightArm.rotateX(-0.6);
    B.LeftForeArm.rotateX(-0.5); B.RightForeArm.rotateX(-0.5);
    if (p.kind === 'elder') {        // telling: one hand raised and moving, head nodding
      B.RightArm.rotateX(-0.9 - 0.25 * Math.sin(t * 1.3)); B.RightArm.rotateZ(-0.3);
      B.RightForeArm.rotateX(-0.6 + 0.3 * Math.sin(t * 2.1));
      B.Head.rotateX(0.08 * Math.sin(t * 2.3));
    } else {
      B.Head.rotateY(0.15 * Math.sin(t * 0.35 + p.ph)); B.Head.rotateX(0.1);
    }
  };

  // camera: starts wide in the dark and slowly pushes in towards the elder, then into the flames
  const path = new THREE.CatmullRomCurve3([
    new THREE.Vector3(0.6, 1.5, 6.5), new THREE.Vector3(0.9, 1.25, 4.2), new THREE.Vector3(0.6, 1.0, 2.7), new THREE.Vector3(0.12, 0.75, 1.1),
    new THREE.Vector3(0.02, 0.66, 0.35)
  ], false, 'centripetal');
  const look = new THREE.CatmullRomCurve3([
    new THREE.Vector3(0, 0.8, 0), new THREE.Vector3(-0.2, 0.9, -0.6), elder.root.position.clone().add(new THREE.Vector3(0, 1.1, 0)),
    new THREE.Vector3(0, 0.6, 0), new THREE.Vector3(0, 0.6, -1)
  ], false, 'centripetal');

  function update(t) {
    U.uTime.value = t;
    const s = smooth(Math.min(1, t / DUR)) * 0.7 + Math.min(1, t / DUR) * 0.3;
    camera.position.copy(path.getPointAt(s));
    camera.lookAt(look.getPointAt(s));
    for (const f of flames) f.lookAt(camera.position.x, f.position.y, camera.position.z);
    const fl = 1 + 0.18 * Math.sin(t * 13.1) + 0.12 * Math.sin(t * 7.3 + 1) + 0.08 * Math.sin(t * 23.7);
    fireLight.intensity = 70 * fl;
    fireLight.position.set(0.04 * Math.sin(t * 5.1), 0.55 + 0.05 * Math.sin(t * 6.3), 0.04 * Math.cos(t * 4.4));
    // sparks rise and drift, each on its own cycle
    const sp = sparks.geometry.attributes.position;
    for (let i = 0; i < sparkN; i++) {
      const [a, b, c, d] = sparkSeed[i], life = 2.5 + a * 2.5, ph = ((t + d * life) % life) / life;
      sp.setXYZ(i, (b - .5) * 0.3 + Math.sin(t * 2 + i) * 0.15 * ph + ph * 0.4, 0.5 + ph * (2.5 + c * 2.5), (c - .5) * 0.3 + Math.cos(t * 1.7 + i) * 0.15 * ph);
    }
    sp.needsUpdate = true;
    const sm = smoke.geometry.attributes.position;
    for (let i = 0; i < smokeN; i++) {
      const [a, b, c] = smokeSeed[i], life = 6 + a * 4, ph = ((t + b * life) % life) / life;
      sm.setXYZ(i, (b - .5) * 0.4 + ph * 1.2, 1.0 + ph * 5, (c - .5) * 0.4 - ph * 0.6);
    }
    sm.needsUpdate = true;
    // the elder talks with his raised hand; heads turn slightly
    for (const p of ppl) { p.mixer.setTime(t + p.ph); sitPose(p, t); }
  }
  return { scene, camera, update };
}
