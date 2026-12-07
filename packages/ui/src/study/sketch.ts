/* Freehand sketches on the frontend: the same gate as the backend's
 * study/sketch.py, applied again to whatever a frame carries.
 *
 * A sketch is the model's own drawing: pen strokes as SVG path data (only
 * M L Q C Z, absolute or relative) in a 0..100 box, and a few handwritten
 * words. The backend already cleans it; this runs the same rules on the
 * object it is given, so a lesson stored by an older build, or one edited by
 * hand, can never put anything but those commands on the page. Nothing here
 * produces markup: strokes become `d` strings of letters and numbers, words
 * are text nodes.
 *
 * Whiteboard strokes are given the seeded wobble of strokes.ts, so a replay or
 * a rewind draws exactly the same picture.
 */
import { rng, seedFrom } from './strokes';
import type { StudySketch, StudySketchWord, StudyStyle } from './types';

export const SKETCH_BOX = 100;
export const MAX_STROKES = 40;
export const MAX_POINTS = 60;
export const MAX_STROKE_CHARS = 700;
export const MAX_TOTAL_CHARS = 6000;
export const MAX_WORDS = 8;
export const MAX_WORD_CHARS = 24;
const MAX_NUMBER_CHARS = 12;

const ARITY: Record<string, number> = { M: 2, L: 2, Q: 4, C: 6, Z: 0 };
const TOKEN = /\s*(?:([MLQCZmlqcz])|(-?(?:\d+\.?\d*|\.\d+)))\s*,?\s*/y;
const clamp = (n: number) => Math.min(Math.max(n, 0), SKETCH_BOX);
const fmt = (n: number) => {
  const s = n.toFixed(1);
  return s.endsWith('.0') ? s.slice(0, -2) : s;
};

type Segment = { cmd: string; pts: [number, number][] };

/* The stroke as absolute segments with every point clamped, or null. */
function parseStroke(raw: unknown): Segment[] | null {
  if (typeof raw !== 'string' || !raw.trim() || raw.length > MAX_STROKE_CHARS) return null;
  const tokens: (string | number)[] = [];
  TOKEN.lastIndex = 0;
  let pos = 0;
  while (pos < raw.length) {
    TOKEN.lastIndex = pos;
    const m = TOKEN.exec(raw);
    if (!m || m[0].length === 0) return null;
    if (m[1]) tokens.push(m[1]);
    else {
      if (m[2].length > MAX_NUMBER_CHARS) return null;
      const n = Number(m[2]);
      if (!Number.isFinite(n)) return null;
      tokens.push(n);
    }
    pos = TOKEN.lastIndex;
  }
  const out: Segment[] = [];
  let cx = 0, cy = 0, sx = 0, sy = 0, points = 0, i = 0;
  let cmd = '';
  let started = false;
  while (i < tokens.length) {
    const tok = tokens[i];
    if (typeof tok === 'string') {
      cmd = tok;
      i += 1;
      if (cmd.toUpperCase() === 'Z') {
        if (!started) return null;
        out.push({ cmd: 'Z', pts: [] });
        cx = sx; cy = sy;
        continue;
      }
    } else if (!cmd || cmd.toUpperCase() === 'Z') {
      return null;
    } else if (cmd === 'M') cmd = 'L';
    else if (cmd === 'm') cmd = 'l';
    const up = cmd.toUpperCase();
    const need = ARITY[up];
    if (!started && up !== 'M') return null;
    const args = tokens.slice(i, i + need);
    if (args.length < need || args.some((a) => typeof a !== 'number')) return null;
    i += need;
    const rel = cmd !== up;
    const pts: [number, number][] = [];
    for (let j = 0; j < need; j += 2) {
      let x = args[j] as number;
      let y = args[j + 1] as number;
      if (rel) { x += cx; y += cy; }
      pts.push([clamp(x), clamp(y)]);
    }
    points += pts.length;
    if (points > MAX_POINTS) return null;
    out.push({ cmd: up, pts });
    [cx, cy] = pts[pts.length - 1];
    if (up === 'M') { sx = cx; sy = cy; started = true; }
  }
  return started && out.length >= 2 ? out : null;
}

const write = (segs: Segment[]) =>
  segs.map((s) => (s.cmd === 'Z' ? 'Z' : `${s.cmd} ${s.pts.map(([x, y]) => `${fmt(x)} ${fmt(y)}`).join(' ')}`)).join(' ');

/* Canonical absolute path data for a stroke, or null when it isn't usable. */
export function cleanStroke(raw: unknown): string | null {
  const segs = parseStroke(raw);
  return segs ? write(segs) : null;
}

/* Control characters, invisible and bidi-override characters out, spaces
   collapsed, cut at the limit. */
export function cleanText(raw: unknown, limit: number): string {
  if (typeof raw !== 'string') return '';
  const text = raw.normalize('NFC').replace(/[\p{Cc}\p{Cf}\p{Cs}\p{Co}\p{Cn}\p{Zl}\p{Zp}]/gu, (c) => (/\s/u.test(c) ? ' ' : ''));
  return [...text.split(/\s+/u).filter(Boolean).join(' ')].slice(0, limit).join('');
}

const num = (v: unknown, fallback: number) =>
  typeof v === 'number' && Number.isFinite(v) ? clamp(v) : fallback;

function cleanWord(raw: unknown): StudySketchWord | null {
  if (!raw || typeof raw !== 'object') return null;
  const w = raw as Record<string, unknown>;
  const text = cleanText(w.text, MAX_WORD_CHARS);
  if (!text) return null;
  const size = w.size === 'small' || w.size === 'big' ? w.size : 'normal';
  return { text, x: num(w.x, 50), y: num(w.y, 50), size };
}

export interface CleanSketch { strokes: Segment[][]; words: StudySketchWord[]; }

/* Everything of a sketch that may be drawn. Total: anything wrong is left out. */
export function cleanSketch(raw: unknown): CleanSketch {
  const out: CleanSketch = { strokes: [], words: [] };
  if (!raw || typeof raw !== 'object') return out;
  const sk = raw as Partial<StudySketch>;
  const strokes = Array.isArray(sk.strokes) ? sk.strokes : [];
  let total = 0;
  for (const s of strokes.slice(0, MAX_STROKES * 3)) {
    if (out.strokes.length >= MAX_STROKES) break;
    if (typeof s === 'string') {
      total += s.length;
      if (total > MAX_TOTAL_CHARS) break;
    }
    const segs = parseStroke(s);
    if (segs) out.strokes.push(segs);
  }
  const words = Array.isArray(sk.words) ? sk.words : [];
  for (const w of words.slice(0, MAX_WORDS * 3)) {
    if (out.words.length >= MAX_WORDS) break;
    const word = cleanWord(w);
    if (word) out.words.push(word);
  }
  return out;
}

/* Rough pen length, in box units: the control polygon. Only used for timing. */
export function strokeLength(segs: Segment[]): number {
  let len = 0;
  let px = 0, py = 0, sx = 0, sy = 0;
  for (const { cmd, pts } of segs) {
    if (cmd === 'Z') { len += Math.hypot(sx - px, sy - py); px = sx; py = sy; continue; }
    for (const [x, y] of pts) {
      if (cmd !== 'M') len += Math.hypot(x - px, y - py);
      px = x; py = y;
    }
    if (cmd === 'M') { sx = px; sy = py; }
  }
  return len;
}

const WOBBLE = 0.7;     // box units: about a pixel on a medium sketch
const r1 = (n: number) => Math.round(n * 10) / 10;

/* The `d` of a stroke. Clean is exact; whiteboard moves every point a little,
   from a generator seeded by the sketch and stroke, so it is the same each time. */
export function strokePath(segs: Segment[], style: StudyStyle, seed: number): string {
  if (style === 'clean') return write(segs);
  const rand = rng(seed);
  const j = () => (rand() - 0.5) * 2 * WOBBLE;
  return segs
    .map(({ cmd, pts }) => (cmd === 'Z'
      ? 'Z'
      : `${cmd} ${pts.map(([x, y]) => `${r1(clamp(x + j()))} ${r1(clamp(y + j()))}`).join(' ')}`))
    .join(' ');
}

export interface PlannedStroke { d: string; length: number; delayMs: number; durationMs: number; }

const STROKE_MS_PER_UNIT = 14;
const STROKE_MIN_MS = 220;
const STROKE_MAX_MS = 800;
const PAUSE_MS = 70;
const MAX_DRAW_MS = 7000;

/* Strokes in order, each starting when the one before ends, squeezed so the
   whole drawing fits in `budgetMs` (never more than seven seconds). */
export function planStrokes(id: string, sketch: CleanSketch, style: StudyStyle, budgetMs = MAX_DRAW_MS): {
  strokes: PlannedStroke[]; endMs: number;
} {
  const lengths = sketch.strokes.map(strokeLength);
  const raw = lengths.map((l) => Math.min(Math.max(l * STROKE_MS_PER_UNIT, STROKE_MIN_MS), STROKE_MAX_MS));
  const natural = raw.reduce((a, b) => a + b, 0) + PAUSE_MS * Math.max(raw.length - 1, 0);
  const k = Math.min(1, Math.min(budgetMs, MAX_DRAW_MS) / Math.max(natural, 1));
  let at = 0;
  const strokes = sketch.strokes.map((segs, i) => {
    const durationMs = Math.max(Math.round(raw[i] * k), 25);
    const planned = {
      d: strokePath(segs, style, seedFrom(`${id}:sketch:${i}`)),
      length: lengths[i], delayMs: Math.round(at), durationMs,
    };
    at += durationMs + PAUSE_MS * k;
    return planned;
  });
  return { strokes, endMs: Math.round(at) };
}
