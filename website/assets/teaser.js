/* Primnox · construction site, shown on primnox.tech until the build is done.
 *
 * Three things move here, and all of them take the shift's palette:
 *  - the ink pool behind the page (the deck's shader), with a drop where you tap;
 *  - the construction scene: the mark being built, drawn in code, so the page
 *    works before any photos exist. A photo for the current stage replaces it
 *    (SITE.stills below) when one is ready;
 *  - the fluid loaders on the crew cards (loaders.css, via --pnx-*).
 * With reduced motion on, everything draws once and holds still. */

/* ── What to change as the build goes on ─────────────────────────────────── */
const SITE = {
  stage: 3, // 1 to 5, see STAGES
  // A photo per stage, e.g. { 3: '/assets/img/stage-3.webp' }. If the file for
  // the current stage exists it replaces the drawn scene.
  stills: { 3: '/assets/img/stage-3.webp' },
};
const STAGES = {
  1: 'Laying the foundations',
  2: 'Raising the first panel',
  3: 'Fitting the second panel',
  4: 'Pouring the colour',
  5: 'Final checks',
};

/* ── Shifts: the five palettes, as the time on site ──────────────────────── */
const SHIFTS = {
  lavender: { label: 'Day shift', d: '#676CA3', m: '#8E95E1', l: '#C2C4EF', lamps: 0.15 },
  dusk: { label: 'Evening shift', d: '#7A4650', m: '#D9826C', l: '#F0B49A', lamps: 0.45 },
  mercury: { label: 'Overcast', d: '#4A4D55', m: '#A9ACB4', l: '#E4E2DC', lamps: 0.3 },
  deepsea: { label: 'Blue hour', d: '#145A63', m: '#3FB8AE', l: '#A8EDE4', lamps: 0.7 },
  candlelight: { label: 'Night shift', d: '#7A4A1E', m: '#E0A85C', l: '#F6D9A8', lamps: 1 },
};
const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
const rgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255);
const rgba = (h, a) => { const [r, g, b] = rgb(h).map((v) => Math.round(v * 255)); return `rgba(${r},${g},${b},${a})`; };

let shiftName = 'lavender';
try { const saved = localStorage.getItem('pp-shift'); if (SHIFTS[saved]) shiftName = saved; } catch (e) { /* storage blocked */ }
let SH = SHIFTS[shiftName];
let colNow = [...rgb(SH.d), ...rgb(SH.m), ...rgb(SH.l)], colTo = colNow.slice();
let lampsNow = SH.lamps;

const shiftsEl = document.querySelector('.shifts');
for (const [k, s] of Object.entries(SHIFTS)) {
  const b = document.createElement('button');
  b.type = 'button';
  b.dataset.k = k;
  b.title = s.label;
  b.setAttribute('aria-label', s.label);
  b.style.cssText = `--d:${s.d};--m:${s.m};--l:${s.l}`;
  b.addEventListener('click', (e) => { e.stopPropagation(); setShift(k, e.clientX, e.clientY); });
  shiftsEl.append(b);
}
function setShift(k, x, y, quiet) {
  shiftName = k; SH = SHIFTS[k];
  const r = document.documentElement.style;
  r.setProperty('--c1', SH.d); r.setProperty('--c2', SH.m); r.setProperty('--c3', SH.l);
  colTo = [...rgb(SH.d), ...rgb(SH.m), ...rgb(SH.l)];
  shiftsEl.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.k === k)));
  document.getElementById('shift-name').textContent = SH.label;
  try { localStorage.setItem('pp-shift', k); } catch (e) { /* storage blocked */ }
  if (!quiet) splash(x ?? innerWidth / 2, y ?? innerHeight / 2, 1.3);
  if (reduce) { colNow = colTo.slice(); lampsNow = SH.lamps; drawInk(); drawScene(4); }
}

/* ── The ink pool (the deck's shader) ────────────────────────────────────── */
const ink = document.getElementById('ink');
let gl = null;
try { gl = ink.getContext('webgl', { antialias: false, premultipliedAlpha: false }); } catch (e) { /* no WebGL */ }
const ND = 24, DR = new Float32Array(ND * 4).fill(-99);
let di = 0, mouse = [0.5, 0.5], mx = 0.5, my = 0.5;
const tnow = () => performance.now() / 1000;
function splash(px, py, s = 0.55) {
  const x = (px - innerWidth / 2) / innerHeight, y = -(py - innerHeight / 2) / innerHeight;
  DR.set([x, y, tnow(), s], (di++ % ND) * 4);
  if (reduce) drawInk();
}
addEventListener('pointermove', (e) => { mouse = [e.clientX / innerWidth, e.clientY / innerHeight]; });
addEventListener('pointerdown', (e) => { if (!e.target.closest('button, a')) splash(e.clientX, e.clientY, 0.6); });

let U = null;
if (gl) {
  const fs = `precision highp float;
uniform vec2 R;uniform float T;uniform vec2 M;uniform vec3 CD,CM,CL;uniform vec4 D[${ND}];
float h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
  return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 p){float v=0.,a=.5;mat2 m=mat2(1.6,1.2,-1.2,1.6);
  for(int i=0;i<5;i++){v+=a*n(p);p=m*p;a*=.5;}return v;}
void main(){
  vec2 uv=(gl_FragCoord.xy-.5*R)/R.y;
  vec2 p=uv*1.7+(M-.5)*.12;float t=T*.035;
  float ring=0.,bloom=0.;
  for(int i=0;i<${ND};i++){
    float age=T-D[i].z; if(age<0.||age>7.) continue;
    float s=D[i].w; vec2 d=uv-D[i].xy; float l=length(d);
    float rad=age*.3*sqrt(s);
    float w=exp(-pow((l-rad)*12./sqrt(s),2.))*exp(-age*.75);
    float w2=exp(-pow((l-rad*.62)*16.,2.))*exp(-age*1.1)*.6;
    p+=normalize(d+1e-4)*(w+w2)*.42*s; ring+=(w+w2)*s;
    bloom+=exp(-l*l*(26./s))*exp(-age*.45)*s*smoothstep(0.,.15,age);
  }
  p+=bloom*.25*vec2(sin(t*9.+uv.y*6.),cos(t*8.+uv.x*6.));
  vec2 q=vec2(fbm(p+vec2(0.,t)),fbm(p+vec2(5.2,1.3)-t*.8));
  vec2 r=vec2(fbm(p+3.4*q+vec2(1.7,9.2)+t*.6),fbm(p+3.4*q+vec2(8.3,2.8)-t*.5));
  float f=fbm(p+3.2*r);
  float vein=pow(1.-abs(2.*fract(f*3.2+t*.4)-1.),9.);
  float fine=pow(1.-abs(2.*fract(f*7.5-t*.3)-1.),16.)*.45;
  vec3 c=vec3(.043,.043,.051);
  c=mix(c,CD*.55,smoothstep(.35,.95,length(q))*.45);
  c+=mix(CD,CM,clamp(r.x,0.,1.))*vein*.22;
  c+=mix(CM,CL,f)*fine*.18;
  c+=mix(CD,CL,clamp(f+.2,0.,1.))*bloom*(.35+.65*vein)*.8;
  c+=mix(CM,vec3(.95),.35)*ring*.55;
  c*=1.-.45*smoothstep(.45,1.2,length(uv*vec2(.75,1.)));
  c*=.88;
  gl_FragColor=vec4(c,1.);
}`;
  const sh = (type, src) => { const o = gl.createShader(type); gl.shaderSource(o, src); gl.compileShader(o); return o; };
  const pr = gl.createProgram();
  gl.attachShader(pr, sh(gl.VERTEX_SHADER, 'attribute vec2 p;void main(){gl_Position=vec4(p,0.,1.);}'));
  gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, fs));
  gl.linkProgram(pr);
  if (gl.getProgramParameter(pr, gl.LINK_STATUS)) {
    gl.useProgram(pr);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(pr, 'p'); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    U = {}; ['R', 'T', 'M', 'CD', 'CM', 'CL', 'D'].forEach((k) => { U[k] = gl.getUniformLocation(pr, k); });
  } else gl = null;
}
if (!gl) ink.style.background = 'radial-gradient(80% 60% at 30% 20%, rgba(103,108,163,.25), transparent), #0B0B0D';
function drawInk() {
  if (!gl) return;
  const w = Math.round(innerWidth * 0.45), h = Math.round(innerHeight * 0.45);
  if (ink.width !== w || ink.height !== h) { ink.width = w; ink.height = h; gl.viewport(0, 0, w, h); }
  gl.uniform2f(U.R, w, h); gl.uniform1f(U.T, reduce ? 40 : tnow()); gl.uniform2f(U.M, mx, 1 - my);
  gl.uniform3f(U.CD, colNow[0], colNow[1], colNow[2]); gl.uniform3f(U.CM, colNow[3], colNow[4], colNow[5]); gl.uniform3f(U.CL, colNow[6], colNow[7], colNow[8]);
  gl.uniform4fv(U.D, DR); gl.drawArrays(gl.TRIANGLES, 0, 3);
}

/* ── The construction scene ──────────────────────────────────────────────── */
/* Drawn in a fixed 1600 x 1100 space and scaled to the frame. The mark is the
   real one (the same two paths), scaled up S times. */
const scene = document.getElementById('scene');
const sx = scene.getContext('2d');
const W = 1600, H = 1100, GROUND = 960, S = 17;
const MX = 640 - 24.4 * S, MY = GROUND - 45.4 * S;
const P1 = new Path2D('M22 8 C22 6.3 20.6 5 18.9 5.4 L15.2 6.3 C13.8 6.6 12.8 7.9 12.8 9.3 L12.8 42.5 C12.8 44.6 15.3 45.7 16.8 44.2 L21.4 39.6 C21.8 39.2 22 38.7 22 38.1 Z');
const P2 = new Path2D('M26 3.6 C26 2.1 27.6 1.1 28.9 1.8 L34.3 4.6 C35.3 5.1 36 6.2 36 7.4 L36 24.6 C36 25.8 35.3 26.9 34.3 27.4 L28.9 30.2 C27.6 30.9 26 29.9 26 28.4 Z');
const X = (u) => MX + u * S, Y = (u) => MY + u * S;
const INK = '#F1EFEA', BODY = '#16161B';
const JIB_Y = 84, TOWER_X = 1230, SLOT_X = X(31);

const stage = Math.min(5, Math.max(1, SITE.stage | 0));
const plan = {
  p1: { 1: 0.1, 2: 0.55, 3: 1, 4: 1, 5: 1 }[stage], // share of panel 1 built
  p2Lift: { 1: null, 2: null, 3: 46, 4: 0, 5: 0 }[stage], // panel 2 height above its slot, null = not on site yet
  p2Fill: { 1: 0, 2: 0, 3: 0, 4: 0.5, 5: 1 }[stage], // colour poured into panel 2
  crane: stage <= 4,
};
document.getElementById('stage-label').textContent = `Stage ${stage} of 5 · ${STAGES[stage]}`;

function sizeScene() {
  const r = scene.getBoundingClientRect(), dpr = Math.min(devicePixelRatio || 1, 2);
  scene.width = Math.round(r.width * dpr); scene.height = Math.round(r.height * dpr);
}
const sparks = [];
function emitSparks(x, y, n) {
  for (let i = 0; i < n; i++) sparks.push({ x, y, vx: (Math.random() - 0.3) * 7, vy: -Math.random() * 6 - 1, life: 1 });
}

function worker(x, y, t, pose, scale = 1) {
  // A small silhouette from behind or side: no face, hard hat lit in the shift's colour.
  const c = sx;
  c.save(); c.translate(x, y); c.scale(scale, scale);
  c.lineCap = 'round'; c.lineJoin = 'round';
  const step = pose === 'walk' ? Math.sin(t * 6) * 7 : 0;
  c.strokeStyle = BODY; c.lineWidth = 9;
  c.beginPath(); c.moveTo(0, -38); c.lineTo(-5 + step, 0); c.moveTo(0, -38); c.lineTo(5 - step, 0); c.stroke(); // legs
  c.fillStyle = BODY; c.beginPath(); c.roundRect(-11, -76, 22, 42, 8); c.fill(); // body
  c.strokeStyle = rgba(SH.l, 0.55); c.lineWidth = 1.5; c.beginPath(); c.roundRect(-11, -76, 22, 42, 8); c.stroke(); // rim light
  c.fillStyle = rgba(SH.l, 0.9); c.fillRect(-11, -62, 22, 4); // reflective strip
  c.strokeStyle = BODY; c.lineWidth = 8;
  c.beginPath();
  if (pose === 'reach') { const a = Math.sin(t * 1.3) * 4; c.moveTo(6, -70); c.lineTo(20, -96 + a); c.lineTo(26, -118 + a); c.moveTo(-6, -70); c.lineTo(-14, -48); }
  else if (pose === 'weld') { c.moveTo(6, -66); c.lineTo(26, -60); c.lineTo(42, -64); c.moveTo(-6, -66); c.lineTo(-10, -44); }
  else { c.moveTo(6, -70); c.lineTo(10 - step * 0.6, -44); c.moveTo(-6, -70); c.lineTo(-10 + step * 0.6, -44); }
  c.stroke();
  c.fillStyle = BODY; c.beginPath(); c.arc(0, -86, 10, 0, Math.PI * 2); c.fill(); // head, seen from behind
  c.fillStyle = SH.l; c.beginPath(); c.arc(0, -90, 12, Math.PI, 0); c.fill(); c.fillRect(-15, -91, 30, 4); // hard hat
  c.restore();
}

function scaffold() {
  const c = sx;
  c.save();
  c.strokeStyle = 'rgba(200,200,210,.28)'; c.lineWidth = 4;
  const xs = [X(9.5), X(24), X(38.5)], tops = [Y(5), Y(0.5), Y(0.5)];
  xs.forEach((x, i) => { c.beginPath(); c.moveTo(x, GROUND); c.lineTo(x, tops[i]); c.stroke(); });
  c.lineWidth = 3;
  for (let y = GROUND - 120; y > Y(3); y -= 120) {
    c.beginPath(); c.moveTo(xs[0] - 20, y); c.lineTo(X(12.4), y); c.moveTo(X(22.4), y); c.lineTo(xs[1] + 10, y); c.stroke();
    c.strokeStyle = 'rgba(200,200,210,.14)';
    c.beginPath(); c.moveTo(xs[0], y); c.lineTo(X(12.4), y + 120); c.stroke();
    c.strokeStyle = 'rgba(200,200,210,.28)';
  }
  // the platform a welder stands on, and the board under the second panel's slot
  c.fillStyle = 'rgba(200,200,210,.32)';
  c.fillRect(xs[0] - 50, GROUND - 360, 140, 8);
  c.fillRect(X(23.5), Y(31.6), X(39) - X(23.5), 8);
  c.restore();
}

function crane(t) {
  const c = sx;
  c.save();
  c.strokeStyle = 'rgba(210,210,220,.42)'; c.lineWidth = 3;
  // tower lattice
  const tw = 46;
  c.beginPath(); c.moveTo(TOWER_X - tw / 2, GROUND); c.lineTo(TOWER_X - tw / 2, JIB_Y); c.moveTo(TOWER_X + tw / 2, GROUND); c.lineTo(TOWER_X + tw / 2, JIB_Y); c.stroke();
  c.lineWidth = 1.6;
  for (let y = GROUND; y > JIB_Y + 20; y -= 46) { c.beginPath(); c.moveTo(TOWER_X - tw / 2, y); c.lineTo(TOWER_X + tw / 2, y - 46); c.lineTo(TOWER_X - tw / 2, y - 46); c.stroke(); }
  // jib and counter-jib
  c.lineWidth = 3;
  c.beginPath(); c.moveTo(SLOT_X - 190, JIB_Y); c.lineTo(W - 40, JIB_Y); c.moveTo(SLOT_X - 190, JIB_Y + 26); c.lineTo(TOWER_X, JIB_Y + 26); c.stroke();
  c.lineWidth = 1.4;
  for (let x = SLOT_X - 190; x < TOWER_X; x += 34) { c.beginPath(); c.moveTo(x, JIB_Y + 26); c.lineTo(x + 17, JIB_Y); c.lineTo(x + 34, JIB_Y + 26); c.stroke(); }
  c.beginPath(); c.moveTo(TOWER_X, JIB_Y); c.lineTo(TOWER_X, JIB_Y - 70); c.lineTo(SLOT_X - 120, JIB_Y); c.moveTo(TOWER_X, JIB_Y - 70); c.lineTo(W - 60, JIB_Y); c.stroke();
  c.fillStyle = 'rgba(30,30,36,.95)'; c.fillRect(W - 120, JIB_Y + 4, 70, 46); // counterweight
  c.fillStyle = 'rgba(30,30,36,.95)'; c.strokeStyle = rgba(SH.l, 0.5); c.beginPath(); c.roundRect(TOWER_X + tw / 2 + 2, JIB_Y + 30, 44, 36, 5); c.fill(); c.stroke(); // cab
  c.fillStyle = rgba(SH.m, 0.25 + 0.5 * lampsNow); c.fillRect(TOWER_X + tw / 2 + 8, JIB_Y + 36, 32, 14); // cab window
  // warning light at the top, blinking
  const blink = reduce ? 1 : (Math.sin(t * 3) > 0.2 ? 1 : 0.2);
  c.fillStyle = rgba('#FF6B5E', blink); c.beginPath(); c.arc(TOWER_X, JIB_Y - 74, 5, 0, Math.PI * 2); c.fill();
  c.restore();
}

function floodlights() {
  const c = sx, a = 0.08 + 0.22 * lampsNow;
  [[70, GROUND - 440, 1], [W - 150, GROUND - 360, -1]].forEach(([x, y, dir]) => {
    c.save();
    const g = c.createRadialGradient(x, y, 0, x, y, 760);
    g.addColorStop(0, rgba(SH.l, a)); g.addColorStop(1, rgba(SH.l, 0));
    c.fillStyle = g; c.beginPath(); c.moveTo(x, y); c.arc(x, y, 760, dir > 0 ? -0.15 : Math.PI - 0.95, dir > 0 ? 0.95 : Math.PI + 0.15); c.closePath(); c.fill();
    c.strokeStyle = 'rgba(200,200,210,.3)'; c.lineWidth = 4; c.beginPath(); c.moveTo(x, y); c.lineTo(x, GROUND); c.stroke();
    c.fillStyle = '#E9E6DF'; c.beginPath(); c.roundRect(x - 14, y - 10, 28, 18, 4); c.fill();
    c.restore();
  });
}

function drawScene(t) {
  const c = sx;
  const k = scene.width / W;
  c.setTransform(k, 0, 0, k, 0, (scene.height - H * k) / 2);
  c.clearRect(0, -200, W, H + 400);

  // sky glow and the ground
  const sky = c.createLinearGradient(0, 0, 0, GROUND);
  sky.addColorStop(0, rgba(SH.d, 0.18)); sky.addColorStop(1, rgba(SH.m, 0.06));
  c.fillStyle = sky; c.fillRect(0, -200, W, GROUND + 200);
  const ground = c.createLinearGradient(0, GROUND, 0, H + 200);
  ground.addColorStop(0, '#141418'); ground.addColorStop(1, '#0B0B0D');
  c.fillStyle = ground; c.fillRect(0, GROUND, W, H + 200 - GROUND);
  c.strokeStyle = rgba(SH.l, 0.22); c.lineWidth = 2; c.beginPath(); c.moveTo(0, GROUND); c.lineTo(W, GROUND); c.stroke();

  floodlights();

  // the blueprint: the whole mark, dashed, so you can see what it will be
  c.save(); c.translate(MX, MY); c.scale(S, S);
  c.setLineDash([0.9, 0.7]); c.lineWidth = 0.18; c.strokeStyle = rgba(SH.l, 0.5);
  c.stroke(P1); c.stroke(P2);
  c.restore();

  scaffold();

  // panel 1, built in courses from the ground up
  c.save(); c.translate(MX, MY); c.scale(S, S);
  c.save(); c.clip(P1);
  const top = 46 - plan.p1 * 41;
  c.fillStyle = INK; c.fillRect(10, top, 14, 46 - top);
  c.strokeStyle = 'rgba(11,11,13,.16)'; c.lineWidth = 0.12;
  for (let y = 46, row = 0; y > top; y -= 2.2, row++) {
    c.beginPath(); c.moveTo(10, y); c.lineTo(24, y); c.stroke();
    for (let x = 12.8 + (row % 2) * 2.3; x < 22; x += 4.6) { c.beginPath(); c.moveTo(x, y); c.lineTo(x, y - 2.2); c.stroke(); }
  }
  c.restore();
  c.restore();

  // panel 2: on the crane, or seated and being filled
  let hookX = SLOT_X, hookY = Y(1.6);
  if (plan.p2Lift !== null) {
    const swing = reduce ? 0 : Math.sin(t * 0.9) * 0.025;
    const lift = plan.p2Lift + (reduce ? 0 : Math.sin(t * 0.7) * 6);
    c.save();
    c.translate(SLOT_X, Y(1.6) - lift); c.rotate(swing); c.translate(-SLOT_X, -(Y(1.6)));
    hookX = SLOT_X; hookY = Y(1.6) - lift;
    c.translate(MX, MY); c.scale(S, S);
    c.fillStyle = rgba(SH.m, 0.22); c.fill(P2);
    c.lineWidth = 0.22; c.strokeStyle = SH.m; c.stroke(P2);
    if (plan.p2Fill > 0) {
      c.save(); c.clip(P2);
      const level = 31 - plan.p2Fill * 30, wob = reduce ? 0 : Math.sin(t * 2.2) * 0.4;
      c.fillStyle = SH.m; c.beginPath(); c.moveTo(24, level);
      for (let x = 24; x <= 38; x += 0.5) c.lineTo(x, level + Math.sin((x + t * 4) * 0.6) * 0.35 + wob * (x - 31) / 7);
      c.lineTo(38, 32); c.lineTo(24, 32); c.closePath(); c.fill();
      c.restore();
    }
    // the glass catching the floodlight
    c.save(); c.clip(P2); c.fillStyle = 'rgba(255,255,255,.08)'; c.fillRect(26, 0, 2.4, 32); c.restore();
    c.restore();
    // rigging: two slings from the hook to the panel's top corners
    c.strokeStyle = 'rgba(220,220,228,.6)'; c.lineWidth = 2;
    c.beginPath(); c.moveTo(hookX, hookY - 70); c.lineTo(X(27), hookY + 4); c.moveTo(hookX, hookY - 70); c.lineTo(X(35), hookY + 50); c.stroke();
  }
  if (plan.crane) {
    crane(t);
    // trolley and cable
    c.fillStyle = 'rgba(40,40,48,1)'; c.fillRect(hookX - 18, JIB_Y + 22, 36, 14);
    c.strokeStyle = 'rgba(220,220,228,.7)'; c.lineWidth = 2;
    const cableEnd = plan.p2Lift !== null ? hookY - 70 : JIB_Y + 260;
    c.beginPath(); c.moveTo(hookX - 4, JIB_Y + 36); c.lineTo(hookX - 4, cableEnd); c.moveTo(hookX + 4, JIB_Y + 36); c.lineTo(hookX + 4, cableEnd); c.stroke();
    c.fillStyle = SH.l; c.beginPath(); c.roundRect(hookX - 10, cableEnd - 4, 20, 16, 4); c.fill(); // hook block
  }

  // the crew
  const pTop = Y(46 - plan.p1 * 41);
  worker(X(17.4), Math.max(pTop + 1, Y(6.6)), t, plan.p2Lift ? 'reach' : 'stand', 1.25); // on top of panel 1, guiding
  worker(X(9.5) - 6, GROUND - 360, t, 'weld', 1.1); // on the platform, welding
  if (!reduce && Math.random() < 0.35) emitSparks(X(9.5) + 40, GROUND - 430, 3);
  const walk = reduce ? 0.4 : (Math.sin(t * 0.25) + 1) / 2;
  c.save(); if (Math.cos(t * 0.25) < 0 && !reduce) { c.translate(2 * (140 + walk * 300), 0); c.scale(-1, 1); }
  worker(140 + walk * 300, GROUND + 2, t, 'walk', 1.15); // on the ground
  c.restore();
  if (stage >= 3) worker(X(31), Y(31.6) + 2, t, 'stand', 1.05); // on the board under the slot

  // sparks
  for (let i = sparks.length - 1; i >= 0; i--) {
    const p = sparks[i];
    p.x += p.vx; p.y += p.vy; p.vy += 0.35; p.life -= 0.035;
    if (p.life <= 0) { sparks.splice(i, 1); continue; }
    c.fillStyle = `rgba(255,${200 + 55 * p.life | 0},${150 * p.life | 0},${p.life})`;
    c.fillRect(p.x, p.y, 3, 3);
  }
}

/* ── The stage's photo, if there is one ──────────────────────────────────── */
const still = document.getElementById('still');
const photo = SITE.stills[stage];
if (photo) {
  still.addEventListener('load', () => { still.hidden = false; scene.hidden = true; });
  still.addEventListener('error', () => still.remove());
  still.alt = `Construction site, stage ${stage}: ${STAGES[stage].toLowerCase()}.`;
  still.src = photo;
}

/* ── Run ─────────────────────────────────────────────────────────────────── */
setShift(shiftName, 0, 0, true);
sizeScene();
addEventListener('resize', () => { sizeScene(); if (reduce) { drawInk(); drawScene(4); } });
if (reduce) {
  drawInk(); drawScene(4);
} else {
  const t0 = tnow();
  const frame = () => {
    colNow = colNow.map((v, i) => v + (colTo[i] - v) * 0.06);
    lampsNow += (SH.lamps - lampsNow) * 0.05;
    mx += (mouse[0] - mx) * 0.03; my += (mouse[1] - my) * 0.03;
    drawInk();
    if (!scene.hidden) drawScene(tnow() - t0);
    requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
  // the opening drop
  setTimeout(() => splash(innerWidth * 0.68, innerHeight * 0.46, 1.1), 400);
}
