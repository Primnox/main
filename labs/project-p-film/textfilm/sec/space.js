// Section 1, 0:00-0:40: the dark, the first stars, a galaxy, one star in an outer arm, and the dive into its small world's clouds.
import * as THREE from 'three';
import { rng, ramp, smooth, NOISE, points } from './lib.js';

export const DUR = 40;

export function build() {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(50, 16 / 9, 0.001, 8000);
  const R = rng(7);
  const tint = () => { const k = R(); return k < .6 ? [0.95, 0.93, 0.88] : k < .85 ? [0.72, 0.8, 0.95] : [1.0, 0.82, 0.62]; };

  // the first stars, all around the start of the flight; a few bright ones with a halo
  const stars = points(30000, () => {
    const u = R() * 2 - 1, th = R() * Math.PI * 2, r = 40 + Math.pow(R(), 0.6) * 1100, s = Math.sqrt(1 - u * u);
    const b = 0.2 + Math.pow(R(), 7) * 2.5;
    return { p: [r * s * Math.cos(th), r * u, r * s * Math.sin(th) - 200], c: tint().map(v => v * b), s: 0.5 + R() * 1.4 };
  });
  scene.add(stars);

  // the galaxy: four log-spiral arms, warm core, bluer arms, star clusters, dark dust lanes, faint halo
  const GAL = new THREE.Vector3(0, -40, -1500), TILT = 0.62;
  const tilt = (x, y, z) => [GAL.x + x, GAL.y + y * Math.cos(TILT) - z * Math.sin(TILT), GAL.z + y * Math.sin(TILT) + z * Math.cos(TILT)];
  const armPoint = (rr, jitter) => {
    const arm = Math.floor(R() * 4), r = 10 + rr * 460;
    const ang = arm * Math.PI / 2 + Math.log(r / 10) * 2.3 + (R() - .5) * jitter;
    const sp = (R() - .5) * (10 + r * 0.07);
    return { x: Math.cos(ang) * r + sp, z: Math.sin(ang) * r + (R() - .5) * (10 + r * 0.07), r };
  };
  const galaxy = points(260000, (i) => {
    if (i < 40000) {                                    // the bulge and halo
      const r = Math.pow(R(), 2.2) * 180, u = R() * 2 - 1, th = R() * 6.283, s = Math.sqrt(1 - u * u);
      const b = 0.5 * Math.exp(-r / 40) + 0.04;
      return { p: tilt(r * s * Math.cos(th), r * u * 0.45, r * s * Math.sin(th)), c: [1.0 * b, 0.88 * b, 0.72 * b], s: 0.6 + R() * 1.6 };
    }
    const a = armPoint(Math.pow(R(), 1.3), 0.7);
    const y = (R() - .5) * (4 + 26 * Math.exp(-a.r / 60));
    const core = Math.exp(-a.r / 90);
    let c = [0.66 + 0.3 * core, 0.7 + 0.22 * core, 0.84 - 0.14 * core];
    if (R() < 0.012) c = [0.85, 0.62, 0.66];            // a few muted pink star-forming knots
    const b = (0.08 + 0.35 * core + Math.pow(R(), 9) * 1.2);
    return { p: tilt(a.x, y, a.z), c: c.map(v => v * b), s: 0.5 + R() * 1.3 };
  });
  scene.add(galaxy);
  const dust = points(30000, () => {                    // dust lanes on the inner edge of each arm
    const a = armPoint(0.08 + Math.pow(R(), 1.1) * 0.8, 0.25);
    return { p: tilt(a.x * 0.97, (R() - .5) * 3, a.z * 0.97), c: [0.35, 0.3, 0.28], s: 4 + R() * 8 };
  }, THREE.MultiplyBlending);
  scene.add(dust);

  // one ordinary star in an outer arm, and its third world
  const SUN = new THREE.Vector3(...tilt(330, 0, 90));
  const sun = new THREE.Mesh(new THREE.SphereGeometry(2.2, 32, 16), new THREE.MeshBasicMaterial({ color: new THREE.Color(1.5, 1.4, 1.2) }));
  sun.position.copy(SUN); scene.add(sun);
  const glow = points(1, () => ({ p: SUN.toArray(), c: [1.0, 0.92, 0.8], s: 90 }));
  scene.add(glow);
  const PLANET = SUN.clone().add(new THREE.Vector3(-26, -3, 34));
  const SUNDIR = SUN.clone().sub(PLANET).normalize();
  const SIDE = new THREE.Vector3().crossVectors(SUNDIR, new THREE.Vector3(0, 1, 0)).normalize();
  const near = (d, sd, up) => PLANET.clone().addScaledVector(SUNDIR, d).addScaledVector(SIDE, sd).add(new THREE.Vector3(0, up, 0));
  const planetMat = new THREE.ShaderMaterial({
    uniforms: { uSun: { value: SUN }, uTime: { value: 0 } },
    vertexShader: `varying vec3 vN; varying vec3 vP; varying vec3 vW;
      void main(){ vN=normalize(mat3(modelMatrix)*normal); vP=position; vW=(modelMatrix*vec4(position,1.)).xyz; gl_Position=projectionMatrix*viewMatrix*vec4(vW,1.); }`,
    fragmentShader: NOISE + `
      varying vec3 vN; varying vec3 vP; varying vec3 vW; uniform vec3 uSun; uniform float uTime;
      void main(){
        vec3 p=normalize(vP);
        float land=fbm(p*2.1+3.1)+.08*fbm(p*14.);
        float lat=abs(p.y);
        vec3 ocean=mix(vec3(.04,.09,.17),vec3(.08,.17,.26),fbm(p*7.));
        vec3 ground=mix(vec3(.28,.31,.18),vec3(.46,.38,.25),smoothstep(.4,.7,fbm(p*10.)));
        ground=mix(ground,vec3(.5,.45,.36),smoothstep(.62,.7,land));
        ground=mix(ground,vec3(.86,.88,.9),smoothstep(.74,.86,lat+.05*fbm(p*20.)));
        float coast=smoothstep(.515,.53,land);
        vec3 col=mix(ocean,ground,coast);
        float cl=smoothstep(.48,.78,fbm(p*3.3+vec3(uTime*.006,0.,0.)))*(.55+.45*fbm(p*18.));
        col=mix(col,vec3(.93,.93,.92),cl);
        vec3 L=normalize(uSun-vW), V=normalize(cameraPosition-vW);
        float d=max(dot(vN,L),0.);
        float rim=pow(1.-max(dot(vN,V),0.),2.5);
        float spec=pow(max(dot(reflect(-L,vN),V),0.),40.)*(1.-coast)*(1.-cl);
        col=col*(.02+1.05*d)+vec3(.3,.5,.9)*rim*(.1+.9*smoothstep(-.3,.5,dot(vN,L)))+vec3(1.,.95,.85)*spec*.5;
        gl_FragColor=vec4(col,1.);
      }`
  });
  const planet = new THREE.Mesh(new THREE.SphereGeometry(1, 192, 96), planetMat);
  planet.position.copy(PLANET); scene.add(planet);
  const moon = new THREE.Mesh(new THREE.SphereGeometry(0.27, 64, 32), new THREE.MeshLambertMaterial({ color: 0x8a8782 }));
  moon.position.copy(PLANET).add(new THREE.Vector3(-3.2, 0.9, -4)); scene.add(moon);
  const sunLight = new THREE.PointLight(0xfff2e0, 3, 0, 0); sunLight.position.copy(SUN); scene.add(sunLight);
  scene.add(new THREE.AmbientLight(0xffffff, 0.02));

  // the flight
  const path = new THREE.CatmullRomCurve3([
    new THREE.Vector3(0, 0, 0), new THREE.Vector3(0, 3, -150), new THREE.Vector3(15, 20, -600),
    new THREE.Vector3(...tilt(420, 160, 520)), new THREE.Vector3(...tilt(370, 40, 200)),
    near(14, 8, 2), near(3.2, 1.6, 0.5), near(1.08, 0.12, 0.05)
  ], false, 'centripetal');
  const look = new THREE.CatmullRomCurve3([
    new THREE.Vector3(0, 0, -100), new THREE.Vector3(0, -20, -900), GAL.clone(), GAL.clone(),
    SUN.clone(), PLANET.clone(), PLANET.clone(), PLANET.clone()
  ], false, 'centripetal');

  // speed profile: slow drift in the dark, sweep over the galaxy, slow arrival, then the dive into the clouds
  const KEYS = [[0, 0], [6, 0.02], [14, 0.2], [24, 0.55], [32, 0.86], [37, 0.96], [40, 1]];
  const progress = t => {
    for (let i = 1; i < KEYS.length; i++) if (t <= KEYS[i][0]) {
      const [t0, s0] = KEYS[i - 1], [t1, s1] = KEYS[i], x = (t - t0) / (t1 - t0);
      return s0 + (s1 - s0) * (x * x * (3 - 2 * x) * 0.5 + x * 0.5);
    }
    return 1;
  };

  function update(t) {
    const s = progress(t);
    camera.position.copy(path.getPointAt(s));
    camera.lookAt(look.getPointAt(Math.min(1, s)));
    stars.material.uniforms.uFade.value = smooth(ramp(t, 1.5, 6.0));
    galaxy.material.uniforms.uFade.value = smooth(ramp(t, 4.0, 10.0));
    dust.material.uniforms.uFade.value = smooth(ramp(t, 6.0, 11.0));
    glow.material.uniforms.uFade.value = smooth(ramp(t, 18, 24));
    planetMat.uniforms.uTime.value = t;
    planet.rotation.y = 1.2 + t * 0.01;
    camera.near = Math.max(0.0005, camera.position.distanceTo(PLANET) * 0.01);
    camera.updateProjectionMatrix();
  }
  return { scene, camera, update };
}
