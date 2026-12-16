/* Editing Word, Excel and PowerPoint by hand (web/office/edit.ts). Every file is saved, opened
 * again and read back; with OFFICE_OUT set they are also written there, for the Python
 * libraries and Microsoft's schemas to check (backend/tests/test_office_edited.py). */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import { Bad, evaluate, read, type Value } from '../src/web/office/calc';
import { typedValue } from '../src/web/office/cells';
import { OfficeEdit, type EditView } from '../src/web/office/edit';
import { officePreview, type OfficeKind } from '../src/web/office';
import { Zip } from '../src/web/office/zip';

const bytes = (name: string) => new Uint8Array(readFileSync(path.join(__dirname, 'fixtures/office', name)));
const kindOf = (name: string) => name.split('.').pop() as OfficeKind;
const open = (name: string) => OfficeEdit.open(kindOf(name), bytes(name), name);
/** Saved, and opened again as the viewer opens it. */
async function again(e: OfficeEdit, name: string): Promise<any> {
  const out = await e.save();
  if (process.env.OFFICE_OUT) {
    mkdirSync(process.env.OFFICE_OUT, { recursive: true });
    writeFileSync(path.join(process.env.OFFICE_OUT, name), out);
  }
  return officePreview(kindOf(name), out);
}
const doc = (e: OfficeEdit) => (e.view as Extract<EditView, { kind: 'document' }>).blocks;
const slides = (e: OfficeEdit) => (e.view as Extract<EditView, { kind: 'slides' }>).slides;
const grid = (e: OfficeEdit, sheet: string) => (e.view as Extract<EditView, { kind: 'sheets' }>).sheets.find((s) => s.name === sheet)!.grid!;
const strip = (v: any): any => JSON.parse(JSON.stringify(v, (k, x) => (k === 'at' || k === 'lines' ? undefined : x)));

describe('a file opened for editing and not changed', () => {
  it.each(['real.pptx', 'dark.pptx', 'orders.xlsx', 'trip.xlsx', 'notes.docx'])('%s comes back as it was', async (name) => {
    expect(await again(await open(name), `same-${name}`)).toEqual(await officePreview(kindOf(name), bytes(name)));
  });
});

describe('a Word document', () => {
  it('keeps bold words and links when the words around them change', async () => {
    const e = await open('plan.docx');
    const b = doc(e)[1]!;
    const was = 'Meet at nine sharp by the gate, then open the map.';
    expect(e.textOf(b.at!)).toBe(was);
    for (const [from, to] of [['Meet', 'We meet'], ['nine', 'ten'], ['the map', 'this map']] as const) e.setWords(b.at!, e.textOf(b.at!).replace(from, to));
    expect((await again(e, 'words-plan.docx')).blocks[1].runs).toEqual([{ t: 'We meet at ' }, { t: 'ten sharp', b: 1 }, { t: ' by the gate, then ' }, { t: 'open this map', href: 'https://example.com/map' }, { t: '.' }]);
    // Cut inside the link: both halves still go there.
    await e.split(b.at!, e.textOf(b.at!).indexOf('this map'));
    const back = await again(e, 'link-plan.docx');
    expect(back.blocks.slice(1, 3).map((x: any) => x.runs.filter((y: any) => y.href).map((y: any) => y.t))).toEqual([['open '], ['this map']]);
  });
  it('Enter makes another bullet, Backspace joins it back, and Undo is the file as it was', async () => {
    const e = await open('plan.docx');
    const start = strip(e.view);
    const b = doc(e).find((x) => x.text === 'Water')!;
    const words = e.textOf(b.at!);
    await e.split(b.at!, 4);
    const next = e.caret!.at;
    expect([e.textOf(b.at!), e.textOf(next)]).toEqual([words.slice(0, 4), words.slice(4)]);
    expect(doc(e).find((x) => x.at === next)!.type).toBe(b.type);
    await again(e, 'split-plan.docx');
    expect(await e.join(next)).toBe(true);
    expect(e.textOf(b.at!)).toBe(words);
    expect(e.caret).toEqual({ at: b.at, offset: 4 });
    await e.undo();
    await e.undo();
    expect(strip(e.view)).toEqual(start);
    expect(e.dirty).toBe(false);
    await e.redo();
    expect(e.textOf(b.at!)).toBe(words.slice(0, 4));
    await e.undo();
    await e.split(b.at!, words.length);
    expect(doc(e).find((x) => x.at === e.caret!.at)).toMatchObject({ type: 'bullet', text: '' });
  });
  it('pastes several lines as several paragraphs, and one Undo takes them back', async () => {
    const e = await open('plan.docx');
    const start = strip(e.view);
    const b = doc(e).find((x) => x.text === 'Water')!;
    await e.paste(b.at!, 2, 4, 'x\ny y\nz');
    expect(doc(e).map((x) => x.text).slice(3, 6)).toEqual(['Wax', 'y y', 'zr']);
    expect(e.caret).toMatchObject({ offset: 1 });
    await e.undo();
    expect(strip(e.view)).toEqual(start);
    await e.redo();
    expect(doc(e)).toHaveLength(start.blocks.length + 2);
    await e.undo();
    await e.enter(b.at!, 1, 4);
    expect(doc(e).map((x) => x.text).slice(3, 5)).toEqual(['W', 'r']);
    await e.undo();
    expect(e.canUndo).toBe(false);
  });
  it('writes after a heading in ordinary words', async () => {
    const e = await open('notes.docx');
    const h = doc(e).find((x) => x.type === 'heading')!;
    await e.split(h.at!, e.textOf(h.at!).length);
    e.setWords(e.caret!.at, 'A new line');
    await e.refresh();
    expect(doc(e).find((x) => x.text === 'A new line')!.type).toBe('paragraph');
    expect((await again(e, 'heading-notes.docx')).blocks.some((x: any) => x.text === 'A new line' && x.type === 'paragraph')).toBe(true);
  });
  it('makes words bold, italic and underlined, and plain again', async () => {
    const e = await open('notes.docx');
    const b = doc(e).find((x) => x.type === 'paragraph' && x.text.length > 20 && !x.runs!.some((r) => r.b || r.i))!;
    await e.format(b.at!, 2, 8, 'b');
    await e.format(b.at!, 4, 10, 'i');
    await e.format(b.at!, 4, 10, 'u');
    const runs = () => doc(e).find((x) => x.at === b.at)!.runs!;
    expect(runs().filter((r) => r.b).map((r) => r.t).join('')).toBe(b.runs!.map((r) => r.t).join('').slice(2, 8));
    expect((await again(e, 'bold-notes.docx')).blocks.flatMap((x: any) => x.runs ?? []).some((r: any) => r.b && r.i && r.u)).toBe(true);
    await e.format(b.at!, 2, 8, 'b');
    expect(runs().some((r) => r.b)).toBe(false);
  });
  it('changes a cell of a table, empties a line and types in it again, and breaks a line', async () => {
    const e = await open('notes.docx');
    const cell = doc(e).find((x) => x.type === 'table')!.cells![1]![0]!;
    e.setWords(cell.lines![0]!.at, 'Saturday & <Sunday>');
    const p = doc(e).find((x) => x.type === 'paragraph' && x.text)!;
    e.setWords(p.at!, '');
    e.setWords(p.at!, 'Typed again');
    await e.breakLine(p.at!, 5);
    const back = await again(e, 'table-notes.docx');
    expect(back.blocks.find((x: any) => x.type === 'table').rows[1][0]).toBe('Saturday & <Sunday>');
    expect(back.blocks.some((x: any) => x.text === 'Typed\n again')).toBe(true);
  });
});

describe('a deck', () => {
  it('changes a title, adds a bullet and edits a table, keeping pictures, charts and notes', async () => {
    const e = await open('real.pptx');
    const title = slides(e)[0]!.shapes.find((s) => s.title)!;
    e.setWords(title.paras![0]!.at!, 'Yearly review');
    const table = slides(e).flatMap((s) => s.shapes).find((s) => s.type === 'table')!;
    e.setWords(table.rows![1]!.cells[1]!.paras[0]!.at!, '99');
    const was: any = await officePreview('pptx', bytes('real.pptx'));
    const back = await again(e, 'words-real.pptx');
    expect(back.slides[0].title).toBe('Yearly review');
    expect(back.slides.flatMap((s: any) => s.shapes).find((s: any) => s.type === 'table').rows[1].cells[1].text).toBe('99');
    expect(back.images).toBe(was.images);
    expect(back.slides.map((s: any) => s.notes)).toEqual(was.slides.map((s: any) => s.notes));
    expect(back.slides.flatMap((s: any) => s.shapes).filter((s: any) => s.type === 'chart')).toEqual(was.slides.flatMap((s: any) => s.shapes).filter((s: any) => s.type === 'chart'));
  });
  it('adds a bullet at the same level and the same size', async () => {
    const e = await open('plan.pptx');
    const body = () => slides(e)[0]!.shapes.find((x) => !x.title && x.paras)!.paras!;
    const last = body()[2]!;
    await e.split(last.at!, e.textOf(last.at!).length);
    expect(body()[3]).toMatchObject({ bullet: last.bullet, level: 1, runs: [] });
    e.setWords(e.caret!.at, 'One more point');
    const back = await again(e, 'bullet-plan.pptx');
    const paras = back.slides[0].shapes.find((x: any) => !x.title && x.paras).paras;
    expect(paras[3]).toMatchObject({ bullet: last.bullet, level: 1, runs: [{ t: 'One more point', size: last.runs[0]!.size }] });
    expect(back.slides[0].notes).toBe('Say hello first.');
    // A slide whose box nobody has filled in yet.
    const empty = slides(e)[1]!.shapes.find((x) => !x.title && x.paras)!;
    e.setWords(empty.paras![0]!.at!, '₹400 each');
    expect((await again(e, 'filled-plan.pptx')).slides[1].shapes[1].text).toBe('₹400 each');
  });
  it('moves a slide, takes one out, puts it back, and keeps at least one', async () => {
    const e = await open('real.pptx');
    const names = () => slides(e).map((s) => s.title);
    const was = names();
    await e.slide(slides(e)[0]!.at!, 1);
    expect(names().slice(0, 2)).toEqual([was[1], was[0]]);
    await e.slide(slides(e)[0]!.at!, 0);
    expect(names()).toEqual([was[0], ...was.slice(2)]);
    expect((await again(e, 'slides-real.pptx')).slides).toHaveLength(was.length - 1);
    await e.undo();
    await e.undo();
    expect(names()).toEqual(was);
    for (let i = was.length; i > 1; i--) await e.slide(slides(e)[0]!.at!, 0);
    await expect(e.slide(slides(e)[0]!.at!, 0)).rejects.toThrow(/at least one slide/);
  });
  it('a box that was emptied is still there to type in', async () => {
    const e = await open('real.pptx');
    const at = slides(e)[0]!.shapes.find((s) => s.title)!.paras![0]!.at!;
    e.setWords(at, '');
    await e.refresh();
    expect(slides(e)[0]!.shapes.flatMap((s) => s.paras ?? []).some((p) => p.at === at)).toBe(true);
    e.setWords(at, 'Back');
    expect((await again(e, 'empty-real.pptx')).slides[0].title).toBe('Back');
  });
});

describe('a workbook', () => {
  const at = (e: OfficeEdit, sheet: string, r: number, c: number) => grid(e, sheet).rows[r - 1]![c - 1]!;
  it('a total follows the number under it, and comes back with Undo', async () => {
    const e = await open('trip.xlsx');
    const g = grid(e, 'Costs');
    const sum = g.rows.flatMap((row, r) => row.map((c, k) => ({ c, r: r + 1, k: k + 1 }))).find((x) => /^=SUM\(C/.test(x.c?.f ?? ''))!;
    const before = at(e, 'Costs', sum.r, 3).v!;
    const was = at(e, 'Costs', 5, 3).v!;
    await e.setCells('Costs', [{ r: 5, c: 3, text: String(was + 1000) }]);
    expect(at(e, 'Costs', sum.r, 3).v).toBe(before + 1000);
    expect(e.late).toBe(0);
    const back = await again(e, 'total-trip.xlsx');
    const sheet = back.sheets.find((s: any) => s.name === 'Costs').grid;
    expect(sheet.rows[sum.r - 1][2]).toMatchObject({ v: before + 1000, f: sum.c!.f });
    // Its own format, still.
    expect(sheet.rows[4][2].t).toMatch(/^₹/);
    await e.undo();
    expect(at(e, 'Costs', sum.r, 3).v).toBe(before);
    expect(e.dirty).toBe(false);
  });
  it('reads what is typed as Excel does', () => {
    expect(typedValue('₹1,20,000.50', 'General')).toEqual({ v: 120000.5, fmt: '"₹"#,##0.00' });
    expect(typedValue('12%', 'General')).toEqual({ v: 0.12, fmt: '0%' });
    expect(typedValue('12', '0.0%')).toMatchObject({ v: 0.12 });
    expect(typedValue('(250)', 'General')).toMatchObject({ v: -250 });
    expect(typedValue('3 Apr 2026', 'General')).toEqual({ v: 46115, fmt: 'd mmm yyyy' });
    expect(typedValue('2026-04-03', 'General')!.v).toBe(46115);
    expect(typedValue('3/4/2026', 'dd/mm/yyyy')!.v).toBe(46115);
    expect(typedValue('4/3/2026', 'm/d/yyyy')!.v).toBe(46115);
    expect(typedValue('3/4/2026', 'General')).toBeNull();
    expect(typedValue('6:30 pm', 'General')!.v).toBeCloseTo(18.5 / 24);
    expect(typedValue('true', 'General')).toMatchObject({ bool: true });
    for (const words of ['Room 12', '31 Feb 2026', '1,2', '12-B', '+91 98765 43210', 'May']) expect(typedValue(words, 'General')).toBeNull();
  });
  it('keeps every cell of a column typed faster than it adds up', async () => {
    const e = await open('list.xlsx');
    await Promise.all([10, 20, 30].map((v, i) => e.setCells('List', [{ r: 2 + i, c: 2, text: String(v) }])));
    expect([2, 3, 4].map((r) => at(e, 'List', r, 2).v)).toEqual([10, 20, 30]);
    expect(at(e, 'List', 6, 4).v).toBe(10 * 2 + 20 * 6 + 30 * 4);
  });
  it('takes words, formulas, dates and empty, in new cells and old', async () => {
    const e = await open('trip.xlsx');
    const n = grid(e, 'Costs').total[0] + 3;
    await e.setCells('Costs', [
      { r: n, c: 1, text: 'Snacks & "tea" <3' }, { r: n, c: 3, text: '250' }, { r: n, c: 4, text: `=C${n}*2` }, { r: n, c: 5, text: '5 Jan 2027' }, { r: n, c: 6, text: `=IF(C${n}>200,"High","Low")` }, { r: n, c: 2, text: "'007" },
    ]);
    expect([1, 2, 4, 6].map((c) => at(e, 'Costs', n, c).t)).toEqual(['Snacks & "tea" <3', '007', expect.stringContaining('500'), 'High']);
    await e.setCells('Costs', [{ r: n, c: 3, text: '' }]);
    expect([4, 6].map((c) => at(e, 'Costs', n, c).v ?? at(e, 'Costs', n, c).t)).toEqual([0, 'Low']);
    await again(e, 'cells-trip.xlsx');
  });
  it('says no to what would break the file, and changes nothing', async () => {
    const e = await open('trip.xlsx');
    const set = (text: string) => e.setCells('Costs', [{ r: 5, c: 3, text: '1' }, { r: 6, c: 3, text }]);
    await expect(set('=SUM(C1:C4')).rejects.toThrow(/isn’t finished/);
    await expect(set('=Nowhere!A1')).rejects.toThrow(/no sheet called “Nowhere”/);
    await expect(set('=FILTER(A1:A9,B1:B9)')).rejects.toThrow(/more than one cell/);
    expect(e.canUndo).toBe(false);
  });
  it('each formula of a copied-down column keeps its own when the first one goes', async () => {
    const e = await open('list.xlsx');
    await e.setCells('List', [{ r: 2, c: 4, text: '7' }]);
    expect([2, 3, 4, 6, 7].map((r) => [at(e, 'List', r, 4).f, at(e, 'List', r, 4).v])).toEqual([[undefined, 7], ['=B3*C3', 120], ['=B4*C4', 222], ['=SUM(D2:D4)', 349], ['=D6/COUNT(D2:D4)', 349 / 3].map((x) => (typeof x === 'number' ? Number(x.toPrecision(17)) : x))]);
    // The other sheet follows; the function this can't work out is left for Excel, and said.
    expect(at(e, 'Share', 1, 2).v).toBe(349 / 4);
    expect(e.late).toBe(1);
    await again(e, 'shared-list.xlsx');
  });
  it('a table keeps its column names, and an array formula is left alone', async () => {
    const e = await open('list.xlsx');
    await e.setCells('List', [{ r: 1, c: 2, text: 'Each ₹' }]);
    expect(await new Zip(await e.save()).text('xl/tables/table1.xml')).toContain('name="Each ₹"');
    await expect(e.setCells('List', [{ r: 1, c: 1, text: '' }])).rejects.toThrow(/can’t be empty/);
    await expect(e.setCells('List', [{ r: 1, c: 1, text: 'cost' }])).rejects.toThrow(/already has a column/);
    await expect(e.setCells('List', [{ r: 6, c: 5, text: '1' }])).rejects.toThrow(/array formula/);
    await again(e, 'table-list.xlsx');
    await e.undo();
    expect(await new Zip(await e.save()).text('xl/tables/table1.xml')).toContain('name="Price"');
  });
  it('drops the list of formulas and asks Excel to work everything out', async () => {
    const e = await open('trip.xlsx');
    await e.setCells('Costs', [{ r: 5, c: 3, text: '1' }]);
    const zip = new Zip(await e.save());
    expect(zip.has('xl/calcChain.xml')).toBe(false);
    expect(await zip.text('xl/workbook.xml')).toMatch(/fullCalcOnLoad="1"/);
    expect(await zip.text('[Content_Types].xml')).not.toMatch(/calcChain/);
  });
});

describe('formulas', () => {
  const cells: Record<string, Value> = { A1: 1, A2: 2, A3: 3, A4: 'four', A5: null, B1: 'Pay', B2: 'paid', B3: 'Pay', B4: 'x', C1: 10, C2: 20, C3: 30, C4: 40, D1: new Bad('#N/A') };
  const run = (f: string) => {
    try {
      const v = evaluate(read(f, 'S'), (_s, r, c) => cells[`${String.fromCharCode(64 + c)}${r}`] ?? null, () => [5, 4]);
      return v instanceof Bad ? v.code : v;
    } catch (e) {
      return e instanceof Bad ? e.code : `! ${(e as Error).constructor.name}`;
    }
  };
  it.each<[string, unknown]>([
    ['=1+2*3^2', 19], ['=-2^2', 4], ['=(1+2)*3', 9], ['=10%*200', 20], ['=0.1+0.2-0.3', 0], ['="a"&1&TRUE', 'a1TRUE'], ['=A1/A5', '#DIV/0!'], ['=A4+1', '#VALUE!'], ['=1=1', true], ['="A"="a"', true], ['=2<>3', true],
    ['=SUM(A1:A5)', 6], ['=SUM(A1:A3,C1)', 16], ['=SUM(A:A)', 6], ['=AVERAGE(A1:A5)', 2], ['=COUNT(A1:A5)', 3], ['=COUNTA(A1:A5)', 4], ['=MAX(C1:C4)-MIN(C1:C4)', 30], ['=MEDIAN(C1:C4)', 25],
    ['=ROUND(1.005,2)', 1.01], ['=ROUND(-2.5,0)', -3], ['=ROUNDUP(1.01,0)', 2], ['=INT(-1.5)', -2], ['=MOD(-3,2)', 1],
    ['=IF(A1>0,"yes","no")', 'yes'], ['=IF(A1>5,1)', false], ['=IFERROR(1/0,"none")', 'none'], ['=IFERROR(D1,0)', 0], ['=AND(A1=1,A2=2)', true], ['=OR(A1=9,A2=2)', true], ['=SUM(D1,1)', '#N/A'],
    ['=SUMIF(B1:B4,"Pay",C1:C4)', 40], ['=SUMIF(C1:C4,">=20")', 90], ['=SUMIFS(C1:C4,B1:B4,"pa*",C1:C4,">10")', 50], ['=COUNTIF(B1:B4,"<>Pay")', 2], ['=SUMPRODUCT(A1:A3,C1:C3)', 140],
    ['=VLOOKUP("x",B1:C4,2,FALSE)', 40], ['=VLOOKUP("q",B1:C4,2,0)', '#N/A'], ['=INDEX(C1:C4,MATCH("paid",B1:B4,0))', 20], ['=XLOOKUP("x",B1:B4,C1:C4,"no")', 40], ['=LEFT("Primnox",4)&LEN("abc")', 'Prim3'],
    ['=STDEV(A1:A3)', '! Beyond'], ['=SUM({1,2})', '! Beyond'], ['=Table1[Cost]', '! Beyond'], ['=1+', '! Unfinished'], ['=SUM(1', '! Unfinished'], ['=)', '! Unfinished'], ['="a', '! Unfinished'],
  ])('%s is %s', (f, want) => {
    expect(run(f)).toEqual(want);
  });
});

describe('a CSV', () => {
  it('is written back with its own separator, quotes and letters', async () => {
    // The empty line is part of the file.
    const text = 'Name;Cost\r\n"Rao; Anil";1.200\r\nZoë;5\r\n';
    const e = await OfficeEdit.open('csv', new TextEncoder().encode(text), 'costs.csv');
    await e.setCells('costs', [{ r: 3, c: 2, text: '6' }, { r: 4, c: 1, text: 'She said "hi"' }]);
    const back = async () => new TextDecoder().decode(await e.save());
    expect(await back()).toBe('Name;Cost\r\n"Rao; Anil";1.200\r\nZoë;6\r\n"She said ""hi""";\r\n');
    await e.undo();
    expect(await back()).toBe(text);
  });
});
