/* What people say about a file, and changes put forward but not made. Both are kept beside the file
 * (artifact data), never in it: the file reads the same with or without them. */
import { pieces } from './docMarkdown';
import { readSheet } from './sheetDoc';
import { openCanvas } from './slideLayouts';

/** The part of a file a comment is about. */
export type Place =
  | { k: 'words'; quote: string; /** Which one, when the same words are there more than once. */ nth: number }
  | { k: 'cells'; sheet: string; ref: string }
  | { k: 'item'; page: string; id: string };
/** Something chosen in a file: in a word or two for a person, and in full for a model. */
export type Picked = { label: string; what: string; place: Place };
export type Remark = { id: string; place?: Place; label?: string; text: string; at: number; done?: number; replies: { text: string; at: number }[] };
export type Proposal = { base: string; text: string };

const cut = (t: string, n: number) => (t.length > n ? `${t.slice(0, n - 1).trimEnd()}…` : t);
export const brief = (t: string) => cut(t.replace(/\s+/g, ' ').trim(), 60);

export function readRemarks(text: string | undefined): Remark[] {
  try {
    const list = JSON.parse(text || '[]') as Remark[];
    return Array.isArray(list) ? list.filter((r) => r && typeof r.id === 'string' && typeof r.text === 'string').map((r) => ({ ...r, at: Number(r.at) || 0, replies: Array.isArray(r.replies) ? r.replies : [] })) : [];
  } catch {
    return [];
  }
}
export function readProposal(text: string | undefined): Proposal | null {
  try {
    const p = JSON.parse(text || 'null') as Proposal | null;
    return p && typeof p.base === 'string' && typeof p.text === 'string' && p.base !== p.text ? p : null;
  } catch {
    return null;
  }
}

// ── words on a page ────────────────────────────────────────────────────────
const textNodes = (root: Node): Text[] => {
  const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const out: Text[] = [];
  while (walk.nextNode()) out.push(walk.currentNode as Text);
  return out;
};
const times = (all: string, what: string, before: number) => {
  let n = 0;
  for (let i = all.indexOf(what); i >= 0 && i < before; i = all.indexOf(what, i + 1)) n++;
  return n;
};
/** The words chosen on a page, so they can be found again after the page has changed around them. */
export function placeOf(root: Node, r: Range): (Place & { k: 'words' }) | null {
  let all = '';
  let [a, b] = [-1, -1];
  for (const t of textNodes(root)) {
    if (r.intersectsNode(t)) {
      const from = t === r.startContainer ? r.startOffset : 0;
      const to = t === r.endContainer ? r.endOffset : t.data.length;
      if (to > from) {
        if (a < 0) a = all.length + from;
        b = all.length + to;
      }
    }
    all += t.data;
  }
  if (a < 0) return null;
  while (a < b && /\s/.test(all[a]!)) a++;
  while (b > a && /\s/.test(all[b - 1]!)) b--;
  const quote = all.slice(a, Math.min(b, a + 1000));
  return quote ? { k: 'words', quote, nth: times(all, quote, a) } : null;
}
/** Where those words are now, or null when they are gone. */
export function findPlace(root: Node, p: Place & { k: 'words' }): Range | null {
  const nodes = textNodes(root);
  const all = nodes.map((t) => t.data).join('');
  let at = -1;
  for (let i = all.indexOf(p.quote), n = 0; i >= 0; i = all.indexOf(p.quote, i + 1), n++) {
    at = i;
    if (n === p.nth) break;
  }
  if (at < 0 || !p.quote) return null;
  const r = document.createRange();
  let done = 0;
  const end = at + p.quote.length;
  for (const t of nodes) {
    const next = done + t.data.length;
    if (at >= done && at < next) r.setStart(t, at - done);
    if (end > done && end <= next) {
      r.setEnd(t, end - done);
      break;
    }
    done = next;
  }
  return r;
}

// ── changes put forward ────────────────────────────────────────────────────
export type Change = { /** Where it starts, in blocks, before and after. */ from: number; to: number; was: string[]; now: string[]; /** The block above it, for finding the place again. */ above: string | null };

/** The steps from one list to another. */
function steps<T>(a: T[], b: T[]): ('=' | '-' | '+')[] {
  const out: ('=' | '-' | '+')[] = [];
  let s = 0;
  while (s < a.length && s < b.length && a[s] === b[s]) s++;
  let [ea, eb] = [a.length, b.length];
  while (ea > s && eb > s && a[ea - 1] === b[eb - 1]) { ea--; eb--; }
  const [n, m] = [ea - s, eb - s];
  for (let i = 0; i < s; i++) out.push('=');
  if (n * m > 1_000_000) for (let i = 0; i < n + m; i++) out.push(i < n ? '-' : '+');
  else {
    const l = Array.from({ length: n + 1 }, () => new Uint32Array(m + 1));
    for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) l[i]![j] = a[s + i] === b[s + j] ? l[i + 1]![j + 1]! + 1 : Math.max(l[i + 1]![j]!, l[i]![j + 1]!);
    let [i, j] = [0, 0];
    while (i < n || j < m) {
      if (i < n && j < m && a[s + i] === b[s + j]) { out.push('='); i++; j++; }
      else if (j >= m || (i < n && l[i + 1]![j]! >= l[i]![j + 1]!)) { out.push('-'); i++; }
      else { out.push('+'); j++; }
    }
  }
  for (let i = ea; i < a.length; i++) out.push('=');
  return out;
}
/** Word by word, for showing: what stayed, went and came. */
export function wordSteps(a: string, b: string): { k: '=' | '-' | '+'; t: string }[] {
  const split = (t: string) => t.match(/\s+|[\p{L}\p{N}_']+|[^\s\p{L}\p{N}_']/gu) ?? [];
  const [x, y] = [split(a), split(b)];
  let [i, j] = [0, 0];
  const out: { k: '=' | '-' | '+'; t: string }[] = [];
  for (const k of steps(x, y)) {
    const t = k === '+' ? y[j++]! : x[i++]!;
    if (k === '=') j++;
    if (out.length && out[out.length - 1]!.k === k) out[out.length - 1]!.t += t;
    else out.push({ k, t });
  }
  return out;
}

export function changesOf(p: Proposal): Change[] {
  const [a, b] = [pieces(p.base).map((x) => x.src), pieces(p.text).map((x) => x.src)];
  const out: Change[] = [];
  let [i, j] = [0, 0];
  let open: Change | null = null;
  for (const k of steps(a, b)) {
    if (k === '=') { open = null; i++; j++; continue; }
    if (!open) out.push(open = { from: i, to: j, was: [], now: [], above: i ? a[i - 1]! : null });
    if (k === '-') open.was.push(a[i++]!); else open.now.push(b[j++]!);
  }
  // As many out as in is so many blocks reworded, and each can be decided on its own.
  return out.flatMap((c) => (c.was.length > 1 && c.was.length === c.now.length
    ? c.was.map((w, n) => ({ from: c.from + n, to: c.to + n, was: [w], now: [c.now[n]!], above: n ? c.was[n - 1]! : c.above })) : [c]));
}

/** A document with some of its blocks replaced. */
function swap(md: string, at: number, count: number, now: string[]): string {
  const p = pieces(md);
  const text = now.join('\n\n');
  if (count) {
    const [a, b] = [p[at]!.start, p[at + count - 1]!.end];
    if (text) return md.slice(0, a) + text + md.slice(b);
    // A block that goes takes the space after it along, or before it at the end.
    const next = p[at + count];
    return next ? md.slice(0, a) + md.slice(next.start) : md.slice(0, at ? p[at - 1]!.end : a) + md.slice(b);
  }
  if (!p.length) return `${text}\n`;
  return at ? `${md.slice(0, p[at - 1]!.end)}\n\n${text}${md.slice(p[at - 1]!.end)}` : `${md.slice(0, p[0]!.start)}${text}\n\n${md.slice(p[0]!.start)}`;
}
/** A change made in a document that may have moved on. Null when there is no longer a place for it. */
export function withChange(md: string, c: Change): string | null {
  const have = pieces(md).map((x) => x.src);
  const near = (found: number[]) => (found.length ? found.reduce((a, b) => (Math.abs(b - c.from) < Math.abs(a - c.from) ? b : a)) : -1);
  if (c.was.length) {
    const at = near(have.map((_, i) => i).filter((i) => c.was.every((w, n) => have[i + n] === w)));
    return at < 0 ? null : swap(md, at, c.was.length, c.now);
  }
  if (c.above === null) return swap(md, 0, 0, c.now);
  const at = near(have.map((_, i) => i + 1).filter((i) => have[i - 1] === c.above));
  return at < 0 ? null : swap(md, at, 0, c.now);
}
/** Yes: it is in the document now, so there is nothing left to put forward. */
export const agreed = (p: Proposal, c: Change): Proposal => ({ base: swap(p.base, c.from, c.was.length, c.now), text: p.text });
/** No: what is put forward says what the document says. */
export const refused = (p: Proposal, c: Change): Proposal => ({ base: p.base, text: swap(p.text, c.to, c.now.length, c.was) });
/** The same changes on the document as it is now, when every one of them still has a place. */
export function carried(p: Proposal, md: string): Proposal {
  if (p.base === md) return p;
  let text: string | null = md;
  for (const c of changesOf(p).reverse()) {
    text = withChange(text, c);
    if (text === null) return p;
  }
  return { base: md, text };
}

/** Is the thing a comment is about still in the file? */
export function stillThere(kind: string, content: string, p: Place): boolean {
  try {
    if (p.k === 'cells') return kind === 'sheet' && readSheet(content).sheets.some((s) => s.name === p.sheet);
    if (p.k === 'item') return openCanvas(kind, content).pages.some((x) => x.id === p.page && x.items.some((i) => i.id === p.id));
  } catch {
    return true;
  }
  return true;
}
