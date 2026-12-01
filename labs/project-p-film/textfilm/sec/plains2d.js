// The walker at dawn, drawn by hand in 2D (no models, no images): a painted anime-style sky with cumulus clouds,
// a low sun, hazy mountain ranges, rolling plains, tall swaying grass, birds, and one small figure walking with a spear.
// Layers move at different speeds (a slow sideways track), the grass sways, the figure walks.
import { rng } from './lib.js';

export const DUR = 20;
const W = 1920, H = 1080;

export function build() {
  const canvas = document.createElement('canvas'); canvas.width = W; canvas.height = H;
  const g = canvas.getContext('2d');
  const R = rng(41);

  // smooth 1D noise for ridgelines
  const N = 512, tab = Array.from({ length: N }, () => R());
  const n1 = x => { const i = Math.floor(x), f = x - i, a = tab[((i % N) + N) % N], b = tab[(((i + 1) % N) + N) % N]; return a + (b - a) * f * f * (3 - 2 * f); };
  const ridge = (x, s) => n1(x * s) * 0.55 + n1(x * s * 2.3 + 7) * 0.3 + n1(x * s * 5.1 + 13) * 0.15;

  // clouds: clusters of round puffs, lit warm from the low sun on the right, shaded cool underneath
  const clouds = [];
  for (let i = 0; i < 9; i++) {
    const cx = R() * W * 1.6 - W * 0.3, cy = 90 + R() * 330, sc = 0.5 + R() * 1.1;
    const puffs = [];
    const n = 10 + Math.floor(R() * 14);
    for (let k = 0; k < n; k++) puffs.push([(R() - .5) * 360 * sc, -Math.pow(R(), 1.5) * 120 * sc, (30 + R() * 70) * sc]);
    puffs.sort((a, b) => a[1] - b[1]);
    clouds.push({ cx, cy, puffs, speed: 4 + R() * 6, sc });
  }
  const birds = Array.from({ length: 14 }, () => [R() * 500 + 900, 260 + R() * 160, R() * 6, 0.6 + R() * 0.6]);
  const ranges = [
    { y: 600, amp: 170, s: 0.0021, col: '#b9b2b4', haze: 0.0, speed: 2 },
    { y: 660, amp: 120, s: 0.0034, col: '#8f8e8f', haze: 0.0, speed: 5 },
    { y: 715, amp: 70, s: 0.0055, col: '#6d6e62', haze: 0.0, speed: 10 },
  ];
  const blades = [];
  for (let i = 0; i < 1400; i++) {
    const depth = Math.pow(R(), 0.7);                   // 0 far (higher on screen), 1 near (bottom)
    blades.push({ x: R() * (W + 400) - 200, d: depth, h: 40 + depth * (160 + R() * 180), w: 2 + depth * 6, lean: (R() - .5) * 0.5,
      tone: R(), ph: R() * 6.28 });
  }
  blades.sort((a, b) => a.d - b.d);

  function sky() {
    const gr = g.createLinearGradient(0, 0, 0, 720);
    gr.addColorStop(0, '#3f5873'); gr.addColorStop(0.45, '#8e9bab'); gr.addColorStop(0.78, '#e2c3a3'); gr.addColorStop(1, '#f2d9b8');
    g.fillStyle = gr; g.fillRect(0, 0, W, H);
    const sx = 1380, sy = 470;
    const sun = g.createRadialGradient(sx, sy, 0, sx, sy, 520);
    sun.addColorStop(0, 'rgba(255,244,222,1)'); sun.addColorStop(0.06, 'rgba(255,236,205,0.95)'); sun.addColorStop(0.25, 'rgba(250,210,170,0.45)'); sun.addColorStop(1, 'rgba(250,210,170,0)');
    g.fillStyle = sun; g.fillRect(0, 0, W, H);
  }
  function cloud(c, t) {
    const x0 = ((c.cx + t * c.speed) % (W * 1.6)) - W * 0.3;
    for (const [dx, dy, r] of c.puffs) {          // shadow body
      g.fillStyle = '#9aa3b4'; g.beginPath(); g.arc(x0 + dx, c.cy + dy + r * 0.25, r, 0, 6.283); g.fill();
    }
    for (const [dx, dy, r] of c.puffs) {          // lit tops, offset towards the sun
      const gr = g.createRadialGradient(x0 + dx + r * 0.35, c.cy + dy - r * 0.4, r * 0.1, x0 + dx, c.cy + dy, r);
      gr.addColorStop(0, '#fff6ea'); gr.addColorStop(0.6, '#f3dcc6'); gr.addColorStop(1, 'rgba(214,190,180,0)');
      g.fillStyle = gr; g.beginPath(); g.arc(x0 + dx, c.cy + dy, r * 0.92, 0, 6.283); g.fill();
    }
  }
  function range(rg, t) {
    g.fillStyle = rg.col; g.beginPath(); g.moveTo(0, H);
    for (let x = 0; x <= W; x += 6) g.lineTo(x, rg.y - ridge(x + t * rg.speed + rg.y * 3, rg.s) * rg.amp);
    g.lineTo(W, H); g.closePath(); g.fill();
    // a lighter rim where the low sun catches the ridge
    g.strokeStyle = 'rgba(255,225,190,0.35)'; g.lineWidth = 2; g.beginPath();
    for (let x = 0; x <= W; x += 6) { const y = rg.y - ridge(x + t * rg.speed + rg.y * 3, rg.s) * rg.amp; x ? g.lineTo(x, y) : g.moveTo(x, y); }
    g.stroke();
  }
  function plain(t) {
    const gr = g.createLinearGradient(0, 700, 0, H);
    gr.addColorStop(0, '#8a7f5c'); gr.addColorStop(0.3, '#6b6443'); gr.addColorStop(1, '#2f2c1f');
    g.fillStyle = gr; g.beginPath(); g.moveTo(0, H);
    for (let x = 0; x <= W; x += 8) g.lineTo(x, 735 - ridge(x + t * 16, 0.004) * 30);
    g.lineTo(W, H); g.fill();
    // sun glare across the ground
    const gl = g.createRadialGradient(1380, 740, 0, 1380, 740, 600);
    gl.addColorStop(0, 'rgba(255,220,170,0.45)'); gl.addColorStop(1, 'rgba(255,220,170,0)');
    g.fillStyle = gl; g.fillRect(0, 700, W, 380);
  }
  function walker(t) {
    // a small dark figure on the ridge of the plain, walking right; drawn as a 2D rig of thick strokes
    const x = 760 + t * 9, base = 735 - ridge(x + t * 16, 0.004) * 30, s = 1.25;
    const ph = t * 3.2, sw = Math.sin(ph);
    g.strokeStyle = '#1c1915'; g.fillStyle = '#1c1915'; g.lineCap = 'round'; g.lineJoin = 'round';
    const hip = [x, base - 40 * s], neck = [x + 3 * s, base - 68 * s];
    const line = (a, b, w) => { g.lineWidth = w * s; g.beginPath(); g.moveTo(...a); g.lineTo(...b); g.stroke(); };
    // legs (thigh + shin), the back one first
    for (const k of [-1, 1]) {
      const a = sw * k * 0.5;
      const knee = [hip[0] + Math.sin(a) * 20 * s, hip[1] + Math.cos(a) * 20 * s];
      const kb = Math.max(0, -Math.sin(ph + (k > 0 ? 0 : Math.PI))) * 0.6;
      const foot = [knee[0] + Math.sin(a - kb) * 20 * s, knee[1] + Math.cos(a - kb) * 20 * s];
      line(hip, knee, 6); line(knee, foot, 5);
    }
    // body in a hide cloak, head with hair
    g.beginPath(); g.moveTo(hip[0] - 7 * s, hip[1] + 4 * s); g.lineTo(neck[0] - 9 * s, neck[1] + 2 * s); g.lineTo(neck[0] + 9 * s, neck[1] + 2 * s);
    g.lineTo(hip[0] + 8 * s, hip[1] + 4 * s); g.closePath(); g.fill();
    g.beginPath(); g.arc(neck[0] + 1 * s, neck[1] - 8 * s, 6.5 * s, 0, 6.283); g.fill();
    g.beginPath(); g.ellipse(neck[0] - 2 * s, neck[1] - 11 * s, 7 * s, 5 * s, -0.3, 0, 6.283); g.fill();
    // arms: one swings, the other holds the spear upright, angled forward
    const sh = [neck[0], neck[1] + 4 * s];
    line(sh, [sh[0] - sw * 10 * s, sh[1] + 24 * s], 4.5);
    const hand = [sh[0] + 12 * s, sh[1] + 16 * s];
    line(sh, hand, 4.5);
    g.lineWidth = 2.2 * s; g.beginPath(); g.moveTo(hand[0] - 6 * s, hand[1] + 30 * s); g.lineTo(hand[0] + 12 * s, hand[1] - 70 * s); g.stroke();
    g.beginPath(); g.moveTo(hand[0] + 12 * s, hand[1] - 70 * s); g.lineTo(hand[0] + 9 * s, hand[1] - 58 * s); g.lineTo(hand[0] + 16 * s, hand[1] - 59 * s); g.fill();
  }
  function grass(t) {
    for (const b of blades) {
      const y0 = 760 + b.d * 340, x0 = b.x - t * (6 + b.d * 30);
      const xx = ((x0 % (W + 400)) + W + 400) % (W + 400) - 200;
      const sway = Math.sin(t * 1.4 + b.ph + xx * 0.004) * (0.12 + 0.18 * b.d) + b.lean;
      const tip = [xx + Math.sin(sway) * b.h, y0 - Math.cos(sway) * b.h];
      const ctrl = [xx + Math.sin(sway * 0.4) * b.h * 0.5, y0 - b.h * 0.55];
      const dark = 0.25 + 0.75 * (1 - b.d);
      const r = Math.round((60 + 70 * b.tone) * dark + 20), gg = Math.round((58 + 52 * b.tone) * dark + 18), bb = Math.round((30 + 20 * b.tone) * dark + 10);
      g.strokeStyle = `rgb(${r},${gg},${bb})`; g.lineWidth = b.w; g.lineCap = 'round';
      g.beginPath(); g.moveTo(xx, y0); g.quadraticCurveTo(ctrl[0], ctrl[1], tip[0], tip[1]); g.stroke();
      // the sun catches the tips of the far blades
      if (b.d < 0.5) { g.strokeStyle = 'rgba(255,214,160,0.5)'; g.lineWidth = b.w * 0.6; g.beginPath(); g.moveTo(ctrl[0], ctrl[1]); g.quadraticCurveTo((ctrl[0] + tip[0]) / 2 + 2, (ctrl[1] + tip[1]) / 2, tip[0], tip[1]); g.stroke(); }
    }
  }
  function flock(t) {
    g.strokeStyle = '#2a2622'; g.lineCap = 'round';
    for (const [bx, by, p, s] of birds) {
      const x = bx + t * 22 * s, y = by - t * 3 + Math.sin(t * 1.3 + p) * 6, f = Math.sin(t * 8 * s + p) * 5;
      g.lineWidth = 2.2 * s; g.beginPath(); g.moveTo(x - 9 * s, y - f); g.quadraticCurveTo(x - 4 * s, y - 3 * s, x, y); g.quadraticCurveTo(x + 4 * s, y - 3 * s, x + 9 * s, y - f); g.stroke();
    }
  }
  function update(t) {
    sky();
    for (const c of clouds) cloud(c, t);
    for (const rg of ranges) range(rg, t);
    plain(t); flock(t); walker(t); grass(t);
  }
  return { canvas, update };
}
