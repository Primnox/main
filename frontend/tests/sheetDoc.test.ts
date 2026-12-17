import { writeFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { sheetAsXlsx } from '../src/lib/sheetXlsx';
import { BLANK_SHEET, asText, chartData, fill, moved, readSheet, renameSheet, setBorders, setCells, setLook, shift, sortRows, worker, writeSheet, type SheetChart } from '../src/lib/sheetDoc';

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
