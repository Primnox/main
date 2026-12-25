/* The thread that what is left to do hangs on: where it runs, how a drop falls down it, and the pool at its foot. Only
 * sums and drawing, for a Painted (app/liquid): the words, the checkboxes and the buttons are HTML beside it. */
import { COLOURS, INK } from '../desk/colours';
import { ball, towards } from '../liquid/shapes';
import { wayOf } from '../../lib/textDir';
import type { Todo } from '../../lib/crs';

/** What is done is teal everywhere in the app. By day a little deeper: as it was, a ring of it was hard to see on white. */
export const liquidOf = (day: boolean) => (day ? towards(COLOURS[0], INK, 0.13) : COLOURS[0]);

export type Bead = { id: number; state: Todo['state'] };
export type Hung = Bead & { y: number; r: number };
/** A drop on its way, and since when (performance.now()). `down`: from its bead to the pool; `up`: back again;
 *  `next`: only to the next bead, where there is no pool. */
export type Run = { id: number; way: 'down' | 'up' | 'next'; born: number; /** How long it is on its way, in ms. */ time: number };

/* A bead fills, and then lets go. */
export const FILL = 170;
export const SETTLE = 900;
/** How long a drop takes for so many pixels: longer for a long way, and never long. */
export const fallTime = (px: number) => Math.min(820, 300 + Math.abs(px) * 0.75);
/** Since it fell in, or since it left, in seconds: what stirs the pool. Less than nothing before that. */
export const since = (r: Run, now: number) => (now - r.born - (r.way === 'up' ? 0 : FILL + r.time)) / 1000;
/** When everything a run starts has come to rest, whatever the way. */
export const LAST = FILL + 820 + SETTLE;

const ease = (t: number) => t * t * (3 - 2 * t);
const part = (t: number) => Math.max(0, Math.min(1, t));

/** How far the pool climbs the thread, in pixels. */
const CLIMBS = 24;
/** How far from a bead's middle the thread is as thin as it gets, in radii. */
const FLARE = 1.75;
/** Where the thread is at a height: a little to one side and back between two beads, and straight for as long as it is
 *  wide from either of them (flare()): bending there, it left them with corners. */
export function lean(y: number, knots: readonly { y: number; id: number; r?: number }[]): number {
  let i = 0;
  while (i < knots.length - 1 && knots[i + 1].y <= y) i += 1;
  const [a, b] = [knots[i], knots[i + 1]];
  if (!a || !b || y <= a.y) return 0;
  const from = a.y + (a.r ?? 0) * FLARE;
  const d = b.y - (b.r ?? 0) * FLARE - from;
  const u = (y - from) / d;
  if (d < 24 || u <= 0 || u >= 1) return 0;
  return Math.min(9, d * 0.15) * (a.id % 2 ? 1 : -1) * Math.sin(u * Math.PI * 2) * Math.sin(u * Math.PI);
}

/** Where a drop is, how far its bead has filled, and whether it has landed. */
export function whereIs(run: Run, from: number, to: number, now: number): { y: number; fill: number; on: boolean; landed: number } {
  const age = now - run.born;
  const wait = run.way === 'up' ? 0 : FILL;
  const t = part((age - wait) / run.time);
  // It falls: slow to let go, and quick at the end. Going up it is let in gently.
  const k = run.way === 'up' ? 1 - (1 - t) ** 2.2 : t ** 1.7;
  return { y: from + (to - from) * k, fill: part(age / FILL), on: age >= wait && t < 1, landed: Math.max(0, age - wait - run.time) };
}

export type Look = { colour: string; /** Poured shades its own beads; Liquid is given its light afterwards. */ shade: boolean };

/** Beads and the thread through them, `top` pixels down from where they were measured. */
export function drawThread(pen: CanvasRenderingContext2D, at: { x: number; top: number; h: number; hung: readonly Hung[]; end: number; pool: number | null; runs: readonly Run[]; now: number; still: boolean }, look: Look) {
  const { x, top, h, hung, end, pool, runs, now, still } = at;
  const seen = (y: number, by = 60) => y > top - by && y < top + h + by;
  // Straight again where the pool climbs to meet it, or it came in beside the tip. With the pool over a long list, not yet.
  const meets = pool === null ? end : Math.min(end, pool - CLIMBS);
  const foot = meets > (hung[hung.length - 1]?.y ?? 0) ? meets : end;
  const knots = [...hung.map((b) => ({ y: b.y, id: b.id, r: b.r })), { y: foot, id: 0, r: 0 }];
  const first = knots[0].y;
  const wide = 7;
  const [y0, y1] = [Math.max(first, top - 20), Math.min(end, top + h + 20)];
  if (y1 > y0) {
    pen.strokeStyle = look.colour;
    pen.lineWidth = wide;
    pen.lineCap = pen.lineJoin = 'round';
    pen.beginPath();
    // Only what is seen is drawn: two hundred things are nine thousand pixels of thread.
    const mine = knots.filter((k, i) => seen(k.y) || (knots[i + 1]?.y ?? k.y) > top - 60 && k.y < top + h + 60);
    for (let y = y0; y <= y1; y += 3) pen.lineTo(x + lean(y, mine), y - top);
    pen.lineTo(x + lean(y1, mine), y1 - top);
    pen.stroke();
  }
  const going = new Map(runs.map((r) => [r.id, r]));
  for (const [i, b] of hung.entries()) {
    if (!seen(b.y)) continue;
    const y = b.y - top;
    const run = going.get(b.id);
    const to = run?.way === 'next' ? hung.slice(i + 1).find((n) => n.state === 'open')?.y : pool ?? undefined;
    const it = run && !still ? whereIs(run, run.way === 'up' ? to ?? end : b.y, run.way === 'up' ? b.y : to ?? b.y, now) : null;
    let r = b.r;
    let full = b.state === 'done' ? 1 : 0;
    if (it && run?.way === 'down') {
      full = it.fill;
      // It has let go: only a knot is left where it hung, until its words have gone too.
      if (it.fill >= 1) r = Math.max(wide * 0.75, b.r * (1 - part((now - run.born - FILL) / 160)));
    } else if (it && run?.way === 'up') r = b.r * Math.max(0.3, part(it.landed / 200));
    else if (it && run?.way === 'next') full = it.fill;
    // What isn't needed any more has nothing to fill: it closes.
    else if (b.state === 'dropped') r = b.r * 0.62;
    flare(pen, x, y, r, i > 0, i < hung.length - 1 || end > b.y + 4, wide, look.colour);
    bead(pen, x, y, r, full, look);
  }
  if (still) return;
  for (const run of runs) {
    const i = hung.findIndex((b) => b.id === run.id);
    if (i < 0) continue;
    const next = run.way === 'next' ? hung.slice(i + 1).find((n) => n.state === 'open')?.y : pool;
    if (next == null) continue;
    const up = run.way === 'up';
    const it = whereIs(run, up ? next : hung[i].y, up ? hung[i].y : next, now);
    if (!it.on || !seen(it.y)) continue;
    const r = Math.min(12, hung[i].r * 0.95);
    drop(pen, x + lean(it.y, knots), it.y - top, r, up ? -1 : 1, look);
  }
}

/** A bead: a ring while it is open, closing as it fills. */
function bead(pen: CanvasRenderingContext2D, x: number, y: number, r: number, full: number, look: Look) {
  const hole = Math.max(0, (r - Math.max(4.5, r * 0.34)) * (1 - ease(full)));
  shaded(pen, x, y, r, look);
  if (hole < 0.6) return;
  pen.save();
  pen.globalCompositeOperation = 'destination-out';
  ball(pen, { x, y, r: hole }, '#000000');
  pen.restore();
}

function shaded(pen: CanvasRenderingContext2D, x: number, y: number, r: number, look: Look) {
  if (!look.shade || r < 6) return ball(pen, { x, y, r }, look.colour);
  const fill = pen.createRadialGradient(x - r * 0.35, y - r * 0.4, r * 0.1, x, y, r * 1.05);
  fill.addColorStop(0, towards(look.colour, '#ffffff', 0.55));
  fill.addColorStop(0.55, look.colour);
  fill.addColorStop(1, towards(look.colour, INK, 0.16));
  pen.fillStyle = fill;
  pen.beginPath();
  pen.arc(x, y, r, 0, Math.PI * 2);
  pen.fill();
}

/** The thread is wide where it leaves a bead, as liquid is. */
function flare(pen: CanvasRenderingContext2D, x: number, y: number, r: number, above: boolean, below: boolean, wide: number, colour: string) {
  if (r < 6) return;
  pen.fillStyle = colour;
  for (const s of [above && -1, below && 1]) {
    if (!s) continue;
    const [far, side] = [y + s * r * FLARE, r * 0.72];
    pen.beginPath();
    pen.moveTo(x - side, y + s * r * 0.66);
    pen.quadraticCurveTo(x - wide * 0.5, y + s * r * 1.05, x - wide * 0.45, far);
    pen.lineTo(x + wide * 0.45, far);
    pen.quadraticCurveTo(x + wide * 0.5, y + s * r * 1.05, x + side, y + s * r * 0.66);
    pen.closePath();
    pen.fill();
  }
}

/** A drop running along the thread: round in front, drawn out behind. */
function drop(pen: CanvasRenderingContext2D, x: number, y: number, r: number, s: 1 | -1, look: Look) {
  pen.fillStyle = look.colour;
  pen.beginPath();
  pen.moveTo(x - r * 0.96, y - s * r * 0.24);
  pen.quadraticCurveTo(x - r * 0.4, y - s * r * 1.5, x, y - s * r * 2.6);
  pen.quadraticCurveTo(x + r * 0.4, y - s * r * 1.5, x + r * 0.96, y - s * r * 0.24);
  pen.closePath();
  pen.fill();
  shaded(pen, x, y, r, look);
}

/* ── The pool ─────────────────────────────────────────────────────────────── */
/** How high it stands for so many done, 0 to 1: each one shows, the first ones most. */
export const fullness = (done: number) => 1 - Math.exp(-Math.max(0, done) / 6);

/** `level`: how far down from the top its surface is. `stir`: seconds since something fell in, for each that did. */
export function drawPool(pen: CanvasRenderingContext2D, at: { w: number; h: number; x: number; level: number; thread: boolean; stir: readonly number[] }, look: Look) {
  const { w, h, x, level, thread, stir } = at;
  const R = Math.min(24, w / 4);
  const surface = (px: number) => {
    const far = Math.abs(px - x);
    let y = level + Math.sin(px / 61 + 0.8) * 2.6 + Math.sin(px / 27 + 2.1) * 1.1;
    // Where the thread comes in, the pool climbs it a little.
    if (thread) y -= CLIMBS * Math.exp(-Math.max(0, far - 3) / 9);
    for (const s of stir) {
      const reached = s * 430;
      if (far < reached) y += 9 * Math.exp(-s * 3.4 - far / 260) * Math.sin(s * 17 - far / 17);
    }
    // Its two ends are round, as the edge of anything poured is.
    const edge = Math.min(px, w - px);
    return edge < R ? y + R * 0.9 * (1 - Math.sqrt(1 - (1 - edge / R) ** 2)) : y;
  };
  pen.fillStyle = look.colour;
  pen.beginPath();
  pen.moveTo(0, h - R);
  for (let px = 0; px <= w; px += 3) pen.lineTo(px, surface(px));
  pen.lineTo(w, surface(w));
  pen.lineTo(w, h - R);
  pen.quadraticCurveTo(w, h, w - R, h);
  pen.lineTo(R, h);
  pen.quadraticCurveTo(0, h, 0, h - R);
  pen.closePath();
  pen.fill();
}

/* ── What it may say ──────────────────────────────────────────────────────── */
/** The most the service sends of what is done or dropped (backend todos/service.py, settled()). */
const SENT = 50;
/** How many were done since the week began, on Sunday as in the app's calendar. The service sends the last fifty only:
 *  where the fiftieth is from this week too, there may be more. */
export function doneThisWeek(settled: readonly Todo[], now = new Date()): { n: number; more: boolean } {
  const from = new Date(now.getFullYear(), now.getMonth(), now.getDate() - now.getDay()).getTime();
  return { n: settled.filter((t) => t.state === 'done' && t.changed_at >= from).length, more: settled.length >= SENT && settled.every((t) => t.changed_at >= from) };
}
export const weekSaid = ({ n, more }: { n: number; more: boolean }) => (n ? `${more ? 'At least ' : ''}${n} done this week` : null);

/** The thread is on the side the words begin: on the right for a list that is mostly in Arabic, Hebrew or Urdu. */
export const sideOf = (texts: readonly string[]): 'ltr' | 'rtl' => (texts.filter((t) => wayOf(t) === 'rtl').length * 2 > texts.length ? 'rtl' : 'ltr');

/** A thing named in a sentence: three hundred letters of it are not a name. */
export const short = (text: string) => (text.length > 64 ? `${[...text].slice(0, 60).join('').trimEnd()}…` : text);
