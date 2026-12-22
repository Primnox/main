import { writeFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { sheetAsXlsx } from '../src/lib/sheetXlsx';
import { BLANK_SHEET, SHEET, asText, chartData, fill, firstCells, moved, readSheet, renameSheet, setBorders, setCells, setLook, shift, sortRows, worker, writeSheet, type SheetChart } from '../src/lib/sheetDoc';

const F = () => readSheet(JSON.stringify({ sheets: [{ name: 'Trip', rows: [['Item', 'Cost'], ['Bus', '₹1,200'], ['Rope', '₹2,500'], ['Total', '=SUM(B2:B3)']] }, { name: 'Two', rows: [['=Trip!B4*2']] }] }));
const show = (f = F(), s = 'Trip') => (ref: [number, number]) => worker(f).show(s, ...ref).text;

describe('a sheet', () => {
  it('works out what is typed, and a total of money is money', () => {
    expect(show()([4, 2])).toBe('₹3,700');
    expect(show(F(), 'Two')([1, 1])).toBe('₹7,400');
    const f = setCells(F(), 0, [{ r: 2, c: 2, text: '₹1,000' }]);
    expect(show(f)([4, 2])).toBe('₹3,500');
    expect(show()([4, 2])).toBe('₹3,700'); // the old one is untouched
  });
  it('says what is wrong, and never goes round in circles', () => {
    const f = setCells(F(), 0, [{ r: 1, c: 4, text: '=D2' }, { r: 2, c: 4, text: '=D1' }, { r: 3, c: 4, text: '=1/0' }, { r: 4, c: 4, text: '=SUM(' }, { r: 5, c: 4, text: '=Gone!A1' }]);
    expect([1, 2, 3, 4, 5].map((r) => worker(f).show('Trip', r, 4).text)).toEqual(['#LOOP!', '#LOOP!', '#DIV/0!', '#ERROR!', '#REF!']);
    expect(worker(f).show('Trip', 3, 4).bad).toMatch(/divides by zero/);
  });
  it('is written a cell to a line and reads back the same', () => {
    const f = setLook(F(), 0, { r1: 1, c1: 1, r2: 1, c2: 2 }, { b: 1 });
    expect(writeSheet(f)).toContain('"B4":{"t":"=SUM(B2:B3)"}\n');
    expect(readSheet(writeSheet(f))).toEqual(f);
    expect(readSheet(BLANK_SHEET).sheets[0]).toMatchObject({ name: 'Sheet1', rows: 100, cols: 26 });
  });
  it('moves formulas when rows and columns come and go, on every sheet', () => {
    const inRow = shift(F(), 0, 'r', 3, 1);
    expect(inRow.sheets[0]!.cells.B5!.t).toBe('=SUM(B2:B4)');
    expect(inRow.sheets[1]!.cells.A1!.t).toBe('=Trip!B5*2');
    expect(shift(F(), 0, 'r', 3, -1).sheets[0]!.cells.B3!.t).toBe('=SUM(B2:B2)');
    expect(shift(F(), 0, 'c', 1, -1).sheets[0]!.cells.A4!.t).toBe('=SUM(A2:A3)');
    expect(shift(F(), 0, 'r', 4, -1).sheets[1]!.cells.A1!.t).toBe('=#REF!*2');
    expect(moved('=A1+$A$1&"B2"&LOG10(C3)', 1, 1)).toBe('=B2+$A$1&"B2"&LOG10(D4)');
  });
  it('fills a series, sorts whole rows, draws borders', () => {
    let f = setCells(F(), 0, [{ r: 1, c: 5, text: '1' }, { r: 2, c: 5, text: '3' }]);
    f = fill(f, 0, { r1: 1, c1: 5, r2: 2, c2: 5 }, { r1: 1, c1: 5, r2: 4, c2: 5 });
    expect([1, 2, 3, 4].map((r) => f.sheets[0]!.cells[`E${r}`]!.t)).toEqual(['1', '3', '5', '7']);
    const s = sortRows(F(), 0, { r1: 2, c1: 1, r2: 3, c2: 2 }, 2, true);
    expect([s.sheets[0]!.cells.A2!.t, s.sheets[0]!.cells.A3!.t]).toEqual(['Rope', 'Bus']);
    expect(setBorders(F(), 0, { r1: 1, c1: 1, r2: 2, c2: 2 }, 'box').sheets[0]!.cells.A1!.s!.bd).toBe('tl');
  });
  it('renames a sheet wherever it is named, and copies and draws what it shows', () => {
    expect(renameSheet(F(), 0, 'My trip').sheets[1]!.cells.A1!.t).toBe("='My trip'!B4*2");
    expect(asText(F(), 0, { r1: 1, c1: 1, r2: 2, c2: 2 }, ',')).toBe('Item,Cost\nBus,"₹1,200"');
    const ch: SheetChart = { id: '1', kind: 'column', range: 'A1:B3', title: '', x: 0, y: 0 };
    expect(chartData(F(), 0, ch, ['#f00'])).toMatchObject({ cats: ['Bus', 'Rope'], series: [{ name: 'Cost', values: [1200, 2500] }] });
  });
});

describe('saved as Excel', () => {
  it('keeps values, formulas and looks (opened by openpyxl and Microsoft\u2019s schemas in test_office_edited.py)', async () => {
    let f = setLook(F(), 0, { r1: 1, c1: 1, r2: 1, c2: 2 }, { b: 1, i: 1, u: 1, x: 1, bg: '#d9dbf7', fg: '#e5646a', a: 'c' });
    f = setBorders(f, 0, { r1: 1, c1: 1, r2: 4, c2: 2 }, 'all');
    f = setCells(f, 0, [{ r: 6, c: 1, text: '=1/0' }, { r: 6, c: 2, text: '="a"&"<b>"' }, { r: 7, c: 1, cell: { k: 'list', o: ['To do', 'Done, "really"'], t: 'To do' } }, { r: 7, c: 2, cell: { k: 'check', t: 'TRUE' } }, { r: 8, c: 1, text: '3 Apr 2026' }]);
    f.sheets[0]!.freeze = 1;
    f.sheets[0]!.w = { 2: 180 };
    const b = await new Promise<Uint8Array>((ok) => { void sheetAsXlsx(f).then((x) => { const r = new FileReader(); r.onload = () => ok(new Uint8Array(r.result as ArrayBuffer)); r.readAsArrayBuffer(x); }); });
    expect(String.fromCharCode(b[0]!, b[1]!)).toBe('PK');
    if (process.env.OFFICE_OUT) writeFileSync(`${process.env.OFFICE_OUT}/made-sheet.xlsx`, b);
  });
});

describe('a sheet as a model wrote it', () => {
  const rows = [['Item', 'Category', 'Planned'], ['Stay, 3 nights, 1,200 a head a night', 'Stay', 18000], ['Food', 'Food', 14000], [], ['Every figure is an estimate for five people over four days, and none is a quote.']];
  const page = (more: object = {}) => readSheet(JSON.stringify({ sheets: [{ name: 'Costs', rows, ...more }] })).sheets[0]!;
  const chart = { kind: 'bar', range: 'A1:C3', title: 'Where it goes' };
  /** Whether the chart lies on a cell with something in it. */
  const covers = (p: ReturnType<typeof page>) => {
    const lefts = [0, 0];
    for (let c = 1; c <= p.cols; c++) lefts[c + 1] = lefts[c]! + (p.w?.[c] ?? SHEET.wide);
    return Object.keys(p.cells).some((ref) => {
      const [c, r] = [ref.charCodeAt(0) - 64, Number(ref.slice(1))];
      return p.charts!.some((ch) => lefts[c]! < ch.x + SHEET.chart.w && lefts[c + 1]! > ch.x && SHEET.head + (r - 1) * SHEET.row < ch.y + SHEET.chart.h && SHEET.head + r * SHEET.row > ch.y);
    });
  };

  it('gives a long name the width it needs, and a note by itself none', () => {
    const p = page();
    expect(p.w![1]).toBeGreaterThan(250);
    expect(p.w![1]).toBeLessThanOrEqual(360);
    expect(p.w![2]).toBeUndefined();
  });
  it('leaves the widths of a sheet a person has saved', () => {
    const saved = JSON.parse(writeSheet(readSheet(JSON.stringify({ sheets: [{ name: 'A', cells: { A1: { t: rows[1]![0] }, B1: { t: 'x' } } }] }))));
    expect(readSheet(JSON.stringify(saved)).sheets[0]!.w).toBeUndefined();
    expect(page({ w: { 1: 90 } }).w).toEqual({ 1: 90 });
  });
  it('moves a chart off the numbers, and puts one where there is room when no place is given', () => {
    expect(covers(page({ charts: [{ ...chart, x: 320, y: 40 }] }))).toBe(false);
    const two = page({ charts: [chart, chart] });
    expect(covers(two)).toBe(false);
    expect(two.charts![1]!.y).toBeGreaterThanOrEqual(two.charts![0]!.y + SHEET.chart.h);
    // Beside a long table, not two screens below it.
    const long = readSheet(JSON.stringify({ sheets: [{ name: 'L', rows: Array.from({ length: 60 }, (_, i) => [`Row ${i}`, i]), charts: [{ ...chart, range: 'A1:B60' }] }] })).sheets[0]!;
    expect(long.charts![0]!.y).toBeLessThan(100);
    expect(long.charts![0]!.x).toBeGreaterThan(200);
  });
  it('keeps a chart where a clear place was given, or where the person put it', () => {
    expect(page({ charts: [{ ...chart, x: 900, y: 60 }] }).charts![0]).toMatchObject({ x: 900, y: 60 });
    expect(page({ charts: [{ ...chart, id: 'k3x', x: 50, y: 40 }] }).charts![0]).toMatchObject({ x: 50, y: 40 });
  });
});

describe('a sheet seen small, and its chart', () => {
  const file = JSON.stringify({ sheets: [{ name: 'Costs', rows: [[{ t: 'Item', s: { bg: '#d9dbf7', b: 1 } }, { t: 'Kind', s: { bg: '#20263a' } }, 'Planned'], ['Stay', 'Bed', { t: '18000', s: { f: '₹#,##0' } }], ['Food', 'Meals', 14000]] }] });
  it('has words that can be read on the colour of their cell', () => {
    const [head, row] = firstCells(file);
    expect(head!.map((c) => c.text)).toEqual(['Item', 'Planned']);
    expect(row!.map((c) => !!c.num)).toEqual([false, true]);
    expect(head![0]!.look).toMatchObject({ backgroundColor: '#d9dbf7', color: '#15151a' });
    // Only words: the first of them. Dark cells get light ones.
    const words = firstCells(JSON.stringify({ sheets: [{ rows: [['A', { t: 'B', s: { bg: '#20263a' } }, 'C', 'D']] }] }));
    expect(words[0]!.map((c) => c.text)).toEqual(['A', 'B', 'C']);
    expect(words[0]![1]!.look.color).toBe('#ffffff');
  });
  it('shows the names and the numbers beside them, and not a column still at nought', () => {
    const trip = JSON.stringify({ sheets: [{ rows: [['Item', 'Kind', 'Planned', 'Spent', 'Left'], ['Stay', 'Bed', 18000, 0, '=C2-D2']] }] });
    expect(firstCells(trip)[0]!.map((c) => c.text)).toEqual(['Item', 'Planned', 'Left']);
    expect(firstCells(trip, 7, 2)[1]!.map((c) => c.text)).toEqual(['Stay', '18000']);
    // A short table goes on as empty lines, and an empty sheet has none to show.
    expect(firstCells(trip, 9)).toHaveLength(9);
    expect(firstCells(BLANK_SHEET)).toEqual([]);
  });
  it('draws no bar for a column of words', () => {
    const f = readSheet(file);
    const drawn = chartData(f, 0, { id: 'a', kind: 'bar', range: 'A1:C3', title: '', x: 0, y: 0 }, ['#f00', '#0f0']);
    expect(drawn.series).toEqual([{ name: 'Planned', color: '#f00', values: [18000, 14000] }]);
    expect(drawn).toMatchObject({ cats: ['Stay', 'Food'], fmt: '₹#,##0' });
    // Nothing but words: still a chart to look at, not a crash.
    expect(chartData(f, 0, { id: 'b', kind: 'column', range: 'A1:B3', title: '', x: 0, y: 0 }, ['#f00']).series).toHaveLength(1);
  });
});
