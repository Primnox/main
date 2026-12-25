/* Where the circles go round "You" (Circles.tsx), and who or what they are. Only sums, so that what has to be true at every
 * size can be tried at every size (tests/memory-circles.test.tsx): no circle on another, on its words or over the edge,
 * and none too small to press. The width is given; the height is what comes out, so a narrow window has a taller one. */
import { COLOURS } from '../desk/colours';
import type { Ball } from '../liquid/shapes';

export type Kind<T> = {
  /** Which one it is: two people can have one name. */
  key: string;
  label: string;
  /** What it is to you, where that is known: "sister". */
  link?: string;
  count: number;
  rows: T[];
  /** Those too small for a circle of their own, together in this one. */
  parts?: Kind<T>[];
};
export const OTHER = 'Others';
export const YOU = 'you';
type About = { category: string; about?: { id: string; name: string; link: string }[] };

/** What is known, by who or what it is about, the most first; what is only about you is in the middle. A memory about two
 *  of them is with both. One that was never filed goes by the older sorting, which knew work, projects and you. */
export function kindsOf<T extends About>(rows: readonly T[]): { you: Kind<T>; rest: Kind<T>[] } {
  const you: Kind<T> = { key: YOU, label: 'You', count: 0, rows: [] };
  const all = new Map<string, Kind<T>>();
  const add = (key: string, label: string, link: string, row: T) => {
    if (!all.has(key)) all.set(key, { key, label, link: link || undefined, count: 0, rows: [] });
    all.get(key)!.rows.push(row);
  };
  for (const r of rows) {
    const them = (r.about ?? []).filter((a) => a.name.trim());
    if (them.length) for (const a of them) add(a.id, a.name.trim(), a.link.trim(), r);
    else if (r.category === 'work' || r.category === 'project') add(r.category, r.category === 'work' ? 'Work' : 'Projects', '', r);
    else you.rows.push(r);
  }
  for (const k of [you, ...all.values()]) k.count = k.rows.length;
  // Two called Sam: which one is which is what they are to you.
  const named = [...all.values()];
  const label = (k: Kind<T>) => (k.link && named.some((o) => o !== k && o.label.toLowerCase() === k.label.toLowerCase()) ? `${k.label}, ${k.link.replace(/^my\s+/i, '')}` : k.label);
  const rest = named.map((k) => ({ ...k, label: label(k) })).sort((a, b) => b.count - a.count || (a.label < b.label ? -1 : 1));
  return { you, rest };
}

/** As many as there is room for, in the order they were in before (`was`), so that forgetting something doesn't send
 *  them all to other places. The rest are one circle, last. */
export function inOrder<T>(kinds: Kind<T>[], room: number, was: readonly string[] = []): Kind<T>[] {
  const place = (k: Kind<T>) => { const i = was.indexOf(k.key); return i < 0 ? was.length : i; };
  const all = [...kinds].sort((a, b) => place(a) - place(b));
  if (all.length <= room) return all;
  const parts = all.slice(room - 1);
  const rows = [...new Set(parts.flatMap((k) => k.rows))]; // one about two of them is one thing
  return [...all.slice(0, room - 1), { key: 'others', label: OTHER, count: rows.length, rows, parts }];
}

/** How many circles a width has room for. */
export const roomFor = (w: number) => (w < 340 ? 6 : w < 480 ? 7 : 8);

/** A colour for each, of the five: by its name, so Food is the colour it was yesterday, and never the same one next to
 *  it. `you` is what the middle is, taken last. */
export function coloursOf(labels: readonly string[], you?: string): string[] {
  const n = labels.length;
  const out: (number | null)[] = labels.map(() => null);
  const hash = (s: string) => [...s.toLowerCase()].reduce((a, c) => (a * 31 + c.codePointAt(0)!) % 9973, 7) % COLOURS.length;
  const mine = COLOURS.findIndex((c) => c.toLowerCase() === you?.toLowerCase());
  for (const i of labels.map((_, k) => k).sort((a, b) => (labels[a] < labels[b] ? -1 : 1))) {
    const beside = n > 1 ? [out[(i + 1) % n], out[(i + n - 1) % n]] : [];
    const cost = (c: number) => (beside.includes(c) ? 1000 : 0) + out.filter((o) => o === c).length * 100 + (c === mine ? 50 : 0) + ((c - hash(labels[i]) + COLOURS.length) % COLOURS.length);
    out[i] = COLOURS.map((_, c) => c).reduce((a, b) => (cost(b) < cost(a) ? b : a));
  }
  return out.map((c) => COLOURS[c ?? 0]);
}

/* ── Words in a circle ─────────────────────────────────────────────────────────── */
const SMALLEST = 14;
const LARGEST = 27;
/** About how wide it is set bold, as a share of its size. Letters outside Latin are taken as square. */
const width = (s: string) => [...s].reduce((n, c) => n + (c.codePointAt(0)! > 0x10ff ? 1.04 : /[mwMW@—]/.test(c) ? 0.9 : /[A-Z\u0900-\u0dff]/.test(c) ? 0.7 : /[ijltfr.,'’ ]/.test(c) ? 0.38 : 0.59), 0);
/** On one line, or on two when it has two words and is wide. */
const linesOf = (label: string) => {
  const one = width(label);
  const at = [...label.matchAll(/\s+/g)].map((m) => m.index);
  if (one <= 4.2 || !at.length) return { wide: one, lines: 1 };
  return { wide: Math.min(...at.map((i) => Math.max(width(label.slice(0, i)), width(label.slice(i).trim())))), lines: 2 };
};
const GAP_IN = 5;
/** A name longer than this ends in dots: one word of thirty letters made every circle as large as itself. */
const LONGEST = 7.4;
/** How large a circle has to be for its name at this size, and how many there are under it. */
const holds = (label: string, size: number, scale: number) => {
  const { wide: all, lines } = linesOf(label);
  const wide = Math.min(LONGEST, all);
  return Math.hypot((wide * size) / 2, ((lines * 1.12 * size + 1.25 * SMALLEST * scale) / 2) * 0.86) + GAP_IN;
};

export type Around = {
  w: number; h: number;
  you: Ball;
  /** In the order they were given. `size` is how large its name is set. */
  balls: (Ball & { size: number })[];
};

/** Room between two circles, from a circle to the edge, and between one and "You" (the neck needs some to be seen). */
const APART = 9;
const EDGE = 6;
const REACH = 26;
/** 44 to press is the least; the words need more. */
const LEAST = 27;

/** They get smaller, all of them, until what they make is no taller than this. A narrow window scrolls anyway. */
const tallest = (w: number) => (w < 480 ? w * 1.2 : Math.min(w * 1.02, 560));

export function around(kinds: readonly { label: string; count: number }[], width_: number, scale = 1): Around {
  const w = Math.max(200, Math.round(width_));
  // On its own it is the picture.
  if (!kinds.length) { const r = Math.round(Math.min(120, w * 0.26)); return { w, h: r * 2 + 40, you: { x: w / 2, y: r + 20, r }, balls: [] }; }
  const you = Math.round(Math.min(52, Math.max(29, w * 0.088)) * Math.min(1.15, scale));
  const cap = Math.min(112, w * 0.178, (w - EDGE * 2) / 2 - you - 4);
  // The smallest holds the longest name: one with less in it, but a longer name, would be larger than one with more.
  const least = Math.min(cap * 0.92, Math.max(LEAST, ...kinds.map((k) => holds(k.label, SMALLEST * scale, scale))));
  let made = place(kinds, w, scale, you, least, cap);
  for (let c = cap * 0.95; c > least && made.h > tallest(w); c *= 0.95) made = place(kinds, w, scale, you, least, c);
  return made;
}

function place(kinds: readonly { label: string; count: number }[], w: number, scale: number, you: number, least: number, cap: number): Around {
  const most = Math.max(1, ...kinds.map((k) => k.count));
  const n = kinds.length;
  // By area, so twice as much looks twice as large. One of four hundred would be a dot, so it stops short of that.
  const part = (count: number) => (n < 2 ? 1 : Math.max(0, (Math.sqrt(count / most) - 0.12) / 0.88));
  const r = kinds.map((k) => Math.round(least + (cap - least) * part(k.count)));

  // Each its share of the way round, the largest at the top; with only two, one on each side.
  const share = r.map((v) => v + APART + 14);
  const all = share.reduce((a, b) => a + b, 0);
  let turn = n === 1 ? -0.9 : n === 2 ? -Math.PI * 0.86 : -Math.PI / 2;
  const reach = Math.min(64, Math.max(REACH, w * 0.09));
  const at = r.map((v, i) => {
    if (i) turn += ((share[i - 1] + share[i]) / 2 / all) * Math.PI * 2;
    // Not all on one ring: every other one a little further out.
    const d = you + reach + v + (n > 3 && i % 2 ? 10 : 0);
    return { x: Math.cos(turn) * d, y: Math.sin(turn) * d, r: v };
  });
  const half = w / 2;
  const inside = (b: Ball) => { const far = Math.max(0, half - EDGE - b.r); b.x = Math.min(far, Math.max(-far, b.x)); };
  const off = (b: Ball, by: number) => {
    const d = Math.hypot(b.x, b.y) || 1;
    const less = you + b.r + by - d;
    if (less > 0) { b.x += (b.x / d) * less; b.y += ((b.y || 0.01) / d) * less; }
  };
  for (let round = 0; round < 260; round++) {
    for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) {
      const [a, b] = [at[i], at[j]];
      const [dx, dy] = [b.x - a.x, b.y - a.y];
      const d = Math.hypot(dx, dy) || 1;
      const less = a.r + b.r + APART + 1 - d;
      if (less <= 0) continue;
      // Between two walls only up and down is left, so it is always pushed a little that way.
      const [ux, uy] = [dx / d, dy / d + (dy >= 0 ? 0.12 : -0.12)];
      a.x -= (ux * less) / 2; a.y -= (uy * less) / 2;
      b.x += (ux * less) / 2; b.y += (uy * less) / 2;
    }
    for (const b of at) { inside(b); off(b, REACH); inside(b); }
  }
  // What the pushing left touching goes up or down until it is clear: there is always room that way.
  const set: Ball[] = [{ x: 0, y: 0, r: you }];
  for (const b of [...at].sort((p, q) => Math.hypot(p.x, p.y) - Math.hypot(q.x, q.y))) {
    const way = b.y < 0 ? -1 : 1;
    for (let k = 0; k < 4000 && set.some((o) => Math.hypot(o.x - b.x, o.y - b.y) < o.r + b.r + APART); k++) b.y += way * 2;
    set.push(b);
  }
  const [left, right] = [Math.min(...set.map((b) => b.x - b.r)), Math.max(...set.map((b) => b.x + b.r))];
  const [top, bottom] = [Math.min(...set.map((b) => b.y - b.r)), Math.max(...set.map((b) => b.y + b.r))];
  const [ox, oy] = [half - (left + right) / 2, EDGE + 4 - top];
  return {
    w,
    h: Math.ceil(bottom - top + (EDGE + 4) * 2),
    you: { x: ox, y: oy, r: you },
    balls: at.map((b, i) => {
      let size = LARGEST * scale;
      while (size > SMALLEST * scale && holds(kinds[i].label, size, scale) > b.r) size -= 0.5;
      return { x: b.x + ox, y: b.y + oy, r: b.r, size: Math.max(SMALLEST * scale, size) };
    }),
  };
}
