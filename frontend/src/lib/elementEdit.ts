/* Changing one element of a page by pointing at it, without asking the model.
 *
 * The page that runs is shown with each of its tags numbered (data-pnx-e), so a click in it
 * names a place in its source. Edits are made to that source as text: parsing the page and
 * writing it out again would reformat every line, and the diff, the timeline and the model
 * would all see a page they didn't write. The numbers never reach what is saved.
 *
 * What a page's own script draws has no tag here, so it has no number: those parts can still
 * be asked about, only not changed by hand. */

const MARK = / data-pnx-e="\d+"/g;
const VOID = new Set(['area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr']);
/** Their insides are not tags. */
const RAW = new Set(['script', 'style', 'textarea', 'title', 'noscript', 'iframe', 'xmp']);
const SKIP = new Set(['html', 'head', 'meta', 'link', 'base', 'script', 'style', 'title', 'noscript', 'template']);
const TOKEN = /<!--[\s\S]*?(?:-->|$)|<!\[CDATA\[[\s\S]*?(?:\]\]>|$)|<![^>]*>|<(\/?)([a-zA-Z][\w:-]*)((?:[^>"']|"[^"]*"|'[^']*')*)>/g;

export type Place = {
  tag: string;
  /** The opening tag: where it starts and ends. */
  start: number;
  opened: number;
  /** Where its closing tag starts and ends, or null when it was never closed. */
  inner: number | null;
  end: number | null;
  parent: Place | null;
};

/** Every element in the source, in order. */
function places(html: string): Place[] {
  const out: Place[] = [];
  const open: Place[] = [];
  TOKEN.lastIndex = 0;
  for (let m = TOKEN.exec(html); m; m = TOKEN.exec(html)) {
    const tag = m[2]?.toLowerCase();
    if (!tag) continue;
    if (m[1]) {
      // Closes the nearest one of its name; anything left open inside it has no certain end.
      let k = open.length - 1;
      while (k >= 0 && open[k]!.tag !== tag) k--;
      if (k < 0) continue;
      open[k]!.inner = m.index;
      open[k]!.end = m.index + m[0].length;
      open.length = k;
      continue;
    }
    const one: Place = { tag, start: m.index, opened: m.index + m[0].length, inner: null, end: null, parent: open[open.length - 1] ?? null };
    out.push(one);
    if (VOID.has(tag) || /\/\s*$/.test(m[3] ?? '')) {
      one.end = one.opened;
      continue;
    }
    if (RAW.has(tag)) {
      const close = new RegExp(`</${tag}\\s*>`, 'ig');
      close.lastIndex = one.opened;
      const c = close.exec(html);
      if (!c) break;
      one.inner = c.index;
      one.end = c.index + c[0].length;
      TOKEN.lastIndex = one.end;
      continue;
    }
    open.push(one);
  }
  return out;
}

/** The page with its visible tags numbered, for showing. */
export function numberElements(html: string): string {
  let out = '';
  let at = 0;
  let n = 0;
  for (const p of places(html)) {
    if (SKIP.has(p.tag) || html.startsWith(' data-pnx-e=', p.start + 1 + p.tag.length)) continue;
    const cut = p.start + 1 + p.tag.length;
    out += `${html.slice(at, cut)} data-pnx-e="${n++}"`;
    at = cut;
  }
  return out + html.slice(at);
}

export const unnumbered = (html: string) => html.replace(MARK, '');

function find(html: string, e: number): Place | null {
  const at = html.indexOf(` data-pnx-e="${e}"`);
  return at < 0 ? null : places(html).find((p) => p.start < at && at < p.opened) ?? null;
}

const escapeText = (t: string) => t.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const unescape = (t: string) =>
  t.replace(/&(?:#(\d+)|#x([\da-f]+)|(amp|lt|gt|quot|apos|nbsp));/gi, (_, d, h, n) =>
    d ? String.fromCodePoint(Number(d)) : h ? String.fromCodePoint(parseInt(h, 16)) : ({ amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ' } as Record<string, string>)[n.toLowerCase()]!);

export type Can = { text: string | null; move: [boolean, boolean]; remove: boolean; copy: boolean };

/** What can be done to it here: its words if it holds only words, and whether it can go up, down or away. */
export function canDo(html: string, e: number): Can | null {
  const all = places(html);
  const at = html.indexOf(` data-pnx-e="${e}"`);
  const p = at < 0 ? null : all.find((x) => x.start < at && at < x.opened);
  if (!p) return null;
  const inside = p.inner === null ? null : html.slice(p.opened, p.inner);
  const words = inside !== null && !/[<]/.test(inside) && p.tag !== 'svg' ? unescape(inside).trim() : null;
  const near = all.filter((x) => x.parent === p.parent && !SKIP.has(x.tag));
  const i = near.indexOf(p);
  const whole = p.end !== null && p.tag !== 'body';
  return {
    text: words || null,
    move: [whole && i > 0 && near[i - 1]!.end !== null, whole && i < near.length - 1 && near[i + 1]!.end !== null],
    remove: whole,
    copy: whole,
  };
}

export type ElementChange =
  | { text: string }
  /** CSS properties to set on it; null puts one back as the page had it. */
  | { style: Record<string, string | null> }
  | { remove: true }
  | { move: 1 | -1 }
  | { copy: true };

/** style="a:b;c:d" with some of it changed. Semicolons inside url() or quotes don't split. */
function restyled(css: string, change: Record<string, string | null>): string {
  const rules = (css.match(/(?:[^;"'(]|"[^"]*"|'[^']*'|\([^)]*\))+/g) ?? []).map((r) => r.trim()).filter(Boolean);
  const kept = rules.filter((r) => !(r.slice(0, r.indexOf(':')).trim().toLowerCase() in change));
  for (const [k, v] of Object.entries(change)) if (v !== null) kept.push(`${k}: ${v.replace(/["<>;]/g, '')}`);
  return kept.join('; ');
}

/** The source with one element changed, or the same source when that can't be done surely. */
export function editElement(html: string, e: number, change: ElementChange): string {
  const p = find(html, e);
  if (!p) return html;
  if ('text' in change) {
    if (p.inner === null) return html;
    const was = html.slice(p.opened, p.inner);
    // The space around the words is the page's layout, not part of them.
    const [lead = '', tail = ''] = [/^\s*/.exec(was)?.[0], /\s*$/.exec(was)?.[0]];
    return html.slice(0, p.opened) + lead + escapeText(change.text) + (was.trim() ? tail : '') + html.slice(p.inner);
  }
  if ('style' in change) {
    const open = html.slice(p.start, p.opened);
    const had = /(\sstyle\s*=\s*)(?:"([^"]*)"|'([^']*)')/i.exec(open);
    const css = restyled(had ? unescape(had[2] ?? had[3] ?? '') : '', change.style).replace(/"/g, '&quot;');
    const next = had
      ? open.slice(0, had.index) + (css ? ` style="${css}"` : '') + open.slice(had.index + had[0].length)
      : css
        ? open.replace(/\s*(\/?)>$/, (_, slash) => ` style="${css}"${slash ? ' /' : ''}>`)
        : open;
    return html.slice(0, p.start) + next + html.slice(p.opened);
  }
  if (p.end === null) return html;
  if ('remove' in change) {
    // With the line it was on, when it had one to itself.
    const before = /\n[ \t]*$/.exec(html.slice(0, p.start));
    const after = /^[ \t]*(?=\r?\n|$)/.exec(html.slice(p.end));
    const [a, b] = before && after ? [before.index, p.end + after[0].length] : [p.start, p.end];
    return html.slice(0, a) + html.slice(b);
  }
  if ('copy' in change) {
    const most = Math.max(-1, ...[...html.matchAll(/ data-pnx-e="(\d+)"/g)].map((m) => Number(m[1])));
    let n = most + 1;
    const gap = /(?:\r?\n[ \t]*)?$/.exec(html.slice(0, p.start))?.[0] ?? '';
    // Two parts of a page can't share an id: the copy goes without.
    const twin = html.slice(p.start, p.end).replace(MARK, () => ` data-pnx-e="${n++}"`).replace(/(<[a-zA-Z][^>]*?)\sid\s*=\s*(?:"[^"]*"|'[^']*')/g, '$1');
    return html.slice(0, p.end) + gap + twin + html.slice(p.end);
  }
  const all = places(html).filter((x) => !SKIP.has(x.tag));
  const me = all.find((x) => x.start === p.start)!;
  const near = all.filter((x) => (x.parent?.start ?? -1) === (me.parent?.start ?? -1));
  const other = near[near.indexOf(me) + change.move];
  if (!other || other.end === null) return html;
  const [a, b] = me.start < other.start ? [me, other] : [other, me];
  return html.slice(0, a.start) + html.slice(b.start, b.end!) + html.slice(a.end!, b.start) + html.slice(a.start, a.end!) + html.slice(b.end!);
}
