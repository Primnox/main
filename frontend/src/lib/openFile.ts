/* A spreadsheet from the computer, opened as a Primnox sheet: values, formulas, number formats,
 * colours and widths. The file itself is not changed. */
import type { Cell } from '../app/viewer/SheetViewer';
import { csvOpen } from '../web/office/csv';
import { workbook } from '../web/office/sheet';
import { Live, Zip } from '../web/office/zip';
import { at, writeSheet, type CellLook, type SheetCell, type SheetPage } from './sheetDoc';

const ROWS = 2000;
const COLS = 60;
/** How wide Excel makes a column nobody has touched. */
const PLAIN = 64;

function lookOf(c: Cell, fmt: string): CellLook | undefined {
  const s: CellLook = {};
  if (c.b) s.b = 1;
  if (c.i) s.i = 1;
  if (c.x) s.x = 1;
  if (c.a) s.a = c.a === 'left' ? 'l' : c.a === 'right' ? 'r' : 'c';
  if (c.c && /^#[0-9a-f]{6}$/i.test(c.c)) s.fg = c.c;
  if (c.bg && /^#[0-9a-f]{6}$/i.test(c.bg)) s.bg = c.bg;
  if (c.top || c.u) s.bd = `${c.top ? 't' : ''}${c.u ? 'b' : ''}`;
  if (fmt && !/^general$/i.test(fmt)) s.f = fmt;
  return Object.keys(s).length ? s : undefined;
}

/** What is in the file, and a sentence about anything left behind. Throws one a person can act on. */
export async function openSheet(name: string, bytes: Uint8Array): Promise<{ title: string; content: string; left: string }> {
  const title = name.replace(/\.[^.]+$/, '').slice(0, 120) || 'Sheet';
  const sheets: SheetPage[] = [];
  let cut = false;
  if (/\.(csv|tsv)$/i.test(name)) {
    const csv = csvOpen(bytes, name);
    const cells: Record<string, SheetCell> = {};
    csv.rows.slice(0, ROWS).forEach((row, r) => row.slice(0, COLS).forEach((t, c) => {
      // A file of data holds values: something in it that starts with = is words, not a formula to run.
      if (t) cells[at(r + 1, c + 1)] = { t: t.startsWith('=') ? `'${t}` : t };
    }));
    cut = csv.rows.length > ROWS || csv.rows.some((r) => r.length > COLS);
    sheets.push({ name: title.slice(0, 31), cells, rows: 100, cols: 26 });
  } else if (/\.xls[xm]$/i.test(name)) {
    const zip = new Zip(bytes);
    zip.live = new Live();
    const { sheets: made, book } = await workbook(zip, ROWS, COLS);
    for (const s of made) {
      const g = s.grid;
      if (!g) continue;
      const page = book!.pages.get(s.name)!;
      const cells: Record<string, SheetCell> = {};
      g.rows.forEach((row, r) => row.forEach((c, i) => {
        if (!c) return;
        const raw = page.cells.get(r + 1)?.get(i + 1);
        const fmt = raw ? book!.formats[raw.style] ?? '' : '';
        const t = c.e ?? c.t ?? '';
        const look = lookOf(c, fmt);
        // Words that read as a number or a formula stay words.
        const typed = typeof raw?.v === 'string' && !raw.f && !raw.n && /^[+\-.\d₹$€£]/.test(t) ? `'${t}` : t;
        if (t || look) cells[at(r + 1, i + 1)] = { ...(t ? { t: typed } : {}), ...(look ? { s: look } : {}) };
      }));
      const w = Object.fromEntries(g.widths.map((px, i) => [i + 1, px] as const).filter(([, px]) => px > 0 && Math.abs(px - PLAIN) > 2).map(([i, px]) => [i, Math.max(40, px)]));
      cut ||= g.cut;
      sheets.push({ name: s.name.slice(0, 31), cells, rows: 100, cols: 26, ...(Object.keys(w).length ? { w } : {}), ...(g.freeze[0] ? { freeze: Math.min(10, g.freeze[0]) } : {}) });
    }
  } else throw new Error('Choose an Excel (.xlsx) or CSV file.');
  if (!sheets.length) throw new Error('There is no sheet in that file to open.');
  return { title, content: writeSheet({ v: 1, sheets }), left: cut ? `Only the first ${ROWS.toLocaleString()} rows and ${COLS} columns of each sheet were opened.` : '' };
}
