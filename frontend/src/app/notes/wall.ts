/* How the notes lie on their wall: which is how large, what of each there is room for, and what colour it is. */
import { COLOURS, knownColour, prefer } from '../desk/colours';
import type { Line } from './glimpse';

/** As tiles: five together, the newest largest, then rows of three. The rest are a list under them, so three hundred notes
 *  are three hundred things to press and not three hundred pictures. */
export const MOST = 14;
/** How many are tiles. Not all but one or two: a list of one note under a wall looks like something went wrong. */
export const onWall = (n: number) => (n <= MOST + 3 ? n : MOST);

export type Size = 'big' | 'tall' | 'strip' | 'small';
export function sizeOf(at: number, of: number): Size {
  if (at === 0) return 'big';
  if (at === 1 && of !== 3) return 'tall';
  return at === 2 && of > 4 ? 'strip' : 'small';
}
/** The last row is as wide as the others, with one tile in it or two. In twelfths; the first five have places of their
 *  own (styles/style-notes.css). */
export function spanOf(at: number, of: number): 4 | 6 | 12 | undefined {
  if (at < 5) return undefined;
  const over = (of - 5) % 3;
  return at < of - over ? 4 : over === 1 ? 12 : 6;
}

/* Rows of words, and about how many letters go in one. A guess is enough: a tile grows to what is in it (its row in the
   grid is as tall as its tallest), so nothing is cut in the middle of a letter, and this only says when to stop. */
const ROOM: Record<Size, { rows: number; across: number }> = {
  big: { rows: 9, across: 38 },
  tall: { rows: 6, across: 28 },
  strip: { rows: 1, across: 34 },
  small: { rows: 3, across: 24 },
};
export type Shown = Line & { rows: number };
export function fit(lines: Line[], size: Size): { shown: Shown[]; more: number } {
  const { rows, across } = ROOM[size];
  let left = rows;
  const shown: Shown[] = [];
  for (const l of lines) {
    if (left <= 0) break;
    // A heading at the very foot is a heading of nothing.
    if (l.head && left === 1 && shown.length) break;
    const needs = Math.max(1, Math.ceil(l.text.length / across));
    // One more than the guess: in a narrow window the same words take more rows.
    shown.push({ ...l, rows: Math.min(left, needs + 1) });
    left -= needs;
  }
  return { shown, more: lines.length - shown.length };
}

const own = (id: string) => [...id].reduce((n, c) => Math.imul(n ^ c.charCodeAt(0), 16777619) >>> 0, 2166136261) % COLOURS.length;
/** The colour of a note wherever it is only named. Asking gives it none, as with old chats (desk/colours.ts). */
export const noteColour = (id: string): string => knownColour(id) ?? COLOURS[own(id)];

/** Colours for the tiles. One that has a colour keeps it, whoever is beside it; a new one takes the first of its own that
 *  its nearest neighbours don't wear, and keeps that. */
export function noteColours(ids: string[]): string[] {
  const out: string[] = [];
  ids.forEach((id, i) => {
    const has = knownColour(id);
    if (has) return void out.push(has);
    const worn = new Set<string>();
    for (let step = 1; step < COLOURS.length && worn.size < COLOURS.length - 1; step += 1)
      for (const c of [out[i - step], ids[i + step] && knownColour(ids[i + step])]) if (c && worn.size < COLOURS.length - 1) worn.add(c);
    const first = own(id);
    const pick = COLOURS.map((_, k) => (first + k) % COLOURS.length).find((k) => !worn.has(COLOURS[k])) ?? first;
    prefer(id, pick);
    out.push(COLOURS[pick]);
  });
  return out;
}
