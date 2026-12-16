/* An Excel file as the sheet viewer draws it. The desktop's reader is office_view.workbook. */
import type { Cell, Grid, Sheet } from '../../app/viewer/SheetViewer';
import { Theme, chartOf, mix } from './look';
import { Unreadable, att, kid, kids, num, parse, rid, yes, type Zip } from './zip';

const MONTHS = 'January February March April May June July August September October November December'.split(' ');
const DAYS = 'Sunday Monday Tuesday Wednesday Thursday Friday Saturday'.split(' ');
/** The formats Excel knows by number alone. */
const BUILT_IN: Record<number, string> = {
  1: '0', 2: '0.00', 3: '#,##0', 4: '#,##0.00', 9: '0%', 10: '0.00%', 11: '0.00E+00', 14: 'mm-dd-yy', 15: 'd-mmm-yy', 16: 'd-mmm', 17: 'mmm-yy',
  18: 'h:mm AM/PM', 19: 'h:mm:ss AM/PM', 20: 'h:mm', 21: 'h:mm:ss', 22: 'm/d/yy h:mm', 37: '#,##0_);(#,##0)', 38: '#,##0_);[Red](#,##0)', 39: '#,##0.00_);(#,##0.00)',
  40: '#,##0.00_);[Red](#,##0.00)', 45: 'mm:ss', 46: '[h]:mm:ss', 47: 'mmss.0', 48: '##0.0E+0', 49: '@',
};
const two = (n: number) => String(n).padStart(2, '0');
export const isDate = (fmt: string) =>
  !/^general$/i.test(fmt) && /[dmyhs]/i.test(fmt.split(';')[0]!.replace(/"[^"]*"|\\.|_.|\[(?!h+\]|m+\]|s+\])[^\]]*\]/gi, ''));

/** A date number as Excel would write it: 3 Jan 2026, 14:30. */
function shownDate(serial: number, fmt: string, from1904: boolean): string {
  const part = fmt.split(';')[0]!;
  const seconds = Math.round(serial * 86400);
  if (/\[h+\]/i.test(part)) return `${Math.floor(seconds / 3600)}:${two(Math.floor(seconds / 60) % 60)}${/s/i.test(part) ? `:${two(seconds % 60)}` : ''}`;
  // Excel believes 1900 was a leap year; every date after February 1900 counts one day too many.
  const day = new Date((from1904 ? Date.UTC(1904, 0, 1) : Date.UTC(1899, 11, serial < 60 ? 31 : 30)) + seconds * 1000);
  const f = part.replace(/\[[^\]]*\]|\\(?=.)|;@|_./g, '');
  const noon = /AM\/PM/i.test(f);
  let out = '';
  for (const m of f.matchAll(/"([^"]*)"|(AM\/PM|y+|m+|d+|h+|s+)|([\s\S])/gi)) {
    const [, lit, tok, ch] = m;
    if (!tok) {
      out += lit ?? ch;
      continue;
    }
    const k = tok[0]!.toLowerCase();
    const n = tok.length;
    if (/^AM/i.test(tok)) out += day.getUTCHours() < 12 ? 'AM' : 'PM';
    else if (k === 'y') out += n > 2 ? day.getUTCFullYear() : two(day.getUTCFullYear() % 100);
    else if (k === 'm' && (/h[^a-z]*$/i.test(f.slice(0, m.index)) || /^[^a-z]*s/i.test(f.slice(m.index! + n)))) out += two(day.getUTCMinutes());
    else if (k === 'm') out += n === 1 ? day.getUTCMonth() + 1 : n === 2 ? two(day.getUTCMonth() + 1) : MONTHS[day.getUTCMonth()]!.slice(0, n === 3 ? 3 : 99);
    else if (k === 'd') out += n === 1 ? day.getUTCDate() : n === 2 ? two(day.getUTCDate()) : DAYS[day.getUTCDay()]!.slice(0, n === 3 ? 3 : 99);
    else if (k === 'h') {
      const h = noon ? day.getUTCHours() % 12 || 12 : day.getUTCHours();
      out += n > 1 ? two(h) : h;
    } else out += two(day.getUTCSeconds());
  }
  return out.trim();
}

/** A date as it is typed, whatever way round the cell shows it: 3 Apr 2026, 14:30. */
const dateTyped = (serial: number, from1904: boolean) =>
  serial < 1 ? shownDate(serial, 'h:mm:ss', from1904).replace(/:00$/, '') : shownDate(serial, serial % 1 ? 'd mmm yyyy h:mm' : 'd mmm yyyy', from1904);

/** A number as Excel would write it: ₹2,800 · 12.5%. */
export function shown(value: number, fmt = 'General', from1904 = false): string {
  if (isDate(fmt)) return shownDate(value, fmt, from1904);
  if (!fmt || /^general$/i.test(fmt) || fmt === '@') return Number.isInteger(value) && Math.abs(value) < 1e15 ? String(value) : String(Number(value.toPrecision(10)));
  const parts = fmt.split(';');
  let part = parts[0]!;
  let number = value;
  if (value < 0 && parts.length > 1) [part, number] = [parts[1]!, -value];
  else if (value === 0 && parts.length > 2) part = parts[2]!;
  part = part.replace(/\[\$([^\]-]*)[^\]]*\]/g, '"$1"').replace(/\[[^\]]*\]|_.|\*./g, '');
  const literals: string[] = [];
  // Held aside as a letter no file uses, or the 2 in "CO2" would be read as a digit.
  const bare = part.replace(/"([^"]*)"|\\(.)/g, (_, a, b) => String.fromCharCode(0xe000 + literals.push(a ?? b) - 1));
  const found = /[#0?][#0?,.]*/.exec(bare);
  let body = bare;
  if (found) {
    const pattern = found[0];
    if (/E[+-]0+/i.test(bare)) return value.toExponential((pattern.split('.')[1] ?? '').length).toUpperCase().replace(/E([+-])(\d)$/, 'E$10$2');
    if (bare.includes('%')) number *= 100;
    const [whole = '', after = ''] = pattern.split('.');
    const trimmed = whole.replace(/,+$/, '');
    number /= 1000 ** (whole.length - trimmed.length);
    const most = after.replace(/[^#0?]/g, '').length;
    const least = (after.match(/0/g) ?? []).length;
    let [head = '0', tail = ''] = Math.abs(number).toFixed(Math.min(20, most)).split('.');
    tail = tail.slice(0, least) + tail.slice(least).replace(/0+$/, '');
    const digits = (whole.match(/0/g) ?? []).length;
    if (trimmed.includes(',')) head = head.replace(/\B(?=(\d{3})+$)/g, ',');
    else if (digits > 1) head = head.padStart(digits, '0');
    const text = tail ? `${head}.${tail}` : head;
    body = (number < 0 && Number(text.replace(/,/g, '')) ? '-' : '') + bare.slice(0, found.index) + text + bare.slice(found.index + pattern.length);
  }
  return body.replace(/[-]/g, (c) => literals[c.charCodeAt(0) - 0xe000] ?? '').trim();
}

type Look = { fmt: string; cell: Partial<Cell>; red: boolean };

/** Every cell format the file has, ready to copy onto a cell. */
function looks(root: Element | null, theme: Theme): Look[] {
  const formats: Record<number, string> = { ...BUILT_IN };
  for (const f of kids(kid(root, 'numFmts'), 'numFmt')) formats[num(att(f, 'numFmtId'))] = att(f, 'formatCode') ?? 'General';
  const names = ['lt1', 'dk1', 'lt2', 'dk2', 'accent1', 'accent2', 'accent3', 'accent4', 'accent5', 'accent6'];
  const colour = (el: Element | null): string | null => {
    const rgb = att(el, 'rgb');
    if (rgb?.length === 8) return rgb === '00000000' ? null : `#${rgb.slice(2)}`;
    const base = theme.colours[names[num(att(el, 'theme'), -1)] ?? ''];
    if (!base) return null;
    const tint = num(att(el, 'tint'));
    return `#${tint < 0 ? mix(base, 1 + tint, 0) : tint ? mix(base, 1 - tint, tint) : base}`;
  };
  const fonts = kids(kid(root, 'fonts'), 'font').map((f) => {
    const c: Partial<Cell> = {};
    const on = (t: string) => !!kid(f, t) && yes(att(kid(f, t), 'val') ?? '1');
    if (on('b')) c.b = 1;
    if (on('i')) c.i = 1;
    if (on('strike')) c.x = 1;
    const size = num(att(kid(f, 'sz'), 'val'), 11);
    if (Math.abs(size - 11) > 0.5) c.s = size;
    const ink = colour(kid(f, 'color'));
    if (ink && ink.toUpperCase() !== '#000000') c.c = ink;
    return c;
  });
  const fills = kids(kid(root, 'fills'), 'fill').map((f) => {
    const p = kid(f, 'patternFill');
    const bg = att(p, 'patternType') === 'solid' ? colour(kid(p, 'fgColor')) : null;
    return bg && bg.toUpperCase() !== '#FFFFFF' ? { bg } : {};
  });
  const borders = kids(kid(root, 'borders'), 'border').map((b) => ({ ...(att(kid(b, 'top'), 'style') ? { top: 1 as const } : {}), ...(att(kid(b, 'bottom'), 'style') ? { u: 1 as const } : {}) }));
  return kids(kid(root, 'cellXfs'), 'xf').map((x) => {
    const fmt = formats[num(att(x, 'numFmtId'))] ?? 'General';
    const align = kid(x, 'alignment');
    const a = att(align, 'horizontal');
    return {
      fmt,
      red: /\[red\]/i.test(fmt),
      cell: { ...fonts[num(att(x, 'fontId'))], ...fills[num(att(x, 'fillId'))], ...borders[num(att(x, 'borderId'))], ...(a && ['left', 'center', 'right'].includes(a) ? { a } : {}), ...(yes(att(align, 'wrapText')) ? { w: 1 as const } : {}) },
    };
  });
}

/** B7 → [7, 2]. */
export function place(ref: string): [number, number] {
  const m = /^\$?([A-Z]+)\$?(\d+)$/i.exec(ref);
  return m ? [Number(m[2]), [...m[1]!.toUpperCase()].reduce((n, c) => n * 26 + c.charCodeAt(0) - 64, 0)] : [0, 0];
}
export const letters = (n: number): string => (n > 0 ? letters(Math.floor((n - 1) / 26)) + String.fromCharCode(65 + ((n - 1) % 26)) : '');

/** A formula copied down is written once; the others only say which one. Each is the same, moved. */
function moved(formula: string, rows: number, cols: number): string {
  return formula.replace(/"[^"]*"|'[^']*'|(\$?)\b([A-Z]{1,3})(\$?)(\d+)\b(?!\()/g, (all, c$, c, r$, r) =>
    c === undefined ? all : `${c$}${c$ ? c : letters(place(`${c}1`)[1] + cols)}${r$}${r$ ? r : Number(r) + rows}`);
}

export type Raw = { v: string | number | null; text: string; f?: string; n?: 1; style: number; el?: Element };
export type Page = { root: Element; cells: Map<number, Map<number, Raw>>; last: [number, number]; part: string };
/** A workbook open for editing: every cell by its place, and how each format shows a number. */
export type Book = { pages: Map<string, Page>; formats: string[]; from1904: boolean; names: Map<string, string> };
/** More than this of sheets is slow to keep open cell by cell. */
const MAX_LIVE = 8_000_000;

/** The first rows of a sheet's XML, whole again. A 40,000-row sheet is 30 MB of it, and parsing
 *  all that to show the start would freeze the page. */
function firstRows(xml: string, most: number): { xml: string; last: number } {
  const open = /<((?:\w+:)?)sheetData\s*>/.exec(xml);
  const p = open?.[1] ?? '';
  const end = open ? xml.lastIndexOf(`</${p}sheetData>`) : -1;
  if (!open || end < 0) return { xml, last: 0 };
  let at = open.index + open[0].length;
  const tail = xml.lastIndexOf(`<${p}row `, end);
  const last = tail >= at ? num(/\br="(\d+)"/.exec(xml.slice(tail, tail + 300))?.[1]) : 0;
  // `most` whole rows, then where the next one starts.
  for (let n = 0; n <= most; n++) {
    const next = xml.indexOf(`<${p}row`, n ? at + 1 : at);
    if (next < 0 || next > end) return { xml, last };
    at = next;
  }
  return { xml: xml.slice(0, at) + xml.slice(end), last };
}

const said = (si: Element | null): string => (kid(si, 't') ? kid(si, 't')!.textContent ?? '' : kids(si, 'r').map((r) => kid(r, 't')?.textContent ?? '').join(''));

export async function workbook(zip: Zip, maxRows = 2000, maxCols = 60): Promise<{ kind: 'sheets'; sheets: Sheet[]; book?: Book }> {
  const main = 'xl/workbook.xml';
  const book = await zip.xml(main);
  if (!book) throw new Unreadable('It is damaged: the sheets are missing.');
  const rels = await zip.rels(main);
  const at = (kind: string) => [...rels.values()].find((r) => r.kind === kind)?.to ?? '';
  const theme = new Theme(await zip.text(at('theme')));
  const styles = looks(await zip.xml(at('styles')), theme);
  const strings = kids(await zip.xml(at('sharedStrings')), 'si').map(said);
  const from1904 = yes(att(kid(book, 'workbookPr'), 'date1904'));
  const read = new Map<string, Page>();
  let live = 0;

  for (const s of kids(kid(book, 'sheets'), 'sheet')) {
    const part = rels.get(rid(s) ?? '')?.to ?? '';
    if (zip.live && (live += zip.entries.get(part)?.size ?? 0) > MAX_LIVE) throw new Unreadable('This workbook is too large to edit here. Download it and change it in Excel.');
    const xml = zip.live ? '' : await zip.text(part);
    if (xml === null) continue;
    const cut = zip.live ? { xml: '', last: 0 } : firstRows(xml, maxRows);
    const root = zip.live ? await zip.xml(part) : parse(cut.xml);
    if (root?.localName !== 'worksheet') continue;
    const cells = new Map<number, Map<number, Raw>>();
    const shared = new Map<string, { f: string; r: number; c: number }>();
    const last: [number, number] = [0, 0];
    let r = 0;
    for (const row of kids(kid(root, 'sheetData'), 'row')) {
      r = num(att(row, 'r'), r + 1);
      let c = 0;
      for (const el of kids(row, 'c')) {
        c = place(att(el, 'r') ?? '')[1] || c + 1;
        const t = att(el, 't') ?? 'n';
        const raw = kid(el, 'v')?.textContent ?? null;
        const style = num(att(el, 's'));
        const fe = kid(el, 'f');
        let f = fe?.textContent ?? '';
        const si = att(fe, 't') === 'shared' ? att(fe, 'si') : null;
        const first = si !== null ? shared.get(si) : undefined;
        if (si !== null && f) shared.set(si, { f, r, c });
        else if (first) f = moved(first.f, r - first.r, c - first.c);
        const one: Raw = { v: null, text: '', style, ...(zip.live ? { el } : {}) };
        if (t === 's') one.v = one.text = strings[num(raw, -1)] ?? '';
        else if (t === 'inlineStr') one.v = one.text = said(kid(el, 'is'));
        else if (t === 'str' || t === 'e') one.v = one.text = raw ?? '';
        else if (t === 'b' && raw !== null) one.v = one.text = raw === '1' ? 'TRUE' : 'FALSE';
        else if (raw !== null && raw !== '') {
          one.v = t === 'd' ? raw : Number(raw);
          one.text = t === 'd' ? raw : shown(Number(raw), styles[style]?.fmt, from1904);
          one.n = 1;
        }
        // Nobody has worked it out yet: the formula is true, a blank would not be.
        if (f && one.v === null) one.v = one.text = `=${f}`;
        else if (f) one.f = `=${f}`;
        if (one.v === null && !style && !zip.live) continue;
        if (!cells.has(r)) cells.set(r, new Map());
        cells.get(r)!.set(c, one);
        if (one.v !== null) {
          last[0] = Math.max(last[0], r);
          last[1] = Math.max(last[1], c);
        }
      }
    }
    if (cut.xml !== xml) last[0] = Math.max(last[0], cut.last);
    read.set(att(s, 'name') ?? '', { root, cells, last, part });
  }

  const range = (ref: string): (string | number | null)[] => {
    const m = /^'?(.+?)'?!([$A-Z0-9:]+)$/i.exec(ref);
    const from = m && read.get(m[1]!.replace(/''/g, "'"));
    if (!from) return [];
    const [a = [0, 0], b = a] = m![2]!.split(':').map(place);
    const out: (string | number | null)[] = [];
    for (let r = a[0]; r <= Math.min(b[0], a[0] + 59); r++) for (let c = a[1]; c <= b[1]; c++) out.push(from.cells.get(r)?.get(c)?.v ?? null);
    return out;
  };

  const sheets: Sheet[] = [];
  for (const s of kids(kid(book, 'sheets'), 'sheet')) {
    const name = att(s, 'name') ?? '';
    const it = read.get(name);
    if (!it || (att(s, 'state') ?? 'visible') !== 'visible') continue;
    const { root, cells, last } = it;
    // Being edited, there is room under and beside what is there.
    const room = zip.live ? [Math.max(12, Math.min(30, 60 - last[0])), 3] : [0, 0];
    const rowsN = Math.min(last[0] + room[0]!, maxRows);
    // A heading merged past the last column with anything in it keeps its width.
    const wide = kids(kid(root, 'mergeCells'), 'mergeCell').map((m) => (att(m, 'ref') ?? '').split(':').map(place)).filter(([a, b]) => a && b && a[1] <= last[1] && a[0] <= last[0] && b[1] - last[1] <= 12);
    for (const [, b] of wide) last[1] = Math.max(last[1], b![1]);
    const colsN = Math.min(zip.live ? Math.max(16, last[1] + room[1]!) : last[1], maxCols);
    const under = new Set<string>();
    const spans = new Map<string, [number, number]>();
    for (const m of kids(kid(root, 'mergeCells'), 'mergeCell')) {
      const [a, b] = (att(m, 'ref') ?? '').split(':').map(place);
      if (!a || !b || a[0] > rowsN || a[1] > colsN) continue;
      const to = [Math.min(b[0], rowsN), Math.min(b[1], colsN)] as const;
      spans.set(a.join(), [to[0] - a[0] + 1, to[1] - a[1] + 1]);
      for (let r = a[0]; r <= to[0]; r++) for (let c = a[1]; c <= to[1]; c++) if (r !== a[0] || c !== a[1]) under.add(`${r},${c}`);
    }
    const sizes = new Map<number, number>();
    const usual = num(att(kid(root, 'sheetFormatPr'), 'defaultColWidth'), 8.43);
    for (const c of kids(kid(root, 'cols'), 'col'))
      for (let n = num(att(c, 'min')); n <= Math.min(num(att(c, 'max')), colsN); n++) sizes.set(n, yes(att(c, 'hidden')) ? 0 : num(att(c, 'width'), usual));
    const widths = Array.from({ length: colsN }, (_, c) => (sizes.get(c + 1) === 0 ? 0 : Math.round((sizes.get(c + 1) ?? usual) * 7 + 5)));
    const rows: Grid['rows'] = [];
    for (let r = 1; r <= rowsN; r++) {
      const line: (Cell | null)[] = [];
      for (let c = 1; c <= colsN; c++) {
        const raw = cells.get(r)?.get(c);
        const span = spans.get(`${r},${c}`);
        if (under.has(`${r},${c}`)) line.push(null);
        else if (!raw && !span) line.push({});
        else {
          const look = raw ? styles[raw.style] : undefined;
          const one: Cell = { t: raw?.text ?? '', ...(raw?.f ? { f: raw.f } : {}), ...(raw?.n ? { n: 1 as const } : {}), ...look?.cell };
          // The number itself, so a selection adds up what is there and not what is shown.
          if (typeof raw?.v === 'number' && !isDate(look?.fmt ?? '')) one.v = raw.v;
          if (zip.live && raw) {
            const typed = raw.f ?? (typeof raw.v !== 'number' ? raw.text : isDate(look?.fmt ?? '') ? dateTyped(raw.v, from1904) : /%/.test(look?.fmt ?? '') ? `${Number((raw.v * 100).toPrecision(12))}%` : String(raw.v));
            if (typed !== one.t) one.e = typed;
          }
          if (look?.red && typeof raw?.v === 'number' && raw.v < 0) one.c = '#C00000';
          if (span && (span[0] > 1 || span[1] > 1)) one.span = span;
          line.push(one);
        }
      }
      rows.push(line);
    }
    const heights: Record<string, number> = {};
    for (const row of kids(kid(root, 'sheetData'), 'row')) {
      const r = num(att(row, 'r'));
      if (r > rowsN) break;
      if (yes(att(row, 'hidden'))) heights[r] = 0;
      else if (att(row, 'ht')) heights[r] = Math.round((num(att(row, 'ht')) * 4) / 3);
    }
    const view = kid(root, 'sheetViews/sheetView');
    const pane = kid(view, 'pane');
    const frozen = /frozen/.test(att(pane, 'state') ?? '');
    const charts: Grid['charts'] = [];
    const drawn = (await zip.rels(it.part)).get(rid(kid(root, 'drawing')) ?? '')?.to;
    if (drawn)
      for (const rel of (await zip.rels(drawn)).values()) {
        const c = rel.kind === 'chart' ? chartOf(await zip.xml(rel.to), theme, range, !!zip.live) : null;
        if (c) charts.push(c);
      }
    const tab = att(kid(root, 'sheetPr/tabColor'), 'rgb');
    const grid: Grid = {
      rows, widths, heights, freeze: frozen ? [num(att(pane, 'ySplit')), num(att(pane, 'xSplit'))] : [0, 0], lines: att(view, 'showGridLines') !== '0',
      charts, cut: last[0] > rowsN || last[1] > colsN, total: last, ...(tab?.length === 8 ? { tab: `#${tab.slice(2)}` } : {}),
    };
    sheets.push({ name, header: [], rows: [], total_rows: last[0], truncated: grid.cut, grid });
  }
  if (!zip.live) return { kind: 'sheets', sheets };
  const names = new Map(kids(kid(book, 'definedNames'), 'definedName').filter((n) => !att(n, 'localSheetId')).map((n) => [(att(n, 'name') ?? '').toUpperCase(), n.textContent ?? '']));
  return { kind: 'sheets', sheets, book: { pages: read, formats: styles.map((x) => x.fmt), from1904, names } };
}

/** A CSV's rows: quotes, commas inside them, doubled quotes, either line ending. */
export function csvRows(text: string, by = ',', blank = false): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let cell = '';
  let quoted = false;
  const t = text.replace(/^﻿/, '');
  for (let i = 0; i < t.length; i++) {
    const ch = t[i]!;
    if (quoted) {
      if (ch !== '"') cell += ch;
      else if (t[i + 1] === '"') {
        cell += '"';
        i++;
      } else quoted = false;
    } else if (ch === '"' && !cell) quoted = true;
    else if (ch === by) {
      row.push(cell);
      cell = '';
    } else if (ch === '\n' || ch === '\r') {
      if (ch === '\r' && t[i + 1] === '\n') i++;
      rows.push([...row, cell]);
      row = [];
      cell = '';
    } else cell += ch;
  }
  if (cell || row.length) rows.push([...row, cell]);
  return blank ? rows : rows.filter((r) => r.some((c) => c !== ''));
}

/** Semicolons in much of Europe, tabs from a copy: whichever the first line uses most. */
export function csvSheet(text: string, name: string, maxRows = 2000, maxCols = 60): Sheet {
  const first = text.slice(0, 4000).split('\n')[0]!;
  const by = /\.tsv$/i.test(name) ? '\t' : [',', ';', '\t', '|'].reduce((a, b) => (first.split(b).length > first.split(a).length ? b : a));
  const all = csvRows(text, by);
  const [header = [], ...rows] = all.slice(0, maxRows + 1).map((r) => r.slice(0, maxCols));
  return { name: name.replace(/\.[^.]+$/, ''), header, rows, total_rows: Math.max(0, all.length - 1), truncated: all.length - 1 > rows.length };
}

/** The words of a workbook, for a model to read: each sheet as rows, then the formulas behind them. */
export function sheetText(sheets: Sheet[]): string {
  return sheets
    .map((s) => {
      const g = s.grid;
      if (!g) return '';
      const cell = (c: Cell | null) => (c?.t ?? '').replace(/\s+/g, ' ').replace(/\|/g, '/');
      const lines = g.rows.map((r, i) => ({ i, t: r.map(cell) })).filter((l) => l.t.some(Boolean)).map((l) => `${l.i + 1} | ${l.t.join(' | ').replace(/[\s|]+$/, '')}`);
      const formulas = g.rows.flatMap((r, i) => r.flatMap((c, k) => (c?.f ? [`${letters(k + 1)}${i + 1} ${c.f}`] : [])));
      return [
        `## Sheet: ${s.name}`,
        `row | ${g.widths.map((_, i) => letters(i + 1)).join(' | ')}`,
        ...lines,
        g.cut ? `[Only the first ${g.rows.length} of ${g.total[0]} rows are here.]` : '',
        formulas.length ? `Formulas: ${formulas.slice(0, 60).join('; ')}${formulas.length > 60 ? `; and ${formulas.length - 60} more` : ''}` : '',
      ]
        .filter(Boolean)
        .join('\n');
    })
    .join('\n\n');
}
