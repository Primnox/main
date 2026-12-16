/* A Word file as the document viewer draws it. The desktop's reader is office_view.document. */
import type { DocBlock, DocCell, DocRun } from '../../app/viewer/DocViewer';
import { Unreadable, all, att, kid, kids, num, pictureAt, rid, yes, type Picture, type Zip } from './zip';

const ALIGN: Record<string, string> = { left: 'left', start: 'left', center: 'center', right: 'right', end: 'right', both: 'justify' };
const MONO = new Set(['consolas', 'courier new', 'cascadia mono', 'cascadia code']);
/** An element's children, with the wrappers that only hold ordinary text opened: content
 *  controls (a whole template can be one), tracked insertions, fields. */
const inside = (el: Element): Element[] =>
  kids(el).flatMap((c) => (c.localName === 'sdt' ? inside(kid(c, 'sdtContent') ?? c) : ['ins', 'smartTag', 'fldSimple', 'customXml', 'moveTo'].includes(c.localName) ? inside(c) : [c]));

type Style = { name: string; color: string | null; num: Element | null };
type Level = { fmt: string; text: string | null; start: number };
type Pic = { image: number; w: number | null; alt: string };
const isPic = (r: DocRun | Pic): r is Pic => 'image' in r;

/** 3 as a list writes it: 3, c, C, iii, III, 03. */
function numeral(n: number, kind: string): string {
  let text = '';
  if (/Letter$/.test(kind)) text = String.fromCharCode(97 + ((n - 1) % 26)).repeat(Math.floor((n - 1) / 26) + 1);
  else if (/Roman$/.test(kind)) {
    let left = n;
    for (const [value, sign] of [[1000, 'm'], [900, 'cm'], [500, 'd'], [400, 'cd'], [100, 'c'], [90, 'xc'], [50, 'l'], [40, 'xl'], [10, 'x'], [9, 'ix'], [5, 'v'], [4, 'iv'], [1, 'i']] as const)
      for (; left >= value; left -= value) text += sign;
  } else return kind === 'decimalZero' ? String(n).padStart(2, '0') : String(n);
  return kind.startsWith('upper') ? text.toUpperCase() : text;
}

export async function wordDoc(zip: Zip, maxBlocks = 2000): Promise<{ preview: { kind: 'document'; blocks: DocBlock[]; images: number; cut?: boolean }; pictures: Picture[] }> {
  const main = 'word/document.xml';
  const root = await zip.xml(main);
  if (!root) throw new Unreadable('It is damaged: the text is missing.');
  const rels = await zip.rels(main);
  const part = (kind: string) => [...rels.values()].find((r) => r.kind === kind)?.to ?? '';
  const pictures: Picture[] = [];
  const colourOf = (rpr: Element | null) => {
    const v = att(kid(rpr, 'color'), 'val');
    return v && /^[0-9a-f]{6}$/i.test(v) ? `#${v.toUpperCase()}` : null;
  };
  const styles = new Map<string, Style>();
  let usual: Style = { name: 'normal', color: null, num: null };
  for (const s of kids(await zip.xml(part('styles')), 'style')) {
    const one = { name: (att(kid(s, 'name'), 'val') ?? '').toLowerCase(), color: colourOf(kid(s, 'rPr')), num: kid(s, 'pPr/numPr') };
    styles.set(att(s, 'styleId') ?? '', one);
    if (att(s, 'type') === 'paragraph' && yes(att(s, 'default'))) usual = one;
  }
  const numbers = await zip.xml(part('numbering'));
  const val = (el: Element, tag: string) => att(kid(el, tag), 'val');
  const kinds = new Map(kids(numbers, 'abstractNum').map((a) => [att(a, 'abstractNumId') ?? '', new Map(kids(a, 'lvl').map((l): [number, Level] => [num(att(l, 'ilvl')), { fmt: val(l, 'numFmt') ?? 'bullet', text: val(l, 'lvlText'), start: num(val(l, 'start'), 1) }]))]));
  const lists = new Map(
    kids(numbers, 'num').map((n) => {
      const which = val(n, 'abstractNumId') ?? '';
      const over = new Map(kids(n, 'lvlOverride').filter((o) => kid(o, 'startOverride')).map((o) => [num(att(o, 'ilvl')), num(val(o, 'startOverride'), 1)]));
      return [att(n, 'numId') ?? '', { which, levels: kinds.get(which) ?? new Map<number, Level>(), over }];
    }),
  );
  // Word counts by list, not by what is next to what: words between two steps don't start it again.
  const count = new Map<string, Map<number, number>>();
  const begun = new Set<string>();
  /** Its number, and how it is written: 3 and "3.", "c)" or "2.1". */
  const counted = (who: string, level: number): { n: number; mark: string | null } => {
    const { which, levels, over } = lists.get(who) ?? { which: '', levels: new Map<number, Level>(), over: new Map<number, number>() };
    if (!count.has(which)) count.set(which, new Map());
    const at = count.get(which)!;
    if (over.size && !begun.has(who)) for (const l of [...at.keys()]) if (l >= Math.min(...over.keys())) at.delete(l);
    begun.add(who);
    at.set(level, (at.get(level) ?? (over.get(level) ?? levels.get(level)?.start ?? 1) - 1) + 1);
    for (const l of [...at.keys()]) if (l > level) at.delete(l);
    const mark = levels.get(level)?.text?.replace(/%(\d)/g, (_, d) => numeral(at.get(Number(d) - 1) ?? 1, levels.get(Number(d) - 1)?.fmt ?? 'decimal')) || null;
    return { n: at.get(level)!, mark };
  };

  const wordsIn = (r: Element) =>
    kids(r)
      .map((c) => {
        if (c.localName === 't') return c.textContent ?? '';
        if (c.localName === 'tab') return '\t';
        if (c.localName === 'noBreakHyphen') return '-';
        return c.localName === 'cr' || (c.localName === 'br' && !['page', 'column'].includes(att(c, 'type') ?? '')) ? '\n' : '';
      })
      .join('');
  const runsOf = (p: Element, href?: string): (DocRun | Pic)[] =>
    inside(p).flatMap((r): (DocRun | Pic)[] => {
      if (r.localName === 'hyperlink') return runsOf(r, rels.get(rid(r) ?? '')?.to);
      if (r.localName !== 'r') return [];
      const out: (DocRun | Pic)[] = [];
      for (const blip of all(r, 'blip')) {
        const rel = rels.get(rid(blip, 'embed') ?? '');
        if (!rel || rel.outside || !zip.has(rel.to)) continue;
        const wide = num(att(all(r, 'extent')[0], 'cx'));
        out.push({ image: pictures.push(pictureAt(rel.to)) - 1, w: wide ? Math.round(wide / 12700) : null, alt: att(all(r, 'docPr')[0], 'descr') ?? '' });
      }
      const t = wordsIn(r);
      if (!t) return out;
      const rp = kid(r, 'rPr');
      const on = (k: string) => !!kid(rp, k) && yes(att(kid(rp, k), 'val') ?? '1');
      const one: DocRun = { t };
      if (on('b')) one.b = 1;
      if (on('i')) one.i = 1;
      if (on('u')) one.u = 1;
      if (on('strike')) one.x = 1;
      if (MONO.has((att(kid(rp, 'rFonts'), 'ascii') ?? '').toLowerCase())) one.code = 1;
      const c = colourOf(rp);
      if (c) one.c = c;
      const raised = att(kid(rp, 'vertAlign'), 'val');
      if (raised === 'superscript' || raised === 'subscript') one.v = raised === 'superscript' ? 'super' : 'sub';
      if (href && /^https?:\/\//.test(href)) one.href = href;
      return [...out, one];
    });

  const paragraph = (p: Element): DocBlock[] => {
    const ppr = kid(p, 'pPr');
    const style = styles.get(att(kid(ppr, 'pStyle'), 'val') ?? '') ?? usual;
    const name = style.name;
    const found = runsOf(p);
    const made: DocBlock[] = found.filter(isPic).map((r) => ({ type: 'image', ref: r.image, w: r.w, alt: r.alt, text: '' }));
    const runs = found.filter((r): r is DocRun => !isPic(r));
    const text = runs.map((r) => r.t).join('').trim();
    const at = zip.live?.mark(p);
    const paged = all(p, 'br').some((b) => att(b, 'type') === 'page');
    // Being edited, an empty line is a place to type, and keeps its bullet.
    if (!text && !(at && !made.length && !paged)) return !made.length && paged ? [{ type: 'break', text: '' }] : made;
    const one: DocBlock = { type: 'paragraph', text, runs, ...(at ? { at } : {}) };
    const align = att(kid(ppr, 'jc'), 'val');
    if (align) one.align = ALIGN[align] ?? 'left';
    const list = kid(ppr, 'numPr') ?? style.num;
    if (name === 'title') Object.assign(one, { type: 'heading', level: 0 });
    else if (name === 'subtitle') one.type = 'subtitle';
    else if (name.startsWith('heading')) Object.assign(one, { type: 'heading', level: num(name.replace(/\D/g, ''), 1) || 1 });
    else if (name.includes('quote')) one.type = 'quote';
    else if (/^(list|bullet)/.test(name) || list) {
      const level = num(att(kid(list, 'ilvl'), 'val'));
      const id = att(kid(list, 'numId'), 'val') ?? '';
      const kind = id === '0' ? 'none' : lists.get(id)?.levels.get(level)?.fmt ?? (name.includes('number') ? 'decimal' : 'bullet');
      if (kind === 'bullet') Object.assign(one, { type: 'bullet', depth: level });
      else if (kind !== 'none') {
        const { n, mark } = counted(id, level);
        Object.assign(one, { type: 'number', depth: level, n }, mark && mark !== `${n}.` ? { mark } : {});
      }
    }
    if (['heading', 'subtitle', 'quote'].includes(one.type) && style.color) one.color = style.color;
    return [...made, one];
  };

  const table = (el: Element): DocBlock | null => {
    const rows: string[][] = [];
    const cells: DocCell[][] = [];
    for (const tr of inside(el).filter((r) => r.localName === 'tr').slice(0, 500)) {
      const rich = inside(tr).filter((c) => c.localName === 'tc').slice(0, 40).map((tc) => {
        const ps = all(tc, 'p');
        const one: DocCell = { runs: ps.flatMap((p, n) => [...(n ? [{ t: '\n' }] : []), ...runsOf(p).filter((r): r is DocRun => !isPic(r))]) };
        if (zip.live) one.lines = ps.map((p) => ({ at: zip.live!.mark(p), runs: runsOf(p).filter((r): r is DocRun => !isPic(r)) }));
        const fill = att(kid(tc, 'tcPr/shd'), 'fill');
        if (fill && /^[0-9a-f]{6}$/i.test(fill)) one.bg = `#${fill}`;
        const align = ALIGN[att(kid(ps[0], 'pPr/jc'), 'val') ?? ''];
        if (align === 'center' || align === 'right') one.align = align;
        const span = num(att(kid(tc, 'tcPr/gridSpan'), 'val'), 1);
        if (span > 1) one.span = span;
        return one;
      });
      rows.push(rich.map((c) => c.runs.map((r) => r.t).join('').trim()));
      cells.push(rich);
    }
    return rows.length ? { type: 'table', rows, cells, head: !!kid(el, 'tr/trPr/tblHeader') || (rows.length > 1 && rows[0]!.length > 1), text: '' } : null;
  };

  const blocks: DocBlock[] = [];
  for (const el of inside(kid(root, 'body') ?? root)) {
    if (blocks.length >= maxBlocks) break;
    if (el.localName === 'p') blocks.push(...paragraph(el));
    else if (el.localName === 'tbl') {
      const t = table(el);
      if (t) blocks.push(t);
    }
  }
  return { preview: { kind: 'document', blocks: blocks.slice(0, maxBlocks), images: pictures.length, ...(blocks.length >= maxBlocks ? { cut: true } : {}) }, pictures };
}

/** The words of a document, for a model to read, as Markdown. */
export function docText(blocks: DocBlock[]): string {
  const clean = (c: string) => c.replace(/\s+/g, ' ').replace(/\|/g, '/');
  return blocks
    .map((b) => {
      const pad = '  '.repeat(b.depth ?? 0);
      switch (b.type) {
        case 'heading':
          return `${'#'.repeat(Math.max(1, Math.min(6, b.level ?? 1)))} ${b.text}`;
        case 'bullet':
          return `${pad}- ${b.text}`;
        case 'number':
          return `${pad}${b.mark ?? `${b.n}.`} ${b.text}`;
        case 'quote':
          return `> ${b.text}`;
        case 'table':
          return (b.rows ?? []).map((r, i) => `| ${r.map(clean).join(' | ')} |${i === 0 && b.head ? `\n|${' --- |'.repeat(r.length)}` : ''}`).join('\n');
        case 'image':
          return b.alt ? `[Picture: ${b.alt}]` : '';
        default:
          return b.text;
      }
    })
    .filter(Boolean)
    .join('\n\n');
}
