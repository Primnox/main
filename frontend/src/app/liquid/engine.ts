/* Draws cards poured or in liquid (shader.ts). One WebGL canvas for the whole app, copied into each card's own: a page
 * may have sixteen of the first, and a chat has more cards than that. A card is drawn once and then costs nothing. It
 * moves only while it is being poured, and for a moment when it is touched. */
import { newGround } from './ground';
import { FRAGMENT, POLISH, SOFTEN, THINKING, VERTEX } from './shader';

const SOURCES = { slab: FRAGMENT, thinking: THINKING, soften: SOFTEN, polish: POLISH };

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
  soften: ['I', 'E', 'V', 'N'],
  polish: ['I', 'H', 'R', 'S', 'Z', 'G'],
} as const;
type Kind = keyof typeof NAMES;
type Program = { program: WebGLProgram; u: Record<string, WebGLUniformLocation | null> };
type Gl = { canvas: HTMLCanvasElement; g: WebGL2RenderingContext; made: Partial<Record<Kind, Program | null>>; soft?: { of: WebGLTexture; a: WebGLTexture; b: WebGLTexture; fa: WebGLFramebuffer; fb: WebGLFramebuffer; w: number; h: number; fine: boolean } };
let gl: Gl | null | undefined;

/* A driver that restarts takes everything with it, and may not give anything new at once. So it is asked again a few
 * times, a little later each time, and everything that has a picture is told (ground.ts). One that goes again and again
 * is left alone: things are flat until the app is opened again. */
const AGAIN = [150, 1000, 4000];
const LOSSES = 3;
const WITHIN = 120_000;
let losses: number[] = [];
let waiting = false;
function lost() {
  gl = undefined;
  waiting = true;
  const now = performance.now();
  losses = [...losses.filter((t) => now - t < WITHIN), now];
  if (losses.length > LOSSES) {
    waiting = false;
    gl = null;
    newGround();
    return;
  }
  const ask = (i: number) => window.setTimeout(() => {
    waiting = false;
    gl = undefined;
    if (!start() && i + 1 < AGAIN.length) {
      waiting = true;
      ask(i + 1);
    } else newGround();
  }, AGAIN[i]);
  ask(0);
}

function start(): Gl | null {
  if (waiting) return null;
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
    // Once each: a canvas that was given up may say so again.
    canvas.addEventListener('webglcontextlost', () => { if (gl?.canvas === canvas) lost(); }, { once: true });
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
  for (const [type, source] of [[g.VERTEX_SHADER, VERTEX], [g.FRAGMENT_SHADER, SOURCES[kind]]] as const) {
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

function texture(g: WebGL2RenderingContext): WebGLTexture {
  const t = g.createTexture()!;
  g.bindTexture(g.TEXTURE_2D, t);
  for (const [k, v] of [[g.TEXTURE_MIN_FILTER, g.LINEAR], [g.TEXTURE_MAG_FILTER, g.LINEAR], [g.TEXTURE_WRAP_S, g.CLAMP_TO_EDGE], [g.TEXTURE_WRAP_T, g.CLAMP_TO_EDGE]] as const) g.texParameteri(g.TEXTURE_2D, k, v);
  return t;
}
/** `drawn`, a flat picture W by H CSS pixels on a clear ground, into `to` as if it were poured of liquid. `depth` is how
 *  far in from its edge it goes on rising. False where it can't be done: show the flat one. */
export function polish(drawn: HTMLCanvasElement, to: HTMLCanvasElement, W: number, H: number, depth: number, day: boolean): boolean {
  const it = start();
  const [soften, light] = it && !it.g.isContextLost() ? [programOf(it, 'soften'), programOf(it, 'polish')] : [null, null];
  const [w, h] = [drawn.width, drawn.height];
  if (!it || !soften || !light || w < 2 || h < 2 || w > 4096 || h > 4096) return false;
  const { g, canvas } = it;
  // Half the size is plenty for something soft, and fine steps matter more there than small ones: eight bits showed as rings.
  const [sw, sh] = [Math.ceil(w / 2), Math.ceil(h / 2)];
  if (!it.soft) {
    const fine = !!g.getExtension('EXT_color_buffer_float') && !!g.getExtension('OES_texture_float_linear');
    it.soft = { of: texture(g), a: texture(g), b: texture(g), fa: g.createFramebuffer()!, fb: g.createFramebuffer()!, w: 0, h: 0, fine };
  }
  const soft = it.soft;
  if (soft.w !== sw || soft.h !== sh) {
    const { fine } = soft;
    for (const [t, f] of [[soft.a, soft.fa], [soft.b, soft.fb]] as const) {
      g.bindTexture(g.TEXTURE_2D, t);
      g.texImage2D(g.TEXTURE_2D, 0, fine ? g.RGBA16F : g.RGBA8, sw, sh, 0, g.RGBA, fine ? g.HALF_FLOAT : g.UNSIGNED_BYTE, null);
      g.bindFramebuffer(g.FRAMEBUFFER, f);
      g.framebufferTexture2D(g.FRAMEBUFFER, g.COLOR_ATTACHMENT0, g.TEXTURE_2D, t, 0);
    }
    soft.w = sw;
    soft.h = sh;
  }
  g.activeTexture(g.TEXTURE0);
  g.bindTexture(g.TEXTURE_2D, soft.of);
  g.pixelStorei(g.UNPACK_FLIP_Y_WEBGL, true);
  g.pixelStorei(g.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
  g.texImage2D(g.TEXTURE_2D, 0, g.RGBA, g.RGBA, g.UNSIGNED_BYTE, drawn);
  g.useProgram(soften.program);
  g.uniform1i(soften.u.I, 0);
  g.uniform1f(soften.u.N, (depth * w) / W);
  g.uniform2f(soften.u.E, 1 / sw, 1 / sh);
  g.viewport(0, 0, sw, sh);
  for (const [from, into, dx, dy] of [[soft.of, soft.fa, 1 / w, 0], [soft.a, soft.fb, 0, 1 / h]] as const) {
    g.bindFramebuffer(g.FRAMEBUFFER, into);
    g.bindTexture(g.TEXTURE_2D, from);
    g.uniform2f(soften.u.V, dx, dy);
    g.drawArrays(g.TRIANGLES, 0, 3);
  }
  g.bindFramebuffer(g.FRAMEBUFFER, null);
  if (canvas.width < w) canvas.width = w;
  if (canvas.height < h) canvas.height = h;
  g.viewport(0, 0, w, h);
  g.clearColor(0, 0, 0, 0);
  g.clear(g.COLOR_BUFFER_BIT);
  g.useProgram(light.program);
  g.activeTexture(g.TEXTURE1);
  g.bindTexture(g.TEXTURE_2D, soft.b);
  g.activeTexture(g.TEXTURE0);
  g.bindTexture(g.TEXTURE_2D, soft.of);
  g.uniform1i(light.u.I, 0);
  g.uniform1i(light.u.H, 1);
  g.uniform2f(light.u.R, W, H);
  g.uniform1f(light.u.S, w / W);
  g.uniform1f(light.u.Z, depth);
  g.uniform1f(light.u.G, day ? 1 : 0);
  g.drawArrays(g.TRIANGLES, 0, 3);
  const pen = to.getContext('2d');
  if (!pen) return false;
  if (to.width !== w) to.width = w;
  if (to.height !== h) to.height = h;
  pen.clearRect(0, 0, w, h);
  pen.drawImage(canvas, 0, canvas.height - h, w, h, 0, 0, w, h);
  return true;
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
