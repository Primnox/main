/* Draws cards poured or in liquid (shader.ts). One WebGL canvas for the whole app, copied into each card's own: a page
 * may have sixteen of the first, and a chat has more cards than that. A card is drawn once and then costs nothing. It
 * moves only while it is being poured, and for a moment when it is touched. */
import { FRAGMENT, VERTEX } from './shader';

export type Skin = {
  /** Card in CSS pixels, and the drop's radius. */
  w: number; h: number; drop: number;
  card: string; light: string; brand: string;
  lit: boolean; day: boolean;
};
/** Room round the card for its uneven edge, and above it for the drop. */
export const SIDE = 14;
export const above = (drop: number) => Math.round(drop * 2.24);

export const POUR = 1250;
const TOUCH = 1500;
type Live = { skin: Skin; to: HTMLCanvasElement; born: number; seed: number; touch: { x: number; y: number; at: number } | null; step?: (poured: number | null) => void };

const linear = (hex: string) => [1, 3, 5].map((i) => (parseInt(hex.slice(i, i + 2), 16) / 255) ** 2.2);
const blend = (a: number[], b: number[], t: number) => a.map((v, i) => v + (b[i] - v) * t);
const NAMES = ['R', 'S', 'B', 'Q', 'K', 'T', 'W', 'L', 'M', 'D', 'G', 'P'] as const;
type Gl = { canvas: HTMLCanvasElement; g: WebGL2RenderingContext; u: Record<(typeof NAMES)[number], WebGLUniformLocation | null> };
let gl: Gl | null | undefined;

function start(): Gl | null {
  if (gl !== undefined) return gl;
  gl = null;
  try {
    const canvas = document.createElement('canvas');
    const g = canvas.getContext('webgl2', { premultipliedAlpha: true, preserveDrawingBuffer: true, antialias: false, depth: false, powerPreference: 'low-power' });
    if (!g) return null;
    const program = g.createProgram()!;
    for (const [kind, source] of [[g.VERTEX_SHADER, VERTEX], [g.FRAGMENT_SHADER, FRAGMENT]] as const) {
      const sh = g.createShader(kind)!;
      g.shaderSource(sh, source);
      g.compileShader(sh);
      if (!g.getShaderParameter(sh, g.COMPILE_STATUS)) return null;
      g.attachShader(program, sh);
    }
    g.linkProgram(program);
    if (!g.getProgramParameter(program, g.LINK_STATUS)) return null;
    g.useProgram(program);
    g.bindBuffer(g.ARRAY_BUFFER, g.createBuffer());
    g.bufferData(g.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), g.STATIC_DRAW);
    const at = g.getAttribLocation(program, 'a');
    g.enableVertexAttribArray(at);
    g.vertexAttribPointer(at, 2, g.FLOAT, false, 0, 0);
    // A driver that restarts takes everything with it: begin again with the next card that is drawn.
    canvas.addEventListener('webglcontextlost', () => { gl = undefined; });
    gl = { canvas, g, u: Object.fromEntries(NAMES.map((n) => [n, g.getUniformLocation(program, n)])) as Gl['u'] };
  } catch {
    gl = null;
  }
  return gl;
}

/** Whether this computer can draw it. Where not, a card has a plain slab (styles/desk.css). */
export const canPour = () => start() !== null;

function draw(card: Live, now: number, still: boolean): boolean {
  const it = start();
  if (!it || it.g.isContextLost()) return false;
  const { g, u, canvas } = it;
  const { skin, to } = card;
  const W = skin.w + SIDE * 2;
  const H = skin.h + above(skin.drop) + SIDE;
  const S = Math.min(2, window.devicePixelRatio || 1);
  const [pw, ph] = [Math.round(W * S), Math.round(H * S)];
  if (pw < 1 || ph < 1 || pw > 4096 || ph > 8192) return false;
  if (canvas.width < pw) canvas.width = pw;
  if (canvas.height < ph) canvas.height = ph;
  g.viewport(0, 0, pw, ph);
  g.clearColor(0, 0, 0, 0);
  g.clear(g.COLOR_BUFFER_BIT);
  const age = still ? 1 : Math.min(1, (now - card.born) / POUR);
  const poured = age * age * (3 - 2 * age);
  if (age < 1) card.step?.(poured);
  const since = card.touch ? (now - card.touch.at) / 1000 : 0;
  const m = linear(skin.card);
  g.uniform2f(u.R, W, H);
  g.uniform1f(u.S, S);
  g.uniform4f(u.B, SIDE, above(skin.drop), skin.w, skin.h);
  // Near the right end, clear of the title; in the middle of a card too narrow to have two ends.
  const x = SIDE + Math.max(skin.w * 0.5, skin.w - skin.drop * 2.9);
  g.uniform4f(u.Q, x, skin.drop * 1.24 + 1, skin.drop, skin.drop * 0.38);
  g.uniform1f(u.K, poured);
  // It comes to rest where it would have been drawn: a card scrolled away and back is the same card.
  g.uniform1f(u.T, card.seed - (1 - age) * 1.4);
  g.uniform4f(u.W, card.touch?.x ?? 0, card.touch?.y ?? 0, since, card.touch && since < TOUCH / 1000 ? 1 : 0);
  g.uniform3fv(u.M, m);
  g.uniform3fv(u.L, blend(m, linear(skin.light), skin.light === '#FFFFFF' ? 0.5 : 0.62));
  g.uniform3fv(u.D, m.map((v) => v * 0.22));
  g.uniform1f(u.G, skin.day ? 1 : 0);
  g.uniform4f(u.P, ...(linear(skin.brand) as [number, number, number]), skin.lit ? 0 : 1);
  g.drawArrays(g.TRIANGLES, 0, 3);
  if (to.width !== pw) to.width = pw;
  if (to.height !== ph) to.height = ph;
  const pen = to.getContext('2d');
  if (!pen) return false;
  pen.clearRect(0, 0, pw, ph);
  pen.drawImage(canvas, 0, canvas.height - ph, pw, ph, 0, 0, pw, ph);
  return true;
}

const moving = new Set<Live>();
let frame = 0;
function tick(now: number) {
  frame = 0;
  for (const c of [...moving]) {
    const began = performance.now();
    const ok = draw(c, now, false);
    // A computer drawing this without a graphics card may take a tenth of a second a frame: then it is simply there.
    const slow = performance.now() - began > 120;
    const over = now - c.born >= POUR && (!c.touch || now - c.touch.at >= TOUCH);
    if (!ok || slow || over) {
      c.touch = null;
      moving.delete(c);
      if (ok && !over) draw(c, now, true);
      c.step?.(null);
    }
  }
  if (moving.size) frame = requestAnimationFrame(tick);
}
const go = (c: Live) => { moving.add(c); frame ||= requestAnimationFrame(tick); };

/** One card's liquid. `born`: when it began to arrive, or null for one that is only there. `step` hears how far it has
 *  got, 0 to 1, and null when it has stopped moving. */
export function liquid(to: HTMLCanvasElement, skin: Skin, seed: number, born: number | null, step?: (poured: number | null) => void) {
  const c: Live = { skin, to, born: born ?? -Infinity, seed, touch: null, step };
  let ok = true;
  if (born !== null) go(c);
  else ok = draw(c, 0, true);
  return {
    ok,
    resize(next: Skin) { c.skin = next; if (!moving.has(c)) draw(c, 0, true); },
    touch(x: number, y: number) { c.touch = { x: x + SIDE, y: y + above(c.skin.drop), at: performance.now() }; go(c); },
    /** Out of sight: its picture is given back, a few megabytes each. */
    rest() { moving.delete(c); to.width = 0; to.height = 0; },
    again() { draw(c, 0, true); },
    stop() { moving.delete(c); },
  };
}
