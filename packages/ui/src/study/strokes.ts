/* Stroke geometry for the two lesson styles.
 *
 * Whiteboard strokes wobble like a hand-drawn marker line, but the wobble is
 * seeded from the object's id: the same lesson always draws exactly the same
 * picture, which is what lets a style switch or a replay be tested and lets a
 * learner who rewinds see the same drawing again. Clean strokes are exact.
 */
import type { StudyStyle } from './types';

/* FNV-1a over the string: a small, stable seed from an object id. */
export function seedFrom(text: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < text.length; i++) {
    h ^= text.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  return h >>> 0;
}

/* mulberry32: tiny, fast, good enough for a pen's wobble, and seedable. */
export function rng(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const WOBBLE = 1.8;
const r1 = (n: number) => Math.round(n * 10) / 10;

export function rectPath(x: number, y: number, w: number, h: number, style: StudyStyle, seed: number): string {
  if (style === 'clean') return `M${r1(x)},${r1(y)}h${r1(w)}v${r1(h)}h${r1(-w)}Z`;
  const rand = rng(seed);
  const j = () => (rand() - 0.5) * 2 * WOBBLE;
  const pts = [
    [x + j(), y + j()],
    [x + w + j(), y + j()],
    [x + w + j(), y + h + j()],
    [x + j(), y + h + j()],
  ];
  let d = `M${r1(pts[0][0])},${r1(pts[0][1])}`;
  for (let i = 1; i <= 4; i++) {
    const [ax, ay] = pts[i - 1];
    const [bx, by] = pts[i % 4];
    const mx = (ax + bx) / 2 + j();
    const my = (ay + by) / 2 + j();
    d += ` Q${r1(mx)},${r1(my)} ${r1(bx)},${r1(by)}`;
  }
  // A marker rarely closes exactly where it started: a small overshoot.
  return `${d} l${r1(4 + j())},${r1(j())}`;
}

export function ellipsePath(cx: number, cy: number, rx: number, ry: number, style: StudyStyle, seed: number): string {
  if (style === 'clean') {
    return `M${r1(cx - rx)},${r1(cy)}a${r1(rx)},${r1(ry)} 0 1,0 ${r1(rx * 2)},0a${r1(rx)},${r1(ry)} 0 1,0 ${r1(-rx * 2)},0`;
  }
  const rand = rng(seed);
  const start = rand() * Math.PI * 2;
  const sweep = Math.PI * 2 + 0.35; // goes a little past the start, as a hand does
  const n = 20;
  let d = '';
  for (let i = 0; i <= n; i++) {
    const a = start + (sweep * i) / n;
    const k = 1 + (rand() - 0.5) * 0.06;
    const px = cx + Math.cos(a) * rx * k;
    const py = cy + Math.sin(a) * ry * k;
    d += `${i === 0 ? 'M' : ' L'}${r1(px)},${r1(py)}`;
  }
  return d;
}

export function linePath(x1: number, y1: number, x2: number, y2: number, style: StudyStyle, seed: number): string {
  if (style === 'clean') return `M${r1(x1)},${r1(y1)} L${r1(x2)},${r1(y2)}`;
  const rand = rng(seed);
  const len = Math.hypot(x2 - x1, y2 - y1) || 1;
  const bow = (rand() - 0.5) * Math.min(10, len * 0.06);
  const mx = (x1 + x2) / 2 + (-(y2 - y1) / len) * bow;
  const my = (y1 + y2) / 2 + ((x2 - x1) / len) * bow;
  return `M${r1(x1)},${r1(y1)} Q${r1(mx)},${r1(my)} ${r1(x2)},${r1(y2)}`;
}
