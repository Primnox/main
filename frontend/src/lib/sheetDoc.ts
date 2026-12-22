/* A spreadsheet made in Primnox: what it holds, what its formulas come to, and how it changes.
 * Kept as JSON with a cell to a line, so the history shows the cell that changed and the model can
 * change one without writing the rest. Formulas, number formats and what typing "₹1,200" means are
 * the same code that edits Excel files (web/office). */
import { Bad, evaluate, read, type Value } from '../web/office/calc';
import { typedValue } from '../web/office/cells';
import { letters, place, shown } from '../web/office/sheet';

export type CellLook = {
  b?: 1; i?: 1; u?: 1; x?: 1;
  /** Where the words sit. Numbers go right by themselves. */
  a?: 'l' | 'c' | 'r';
  fg?: string; bg?: string;
  /** An Excel number format. */
  f?: string;
  /** Which sides have a line: any of t r b l. */
  bd?: string;
};
export type SheetCell = { /** As it was typed; a formula starts with =. */ t?: string; s?: CellLook; /** A box to tick, or a choice from `o`. */ k?: 'check' | 'list' | 'date' | 'person'; o?: string[] };
export type SheetChart = { id: string; kind: 'column' | 'bar' | 'line' | 'area' | 'pie'; range: string; title: string; x: number; y: number };
export type SheetPage = { name: string; cells: Record<string, SheetCell>; w?: Record<string, number>; rows: number; cols: number; freeze?: number; charts?: SheetChart[] };
export type SheetFile = { v: 1; sheets: SheetPage[] };
export type Area = { r1: number; c1: number; r2: number; c2: number };

export const at = (r: number, c: number) => `${letters(c)}${r}`;
export const areaName = (a: Area) => (a.r1 === a.r2 && a.c1 === a.c2 ? at(a.r1, a.c1) : `${at(a.r1, a.c1)}:${at(a.r2, a.c2)}`);
export function readArea(text: string): Area | null {
  const m = /^\$?([A-Za-z]{1,3})\$?(\d{1,7})(?::\$?([A-Za-z]{1,3})\$?(\d{1,7}))?$/.exec(text.trim());
  if (!m) return null;
  const [r1, c1] = place(`${m[1]}${m[2]}`.toUpperCase());
  const [r2, c2] = m[3] ? place(`${m[3]}${m[4]}`.toUpperCase()) : [r1, c1];
  return { r1: Math.min(r1, r2), c1: Math.min(c1, c2), r2: Math.max(r1, r2), c2: Math.max(c1, c2) };
}

const blank = (name: string): SheetPage => ({ name, cells: {}, rows: 100, cols: 26 });
export const BLANK_SHEET = JSON.stringify({ v: 1, sheets: [{ name: 'Sheet1', cells: {} }] });

/** What the editor draws with: a row, the letters above them, a column nobody has sized, a chart. */
export const SHEET = { row: 29, head: 28, wide: 108, chart: { w: 440, h: 300 } } as const;
/** About what `text` takes in the sheet's type, with the room at its sides. */
export const widthFor = (text: string): number => Math.ceil(text.length * 7.3) + 18;

/* A model gives a table and no widths, and "Stay, 3 nights, ₹1,200 a head" was cut at "Stay, 3 nigh…".
 * Only what it wrote as `rows`: a sheet a person has saved keeps the widths they left. */
function natural(page: SheetPage): Record<string, number> {
  const inRow = new Map<number, number>();
  const all = Object.entries(page.cells).map(([ref, c]) => ({ at: place(ref), c }));
  for (const { at: [r] } of all) inRow.set(r, (inRow.get(r) ?? 0) + 1);
  const w: Record<string, number> = {};
  for (const { at: [r, c], c: cell } of all) {
    // A line by itself is a note: it runs on over the empty cells beside it (SheetEditor).
    if (!cell.t || cell.t.startsWith('=') || inRow.get(r) === 1) continue;
    const need = Math.min(360, widthFor(cell.t) + (cell.s?.b || r === 1 ? 6 : 0));
    if (need > (w[c] ?? SHEET.wide)) w[c] = need;
  }
  return w;
}

/* Where a chart goes when nobody has said, or when a model said a place that is on the numbers (it
 * can't see the sheet; ours was "x 300, y 60" in the example it was given, and it was copied). Under a
 * short table, where a narrow panel shows it; beside a long one. A chart the editor has saved has an
 * `id`, and is left where the person put it. */
function placeCharts(page: SheetPage, raw: Partial<SheetChart>[]): SheetChart[] {
  const lefts = [0, 0];
  for (let c = 1; c <= page.cols; c++) lefts[c + 1] = lefts[c]! + (page.w?.[c] ?? SHEET.wide);
  const { row, head, chart } = SHEET;
  const filled = Object.entries(page.cells).filter(([, c]) => c.t !== undefined || c.k).map(([ref]) => place(ref));
  const [h, w] = size(page);
  const done: SheetChart[] = [];
  const free = (x: number, y: number) =>
    !filled.some(([r, c]) => lefts[c]! < x + chart.w && lefts[c + 1]! > x && head + (r - 1) * row < y + chart.h && head + r * row > y)
    && !done.some((d) => d.x < x + chart.w && d.x + chart.w > x && d.y < y + chart.h && d.y + chart.h > y);
  for (const [i, c] of raw.entries()) {
    const given = typeof c.x === 'number' && typeof c.y === 'number';
    let [x, y] = [Number(c.x) || 40, Number(c.y) || 40];
    if (c.id === undefined && !(given && free(x, y))) {
      [x, y] = h <= 18 ? [24, head + (h + 1) * row] : [(lefts[w + 1] ?? 0) + 24, head + 12];
      while (!free(x, y)) y += chart.h + 16;
    }
    done.push({ id: String(c.id ?? i), kind: c.kind ?? 'column', range: c.range!, title: c.title ?? '', x, y });
  }
  return done;
}

/** A sheet as it was saved, or as a model wrote it: `rows` of plain values will do. */
export function readSheet(text: string): SheetFile {
  const raw = JSON.parse(text || '{}') as { sheets?: unknown };
  const list = Array.isArray(raw.sheets) && raw.sheets.length ? raw.sheets : [{}];
  const names = new Set<string>();
  return {
    v: 1,
    sheets: list.map((s: Record<string, unknown>, n) => {
      const page = blank(String(s?.name ?? `Sheet${n + 1}`).slice(0, 31) || `Sheet${n + 1}`);
      while (names.has(page.name)) page.name += ' 2';
      names.add(page.name);
      const put = (ref: string, c: unknown) => {
        const cell: SheetCell = c && typeof c === 'object' ? { ...(c as SheetCell) } : { t: String(c ?? '') };
        if (cell.t !== undefined) cell.t = String(cell.t);
        if (cell.t === '') delete cell.t;
        if (/^[A-Z]{1,3}[1-9]\d{0,5}$/.test(ref) && Object.keys(cell).length) page.cells[ref] = cell;
      };
      if (Array.isArray(s?.rows)) s.rows.forEach((row: unknown, r: number) => Array.isArray(row) && row.forEach((c, i) => put(at(r + 1, i + 1), c)));
      for (const [ref, c] of Object.entries((s?.cells as object) ?? {})) put(ref.toUpperCase(), c);
      const [h, w] = size(page);
      page.rows = Math.max(100, h + 20, typeof s?.rows === 'number' ? s.rows : 0);
      page.cols = Math.max(26, w + 4, typeof s?.cols === 'number' ? s.cols : 0);
      if (s?.w && typeof s.w === 'object') page.w = s.w as Record<string, number>;
      else if (Array.isArray(s?.rows)) {
        const w = natural(page);
        if (Object.keys(w).length) page.w = w;
      }
      if (typeof s?.freeze === 'number' && s.freeze > 0) page.freeze = Math.min(10, s.freeze);
      if (Array.isArray(s?.charts)) page.charts = (s.charts as SheetChart[]).filter((c) => c && readArea(c.range ?? ''));
      if (page.charts) page.charts = placeCharts(page, page.charts);
      return page;
    }),
  };
}
export function writeSheet(f: SheetFile): string {
  const order = (a: string, b: string) => { const [p, q] = [place(a), place(b)]; return p[0] - q[0] || p[1] - q[1]; };
  return `{"v":1,"sheets":[\n${f.sheets.map((s) => {
    const { cells, rows, cols, ...rest } = s;
    const more = { ...rest, ...(rows > 100 ? { rows } : {}), ...(cols > 26 ? { cols } : {}) };
    return `${JSON.stringify(more).slice(0, -1)},"cells":{\n${Object.keys(cells).sort(order).map((k) => `"${k}":${JSON.stringify(cells[k])}`).join(',\n')}\n}}`;
  }).join(',\n')}\n]}\n`;
}

/** How far down and across there is anything. */
export function size(p: SheetPage): [number, number] {
  let [h, w] = [0, 0];
  for (const [k, c] of Object.entries(p.cells)) {
    if (c.t === undefined && !c.k) continue;
    const [r, col] = place(k);
    h = Math.max(h, r);
    w = Math.max(w, col);
  }
  return [h, w];
}

export type Shown = { text: string; v: Value; num: boolean; bad?: string };
/** Works out cells as they are asked for, once each. Make a new one after a change. */
export function worker(f: SheetFile) {
  const pages = new Map(f.sheets.map((s) => [s.name, s]));
  const byName = (n: string) => pages.get(n) ?? f.sheets.find((s) => s.name.toLowerCase() === n.toLowerCase());
  const done = new Map<string, { v: Value; fmt: string }>();
  const doing = new Set<string>();
  const sizes = new Map<string, [number, number]>();
  const value = (sheet: string, r: number, c: number): { v: Value; fmt: string } => {
    const page = byName(sheet);
    if (!page) return { v: new Bad('#REF!'), fmt: '' };
    const key = `${page.name}\n${r},${c}`;
    const was = done.get(key);
    if (was) return was;
    const cell = page.cells[at(r, c)];
    let fmt = cell?.s?.f ?? '';
    let v: Value = null;
    if (cell?.t?.startsWith('=') && cell.t.length > 1) {
      if (doing.has(key)) return { v: new Bad('#LOOP!'), fmt: '' };
      doing.add(key);
      try {
        const tree = read(cell.t, page.name);
        v = evaluate(tree, (s, y, x) => {
          const got = value(s, y, x);
          // A total of money is money.
          if (!fmt && got.fmt && typeof got.v === 'number') fmt = got.fmt;
          return got.v;
        }, (s) => {
          const p = byName(s);
          if (!p) return [1, 1];
          if (!sizes.has(p.name)) sizes.set(p.name, size(p));
          return sizes.get(p.name)!;
        }) ?? 0;
        if (/\bCOUNT|LEN\(|ROWS?\(/i.test(cell.t) && !cell.s?.f) fmt = '';
      } catch (e) {
        v = e instanceof Bad ? e : new Bad('#ERROR!');
      }
      doing.delete(key);
    } else if (cell?.k === 'check') v = /^true$/i.test(cell.t ?? '');
    else if (cell?.t !== undefined) {
      const n = fmt === '@' ? null : typedValue(cell.t, fmt);
      if (!n) v = cell.t.replace(/^'(?=.)/, '');
      else {
        v = n.bool !== undefined ? n.bool : n.v;
        fmt ||= n.fmt ?? '';
      }
    }
    const out = { v, fmt };
    done.set(key, out);
    return out;
  };
  return {
    value: (sheet: string, r: number, c: number) => value(sheet, r, c).v,
    format: (sheet: string, r: number, c: number) => value(sheet, r, c).fmt,
    show(sheet: string, r: number, c: number): Shown {
      const { v, fmt } = value(sheet, r, c);
      if (v === null) return { text: '', v, num: false };
      if (v instanceof Bad) return { text: v.code, v, num: false, bad: WHY[v.code] ?? 'This formula can’t be worked out.' };
      if (typeof v === 'number') return { text: shown(v, fmt || 'General'), v, num: true };
      return { text: typeof v === 'boolean' ? (v ? 'TRUE' : 'FALSE') : v, v, num: false };
    },
  };
}
const WHY: Record<string, string> = {
  '#DIV/0!': 'This divides by zero or by an empty cell.', '#REF!': 'This points at a cell or a sheet that is gone.', '#NAME?': 'There is a word in this formula that isn’t a function Primnox knows.',
  '#VALUE!': 'This does sums on a cell that holds words.', '#N/A': 'What this looks for wasn’t found.', '#LOOP!': 'This formula depends on itself.', '#ERROR!': 'This formula isn’t finished, or uses something Primnox can’t work out.',
};

// ── moving formulas ─────────────────────────────────────────────────────────
const REF = /("(?:[^"]|"")*")|((?:'(?:[^']|'')+'|[A-Za-z_][\w.]*)!)?(\$?)([A-Za-z]{1,3})(\$?)(\d{1,7})(?![\w(])/g;
const inner = (sheet?: string) => sheet?.slice(0, -1).replace(/^'|'$/g, '').replace(/''/g, "'");
/** A formula copied somewhere else: what isn't held with $ moves with it. */
export const moved = (f: string, dr: number, dc: number) =>
  !f.startsWith('=') ? f : f.replace(REF, (all, str, sheet = '', a, col, b, row) => {
    if (str) return all;
    const c = a ? 0 : dc;
    const r = b ? 0 : dr;
    const [y, x] = place(`${col.toUpperCase()}${row}`);
    return y + r < 1 || x + c < 1 ? '#REF!' : `${sheet}${a}${letters(x + c)}${b}${y + r}`;
  });
/** A formula after rows or columns went in (by > 0) or out of a sheet. */
function shifted(f: string, home: string, sheet: string, axis: 'r' | 'c', from: number, by: number): string {
  if (!f.startsWith('=')) return f;
  const one = (n: number, end: boolean) => (n < from ? n : by < 0 && n < from - by ? (end ? from - 1 : from) : n + by);
  // Ranges first, so one whose end is deleted shrinks and isn't lost.
  const done = f.replace(/("(?:[^"]|"")*")|((?:'(?:[^']|'')+'|[A-Za-z_][\w.]*)!)?(\$?)([A-Za-z]{1,3})(\$?)(\d{1,7})(?::(\$?)([A-Za-z]{1,3})(\$?)(\d{1,7}))?(?![\w(])/g,
    (all, str, sh = '', a, col, b, row, a2, col2, b2, row2) => {
      if (str || (inner(sh) || home).toLowerCase() !== sheet.toLowerCase()) return all;
      const [r, c] = place(`${col.toUpperCase()}${row}`);
      const gone = (n: number) => by < 0 && n >= from && n < from - by;
      if (!col2) return gone(axis === 'r' ? r : c) ? '#REF!' : `${sh}${a}${letters(axis === 'c' ? one(c, false) : c)}${b}${axis === 'r' ? one(r, false) : r}`;
      const [r2, c2] = place(`${col2.toUpperCase()}${row2}`);
      if (gone(axis === 'r' ? r : c) && gone(axis === 'r' ? r2 : c2)) return '#REF!';
      return `${sh}${a}${letters(axis === 'c' ? one(c, false) : c)}${b}${axis === 'r' ? one(r, false) : r}:${a2}${letters(axis === 'c' ? one(c2, true) : c2)}${b2}${axis === 'r' ? one(r2, true) : r2}`;
    });
  return done;
}

// ── changes. Each gives a new file and leaves the old one as it was, which is what Undo keeps. ──
const withPage = (f: SheetFile, n: number, p: SheetPage): SheetFile => ({ ...f, sheets: f.sheets.map((s, i) => (i === n ? p : s)) });
const each = (a: Area, go: (r: number, c: number) => void) => { for (let r = a.r1; r <= a.r2; r++) for (let c = a.c1; c <= a.c2; c++) go(r, c); };

export function setCells(f: SheetFile, n: number, changes: { r: number; c: number; cell?: Partial<SheetCell>; text?: string }[]): SheetFile {
  const p = f.sheets[n]!;
  const cells = { ...p.cells };
  let [rows, cols] = [p.rows, p.cols];
  for (const { r, c, cell, text } of changes) {
    const next: SheetCell = { ...cells[at(r, c)], ...cell };
    if (text !== undefined) next.t = text;
    if (!next.t) delete next.t;
    for (const k of Object.keys(next) as (keyof SheetCell)[]) if (next[k] === undefined) delete next[k];
    if (next.s && !Object.keys(next.s).length) delete next.s;
    if (Object.keys(next).length) cells[at(r, c)] = next;
    else delete cells[at(r, c)];
    rows = Math.max(rows, r + 20);
    cols = Math.max(cols, c + 2);
  }
  return withPage(f, n, { ...p, cells, rows, cols });
}
export function setLook(f: SheetFile, n: number, a: Area, look: Partial<CellLook>): SheetFile {
  const out: Parameters<typeof setCells>[2] = [];
  each(a, (r, c) => {
    const s: CellLook = { ...f.sheets[n]!.cells[at(r, c)]?.s, ...look };
    for (const k of Object.keys(s) as (keyof CellLook)[]) if (s[k] === undefined) delete s[k];
    out.push({ r, c, cell: { s } });
  });
  return setCells(f, n, out);
}
export function setBorders(f: SheetFile, n: number, a: Area, how: 'all' | 'box' | 'none'): SheetFile {
  const out: Parameters<typeof setCells>[2] = [];
  each(a, (r, c) => {
    const bd = how === 'all' ? 'trbl' : how === 'none' ? undefined : `${r === a.r1 ? 't' : ''}${c === a.c2 ? 'r' : ''}${r === a.r2 ? 'b' : ''}${c === a.c1 ? 'l' : ''}` || undefined;
    const s = { ...f.sheets[n]!.cells[at(r, c)]?.s, bd };
    if (!bd) delete s.bd;
    out.push({ r, c, cell: { s } });
  });
  return setCells(f, n, out);
}
/** Rows or columns put in before `from`, or (by < 0) taken out from there on. */
export function shift(f: SheetFile, n: number, axis: 'r' | 'c', from: number, by: number): SheetFile {
  const target = f.sheets[n]!;
  const step = (x: number) => (x < from ? x : by < 0 && x < from - by ? null : x + by);
  return {
    ...f,
    sheets: f.sheets.map((s, i) => {
      const cells: Record<string, SheetCell> = {};
      for (const [k, cell] of Object.entries(s.cells)) {
        const t = cell.t?.startsWith('=') ? shifted(cell.t, s.name, target.name, axis, from, by) : cell.t;
        const next = t === cell.t ? cell : { ...cell, t };
        if (i !== n) {
          cells[k] = next;
          continue;
        }
        const [r, c] = place(k);
        const to = step(axis === 'r' ? r : c);
        if (to !== null) cells[axis === 'r' ? at(to, c) : at(r, to)] = next;
      }
      if (i !== n) return { ...s, cells };
      const w = axis === 'c' && s.w ? Object.fromEntries(Object.entries(s.w).flatMap(([k, v]) => { const to = step(Number(k)); return to === null ? [] : [[to, v]]; })) : s.w;
      const charts = s.charts?.map((c) => ({ ...c, range: shifted(`=${c.range}`, s.name, s.name, axis, from, by).slice(1) })).filter((c) => readArea(c.range));
      return { ...s, cells, ...(w ? { w } : {}), ...(charts ? { charts } : {}), rows: axis === 'r' ? Math.max(20, s.rows + by) : s.rows, cols: axis === 'c' ? Math.max(5, s.cols + by) : s.cols };
    }),
  };
}
/** Rows put in order by one column. Formulas go with their row. */
export function sortRows(f: SheetFile, n: number, a: Area, by: number, down: boolean): SheetFile {
  const p = f.sheets[n]!;
  const w = worker(f);
  const rows = Array.from({ length: a.r2 - a.r1 + 1 }, (_, i) => a.r1 + i);
  const rank = (v: Value) => (v === null || v === '' ? 3 : typeof v === 'number' ? 0 : typeof v === 'string' ? 1 : 2);
  const sorted = rows.map((r) => ({ r, v: w.value(p.name, r, by) })).sort((x, y) => {
    const [i, j] = [rank(x.v), rank(y.v)];
    if (i !== j) return i === 3 || j === 3 ? i - j : (i - j) * (down ? -1 : 1);
    const d = typeof x.v === 'number' && typeof y.v === 'number' ? x.v - y.v : String(x.v).localeCompare(String(y.v), undefined, { numeric: true, sensitivity: 'base' });
    return d * (down ? -1 : 1) || x.r - y.r;
  });
  const cells = { ...p.cells };
  each(a, (r, c) => delete cells[at(r, c)]);
  sorted.forEach(({ r }, i) => {
    for (let c = a.c1; c <= a.c2; c++) {
      const cell = p.cells[at(r, c)];
      if (cell) cells[at(a.r1 + i, c)] = cell.t?.startsWith('=') ? { ...cell, t: moved(cell.t, a.r1 + i - r, 0) } : cell;
    }
  });
  return withPage(f, n, { ...p, cells });
}
/** Drags a block out over more cells: 1, 2 goes on to 3; formulas follow. */
export function fill(f: SheetFile, n: number, from: Area, to: Area): SheetFile {
  const p = f.sheets[n]!;
  const out: Parameters<typeof setCells>[2] = [];
  const down = to.r2 > from.r2 || to.r1 < from.r1;
  const [h, wide] = [from.r2 - from.r1 + 1, from.c2 - from.c1 + 1];
  each(to, (r, c) => {
    if (r >= from.r1 && r <= from.r2 && c >= from.c1 && c <= from.c2) return;
    const mod = (x: number, m: number) => ((x % m) + m) % m;
    const [sr, sc] = [from.r1 + mod(r - from.r1, h), from.c1 + mod(c - from.c1, wide)];
    const cell = p.cells[at(sr, sc)];
    const line = down ? Array.from({ length: h }, (_, i) => p.cells[at(from.r1 + i, sc)]?.t) : Array.from({ length: wide }, (_, i) => p.cells[at(sr, from.c1 + i)]?.t);
    const nums = line.map((x) => (x && /^-?\d+(\.\d+)?$/.test(x) ? Number(x) : NaN));
    let t = cell?.t?.startsWith('=') ? moved(cell.t, r - sr, c - sc) : cell?.t;
    if (nums.length > 1 && nums.every((x) => !Number.isNaN(x))) {
      const gap = nums[1]! - nums[0]!;
      if (nums.every((x, i) => !i || Math.abs(x - nums[i - 1]! - gap) < 1e-9)) t = String(Number((nums[0]! + gap * (down ? r - from.r1 : c - from.c1)).toPrecision(12)));
    }
    out.push({ r, c, cell: cell ? { ...cell, t } : { t: undefined, s: undefined, k: undefined, o: undefined } });
  });
  return setCells(f, n, out);
}
export function renameSheet(f: SheetFile, n: number, name: string): SheetFile {
  const old = f.sheets[n]!.name;
  const said = /^[A-Za-z_]\w*$/.test(name) ? name : `'${name.replace(/'/g, "''")}'`;
  return { ...f, sheets: f.sheets.map((s, i) => ({
    ...s, name: i === n ? name : s.name,
    cells: Object.fromEntries(Object.entries(s.cells).map(([k, c]) => [k, c.t?.startsWith('=') ? { ...c, t: c.t.replace(/("(?:[^"]|"")*")|((?:'(?:[^']|'')+'|[A-Za-z_][\w.]*)!)/g, (all, str, sh) => (!str && inner(sh)?.toLowerCase() === old.toLowerCase() ? `${said}!` : all)) } : c])),
  })) };
}
export const addSheet = (f: SheetFile): SheetFile => {
  let n = f.sheets.length + 1;
  while (f.sheets.some((s) => s.name === `Sheet${n}`)) n++;
  return { ...f, sheets: [...f.sheets, blank(`Sheet${n}`)] };
};

/** The numbers a chart draws: the first column names them when it is words, the first row names each set. */
export function chartData(f: SheetFile, n: number, ch: SheetChart, colors: string[]) {
  const a = readArea(ch.range)!;
  const w = worker(f);
  const name = f.sheets[n]!.name;
  const v = (r: number, c: number) => w.value(name, r, c);
  const say = (r: number, c: number) => w.show(name, r, c).text;
  const words = (x: Value) => typeof x === 'string';
  const head = a.r2 > a.r1 && Array.from({ length: a.c2 - a.c1 + 1 }, (_, i) => v(a.r1, a.c1 + i)).some(words) && !words(v(a.r1 + 1, a.c2));
  const r1 = a.r1 + (head ? 1 : 0);
  const named = a.c2 > a.c1 && typeof v(r1, a.c1) !== 'number';
  const c1 = a.c1 + (named ? 1 : 0);
  const rows = Array.from({ length: a.r2 - r1 + 1 }, (_, i) => r1 + i);
  // A column with no numbers in it is no series: "Category" beside "Planned" took half the room of every bar
  // and a line in the key, for nothing. Unless none has any, when an empty chart says so.
  const all = Array.from({ length: a.c2 - c1 + 1 }, (_, i) => c1 + i);
  const told = all.filter((c) => rows.some((r) => typeof v(r, c) === 'number'));
  const from = (told.length ? told : all).slice(0, ch.kind === 'pie' ? 1 : 8);
  const series = from.map((c, i) => ({
    name: head ? say(a.r1, c) : letters(c), color: colors[i % colors.length]!,
    values: rows.map((r) => { const x = v(r, c); return typeof x === 'number' ? x : null; }),
    ...(ch.kind === 'pie' ? { colors: rows.map((_, k) => colors[k % colors.length]!) } : {}),
  }));
  return { kind: ch.kind, cats: rows.map((r) => (named ? say(r, a.c1) : String(r - r1 + 1))), series, title: ch.title, stacked: false, fmt: f.sheets[n]!.cells[at(r1, from[0]!)]?.s?.f };
}

const quote = (t: string, by: string) => (t.includes(by) || /["\n\r]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t);
export function asText(f: SheetFile, n: number, a: Area, by: string): string {
  const w = worker(f);
  return Array.from({ length: a.r2 - a.r1 + 1 }, (_, i) => Array.from({ length: a.c2 - a.c1 + 1 }, (__, j) => quote(w.show(f.sheets[n]!.name, a.r1 + i, a.c1 + j).text, by)).join(by)).join('\n');
}

/** The top-left corner of a sheet, worked out, for a picture of it. */
/** Words that can be read on a colour. */
export const inkOn = (bg: string): string => {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(bg.slice(i, i + 2), 16)) as [number, number, number];
  return 0.299 * r + 0.587 * g + 0.114 * b > 140 ? '#15151a' : '#ffffff';
};
/** The top of a sheet, to be seen small: the names and the numbers beside them. "Category" between the two was
 *  "C…", "S…", "F…" on a phone, and told nobody anything. */
export function firstCells(text: string, rows = 7, cols = 3): { text: string; num?: boolean; look: { fontWeight?: number; backgroundColor?: string; color?: string } }[][] {
  const f = readSheet(text);
  const page = f.sheets[0]!;
  const [h, w] = size(page);
  const work = worker(f);
  // Past the end there are still rows, as on any sheet of paper: a short table was a sheet and a black hole.
  const down = h ? Array.from({ length: rows }, (_, r) => r + 1) : [];
  const across = Array.from({ length: Math.min(w, 12) }, (_, c) => c + 1);
  // A column still all noughts (nothing spent yet) says no more than words would.
  const counts = across.slice(1).filter((c) => down.some((r) => { const x = work.value(page.name, r, c); return typeof x === 'number' && x !== 0; }));
  const picked = [1, ...(counts.length ? counts : across.slice(1))].slice(0, Math.max(1, cols)).sort((a, b) => a - b);
  return down.map((r) =>
    picked.map((c) => {
      const s = page.cells[at(r, c)]?.s;
      const shows = work.show(page.name, r, c);
      const ink = s?.fg ?? (s?.bg ? inkOn(s.bg) : undefined);
      return { text: shows.text, ...(shows.num ? { num: true } : {}), look: { ...(s?.b ? { fontWeight: 700 } : {}), ...(s?.bg ? { backgroundColor: s.bg } : {}), ...(ink ? { color: ink } : {}) } };
    }),
  );
}
