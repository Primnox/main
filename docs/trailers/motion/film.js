/* "Who else does?": the Primnox motion graphic, 34 s, 1920x1080, 120 bpm.
 *
 * Timing, cuts, music and the drawing helpers are the app's own motion kit
 * (frontend/src/app/kits/motion.js). The scenes are drawn here because each one shows
 * a mechanism the kit has no type for. Every frame is a pure function of `t`, so
 * render.mjs can draw frames in any order. Only claims 2.0 meets today
 * (docs/launch-video-feature-gaps.md). The people and details shown are made up.
 */
const M = Motion, TAU = Math.PI * 2;
const P = { deep: '#676CA3', main: '#8E95E1', light: '#C2C4EF', ink: '#0B0B0D', card: '#17171C', raised: '#23232B',
            fg: '#F2F2F5', mut: '#A3A3B0', warm: '#F0B49A', red: '#FF6B6B', mark: '#F1EFEA' };
// The brand mark's two panels, from packages/ui/src/components/PrimnoxMark.tsx.
const STEM = new Path2D('M22 8 C22 6.3 20.6 5 18.9 5.4 L15.2 6.3 C13.8 6.6 12.8 7.9 12.8 9.3 L12.8 42.5 C12.8 44.6 15.3 45.7 16.8 44.2 L21.4 39.6 C21.8 39.2 22 38.7 22 38.1 Z');
const FLAG = new Path2D('M26 3.6 C26 2.1 27.6 1.1 28.9 1.8 L34.3 4.6 C35.3 5.1 36 6.2 36 7.4 L36 24.6 C36 25.8 35.3 26.9 34.3 27.4 L28.9 30.2 C27.6 30.9 26 29.9 26 28.4 Z');
const MONO = 'Consolas, "JetBrains Mono", "DejaVu Sans Mono", monospace';
const rnd = (n) => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
const { clamp, lerp, expo, easeInOut, easeIn, back, spring, appear } = M;
const seg = (t, a, b) => clamp((t - a) / (b - a));
const at = (fn) => { M.ctx.save(); fn(M.ctx); M.ctx.restore(); };

function mark(cx, cy, h, t = 9) {              // the panels slide in from above and below
  const s = h / 45, a = expo(t / .5), b = expo((t - .12) / .5);
  at((c) => {
    c.translate(cx - 24.4 * s, cy - 23.4 * s); c.scale(s, s);
    c.save(); c.globalAlpha *= clamp(a * 1.5); c.translate(0, (1 - a) * 60); c.fillStyle = P.mark; c.fill(STEM); c.restore();
    c.save(); c.globalAlpha *= clamp(b * 1.5); c.translate(0, (b - 1) * 60); c.fillStyle = P.main; c.fill(FLAG); c.restore();
  });
}
const head = (s, x, y, size, t, start = 0, o = {}) => M.reveal([].concat(s), x, y, size, t, start, { stagger: .07, ...o });
function pill(s, x, y, o = {}) {               // centred on x, y
  const { size = 38, fill = P.raised, color = P.fg, alpha = 1, mono = false, stroke } = o;
  const w = M.measure(s, size, 600, mono ? MONO : undefined) + size * 1.3, h = size * 1.75;
  M.box(x - w / 2, y - h / 2, w, h, h / 2, { fill, stroke, alpha });
  M.text(s, x, y + size * .35, { size, weight: 600, color, alpha, family: mono ? MONO : undefined });
  return w;
}

/* 1. The hook */
function hook(t) { head(['Your AI knows', 'a lot about you.'], 960, 500, 176, t, .05, { stagger: .13 }); }

/* 2. Eyes open in the dark, all looking at the line */
const EYES = [];
for (let r = 0; r < 6; r++) for (let c = 0; c < 9; c++) {
  const i = r * 9 + c, x = 120 + c * 210 + (r % 2 ? 60 : -40) + rnd(i) * 40, y = 90 + r * 180 + rnd(i + 50) * 36;
  if (Math.abs(x - 960) < 680 && Math.abs(y - 540) < 175) continue;
  EYES.push({ x, y, w: 62 + rnd(i + 9) * 40, d: .08 + rnd(i + 20) * .75, b: .9 + rnd(i + 70) * .7 });
}
function eyes(t, shut = 0) {
  for (const e of EYES) {
    const blink = 1 - Math.exp(-(((t - e.b) / .05) ** 2));
    const open = expo((t - e.d) / .28) * blink * (1 - shut);
    if (open < .02) continue;
    const h = e.w * .62 * open, a = Math.atan2(540 - e.y, 960 - e.x);
    at((c) => {
      c.translate(e.x, e.y); c.beginPath(); c.moveTo(-e.w, 0); c.quadraticCurveTo(0, -h * 1.7, e.w, 0); c.quadraticCurveTo(0, h * 1.7, -e.w, 0); c.closePath();
      c.fillStyle = P.fg; c.fill(); c.clip();
      const px = Math.cos(a) * e.w * .3, py = Math.sin(a) * e.w * .16;
      c.fillStyle = P.main; c.beginPath(); c.arc(px, py, e.w * .4, 0, TAU); c.fill();
      c.fillStyle = P.ink; c.beginPath(); c.arc(px, py, e.w * .2, 0, TAU); c.fill();
      c.fillStyle = '#fff'; c.beginPath(); c.arc(px - e.w * .1, py - e.w * .12, e.w * .06, 0, TAU); c.fill();
    });
  }
}
function watched(t) { eyes(t, easeInOut(seg(t, 1.72, 1.95))); head('Who else does?', 960, 592, 168, t, .1, { stagger: .13 }); }

/* 3. The mark */
function reveal(t) {
  for (let k = 0; k < 3; k++) { const p = clamp((t - .05 - k * .16) / 1.3); if (p > 0 && p < 1) M.ring(960, 380, 160 + expo(p) * 900, 1, { width: 14 * (1 - p), color: k % 2 ? P.light : P.main, alpha: .5 * (1 - p) }); }
  M.glow(960, 380, 620, P.main, .26 + .1 * M.pulse());
  mark(960, 370, 330 * (1 + .03 * M.pulse()), t);
  head('Primnox', 960, 725, 150, t, .4);
  head('A personal AI that lives on your PC.', 960, 830, 58, t, .75, { weight: 500, color: P.light, stagger: .06 });
}

/* 4. Pull the Wi-Fi and it keeps answering */
function wifi(x, y, s, off, alpha) {
  at((c) => {
    c.globalAlpha *= alpha; c.translate(x, y); c.lineCap = 'round'; c.lineWidth = s * .15; c.strokeStyle = c.fillStyle = off > 0 ? P.mut : P.light;
    [.38, .72, 1.06].forEach((r) => { c.globalAlpha = alpha * (1 - off * .55); c.beginPath(); c.arc(0, 0, s * r, -Math.PI * .75, -Math.PI * .25); c.stroke(); });
    c.beginPath(); c.arc(0, 0, s * .12, 0, TAU); c.fill();
    if (off > 0) { c.globalAlpha = alpha; c.strokeStyle = P.red; c.beginPath(); c.moveTo(-s * .85, -s * 1.12); c.lineTo(lerp(-s * .85, s * .85, off), lerp(-s * 1.12, s * .22, off)); c.stroke(); }
  });
}
function offline(t) {
  const a = appear(t, 0, .4), cut = expo((t - 1) / .3), y0 = (1 - a) * 80;
  head(['No Wi-Fi?', 'No problem.'], 130, 455, 118, t, 1.1, { align: 'left', stagger: .12 });
  if (t > 1.9) head(['Local models run', 'on your own machine.'], 130, 690, 50, t, 1.9, { align: 'left', weight: 500, color: P.mut, stagger: .04, lh: 1.25 });
  { const m = easeInOut(seg(t, 1, 1.35)); wifi(lerp(470, 215, m), lerp(640, 295, m), lerp(250, 82, m), cut, a); }
  at((c) => {
    c.translate(0, y0); c.globalAlpha = a;
    M.glow(1360, 500, 640, P.main, .22);
    M.box(920, 210, 880, 570, 30, { fill: '#2A2A34' }); M.box(938, 228, 844, 534, 16, { fill: P.ink });
    c.fillStyle = '#3A3A47'; c.beginPath(); c.moveTo(850, 780); c.lineTo(1870, 780); c.lineTo(1840, 818); c.quadraticCurveTo(1836, 826, 1820, 826); c.lineTo(900, 826); c.quadraticCurveTo(884, 826, 880, 818); c.closePath(); c.fill();
    M.box(1270, 780, 180, 14, 7, { fill: '#2A2A34' });
    const q = 'Plan my week around the exam', qw = M.measure(q, 34, 500) + 56;
    M.box(1746 - qw, 266, qw, 68, 24, { fill: P.main, alpha: appear(t, .3, .25) });
    M.text(q, 1746 - qw + 28, 312, { size: 34, weight: 500, color: P.ink, align: 'left', alpha: appear(t, .3, .25) });
    if (t > .7) {
      mark(995, 402, 46);
      const words = 'Sure. Mornings for revision, one mock paper on Wednesday, evenings off. The night before: sleep, not chapter nine.'.split(' ');
      const n = Math.min(words.length, Math.floor((t - .7) * 7.5));
      M.wrap(words.slice(0, n).join(' '), 690, 40, 500).forEach((l, i) => M.text(l, 1040, 414 + i * 58, { size: 40, weight: 500, align: 'left' }));
    }
    const o = cut > .5; M.dot(976, 722, 8, o ? P.warm : P.light); M.text(o ? 'Offline · still replying' : 'Online', 998, 732, { size: 28, weight: 600, color: o ? P.warm : P.mut, align: 'left' });
  });
}

/* 5. The Privacy Mirror: a line of details passes through the glass and comes out masked */
const LEAKS = [['Ani', '§FIRSTNAME_1§'], ['Rao', '§LASTNAME_1§'], ['ani@example.com', '§EMAIL_1§']];
function mirror(t) {
  const back2 = t > 3.55, a = appear(t, 0, .4);
  if (!back2) head('Before the cloud, your details change.', 960, 190, 82, t, .05);
  else head('The answer comes home as you.', 960, 190, 82, t, 3.6);
  M.text('Your PC', 480, 300, { size: 36, weight: 600, color: P.light, alpha: a });
  M.text('The cloud', 1440, 300, { size: 36, weight: 600, color: P.mut, alpha: a });
  LEAKS.forEach(([real, fake], i) => {
    const y = 450 + i * 160, s0 = .45 + i * .42;
    const go = easeInOut(seg(t, s0, s0 + .95)), home = easeInOut(seg(t, 3.55 + i * .16, 4.35 + i * .16));
    const x = lerp(lerp(480, 1440, go), 480, home), al = appear(t, .1 + i * .08, .3);
    if (go > 0 && go < 1 || home > 0 && home < 1) for (let k = 1; k < 9; k++) M.dot(x - k * 34 * (home > 0 ? -1 : 1), y, 13 - k * 1.2, x > 960 ? P.main : P.warm, .3 * (1 - k / 9));
    const w = M.measure(real, 60, 600) + 78;
    at((c) => { c.globalAlpha = .55 * clamp(go * 4) * (1 - home); c.setLineDash([10, 12]); c.strokeStyle = P.warm; c.lineWidth = 3; c.beginPath(); c.roundRect(480 - w / 2, y - 52, w, 104, 52); c.stroke(); });
    // Clip each half at the glass so the swap happens exactly on it.
    at((c) => { c.beginPath(); c.rect(0, 0, 960, 1080); c.clip(); pill(real, x, y, { size: 60, fill: P.warm, color: P.ink, alpha: al }); });
    at((c) => { c.beginPath(); c.rect(960, 0, 960, 1080); c.clip(); pill(fake, x, y, { size: 54, mono: true, fill: P.raised, color: P.light, stroke: P.deep, alpha: al }); });
    for (const hit of [s0 + .475, 3.95 + i * .16]) { const p = (t - hit) / .5; if (p > 0 && p < 1) M.ring(960, y, 20 + expo(p) * 130, 1, { width: 7 * (1 - p), color: P.light, alpha: 1 - p }); }
  });
  at((c) => {
    c.globalAlpha = a; M.glow(960, 610, 330, P.main, .3);
    const g = c.createLinearGradient(944, 0, 976, 0); g.addColorStop(0, 'rgba(194,196,239,.25)'); g.addColorStop(.5, '#F2F2FF'); g.addColorStop(1, 'rgba(142,149,225,.35)');
    const h = 600 * expo(t / .5); c.fillStyle = g; c.beginPath(); c.roundRect(948, 620 - h / 2, 24, h, 12); c.fill();
  });
  M.text('Privacy Mirror', 960, 985, { size: 40, weight: 700, color: P.light, alpha: a });
}

/* 6. Memory: lanterns on a river; one refuses to stay */
function lantern(x, y, s, label, glow, alpha = 1) {
  at((c) => {
    c.globalAlpha *= alpha; c.translate(x, y); c.scale(s, s);
    M.glow(0, 0, 240, glow, .5);
    const g = c.createLinearGradient(0, -80, 0, 80); g.addColorStop(0, glow); g.addColorStop(1, '#FFF1E2');
    c.fillStyle = g; c.beginPath(); c.moveTo(-105, -78); c.quadraticCurveTo(0, -112, 105, -78); c.lineTo(86, 78); c.quadraticCurveTo(0, 96, -86, 78); c.closePath(); c.fill();
    c.fillStyle = 'rgba(11,11,13,.22)'; c.fillRect(-90, 60, 180, 6);
    label.split('|').forEach((l, i, all) => M.text(l, 0, 14 - (all.length - 1) * 20 + i * 42, { size: 36, weight: 700, color: P.ink, maxW: 158 }));
  });
}
function river(t) {
  const c0 = M.ctx, sky = c0.createLinearGradient(0, 0, 0, 1080); sky.addColorStop(0, '#07070C'); sky.addColorStop(.56, '#23243C'); sky.addColorStop(.561, '#12131F'); sky.addColorStop(1, '#0B0B12');
  c0.fillStyle = sky; c0.fillRect(-100, -100, 2120, 1280);
  for (let i = 0; i < 60; i++) M.dot(rnd(i) * 1920, rnd(i + 99) * 440, 1 + rnd(i + 5) * 2, P.light, .25 + .4 * Math.abs(Math.sin(t * 2 + i)));
  at((c) => { c.fillStyle = '#0D0E17';                         // the far bank: steps, spires, flags
    [[60, 190], [250, 130], [430, 240], [690, 110], [900, 170], [1130, 260], [1390, 120], [1590, 205], [1800, 150]].forEach(([x, h], i) => {
      c.fillRect(x - 85, 605 - h * .5, 170, h * .5); c.beginPath(); c.moveTo(x - 48, 606 - h * .5); c.quadraticCurveTo(x - 40, 605 - h * .95, x, 605 - h * 1.25); c.quadraticCurveTo(x + 40, 605 - h * .95, x + 48, 606 - h * .5); c.fill();
      for (let k = 0; k < 4; k++) M.dot(x - 60 + k * 40, 605 - h * .22, 4, P.warm, .35 + .5 * rnd(i * 9 + k)); });
    c.fillRect(0, 575, 1920, 32); });
  const L = [['Exam on|Friday', 330, 720, .92, 0], ['Vegetarian', 800, 850, 1.12, .22], ['Prefers|Telugu', 1330, 735, .92, .44]];
  const bob = (x) => Math.sin(t * 1.7 + x) * 9;
  L.forEach(([s, x, y, k, d]) => {
    const e = back(seg(t, .15 + d, .75 + d)), yy = y + bob(x) + (1 - e) * 240; if (t < .15 + d) return;
    const dx = x + t * 14;
    at((c) => { c.globalAlpha = .28; for (let r = 0; r < 6; r++) { const w = (150 - r * 18) * k; c.fillStyle = P.warm; c.beginPath(); c.roundRect(dx - w / 2 + Math.sin(t * 3 + r * 2) * 14, yy + 100 * k + r * 17, w, 6, 3); c.fill(); } });
    lantern(dx, yy, k, s, P.warm, clamp(e * 1.6));
  });
  if (t < 2) head('It remembers you, chat after chat.', 960, 175, 88, t, .1);
  else head('But never your passwords or cards.', 960, 175, 88, t, 2);
  if (t > 1.95) {
    const e = back(seg(t, 1.95, 2.35)), g = seg(t, 2.85, 3.5);
    if (g < .35) lantern(1690, 860 + (1 - e) * 200, .95 * lerp(1, 1.08, g * 3), '4111 ••••|••••', P.red, clamp(e * 1.5) * (1 - g * 2.8));
    if (g > 0 && g < 1) for (let i = 0; i < 90; i++) { const a = rnd(i) * TAU, r = expo(g) * (90 + rnd(i + 3) * 250); M.dot(1690 + (rnd(i + 7) - .5) * 160 + Math.cos(a) * r, 850 + (rnd(i + 8) - .5) * 130 + Math.sin(a) * r * .7 - g * 90, 3 + rnd(i + 2) * 6, i % 3 ? P.red : P.warm, 1 - g); }
  }
}

/* 7. The sandbox: a glass cube; the command bounces off the inside */
const CX = 1370, CY = 575, S = 285;
const iso = (x, y, z, sp = 0) => { const a = .62 + sp, X = x * Math.cos(a) - z * Math.sin(a), Z = x * Math.sin(a) + z * Math.cos(a); return [CX + X * S, CY + y * S * .94 + Z * S * .36]; };
function face(pts, fill, stroke, w = 5) { at((c) => { c.beginPath(); pts.forEach((p, i) => (i ? c.lineTo(...p) : c.moveTo(...p))); c.closePath(); if (fill) { c.fillStyle = fill; c.fill(); } if (stroke) { c.strokeStyle = stroke; c.lineWidth = w; c.lineJoin = 'round'; c.stroke(); } }); }
const tri = (u) => 1 - 4 * Math.abs(((u % 1) + 1) % 1 - .5);      // -1..1..-1, a bounce
function sandbox(t) {
  const sp = Math.sin(t * .6) * .12, e = back(seg(t, .05, .55));
  head(['AI writes', 'the code.'], 130, 360, 122, t, .05, { align: 'left', stagger: .1 });
  if (t > 1.5) head(['The sandbox', 'holds it.'], 130, 645, 122, t, 1.5, { align: 'left', stagger: .1, color: P.main });
  at((c) => {
    c.translate(CX, CY); c.scale(e, e); c.translate(-CX, -CY); M.glow(CX, CY, 620, P.main, .25);
    const v = (x, y, z) => iso(x, y, z, sp), q = (f, fill) => face(f, fill, null);
    q([v(-1, 1, -1), v(1, 1, -1), v(1, 1, 1), v(-1, 1, 1)], 'rgba(103,108,163,.45)');
    face([v(-1, -1, -1), v(1, -1, -1), v(1, 1, -1), v(-1, 1, -1)], 'rgba(35,36,58,.75)', P.deep, 3);
    face([v(-1, -1, -1), v(-1, -1, 1), v(-1, 1, 1), v(-1, 1, -1)], 'rgba(35,36,58,.5)', P.deep, 3);
    const bt = Math.max(0, t - .7), x = tri(bt * .9 + .5) * .55, y = tri(bt * 1.35 + .45) * .7, z = tri(bt * .5 + .2) * .3, [px, py] = v(x, y, z);
    const done = seg(t, 3.05, 3.5);
    if (t > .6 && done < .25) { M.glow(px, py, 220, P.red, .5); at((k) => { k.translate(px, py); k.rotate(Math.sin(bt * 6) * .16); pill('rm -rf /', 0, 0, { size: 46, mono: true, fill: P.red, color: P.ink }); }); }
    if (done > 0) for (let i = 0; i < 80; i++) { const a = rnd(i) * TAU, r = expo(done) * (60 + rnd(i + 4) * 170); at((k) => { k.translate(CX + Math.cos(a) * r, CY + Math.sin(a) * r + done * 70); k.rotate(i + done * 6); k.globalAlpha = 1 - done * .75; k.fillStyle = [P.main, P.light, P.warm, P.red][i % 4]; k.fillRect(-9, -5, 18, 10); }); }
    const hit = Math.exp(-(((bt * 1.35 + .45) * 2 % 1) * 6)) * (t > .7 && done === 0 ? 1 : 0);
    face([v(-1, -1, 1), v(1, -1, 1), v(1, 1, 1), v(-1, 1, 1)], `rgba(142,149,225,${.1 + .16 * hit})`, P.light, 6);
    face([v(1, -1, -1), v(1, -1, 1), v(1, 1, 1), v(1, 1, -1)], `rgba(194,196,239,${.07 + .12 * hit})`, P.light, 6);
    face([v(-1, -1, -1), v(1, -1, -1), v(1, -1, 1), v(-1, -1, 1)], 'rgba(194,196,239,.13)', P.light, 6);
  });
  if (t > 2.2) head(['Isolated by the operating system.', 'No sandbox, no run.'], 130, 880, 44, t, 2.2, { align: 'left', weight: 500, color: P.mut, stagger: .04, lh: 1.3 });
}

/* 8. It drives; you hold Esc and it stops */
const ESC = 2.35, HOLD = .75;
function control(t) {
  const on = appear(t, .35, .4) * (1 - expo((t - ESC - HOLD) / .25)), k = Math.min(t, ESC + HOLD);
  const g = on * (.75 + .25 * M.pulse());
  M.windowFrame(170, 135, 900, 560, 'Budget.xlsx', appear(t, .05, .3));
  for (let r = 0; r < 6; r++) for (let c = 0; c < 4; c++) {
    const i = r * 4 + c, filled = c === 0 || k > .8 + r * .22 + (c - 1) * .06, x = 205 + c * 210, y = 222 + r * 76;
    M.box(x, y, 196, 64, 8, { fill: r === 0 ? '#2D2E42' : P.raised, alpha: appear(t, .1, .3) });
    const s = r === 0 ? ['Item', 'Plan', 'Actual', 'Left'][c] : c === 0 ? ['Rent', 'Food', 'Books', 'Travel', 'Chai'][r - 1] : String([[900, 900, 0], [400, 360, 40], [120, 95, 25], [150, 130, 20], [40, 85, -45]][r - 1][c - 1]);
    if (filled || r === 0) M.text(s, x + 20, y + 43, { size: 30, weight: r === 0 ? 700 : 500, align: 'left', color: s === '-45' ? P.red : P.fg, alpha: appear(t, r === 0 || c === 0 ? .1 : .8 + r * .22 + (c - 1) * .06, .15) });
  }
  M.windowFrame(1130, 220, 600, 420, 'Report', appear(t, .2, .3));
  [[.42, 0], [.7, 1], [.5, 2], [.9, 3]].forEach(([h, i]) => { const b = 250 * h * expo((k - 1.5 - i * .12) / .4); if (b > 0) M.box(1195 + i * 125, 605 - b, 90, b, 10, { fill: i === 3 ? P.main : P.deep }); });
  const path = [[.35, 960, 900], [.85, 500, 330], [1.4, 1000, 610], [1.9, 1590, 390], [2.5, 1310, 530], [3.1, 1780, 720]];
  let pos = path[0].slice(1); for (let i = 1; i < path.length; i++) { const [t0, x0, y0] = path[i - 1], [t1, x1, y1] = path[i]; if (k >= t0) { const p = easeInOut(seg(k, t0, t1)); pos = [lerp(x0, x1, p), lerp(y0, y1, p) - Math.sin(p * Math.PI) * 50]; } }
  at((c) => { c.translate(...pos); c.scale(1.5, 1.5); M.cursor(0, 0, 0); });
  at((c) => {                                                    // the glowing screen edge
    c.globalAlpha = g; for (let i = 0; i < 14; i++) { c.strokeStyle = P.main; c.globalAlpha = g * .16 * (1 - i / 14); c.lineWidth = 12 + i * 12; c.strokeRect(-6, -6, 1932, 1092); }
    c.globalAlpha = on; c.strokeStyle = P.light; c.lineWidth = 8; c.strokeRect(4, 4, 1912, 1072);
  });
  const lab = 'Primnox is using your mouse and keyboard · hold Esc to stop', lw = M.measure(lab, 34, 600) + 60;   // glow.LABEL
  M.box(960 - lw / 2, 30, lw, 62, 31, { fill: P.main, alpha: on }); M.text(lab, 960, 73, { size: 34, weight: 600, color: P.ink, alpha: on });
  const down = t >= ESC ? 1 : 0, kx = 360, ky = 900, ke = back(seg(t, 1.85, 2.2));
  if (t > 1.85) at((c) => {
    c.translate(kx, ky); c.scale(ke, ke);
    M.box(-90, -58, 180, 134, 24, { fill: '#0A0A0E' }); M.box(-90, -78 + down * 16, 180, 134, 24, { fill: down ? P.light : '#3A3A47', stroke: 'rgba(255,255,255,.2)' });
    M.text('Esc', 0, 6 + down * 16, { size: 52, weight: 700, color: down ? P.ink : P.fg });
    M.ring(0, 0, 128, seg(t, ESC, ESC + HOLD), { width: 12, color: P.light });
  });
  if (t < ESC) head('It can use your computer.', t > 1.85 ? 1130 : 1130, 935, 92, t, .3); else head('Hold Esc. It’s yours again.', 1130, 935, 92, t, ESC);
}

/* 10. End card with the real mark */
function end(t) {
  M.glow(960, 350, 720, P.main, .22 + .08 * M.pulse());
  mark(960, 330, 300 * (1 + .025 * M.pulse()), t);
  head('Primnox', 960, 690, 168, t, .3);
  head('Your models. Your files. Your computer.', 960, 800, 56, t, .65, { weight: 500, color: P.fg, stagger: .07 });
  M.text('primnox.tech', 960, 920, { size: 48, weight: 700, color: P.main, alpha: appear(t, 1.4, .4) });
}

// The kit's skill documents draw(t, dur, M) but the kit calls draw(scene, t, dur, M): take the first number, so either works.
const scene = (fn) => (...a) => fn(a.find((v) => typeof v === 'number'));
const cue = (beat, sound, dur) => ({ at: beat * .5, sound, dur });
Motion.film({
  title: 'Primnox: who else does?', bpm: 120, format: 'landscape',
  colors: { bg: P.ink, fg: P.fg, muted: P.mut, accent: P.main, accent2: P.light, panel: P.card, panel2: P.raised },
  scenes: [
    { draw: scene(hook), beats: 4 },
    { draw: scene(watched), beats: 4, cut: 'cut', push: .1 },
    { draw: scene(reveal), beats: 6, cut: 'flash' },
    { draw: scene(offline), beats: 8, cut: 'whip', push: .02 },
    { draw: scene(mirror), beats: 10, cut: 'wipe', push: 0 },
    { draw: scene(river), beats: 8, cut: 'zoom' },
    { draw: scene(sandbox), beats: 8, cut: 'punch', push: .02 },
    { draw: scene(control), beats: 8, cut: 'whip', push: 0 },
    { type: 'words', beats: 4, cut: 'punch', words: ['Chat.', 'Code.', 'Study.', 'Create.'] },
    { draw: scene(end), beats: 8, cut: 'flash' },
  ],
  music: { sections: [
    { bars: 2, chords: ['Am7', 'Fmaj7'], beat: 'none', arp: false },
    { bars: 7, chords: ['Am7', 'Fmaj7', 'C', 'G'], beat: 'drive' },
    { bars: 2, chords: ['Fmaj7', 'G'], beat: 'half' },              // the river breathes
    { bars: 5, chords: ['Am7', 'Fmaj7', 'C', 'G'], beat: 'drive' },
    { bars: 1, chords: ['Am7'], beat: 'soft' } ] },
  cues: [cue(5.6, 'rise', 1.1), cue(17, 'hit'), cue(15.4, 'type', .9),
    ...[0, 1, 2].flatMap((i) => [{ at: 11 + .925 + i * .42, sound: 'chime' }, { at: 14.95 + i * .16, sound: 'pop' }]),
    { at: 18.9, sound: 'whoosh' }, { at: 23.05, sound: 'success' },
    { at: 24 + 2.35, sound: 'tick' }, { at: 24 + 2.35, sound: 'rise', dur: .7 }, { at: 24 + 3.1, sound: 'hit' }, { at: 30.35, sound: 'chime' }],
});
