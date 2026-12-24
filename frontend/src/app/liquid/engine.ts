/* Draws cards poured or in liquid (shader.ts). One WebGL canvas for the whole app, copied into each card's own: a page
 * may have sixteen of the first, and a chat has more cards than that. A card is drawn once and then costs nothing. It
 * moves only while it is being poured, and for a moment when it is touched. */
import { FRAGMENT, THINKING, VERTEX } from './shader';

export type Skin = {
  /** The slab in CSS pixels, the room round it, the room above it, and the drop's radius: 0 for none. */
  w: number; h: number; side: number; top: number; drop: number;
  /** How far its edge strays, in pixels. */
  wobble: number;
  card: string; light: string; brand: string;
  lit: boolean; day: boolean;
};
/** Room round a card for its uneven edge, and above it for the drop. A tile has its own, inside it (Skin.tsx). */
export const SIDE = 14;
export const above = (drop: number) => Math.round(drop * 2.24);

export const POUR = 1250;
const TOUCH = 1500;
type Live = { skin: Skin; to: HTMLCanvasElement; born: number; seed: number; touch: { x: number; y: number; at: number } | null; step?: (poured: number | null) => void };

const linear = (hex: string) => [1, 3, 5].map((i) => (parseInt(hex.slice(i, i + 2), 16) / 255) ** 2.2);
const blend = (a: number[], b: number[], t: number) => a.map((v, i) => v + (b[i] - v) * t);
const NAMES = {
  slab: ['R', 'S', 'B', 'Q', 'K', 'T', 'W', 'L', 'M', 'D', 'G', 'P', 'A'],
  thinking: ['R', 'S', 'T', 'G', 'Q', 'X', 'H', 'L', 'M', 'D', 'P'],
} as const;
type Kind = keyof typeof NAMES;
type Program = { program: WebGLProgram; u: Record<string, WebGLUniformLocation | null> };
type Gl = { canvas: HTMLCanvasElement; g: WebGL2RenderingContext; made: Partial<Record<Kind, Program | null>> };
let gl: Gl | null | undefined;

function start(): Gl | null {
  if (gl !== undefined) return gl;
  gl = null;
  try {
    const canvas = document.createElement('canvas');
    const g = canvas.getContext('webgl2', { premultipliedAlpha: true, preserveDrawingBuffer: true, antialias: false, depth: false, powerPreference: 'low-power' });
    if (!g) return null;
    g.bindBuffer(g.ARRAY_BUFFER, g.createBuffer());
    g.bufferData(g.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), g.STATIC_DRAW);
    g.enableVertexAttribArray(0);
    g.vertexAttribPointer(0, 2, g.FLOAT, false, 0, 0);
    // A driver that restarts takes everything with it: begin again with the next thing that is drawn.
    canvas.addEventListener('webglcontextlost', () => { gl = undefined; });
    gl = { canvas, g, made: {} };
    if (!programOf(gl, 'slab')) gl = null;
  } catch {
    gl = null;
  }
  return gl;
}

/** Made when it is first wanted, and once. */
function programOf(it: Gl, kind: Kind): Program | null {
  const had = it.made[kind];
  if (had !== undefined) return had;
  it.made[kind] = null;
  const { g } = it;
  const program = g.createProgram()!;
  for (const [type, source] of [[g.VERTEX_SHADER, VERTEX], [g.FRAGMENT_SHADER, kind === 'slab' ? FRAGMENT : THINKING]] as const) {
    const sh = g.createShader(type)!;
    g.shaderSource(sh, source);
    g.compileShader(sh);
    if (!g.getShaderParameter(sh, g.COMPILE_STATUS)) {
      if (import.meta.env.DEV) console.error(g.getShaderInfoLog(sh));
      return null;
    }
    g.attachShader(program, sh);
  }
  g.bindAttribLocation(program, 0, 'a');
  g.linkProgram(program);
  if (!g.getProgramParameter(program, g.LINK_STATUS)) return null;
  return (it.made[kind] = { program, u: Object.fromEntries(NAMES[kind].map((n) => [n, g.getUniformLocation(program, n)])) });
}

/** One picture, W by H CSS pixels, into `to`. `set` gives the program what it needs. */
function paint(kind: Kind, to: HTMLCanvasElement, W: number, H: number, set: (g: WebGL2RenderingContext, u: Program['u']) => void): boolean {
  const it = start();
  const p = it && !it.g.isContextLost() ? programOf(it, kind) : null;
  if (!it || !p) return false;
  const { g, canvas } = it;
  const S = Math.min(2, window.devicePixelRatio || 1);
  const [pw, ph] = [Math.round(W * S), Math.round(H * S)];
  if (pw < 1 || ph < 1 || pw > 4096 || ph > 8192) return false;
  if (canvas.width < pw) canvas.width = pw;
  if (canvas.height < ph) canvas.height = ph;
  g.viewport(0, 0, pw, ph);
  g.clearColor(0, 0, 0, 0);
  g.clear(g.COLOR_BUFFER_BIT);
  g.useProgram(p.program);
  g.uniform2f(p.u.R, W, H);
  g.uniform1f(p.u.S, S);
  set(g, p.u);
  g.drawArrays(g.TRIANGLES, 0, 3);
  if (to.width !== pw) to.width = pw;
  if (to.height !== ph) to.height = ph;
  const pen = to.getContext('2d');
  if (!pen) return false;
  pen.clearRect(0, 0, pw, ph);
  pen.drawImage(canvas, 0, canvas.height - ph, pw, ph, 0, 0, pw, ph);
  return true;
}

/** Whether this computer can draw it. Where not, a card has a plain slab (styles/desk.css). */
export const canPour = () => start() !== null;

function draw(card: Live, now: number, still: boolean): boolean {
  const { skin, to } = card;
  const age = still ? 1 : Math.min(1, (now - card.born) / POUR);
  const poured = age * age * (3 - 2 * age);
  if (age < 1) card.step?.(poured);
  const since = card.touch ? (now - card.touch.at) / 1000 : 0;
  const m = linear(skin.card);
  return paint('slab', to, skin.w + skin.side * 2, skin.h + skin.top + skin.side, (g, u) => {
    g.uniform4f(u.B, skin.side, skin.top, skin.w, skin.h);
    // Near the right end, clear of the title; in the middle of a card too narrow to have two ends.
    g.uniform4f(u.Q, skin.side + Math.max(skin.w * 0.5, skin.w - skin.drop * 2.9), skin.drop * 1.24 + 1, skin.drop, skin.drop * 0.38);
    g.uniform1f(u.K, poured);
    g.uniform1f(u.A, skin.wobble);
    // It comes to rest where it would have been drawn: a card scrolled away and back is the same card.
    g.uniform1f(u.T, card.seed - (1 - age) * 1.4);
    g.uniform4f(u.W, card.touch?.x ?? 0, card.touch?.y ?? 0, since, card.touch && since < TOUCH / 1000 ? 1 : 0);
    g.uniform3fv(u.M, m);
    g.uniform3fv(u.L, blend(m, linear(skin.light), skin.light === '#FFFFFF' ? 0.5 : 0.62));
    g.uniform3fv(u.D, m.map((v) => v * 0.22));
    g.uniform1f(u.G, skin.day ? 1 : 0);
    g.uniform4f(u.P, ...(linear(skin.brand) as [number, number, number]), skin.lit ? 0 : 1);
  });
}

/** What the drop reaches for: where it is, from the middle, and how far it has been reached. */
export type Reach = { x: number; y: number; r: number; k: number; colour: string };
/** One moment of the drop thinking. False where it can't be drawn. */
export function thinking(to: HTMLCanvasElement, at: { w: number; h: number; r: number; t: number; brand: string; lit: boolean; day: boolean; reaches: Reach[] }): boolean {
  const m = linear(at.brand);
  const three = [0, 1, 2].map((i) => at.reaches[i] ?? { x: 0, y: 0, r: 0, k: 0, colour: at.brand });
  return paint('thinking', to, at.w, at.h, (g, u) => {
    g.uniform1f(u.T, at.t);
    g.uniform1f(u.G, at.day ? 1 : 0);
    g.uniform4f(u.Q, at.w / 2, at.h / 2, at.r, 1);
    g.uniform4fv(u.X, three.flatMap((e) => [at.w / 2 + e.x, at.h / 2 + e.y, e.r, e.k]));
    g.uniform3fv(u.H, three.flatMap((e) => linear(e.colour)));
    g.uniform3fv(u.M, m);
    g.uniform3fv(u.L, blend(m, [1, 1, 1], 0.5));
    g.uniform3fv(u.D, m.map((v) => v * 0.22));
    g.uniform4f(u.P, 0, 0, 0, at.lit ? 0 : 1);
  });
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
    touch(x: number, y: number) { c.touch = { x: x + c.skin.side, y: y + c.skin.top, at: performance.now() }; go(c); },
    /** Out of sight: its picture is given back, a few megabytes each. */
    rest() { moving.delete(c); to.width = 0; to.height = 0; },
    again() { draw(c, 0, true); },
    stop() { moving.delete(c); },
  };
}
