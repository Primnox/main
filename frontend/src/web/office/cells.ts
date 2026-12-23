/* Cells of an Excel file open for editing: what was typed, read as Excel would read it, and the
 * formulas that follow from it (calc.ts). */
import type { Sheet } from '../../app/viewer/SheetViewer';
import { Bad, Unfinished, again, read } from './calc';
import { isDate, letters, place, workbook, type Book } from './sheet';
import type { Tape } from './tape';
import { Refused, XML, make } from './write';
import { att, kid, kids, num, type Zip } from './zip';

export type CellChange = { r: number; c: number; text: string };

const MAIN = 'xl/workbook.xml';
/** Functions newer than the file format are written with a mark, or Excel shows #NAME?. */
const NEWER = /(?<![\w.])(XLOOKUP|XMATCH|CONCAT|TEXTJOIN|IFS|SWITCH|MAXIFS|MINIFS|IFNA)(?=\s*\()/gi;
const SPILLS = /(?<![\w.])(FILTER|SORT|SORTBY|UNIQUE|SEQUENCE|RANDARRAY|LET|LAMBDA)\s*\(/i;

export class Cells {
  /** Totals this couldn't work out: Excel does when it opens the file. */
  late = 0;
  private book!: Book;

  constructor(private zip: Zip, private tape: Tape) {}

  async refresh(): Promise<Sheet[]> {
    const { sheets, book } = await workbook(this.zip);
    this.book = book!;
    return sheets;
  }

  async set(sheet: string, list: CellChange[]): Promise<void> {
    const page = this.book.pages.get(sheet);
    if (!page) throw new Refused('That sheet is no longer in the file.');
    const cell = (x: CellChange) => page.cells.get(x.r)?.get(x.c)?.el;
    // Said before anything is changed: half a paste is worse than none.
    for (const x of list) {
      const f = kid(cell(x), 'f');
      if (f && (att(f, 't') === 'dataTable' || (att(f, 't') === 'array' && (att(f, 'ref') ?? '').includes(':')))) throw new Refused(`${letters(x.c)}${x.r} is part of an array formula. Change it in Excel.`);
      if (isFormula(x.text)) this.check(x.text, sheet);
    }
    const names = await this.headings(page.part, list);
    await this.tape.recordSlow(async () => {
      if (list.some((x) => att(kid(cell(x), 'f'), 't') === 'shared')) this.unshare(sheet);
      for (const { col, name } of names) this.tape.copy(col).setAttribute('name', name);
      for (const x of list) await this.write(page.root, x, sheet);
      // Read it back, then follow the formulas from what is there now.
      this.book = (await workbook(this.zip)).book!;
      const { done, late } = again(this.book, list.map(({ r, c }) => ({ sheet, r, c })));
      for (const { sheet: s, r, c, v } of done.values()) {
        const el = this.book.pages.get(s)?.cells.get(r)?.get(c)?.el;
        if (!el) continue;
        const own = this.tape.copy(el);
        kid(own, 'v')?.remove();
        own.removeAttribute('t');
        if (typeof v !== 'number') own.setAttribute('t', v instanceof Bad ? 'e' : typeof v === 'boolean' ? 'b' : 'str');
        const val = make(own, 'v');
        val.textContent = v instanceof Bad ? v.code : typeof v === 'boolean' ? String(Number(v)) : String(v ?? '');
        kid(own, 'f')!.after(val);
      }
      this.late = late;
    });
  }

  private check(text: string, sheet: string) {
    if (SPILLS.test(text)) throw new Refused('That function fills more than one cell. Write it in Excel.');
    type Tree = ReturnType<typeof read>;
    let tree: Tree;
    try {
      tree = read(text, sheet, this.book.names);
    } catch (e) {
      if (e instanceof Unfinished) throw new Refused('That formula isn’t finished. Check its brackets and quotes.');
      throw e;
    }
    const gone = (n: Tree | null | undefined): string | null =>
      !n ? null : n.k === 'ref' ? (this.book.pages.has(n.ref.sheet) ? null : n.ref.sheet) : n.k === 'fn' ? (n.args.map(gone).find(Boolean) ?? null) : n.k === 'op' ? (gone(n.a) ?? gone(n.b)) : null;
    const missing = gone(tree);
    if (missing) throw new Refused(`There is no sheet called “${missing}” in this file.`);
  }

  /** A formula copied down is written once. Before one of them changes, each gets its own. */
  private unshare(sheet: string) {
    for (const row of this.book.pages.get(sheet)!.cells.values())
      for (const raw of row.values()) {
        const words = raw.f ?? raw.text;
        if (att(kid(raw.el, 'f'), 't') !== 'shared' || !words.startsWith('=')) continue;
        const own = kid(this.tape.copy(raw.el!), 'f')!;
        for (const a of ['t', 'si', 'ref']) own.removeAttribute(a);
        own.textContent = words.slice(1);
      }
  }

  /** A table's heading is also the name of its column, and Excel calls the file damaged if they differ. */
  private async headings(part: string, list: CellChange[]): Promise<{ col: Element; name: string }[]> {
    const out: { col: Element; name: string }[] = [];
    for (const rel of (await this.zip.rels(part)).values()) {
      if (rel.kind !== 'table') continue;
      const t = await this.zip.xml(rel.to);
      const [a, b] = (att(t, 'ref') ?? '').split(':').map(place);
      if (!t || !a || !b || att(t, 'headerRowCount') === '0') continue;
      const cols = kids(kid(t, 'tableColumns'), 'tableColumn');
      for (const x of list) {
        const col = x.r === a[0] && x.c >= a[1] && x.c <= b[1] ? cols[x.c - a[1]] : undefined;
        const was = att(col, 'name') ?? '';
        const name = x.text.trim();
        if (!col || name === was) continue;
        if (!name) throw new Refused('This heading names a column of a table, so it can’t be empty.');
        if (cols.some((c) => c !== col && (att(c, 'name') ?? '').toLowerCase() === name.toLowerCase())) throw new Refused(`This table already has a column called “${name}”.`);
        const used = [...this.book.pages.values()].some((p) => [...p.cells.values()].some((row) => [...row.values()].some((c) => /\[@?/.test(kid(c.el, 'f')?.textContent ?? '') && kid(c.el, 'f')!.textContent!.includes(`${was}]`))));
        if (used) throw new Refused(`Formulas in this file use the column name “${was}”. Change it in Excel, which updates them.`);
        out.push({ col, name });
      }
    }
    return out;
  }

  private async write(root: Element, { r, c, text }: CellChange, sheet: string) {
    const data = kid(root, 'sheetData');
    if (!data) return;
    const row = kids(data, 'row').find((x) => num(att(x, 'r')) >= r);
    let line = row && num(att(row, 'r')) === r ? row : null;
    if (!line) {
      if (!text) return;
      line = make(data, 'row');
      line.setAttribute('r', String(r));
      this.tape.add(line, data, row ?? null);
    }
    const next = kids(line, 'c').find((x) => place(att(x, 'r') ?? '')[1] >= c);
    let cell: Element;
    if (next && place(att(next, 'r') ?? '')[1] === c) cell = this.tape.copy(next);
    else {
      if (!text) return;
      cell = make(data, 'c');
      cell.setAttribute('r', `${letters(c)}${r}`);
      // A new line in a list looks like the line above it.
      const above = this.book.pages.get(sheet)?.cells.get(r - 1)?.get(c);
      const style = att(line, 's') ?? (above?.n || above?.f ? String(above.style) : null);
      if (style && style !== '0') cell.setAttribute('s', style);
      this.tape.add(cell, line, next ?? null);
    }
    for (const k of ['f', 'v', 'is']) kid(cell, k)?.remove();
    for (const k of ['t', 'cm', 'vm']) cell.removeAttribute(k);
    if (!text) return;
    const put = (name: string, words: string) => {
      const el = make(cell, name);
      el.textContent = words;
      cell.prepend(el);
      return el;
    };
    if (isFormula(text)) return void put('f', text.slice(1).replace(NEWER, (m) => `_xlfn.${m.toUpperCase()}`));
    const style = num(att(cell, 's'));
    const fmt = this.book.formats[style] ?? 'General';
    const typed = fmt === '@' ? null : typedValue(text, fmt, this.book.from1904);
    if (typed?.bool !== undefined) {
      put('v', String(Number(typed.bool)));
      cell.setAttribute('t', 'b');
    } else if (typed) {
      put('v', String(typed.v));
      if (typed.fmt && /^general$/i.test(fmt)) cell.setAttribute('s', String(await this.styled(style, typed.fmt)));
    } else {
      const words = text.startsWith("'") ? text.slice(1) : text;
      cell.setAttribute('t', 'inlineStr');
      const t = make(cell, 't');
      t.textContent = words;
      if (/^\s|\s$/.test(words)) t.setAttributeNS(XML, 'xml:space', 'preserve');
      put('is', '').append(t);
    }
  }

  /** The same look, showing its number another way: typing 12% makes a percent cell. */
  private async styled(base: number, format: string): Promise<number> {
    const root = await this.zip.xml([...(await this.zip.rels(MAIN)).values()].find((x) => x.kind === 'styles')?.to ?? '');
    const list = kid(root, 'cellXfs');
    if (!root || !list) return base;
    let id = ({ '0%': 9, '0.00%': 10 } as Record<string, number>)[format] ?? 0;
    if (!id) {
      let formats = kid(root, 'numFmts');
      if (!formats) {
        formats = make(root, 'numFmts');
        root.prepend(formats);
      }
      const has = kids(formats, 'numFmt').find((f) => att(f, 'formatCode') === format);
      id = has ? num(att(has, 'numFmtId')) : Math.max(163, ...kids(formats, 'numFmt').map((f) => num(att(f, 'numFmtId')))) + 1;
      if (!has) {
        const f = make(formats, 'numFmt');
        f.setAttribute('numFmtId', String(id));
        f.setAttribute('formatCode', format);
        formats.append(f);
        formats.setAttribute('count', String(kids(formats, 'numFmt').length));
      }
    }
    const xfs = kids(list, 'xf');
    const from = xfs[base] ?? xfs[0]!;
    const same = xfs.findIndex((x) => att(x, 'numFmtId') === String(id) && ['fontId', 'fillId', 'borderId'].every((k) => att(x, k) === att(from, k)) && kids(x).length === kids(from).length);
    if (same >= 0) return same;
    const xf = from.cloneNode(true) as Element;
    xf.setAttribute('numFmtId', String(id));
    xf.setAttribute('applyNumberFormat', '1');
    list.append(xf);
    list.setAttribute('count', String(xfs.length + 1));
    this.tape.dirt(xf);
    return xfs.length;
  }

  /** The parts a saved workbook needs besides the sheets that changed. */
  async save(write: (part: string, root: Element) => void, remove: (part: string) => void): Promise<void> {
    const open = async (part: string) => (await this.zip.xml(part))!.cloneNode(true) as Element;
    const book = await open(MAIN);
    let pr = kid(book, 'calcPr');
    if (!pr) {
      pr = make(book, 'calcPr');
      ['definedNames', 'externalReferences', 'functionGroups', 'sheets'].map((k) => kid(book, k)).find(Boolean)!.after(pr);
    }
    // Excel works every formula out again as it opens: nothing worked out here has the last word.
    pr.setAttribute('fullCalcOnLoad', '1');
    write(MAIN, book);
    // The list of which cells have formulas is out of date. Excel makes a new one.
    const chain = [...(await this.zip.rels(MAIN)).values()].find((x) => x.kind === 'calcChain')?.to;
    if (!chain) return;
    remove(chain);
    const rels = await open('xl/_rels/workbook.xml.rels');
    kids(rels, 'Relationship').find((x) => /\/calcChain$/.test(x.getAttribute('Type') ?? ''))?.remove();
    write('xl/_rels/workbook.xml.rels', rels);
    const types = await open('[Content_Types].xml');
    kids(types, 'Override').find((x) => x.getAttribute('PartName') === `/${chain}`)?.remove();
    write('[Content_Types].xml', types);
  }
}

const isFormula = (t: string) => t.startsWith('=') && t.length > 1;

const MONTH = 'jan feb mar apr may jun jul aug sep oct nov dec'.split(' ');
/** A date as Excel keeps one: days since 1900, which it believes was a leap year. */
function serial(y: number, m: number, d: number, from1904: boolean): number | null {
  if (y < 100) y += y < 30 ? 2000 : 1900;
  const t = Date.UTC(y, m - 1, d);
  const back = new Date(t);
  if (y < 1901 || back.getUTCMonth() !== m - 1 || back.getUTCDate() !== d) return null;
  return Math.round((t - (from1904 ? Date.UTC(1904, 0, 1) : Date.UTC(1899, 11, 30))) / 86_400_000);
}

/** What was typed, as Excel would take it: ₹1,200 · 12% · 3 Apr 2026 · TRUE. Null is words. */
export function typedValue(text: string, fmt: string, from1904 = false): { v: number; bool?: boolean; fmt?: string } | null {
  const t = text.trim();
  if (t.length > 100) return null;          // no number or date is this long, and a long list of commas took minutes to say so
  if (/^(true|false)$/i.test(t)) return { v: 0, bool: /^t/i.test(t) };
  const m = /^(\()?\s*([-+])?\s*([₹$€£¥])?\s*([-+])?(\d{1,3}(?:,\d{2,3})+(?:\.\d*)?|\d+\.?\d*(?:e[-+]?\d+)?|\.\d+)\s*(%)?\s*(\))?$/i.exec(t);
  if (m && !!m[1] === !!m[7]) {
    let v = Number(m[5]!.replace(/,/g, ''));
    if (m[2] === '-' || m[4] === '-' || m[1]) v = -v;
    // Typing 12 into a percent cell means 12%.
    if (m[6] || fmt.includes('%')) v = Number((v / 100).toPrecision(15));
    if (!Number.isFinite(v)) return null;
    const places = /\.\d*[1-9]/.test(m[5]!) ? '.00' : '';
    return { v, fmt: m[6] ? `0${places}%` : m[3] ? `"${m[3]}"#,##0${places}` : m[5]!.includes(',') ? `#,##0${places}` : undefined };
  }
  const clock = /^(?:(.*\S)[\s,]+)?(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(am|pm)?$/i.exec(t);
  if (clock && (Number(clock[2]) > 23 || Number(clock[3]) > 59)) return null;
  const day = clock ? (clock[1] ?? '') : t;
  const time = clock ? (((Number(clock[2]) % (clock[5] ? 12 : 24)) + (/pm/i.test(clock[5] ?? '') ? 12 : 0)) * 3600 + Number(clock[3]) * 60 + Number(clock[4] ?? 0)) / 86400 : 0;
  if (clock && !day) return { v: time, fmt: 'h:mm' };
  let d: number | null = null;
  const iso = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(day);
  const named = /^(\d{1,2})[\s-]+([a-z]{3,9})\.?,?[\s-]+(\d{4}|\d{2})$/i.exec(day);
  const plain = /^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4}|\d{2})$/.exec(day);
  if (iso) d = serial(Number(iso[1]), Number(iso[2]), Number(iso[3]), from1904);
  else if (named) {
    const month = MONTH.indexOf(named[2]!.slice(0, 3).toLowerCase()) + 1;
    if (month) d = serial(Number(named[3]), month, Number(named[1]), from1904);
  } else if (plain && isDate(fmt)) {
    // 3/4/2026 is read the way round the cell writes it.
    const monthFirst = /^[^d]*m/i.test(fmt.replace(/\[[^\]]*\]/g, ''));
    const [a, b] = [Number(plain[1]), Number(plain[2])];
    d = serial(Number(plain[3]), monthFirst ? a : b, monthFirst ? b : a, from1904);
  }
  return d === null ? null : { v: Number((d + time).toFixed(8)), fmt: time ? 'd mmm yyyy h:mm' : 'd mmm yyyy' };
}
