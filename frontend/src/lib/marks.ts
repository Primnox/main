/* Passages you marked in replies.
 *
 * A mark is where it is, never what it says: from one place to another in a reply of a certain
 * length. The words stay where they were, in the chat, and nothing here copies them out of it. A
 * finished reply never changes, so the length is all it takes to know it is still that text; when it
 * isn't (a drawing not loaded yet, a reply shown another way) the mark waits and is not drawn, rather
 * than drawn over the wrong words. Kept in this browser. */
import { useSyncExternalStore } from 'react';

export type Mark = { at: number; size: number; of: number };
type All = Readonly<Record<string, readonly Mark[]>>;

const KEY = 'primnox.marks';
/** Replies with marks in them. The oldest are let go first. */
const MOST = 400;
let all: All | null = null;
const listeners = new Set<() => void>();

const whole = (n: unknown): n is number => typeof n === 'number' && Number.isInteger(n) && n >= 0;
const sound = (m: unknown): m is Mark => {
  const x = m as Mark;
  return !!x && whole(x.at) && whole(x.size) && x.size > 0 && whole(x.of) && x.at + x.size <= x.of;
};

function load(): All {
  if (all) return all;
  try {
    const got: unknown = JSON.parse(localStorage.getItem(KEY) ?? '{}');
    all = got && typeof got === 'object' && !Array.isArray(got)
      ? Object.fromEntries(Object.entries(got).map(([id, list]) => [id, Array.isArray(list) ? list.filter(sound) : []] as const).filter(([, list]) => list.length))
      : {};
  } catch {
    all = {};
  }
  return all;
}

function put(turnId: string, list: readonly Mark[]) {
  const rest = Object.entries(load()).filter(([id]) => id !== turnId);
  all = Object.fromEntries([...rest, ...(list.length ? [[turnId, list] as const] : [])].slice(-MOST));
  try {
    localStorage.setItem(KEY, JSON.stringify(all));
  } catch {
    /* marked until the app is closed */
  }
  listeners.forEach((f) => f());
}

export const marksOf = (turnId: string): readonly Mark[] => load()[turnId] ?? [];
export const useMarks = (): All =>
  useSyncExternalStore((f) => {
    listeners.add(f);
    return () => void listeners.delete(f);
  }, load);

/** Mark a passage. One that touches or runs over another becomes one with it. */
export function addMark(turnId: string, m: Mark): Mark {
  let one = m;
  const rest: Mark[] = [];
  for (const x of [...marksOf(turnId)].sort((a, b) => a.at - b.at)) {
    if (x.of !== m.of) continue; // from when the reply was shown another way: never drawn again
    if (x.at <= one.at + one.size && one.at <= x.at + x.size) {
      const at = Math.min(x.at, one.at);
      one = { at, size: Math.max(x.at + x.size, one.at + one.size) - at, of: m.of };
    } else rest.push(x);
  }
  put(turnId, [...rest, one].sort((a, b) => a.at - b.at));
  return one;
}
export const removeMark = (turnId: string, m: Mark): void => put(turnId, marksOf(turnId).filter((x) => x.at !== m.at || x.size !== m.size));
/** The mark at a place in a reply, if there is one. */
export const markAt = (turnId: string, place: number, of: number): Mark | undefined => marksOf(turnId).find((m) => m.of === of && place >= m.at && place < m.at + m.size);

/** For tests: read what is stored again. */
export const forgetMarks = () => {
  all = null;
};

/* ── Places in a reply ─────────────────────────────────────────────────────── */

/* Not what comes and goes with use: a button that turns to "Copied", a diagram that is still being
   drawn. Counting those, a mark was lost each time one of them changed. */
const SKIP = 'button,svg,style,script,textarea,input,[data-find-skip],[aria-live]';

function texts(reply: Element): Text[] {
  const out: Text[] = [];
  const walk = reply.ownerDocument.createTreeWalker(reply, NodeFilter.SHOW_TEXT);
  for (let n = walk.nextNode(); n; n = walk.nextNode()) if (!(n.parentElement?.closest(SKIP) && reply.contains(n.parentElement.closest(SKIP)))) out.push(n as Text);
  return out;
}

export const lengthOf = (reply: Element): number => texts(reply).reduce((n, t) => n + t.data.length, 0);

/** A selection as a place, without the spaces at its ends. Null when there is nothing in it. */
export function placeOfRange(reply: Element, range: Range): Mark | null {
  let count = 0;
  let from = -1;
  let to = -1;
  let words = '';
  for (const t of texts(reply)) {
    if (range.intersectsNode(t)) {
      const a = t === range.startContainer ? range.startOffset : 0;
      const b = t === range.endContainer ? range.endOffset : t.data.length;
      if (b > a) {
        if (from < 0) from = count + a;
        to = count + b;
        words += t.data.slice(a, b);
      }
    }
    count += t.data.length;
  }
  if (from < 0 || !words.trim()) return null;
  from += words.length - words.trimStart().length;
  to -= words.length - words.trimEnd().length;
  return { at: from, size: to - from, of: count };
}

/** Where a caret stands in a reply. */
export function placeOfPoint(reply: Element, caret: Range): { at: number; of: number } | null {
  let count = 0;
  let at = -1;
  for (const t of texts(reply)) {
    if (t === caret.startContainer) at = count + caret.startOffset;
    count += t.data.length;
  }
  return at < 0 ? null : { at, of: count };
}

const PIECE = 'p,li,pre,h1,h2,h3,h4,h5,h6,td,th,blockquote,div';
/** The words at a place, as they are read: two cells of a table, or two paragraphs, don't run into one word. Null when the
 *  reply isn't the text the mark was made in. */
export function wordsAt(reply: Element, m: Mark): string | null {
  const all = texts(reply);
  if (all.reduce((n, t) => n + t.data.length, 0) !== m.of) return null;
  let count = 0;
  let words = '';
  let before: Element | null = null;
  for (const t of all) {
    const from = Math.max(0, m.at - count);
    const to = Math.min(t.data.length, m.at + m.size - count);
    if (to > from) {
      const piece = t.parentElement?.closest(PIECE) ?? null;
      if (before && piece !== before) words += ' ';
      words += t.data.slice(from, to);
      before = piece;
    }
    count += t.data.length;
  }
  return words.replace(/\s+/g, ' ').trim() || null;
}

/** A place as a range to draw, or null when the reply isn't the text it was made in. */
export function rangeOfPlace(reply: Element, m: Mark): Range | null {
  const all = texts(reply);
  if (all.reduce((n, t) => n + t.data.length, 0) !== m.of) return null;
  const range = reply.ownerDocument.createRange();
  let count = 0;
  let begun = false;
  for (const t of all) {
    const next = count + t.data.length;
    if (!begun && m.at < next) {
      range.setStart(t, m.at - count);
      begun = true;
    }
    if (begun && m.at + m.size <= next) {
      range.setEnd(t, m.at + m.size - count);
      return range;
    }
    count = next;
  }
  return null;
}
