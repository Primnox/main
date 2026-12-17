/* Things placed on a page: what a whiteboard, a deck of slides and a design are all made of.
 * This says what the things are, where they sit and what they look like as a picture;
 * app/workspace/CanvasEditor.tsx is where they are moved about.
 *
 * Kept as JSON with a thing to a line, so the history shows which one changed and the model can
 * change one without writing the rest. What a model leaves out (an id, a size) is filled in. */
export type Kind = 'note' | 'text' | 'rect' | 'ellipse' | 'diamond' | 'tri' | 'frame' | 'pen' | 'line' | 'stamp' | 'image';
export type Item = {
  id: string; k: Kind;
  /** A line goes from x,y by w,h, which may be less than nothing. */
  x: number; y: number; w: number; h: number;
  /** Turned, in degrees. */
  r?: number;
  t?: string;
  /** What it is filled with, and its line: a colour, a name in COLOURS, or a word the theme answers for. */
  c?: string; s?: string; sw?: number; dash?: 1;
  ink?: string; fs?: number; b?: 1; i?: 1; u?: 1; a?: 'l' | 'c' | 'r'; v?: 't' | 'm' | 'b'; font?: 'sans' | 'serif' | 'mono' | 'hand';
  /** Corners. */
  rd?: number;
  /** See-through, 0 to 1. */
  o?: number;
  /** A pen's path: pairs, each in thousandths of its width and height. */
  pts?: number[];
  from?: string; to?: string; bend?: 1;
  /** Arrowheads: at its end unless it says otherwise. */
  ar?: 0 | 1 | 2;
  src?: string; fit?: 'cover' | 'contain';
  /** Words as wide as they are, until someone gives them a width. */
  auto?: 1;
  g?: string; lock?: 1; name?: string; hide?: 1;
};
export type Page = { id: string; name: string; items: Item[]; bg?: string; notes?: string };
export type Theme = { name: string; bg: string; ink: string; soft: string; accent: string; accent2: string; font: 'sans' | 'serif' | 'mono' };
export type CanvasFile = { v: 1; pages: Page[]; size?: [number, number]; theme?: string };
export type Box = { x: number; y: number; w: number; h: number };

export const COLOURS: Record<string, string> = {
  yellow: '#ffe066', orange: '#ffb570', red: '#ff9a9a', pink: '#f9a8d4', purple: '#c4b5fd', blue: '#93c5fd', teal: '#7ee0d2', green: '#86d992', grey: '#cbd0da', white: '#ffffff', black: '#1b1b20',
};
export const THEMES: Theme[] = [
  { name: 'Paper', bg: '#ffffff', ink: '#17171c', soft: '#6b6f7b', accent: '#5b62d6', accent2: '#e4e6fb', font: 'sans' },
  { name: 'Night', bg: '#0c0c10', ink: '#f4f4f7', soft: '#a0a3b0', accent: '#8e95e1', accent2: '#1d1f33', font: 'sans' },
  { name: 'Sand', bg: '#f7f1e6', ink: '#2c241b', soft: '#7d705f', accent: '#b4552d', accent2: '#ecdcc4', font: 'serif' },
  { name: 'Forest', bg: '#10251c', ink: '#eef6ee', soft: '#9db8a6', accent: '#7fd18b', accent2: '#1c3a2c', font: 'sans' },
  { name: 'Ocean', bg: '#eef6fb', ink: '#10283a', soft: '#587386', accent: '#1177b8', accent2: '#cfe6f5', font: 'sans' },
  { name: 'Ink', bg: '#fafafa', ink: '#111111', soft: '#777777', accent: '#111111', accent2: '#e9e9e9', font: 'mono' },
];
export const themeOf = (f: CanvasFile) => THEMES.find((t) => t.name.toLowerCase() === (f.theme ?? '').toLowerCase()) ?? THEMES[0]!;
/** A colour as the browser takes it. On a board, which has no theme, `ink` is whatever the app writes in. */
export function paint(c: string | undefined, theme: Theme | null, or = 'none'): string {
  if (!c || c === 'none') return c ? 'none' : or;
  if (theme && c in theme && c !== 'name' && c !== 'font') return theme[c as 'ink'];
  if (c === 'ink') return 'currentColor';
  if (c === 'accent') return '#8e95e1';
  if (c === 'soft') return '#8a8f9c';
  return COLOURS[c] ?? (/^#[0-9a-f]{3,8}$|^(rgb|hsl)a?\([\d\s.,%/]+\)$/i.test(c) ? c : or);
}
/** Ink that can be read on a fill. */
export function inkOn(fill: string, or: string): string {
  const m = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(fill);
  if (!m) return or;
  const [r, g, b] = m.slice(1).map((x) => parseInt(x, 16)) as [number, number, number];
  return 0.299 * r + 0.587 * g + 0.114 * b > 140 ? '#1b1b20' : '#ffffff';
}
export const FONTS = {
  sans: '"Segoe UI Variable Display","Segoe UI",system-ui,-apple-system,Roboto,sans-serif', serif: 'Georgia,"Iowan Old Style","Times New Roman",serif',
  mono: '"Cascadia Code",Consolas,ui-monospace,Menlo,monospace', hand: '"Segoe Print","Bradley Hand","Comic Sans MS",cursive',
};

let n = 0;
export const newId = () => `${Date.now().toString(36).slice(-4)}${(n++ % 1296).toString(36)}${Math.random().toString(36).slice(2, 5)}`;

// ── words ───────────────────────────────────────────────────────────────────
let pen: CanvasRenderingContext2D | null | undefined;
function wide(t: string, fs: number, bold: boolean, font: string): number {
  if (pen === undefined) {
    try {
      pen = typeof document === 'undefined' || /jsdom/i.test(navigator.userAgent) ? null : document.createElement('canvas').getContext('2d');
    } catch {
      pen = null;
    }
  }
  if (!pen) return t.length * fs * (bold ? 0.56 : 0.52);
  pen.font = `${bold ? 600 : 400} ${fs}px ${font}`;
  return pen.measureText(t).width;
}
/** Words broken into the lines they take in a width. */
export function wrap(t: string, w: number, fs: number, bold = false, font = FONTS.sans): string[] {
  const out: string[] = [];
  for (const para of t.split('\n')) {
    let line = '';
    for (const word of para.split(/(?<=\s)/)) {
      if (line && wide((line + word).trimEnd(), fs, bold, font) > w) {
        out.push(line.trimEnd());
        line = '';
      }
      let rest = word;
      // One word longer than the line is cut, as the page does.
      while (rest.length > 1 && wide(rest.trimEnd(), fs, bold, font) > w) {
        let k = rest.length - 1;
        while (k > 1 && wide(rest.slice(0, k), fs, bold, font) > w) k--;
        out.push(line + rest.slice(0, k));
        line = '';
        rest = rest.slice(k);
      }
      line += rest;
    }
    out.push(line.trimEnd());
  }
  return out;
}
export const LEAD = 1.3;
/** How big a thing's words are. A note's shrink until they fit on it. */
export function sizeOf(it: Item): number {
  if (it.fs) return it.fs;
  if (it.k === 'text') return 20;
  if (it.k === 'frame') return 16;
  if (it.k !== 'note') return 16;
  const [w, h] = [it.w - 24, it.h - 24];
  for (const fs of [24, 20, 17, 14, 12, 10]) {
    const lines = wrap(it.t ?? '', w, fs);
    if (lines.length * fs * LEAD <= h && !(it.t ?? '').split(/\s/).some((x) => wide(x, fs, false, FONTS.sans) > w)) return fs;
  }
  return 10;
}
export function textBox(it: Pick<Item, 't' | 'fs' | 'b' | 'font' | 'w' | 'auto'>): { w: number; h: number } {
  const fs = it.fs ?? 20;
  const font = FONTS[it.font ?? 'sans'];
  const lines = it.auto ? (it.t ?? '').split('\n') : wrap(it.t ?? '', it.w, fs, !!it.b, font);
  return { w: it.auto ? Math.ceil(Math.max(fs, ...lines.map((l) => wide(l, fs, !!it.b, font))) + 2) : it.w, h: Math.ceil(Math.max(1, lines.length) * fs * LEAD) };
}

// ── reading and writing ─────────────────────────────────────────────────────
const KINDS: Record<string, Kind> = { note: 'note', sticky: 'note', text: 'text', rect: 'rect', box: 'rect', shape: 'rect', ellipse: 'ellipse', circle: 'ellipse', diamond: 'diamond', tri: 'tri', triangle: 'tri', frame: 'frame', artboard: 'frame', pen: 'pen', line: 'line', arrow: 'line', connector: 'line', stamp: 'stamp', emoji: 'stamp', image: 'image', picture: 'image' };
const SIZES: Record<Kind, [number, number]> = { note: [160, 160], text: [200, 26], rect: [160, 100], ellipse: [140, 140], diamond: [150, 120], tri: [140, 120], frame: [360, 480], pen: [100, 100], line: [160, 0], stamp: [44, 44], image: [320, 220] };
const num = (v: unknown, or: number) => (typeof v === 'number' && Number.isFinite(v) ? v : or);
const neat = (v: number) => Math.round(v * 10) / 10;
/** Only a picture held in the file: one fetched from somewhere would tell them it was opened. */
export const safePicture = (src: unknown) => (typeof src === 'string' && /^data:image\/(png|jpe?g|gif|webp);base64,[A-Za-z0-9+/=\s]+$/i.test(src) ? src : undefined);

function readItem(raw: unknown): Item | null {
  if (!raw || typeof raw !== 'object') return null;
  const x = raw as Record<string, unknown>;
  const k = KINDS[String(x.k ?? x.kind ?? x.type ?? '').toLowerCase()];
  if (!k) return null;
  const it = { ...x, k, id: String(x.id ?? newId()), x: num(x.x, 0), y: num(x.y, 0) } as Item & Record<string, unknown>;
  delete it.kind;
  delete it.type;
  it.w = k === 'line' ? num(x.w, 160) : Math.max(1, num(x.w, SIZES[k][0]));
  it.h = k === 'line' ? num(x.h, 0) : Math.max(1, num(x.h, SIZES[k][1]));
  if (it.t !== undefined) it.t = String(it.t);
  // These are written into a picture as they are: only ever a number.
  for (const n of ['r', 'sw', 'fs', 'rd', 'o', 'ar'] as const) if (it[n] !== undefined && typeof it[n] !== 'number') delete it[n];
  if (k === 'text') {
    if (x.w === undefined) it.auto = 1;
    if (x.w === undefined || x.h === undefined) Object.assign(it, textBox(it));
  }
  if (k === 'image') it.src = safePicture(x.src);
  if (k === 'pen') {
    if (!Array.isArray(x.pts) || x.pts.length < 2 || !x.pts.every((p) => typeof p === 'number')) return null;
  }
  return it;
}
export function readCanvas(text: string): CanvasFile {
  const raw = JSON.parse(text || '{}') as Record<string, unknown>;
  const list = Array.isArray(raw.pages) && raw.pages.length ? raw.pages : Array.isArray(raw.slides) && raw.slides.length ? raw.slides : [{ items: raw.items ?? [] }];
  const size = Array.isArray(raw.size) && raw.size.length === 2 && raw.size.every((v) => num(v, 0) > 50) ? (raw.size as [number, number]) : undefined;
  return {
    v: 1,
    ...(size ? { size } : {}),
    ...(typeof raw.theme === 'string' ? { theme: raw.theme } : {}),
    pages: list.map((p: Record<string, unknown>, i) => {
      const seen = new Set<string>();
      const items = (Array.isArray(p?.items) ? p.items : []).map(readItem).filter((x): x is Item => !!x);
      for (const it of items) {
        if (seen.has(it.id)) it.id = newId();
        seen.add(it.id);
      }
      return { id: String(p?.id ?? newId()), name: String(p?.name ?? `Page ${i + 1}`), items, ...(typeof p?.bg === 'string' ? { bg: p.bg } : {}), ...(p?.notes ? { notes: String(p.notes) } : {}) };
    }),
  };
}
export function writeCanvas(f: CanvasFile): string {
  const line = (it: Item) => JSON.stringify({ ...it, x: neat(it.x), y: neat(it.y), w: neat(it.w), h: neat(it.h), ...(it.r ? { r: neat(it.r) } : { r: undefined }) });
  const { pages, ...rest } = f;
  return `${JSON.stringify(rest).slice(0, -1)},"pages":[\n${pages.map((p) => {
    const { items, ...more } = p;
    return `${JSON.stringify(more).slice(0, -1)},"items":[\n${items.map(line).join(',\n')}\n]}`;
  }).join(',\n')}\n]}\n`;
}
export const blankCanvas = (more: Partial<CanvasFile> = {}) => writeCanvas({ v: 1, pages: [{ id: newId(), name: 'Page 1', items: [] }], ...more });

// ── where things are ────────────────────────────────────────────────────────
const turn = (x: number, y: number, deg: number) => {
  const a = (deg * Math.PI) / 180;
  return [x * Math.cos(a) - y * Math.sin(a), x * Math.sin(a) + y * Math.cos(a)] as const;
};
/** The upright box a thing takes up, however it is turned. */
export function boxOf(it: Item): Box {
  if (it.k === 'line') return { x: Math.min(it.x, it.x + it.w), y: Math.min(it.y, it.y + it.h), w: Math.abs(it.w), h: Math.abs(it.h) };
  if (!it.r) return { x: it.x, y: it.y, w: it.w, h: it.h };
  const [cx, cy] = [it.x + it.w / 2, it.y + it.h / 2];
  const c = [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([a, b]) => turn((a! * it.w) / 2, (b! * it.h) / 2, it.r!));
  const [xs, ys] = [c.map((p) => p[0]), c.map((p) => p[1])];
  const [x, y] = [Math.min(...xs), Math.min(...ys)];
  return { x: cx + x, y: cy + y, w: Math.max(...xs) - x, h: Math.max(...ys) - y };
}
export function around(boxes: Box[]): Box | null {
  if (!boxes.length) return null;
  const x = Math.min(...boxes.map((b) => b.x));
  const y = Math.min(...boxes.map((b) => b.y));
  return { x, y, w: Math.max(...boxes.map((b) => b.x + b.w)) - x, h: Math.max(...boxes.map((b) => b.y + b.h)) - y };
}
export const touches = (a: Box, b: Box) => a.x <= b.x + b.w && a.x + a.w >= b.x && a.y <= b.y + b.h && a.y + a.h >= b.y;
export const holds = (a: Box, b: Box) => b.x >= a.x - 1 && b.y >= a.y - 1 && b.x + b.w <= a.x + a.w + 1 && b.y + b.h <= a.y + a.h + 1;

type P = [number, number];
/** Where a line from a thing's middle to somewhere leaves it. */
function edgeOf(it: Item, to: P): P {
  const [cx, cy] = [it.x + it.w / 2, it.y + it.h / 2];
  let [dx, dy] = it.r ? turn(to[0] - cx, to[1] - cy, -it.r) : [to[0] - cx, to[1] - cy];
  if (!dx && !dy) return [cx, cy];
  const [a, b] = [it.w / 2 + 4, it.h / 2 + 4];
  const k = it.k === 'ellipse' || it.k === 'stamp' ? 1 / Math.hypot(dx / a, dy / b) : it.k === 'diamond' ? 1 / (Math.abs(dx) / a + Math.abs(dy) / b) : Math.min(a / Math.abs(dx || 1e-9), b / Math.abs(dy || 1e-9));
  [dx, dy] = it.r ? turn(dx * k, dy * k, it.r) : [dx * k, dy * k];
  return [cx + dx, cy + dy];
}
/** A line's ends: on the things it joins, wherever they have been moved to. */
export function lineEnds(it: Item, find: (id: string) => Item | undefined): [P, P] {
  const a = it.from ? find(it.from) : undefined;
  const b = it.to ? find(it.to) : undefined;
  const mid = (x: Item): P => [x.x + x.w / 2, x.y + x.h / 2];
  const p: P = a ? mid(a) : [it.x, it.y];
  const q: P = b ? mid(b) : [it.x + it.w, it.y + it.h];
  if (it.bend) {
    // A bent line leaves by the middle of a side.
    const across = Math.abs(q[0] - p[0]) > Math.abs(q[1] - p[1]);
    const side = (x: Item, o: P): P => (across ? [mid(x)[0] + (Math.sign(o[0] - mid(x)[0]) || 1) * (x.w / 2 + 4), mid(x)[1]] : [mid(x)[0], mid(x)[1] + (Math.sign(o[1] - mid(x)[1]) || 1) * (x.h / 2 + 4)]);
    return [a ? side(a, q) : p, b ? side(b, p) : q];
  }
  return [a ? edgeOf(a, q) : p, b ? edgeOf(b, p) : q];
}
export function linePath([p, q]: [P, P], bend: boolean): string {
  const [dx, dy] = [q[0] - p[0], q[1] - p[1]];
  if (!bend || Math.abs(dx) < 2 || Math.abs(dy) < 2) return `M${neat(p[0])} ${neat(p[1])}L${neat(q[0])} ${neat(q[1])}`;
  const across = Math.abs(dx) > Math.abs(dy);
  const c = Math.min(12, Math.abs(dx) / 2, Math.abs(dy) / 2);
  const [sx, sy] = [Math.sign(dx), Math.sign(dy)];
  if (across) {
    const m = p[0] + dx / 2;
    return `M${neat(p[0])} ${neat(p[1])}H${neat(m - sx * c)}Q${neat(m)} ${neat(p[1])} ${neat(m)} ${neat(p[1] + sy * c)}V${neat(q[1] - sy * c)}Q${neat(m)} ${neat(q[1])} ${neat(m + sx * c)} ${neat(q[1])}H${neat(q[0])}`;
  }
  const m = p[1] + dy / 2;
  return `M${neat(p[0])} ${neat(p[1])}V${neat(m - sy * c)}Q${neat(p[0])} ${neat(m)} ${neat(p[0] + sx * c)} ${neat(m)}H${neat(q[0] - sx * c)}Q${neat(q[0])} ${neat(m)} ${neat(q[0])} ${neat(m + sy * c)}V${neat(q[1])}`;
}
/** An arrowhead at `q`, for a line that arrives from `p` (or, bent, along its last stretch). */
export function head([p, q]: [P, P], bend: boolean, sw: number): string {
  const [dx, dy] = [q[0] - p[0], q[1] - p[1]];
  const straight = !bend || Math.abs(dx) < 2 || Math.abs(dy) < 2;
  const ang = straight ? Math.atan2(dy, dx) : Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? 0 : Math.PI) : dy > 0 ? Math.PI / 2 : -Math.PI / 2;
  const size = 7 + sw * 2;
  const at = (t: number): P => [q[0] - size * Math.cos(ang + t), q[1] - size * Math.sin(ang + t)];
  const [a, b] = [at(0.48), at(-0.48)];
  return `M${neat(a[0])} ${neat(a[1])}L${neat(q[0])} ${neat(q[1])}L${neat(b[0])} ${neat(b[1])}`;
}
/** A pen's points as one smooth line, in a box of w by h. */
export function penPath(pts: number[], w: number, h: number): string {
  const p: P[] = [];
  for (let i = 0; i + 1 < pts.length; i += 2) p.push([(pts[i]! / 1000) * w, (pts[i + 1]! / 1000) * h]);
  if (p.length === 1) return `M${neat(p[0]![0])} ${neat(p[0]![1])}l.1 0`;
  let d = `M${neat(p[0]![0])} ${neat(p[0]![1])}`;
  for (let i = 1; i < p.length - 1; i++) d += `Q${neat(p[i]![0])} ${neat(p[i]![1])} ${neat((p[i]![0] + p[i + 1]![0]) / 2)} ${neat((p[i]![1] + p[i + 1]![1]) / 2)}`;
  const e = p[p.length - 1]!;
  return `${d}L${neat(e[0])} ${neat(e[1])}`;
}
/** What was drawn, as a thing: fewer points where the line is straight. */
export function penItem(raw: P[], s: string, sw: number, o?: number): Item {
  const keep = (a: number, b: number, out: number[]) => {
    let [far, at] = [0, -1];
    const [p, q] = [raw[a]!, raw[b]!];
    const len = Math.hypot(q[0] - p[0], q[1] - p[1]);
    for (let i = a + 1; i < b; i++) {
      const d = len ? Math.abs((q[0] - p[0]) * (p[1] - raw[i]![1]) - (p[0] - raw[i]![0]) * (q[1] - p[1])) / len : Math.hypot(raw[i]![0] - p[0], raw[i]![1] - p[1]);
      if (d > far) [far, at] = [d, i];
    }
    if (far > 0.7) { keep(a, at, out); out.push(at); keep(at, b, out); }
  };
  const mid: number[] = [];
  if (raw.length > 2) keep(0, raw.length - 1, mid);
  const p = [0, ...mid, ...(raw.length > 1 ? [raw.length - 1] : [])].map((i) => raw[i]!);
  const b = around(p.map(([x, y]) => ({ x, y, w: 0, h: 0 })))!;
  const [w, h] = [Math.max(1, b.w), Math.max(1, b.h)];
  return { id: newId(), k: 'pen', x: b.x, y: b.y, w, h, s, sw, ...(o ? { o } : {}), pts: p.flatMap(([x, y]) => [Math.round(((x - b.x) / w) * 1000), Math.round(((y - b.y) / h) * 1000)]) };
}

/** Holding a thing near another's edge or middle, it goes there. `by` is how far it is being moved. */
export function snap(moving: Box, others: Box[], near: number): { dx: number; dy: number; lines: { x?: number; y?: number; a: number; b: number }[] } {
  const marks = (b: Box, axis: 'x' | 'y') => (axis === 'x' ? [b.x, b.x + b.w / 2, b.x + b.w] : [b.y, b.y + b.h / 2, b.y + b.h]);
  const best = (axis: 'x' | 'y') => {
    let found: { d: number; at: number; o: Box } | null = null;
    for (const o of others) for (const m of marks(o, axis)) for (const v of marks(moving, axis)) if (Math.abs(m - v) <= near && (!found || Math.abs(m - v) < Math.abs(found.d))) found = { d: m - v, at: m, o };
    return found as { d: number; at: number; o: Box } | null;
  };
  const [x, y] = [best('x'), best('y')];
  const lines = [];
  if (x) lines.push({ x: x.at, a: Math.min(moving.y, x.o.y), b: Math.max(moving.y + moving.h, x.o.y + x.o.h) });
  if (y) lines.push({ y: y.at, a: Math.min(moving.x, y.o.x), b: Math.max(moving.x + moving.w, y.o.x + y.o.w) });
  return { dx: x?.d ?? 0, dy: y?.d ?? 0, lines };
}

// ── changes ─────────────────────────────────────────────────────────────────
export const withPage = (f: CanvasFile, at: number, go: (p: Page) => Page): CanvasFile => {
  const was = f.pages[at]!;
  const next = go(was);
  return next === was ? f : { ...f, pages: f.pages.map((p, i) => (i === at ? next : p)) };
};
/** Copies of some things, joined to each other as the first ones were. */
export function copies(items: Item[], dx: number, dy: number): Item[] {
  const ids = new Map(items.map((i) => [i.id, newId()]));
  const groups = new Map<string, string>();
  return items.map((i) => {
    const g = i.g && (groups.get(i.g) ?? groups.set(i.g, newId()).get(i.g));
    return { ...i, id: ids.get(i.id)!, x: i.x + dx, y: i.y + dy, ...(g ? { g } : {}), ...(i.from ? { from: ids.get(i.from) ?? i.from } : {}), ...(i.to ? { to: ids.get(i.to) ?? i.to } : {}) };
  });
}
/** Things gone, and the lines that joined them let go where they were. */
export function without(p: Page, ids: Set<string>): Page {
  const find = (id: string) => p.items.find((i) => i.id === id);
  return {
    ...p,
    items: p.items.filter((i) => !ids.has(i.id)).map((i) => {
      if (i.k !== 'line' || (!ids.has(i.from ?? '') && !ids.has(i.to ?? ''))) return i;
      const [a, b] = lineEnds(i, find);
      const { from, to, ...rest } = i;
      return { ...rest, x: a[0], y: a[1], w: b[0] - a[0], h: b[1] - a[1], ...(from && !ids.has(from) ? { from } : {}), ...(to && !ids.has(to) ? { to } : {}) };
    }),
  };
}

// ── as a picture ────────────────────────────────────────────────────────────
const esc = (t: string) => t.replace(/[^\t\n\r -￿]/g, '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const PAD: Partial<Record<Kind, number>> = { note: 12, rect: 10, ellipse: 18, diamond: 26, tri: 22 };
/** The plain outline of a shape in a box of w by h. */
export function shapePath(k: Kind, w: number, h: number): string {
  if (k === 'diamond') return `M${w / 2} 0L${w} ${h / 2}L${w / 2} ${h}L0 ${h / 2}Z`;
  if (k === 'tri') return `M${w / 2} 0L${w} ${h}L0 ${h}Z`;
  return '';
}
export const padOf = (k: Kind) => PAD[k] ?? 0;
/** How it looks when nothing was said about it. */
export function lookOf(it: Item, theme: Theme | null): { fill: string; line: string; sw: number; ink: string; font: string } {
  const shape = ['rect', 'ellipse', 'diamond', 'tri'].includes(it.k);
  const fill = paint(it.c, theme, it.k === 'note' ? COLOURS.yellow : it.k === 'frame' ? (theme ? theme.bg : 'rgba(128,132,148,0.10)') : shape ? (theme ? theme.accent2 : 'rgba(142,149,225,0.16)') : 'none');
  const line = paint(it.s, theme, it.k === 'pen' || it.k === 'line' ? (theme ? theme.ink : 'currentColor') : it.k === 'frame' && !theme ? 'rgba(128,132,148,0.45)' : shape && !theme ? '#8e95e1' : 'none');
  const base = theme ? theme.ink : 'currentColor';
  return { fill, line, sw: it.sw ?? (it.k === 'pen' ? 3 : it.k === 'frame' ? 1 : 2), ink: paint(it.ink, theme, shape || it.k === 'note' ? inkOn(fill, base) : base), font: FONTS[it.font ?? theme?.font ?? 'sans'] };
}

function svgItem(it: Item, theme: Theme | null, find: (id: string) => Item | undefined): string {
  if (it.hide) return '';
  const { fill, line, sw, ink, font } = lookOf(it, theme);
  const dash = it.dash ? ` stroke-dasharray="${sw * 3} ${sw * 2.5}"` : '';
  const see = it.o !== undefined && it.o < 1 ? ` opacity="${it.o}"` : '';
  if (it.k === 'line') {
    const ends = lineEnds(it, find);
    const st = `fill="none" stroke="${line}" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round"`;
    const ar = it.ar ?? 1;
    const mid: P = [(ends[0][0] + ends[1][0]) / 2, (ends[0][1] + ends[1][1]) / 2];
    return `<g${see}><path d="${linePath(ends, !!it.bend)}" ${st}${dash}/>${ar ? `<path d="${head(ends, !!it.bend, sw)}" ${st}/>` : ''}${ar === 2 ? `<path d="${head([ends[1], ends[0]], !!it.bend, sw)}" ${st}/>` : ''}${it.t ? `<text x="${neat(mid[0])}" y="${neat(mid[1] - 6)}" text-anchor="middle" font-family="${esc(font)}" font-size="${it.fs ?? 14}" fill="${ink}">${esc(it.t)}</text>` : ''}</g>`;
  }
  const at = `transform="translate(${neat(it.x)} ${neat(it.y)})${it.r ? ` rotate(${neat(it.r)} ${neat(it.w / 2)} ${neat(it.h / 2)})` : ''}"${see}`;
  if (it.k === 'pen') return `<g ${at}><path d="${penPath(it.pts ?? [], it.w, it.h)}" fill="none" stroke="${line}" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round"/></g>`;
  if (it.k === 'stamp') return `<g ${at}><text x="${it.w / 2}" y="${it.h * 0.82}" text-anchor="middle" font-size="${it.h * 0.82}">${esc(it.t ?? '')}</text></g>`;
  if (it.k === 'image') return it.src ? `<g ${at}><image href="${it.src}" width="${it.w}" height="${it.h}" preserveAspectRatio="xMidYMid ${it.fit === 'contain' ? 'meet' : 'slice'}"/></g>` : `<g ${at}><rect width="${it.w}" height="${it.h}" rx="8" fill="rgba(128,132,148,0.2)"/></g>`;
  const stroke = line === 'none' ? '' : ` stroke="${line}" stroke-width="${sw}"${dash}`;
  const rd = it.rd ?? (it.k === 'frame' ? (theme ? 0 : 12) : it.k === 'rect' ? 8 : it.k === 'note' ? 3 : 0);
  const shape = it.k === 'text' ? '' : it.k === 'ellipse' ? `<ellipse cx="${it.w / 2}" cy="${it.h / 2}" rx="${it.w / 2}" ry="${it.h / 2}" fill="${fill}"${stroke}/>` : shapePath(it.k, it.w, it.h) ? `<path d="${shapePath(it.k, it.w, it.h)}" fill="${fill}" stroke-linejoin="round"${stroke}/>` : `<rect width="${neat(it.w)}" height="${neat(it.h)}" rx="${rd}" fill="${fill}"${stroke}/>`;
  let words = '';
  if (it.t) {
    const fs = sizeOf(it);
    const pad = padOf(it.k);
    const bold = !!it.b || it.k === 'frame';
    const lines = it.k === 'frame' || it.auto ? it.t.split('\n') : wrap(it.t, it.w - pad * 2, fs, bold, font);
    const tall = lines.length * fs * LEAD;
    const a = it.a ?? (it.k === 'text' || it.k === 'note' || it.k === 'frame' ? 'l' : 'c');
    const v = it.v ?? (it.k === 'text' || it.k === 'note' ? 't' : 'm');
    const top = it.k === 'frame' ? -fs * LEAD - 4 : v === 't' ? pad : v === 'b' ? it.h - pad - tall : (it.h - tall) / 2;
    const x = a === 'l' ? pad : a === 'r' ? it.w - pad : it.w / 2;
    words = `<text font-family="${esc(font)}" font-size="${fs}" fill="${it.k === 'frame' && !theme ? 'currentColor' : ink}"${bold ? ' font-weight="600"' : ''}${it.i ? ' font-style="italic"' : ''}${it.u ? ' text-decoration="underline"' : ''} text-anchor="${{ l: 'start', c: 'middle', r: 'end' }[a]}">${lines.map((l, i) => `<tspan x="${neat(x)}" y="${neat(top + (i + 0.8) * fs * LEAD - fs * 0.04)}">${esc(l) || ' '}</tspan>`).join('')}</text>`;
  }
  return `<g ${at}>${shape}${words}</g>`;
}
/** A page as an SVG that stands on its own. `ink` is what a board, which has no colours of its own, is written in. */
export function svgOf(f: CanvasFile, at: number, { ink = '#1b1b20', only, bg }: { ink?: string; only?: Set<string>; bg?: string } = {}): string {
  const p = f.pages[at]!;
  const theme = f.size || f.theme ? themeOf(f) : null;
  const find = (id: string) => p.items.find((i) => i.id === id);
  const items = only ? p.items.filter((i) => only.has(i.id)) : p.items;
  const lined = items.map((i) => {
    if (i.k !== 'line') return i.k === 'frame' && i.t ? { ...boxOf(i), y: boxOf(i).y - 26, h: boxOf(i).h + 26 } : boxOf(i);
    const [a, b] = lineEnds(i, find);
    return { x: Math.min(a[0], b[0]), y: Math.min(a[1], b[1]), w: Math.abs(a[0] - b[0]), h: Math.abs(a[1] - b[1]) };
  });
  const b = f.size && !only ? { x: 0, y: 0, w: f.size[0], h: f.size[1] } : around(lined) ?? { x: 0, y: 0, w: 400, h: 240 };
  const m = f.size && !only ? 0 : only ? 0 : 32;
  const back = bg ?? (f.size ? paint(p.bg, theme, theme!.bg) : undefined);
  const box = [neat(b.x - m), neat(b.y - m), neat(b.w + m * 2), neat(b.h + m * 2)];
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${box.join(' ')}" width="${box[2]}" height="${box[3]}" color="${ink}">${back ? `<rect x="${box[0]}" y="${box[1]}" width="${box[2]}" height="${box[3]}" fill="${back}"/>` : ''}${items.map((i) => svgItem(i, theme, find)).join('')}</svg>`;
}

// ── ready-made boards ───────────────────────────────────────────────────────
const tint = (c: string) => `${COLOURS[c]}33`;
const note = (x: number, y: number, t: string, c: string, id = newId()): Item => ({ id, k: 'note', x, y, w: 140, h: 140, t, c });
const column = (i: number, t: string, c: string, w = 340, h = 560): Item => ({ id: newId(), k: 'frame', x: i * (w + 32), y: 0, w, h, t, c: tint(c), s: `${COLOURS[c]}88` });
export const TEMPLATES: { name: string; hint: string; make: () => Item[] }[] = [
  { name: 'Retro', hint: 'What went well, what to improve, what to do', make: () => [column(0, 'Went well', 'green'), column(1, 'To improve', 'red'), column(2, 'Actions', 'blue'), note(20, 20, 'Demo', 'green'), note(392, 20, 'Long calls', 'yellow')] },
  { name: 'Kanban', hint: 'To do, doing, done', make: () => [column(0, 'To do', 'grey', 220), column(1, 'Doing', 'blue', 220), column(2, 'Done', 'green', 220), ...['First task', 'Second task'].map((t, i): Item => ({ id: newId(), k: 'rect', x: 16, y: 16 + i * 76, w: 188, h: 60, t, c: 'white', s: 'none', rd: 8, a: 'l' }))] },
  {
    name: 'Flowchart', hint: 'Steps joined by arrows',
    make: () => {
      const [a, b, c, d, e] = [newId(), newId(), newId(), newId(), newId()];
      const join = (from: string, to: string, t?: string): Item => ({ id: newId(), k: 'line', x: 0, y: 0, w: 0, h: 0, from, to, bend: 1, ...(t ? { t } : {}) });
      return [
        { id: a, k: 'ellipse', x: 20, y: 0, w: 160, h: 70, t: 'Start' }, { id: b, k: 'rect', x: 10, y: 140, w: 180, h: 80, t: 'Do something' }, { id: c, k: 'diamond', x: 10, y: 290, w: 180, h: 130, t: 'Did it work?' },
        { id: d, k: 'rect', x: 280, y: 315, w: 180, h: 80, t: 'Try again' }, { id: e, k: 'ellipse', x: 20, y: 500, w: 160, h: 70, t: 'Done' }, join(a, b), join(b, c), join(c, e, 'Yes'), join(c, d, 'No'),
      ];
    },
  },
  {
    name: 'Mind map', hint: 'One idea, and what comes from it',
    make: () => {
      const mid = newId();
      const ideas: [string, number, number, string][] = [['Why', -300, -150, 'blue'], ['Who', -320, 90, 'teal'], ['What', 260, -150, 'purple'], ['When', 280, 90, 'orange']];
      const made = ideas.map(([t, x, y, c]): Item => ({ id: newId(), k: 'rect', x, y, w: 150, h: 60, t, c, s: 'none', rd: 30 }));
      return [{ id: mid, k: 'ellipse', x: -100, y: -60, w: 200, h: 120, t: 'Main idea', c: 'yellow', s: 'none', fs: 22, b: 1 }, ...made, ...made.map((m): Item => ({ id: newId(), k: 'line', x: 0, y: 0, w: 0, h: 0, from: mid, to: m.id, ar: 0, s: 'soft' }))];
    },
  },
  {
    name: 'Two by two', hint: 'Sort things by effort and worth',
    make: () => [
      ...[['Quick wins', 0, 0, 'green'], ['Big bets', 1, 0, 'blue'], ['Fill-ins', 0, 1, 'grey'], ['Leave it', 1, 1, 'red']].map(([t, x, y, c]): Item => ({ id: newId(), k: 'rect', x: (x as number) * 316, y: (y as number) * 316, w: 300, h: 300, t: t as string, c: tint(c as string), s: 'none', a: 'l', v: 't', b: 1, ink: 'ink' })),
      { id: newId(), k: 'text', x: 250, y: 636, w: 130, h: 26, t: 'Effort →', auto: 1, ink: 'soft' }, { id: newId(), k: 'text', x: -96, y: 292, w: 90, h: 26, t: 'Worth', auto: 1, ink: 'soft' },
    ],
  },
];
