/* Primnox Web reads Office files itself (web/office), the desktop with Python (office_view.py).
 * Both are held to the same answers: fixtures/office/*.json, written by the desktop's reader
 * (backend/tests/test_office_view.py says how) and checked there too. */
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import { officePicture, officePreview, officeText, type OfficeKind } from '../src/web/office';
import { csvSheet, shown } from '../src/web/office/sheet';
import { Zip } from '../src/web/office/zip';

const at = (name: string) => path.join(__dirname, 'fixtures/office', name);
const bytes = (name: string) => new Uint8Array(readFileSync(at(name)));
const kind = (name: string) => name.split('.').pop() as OfficeKind;

/** Where two answers differ; numbers may by a rounding. */
function differences(want: any, got: any, where = ''): string[] {
  if (typeof want === 'number' && typeof got === 'number') return Math.abs(want - got) > 2e-4 * Math.max(1, Math.abs(want)) ? [`${where}: ${want} / ${got}`] : [];
  if (want && got && typeof want === 'object' && typeof got === 'object') return [...new Set([...Object.keys(want), ...Object.keys(got)])].flatMap((k) => differences(want[k], got[k], `${where}.${k}`));
  return (want ?? null) === (got ?? null) ? [] : [`${where}: ${JSON.stringify(want)} / ${JSON.stringify(got)}`];
}

describe('Office files on the web', () => {
  it.each(['real.pptx', 'dark.pptx', 'kit.pptx', 'orders.xlsx', 'trip.xlsx', 'notes.docx'])('reads %s as the desktop does', async (name) => {
    const want = JSON.parse(readFileSync(at(`${name}.json`), 'utf8'));
    const got = JSON.parse(JSON.stringify(await officePreview(kind(name), bytes(name))));
    // The plain rows are the desktop's fallback for huge workbooks; the outline lines are only its own.
    for (const s of [...(want.sheets ?? []), ...(got.sheets ?? [])]) for (const k of ['header', 'rows', 'total_rows']) delete s[k];
    for (const s of want.slides ?? []) delete s.lines;
    expect(differences(want, got)).toEqual([]);
  });
  it('gives a model the words, the numbers and the notes', async () => {
    const deck = await officeText('pptx', bytes('real.pptx'));
    expect(deck).toContain('Speaker notes: Welcome everyone.');
    expect(deck).toContain('| Hampi | 42 | 31% |');
    expect(deck).toContain('Q4 = 2400');
    const book = await officeText('xlsx', bytes('trip.xlsx'));
    expect(book).toContain('5 | Stay | 20 Dec 2026 | ₹2,800');
    expect(book).toContain('F5 =D5/C5');
    const doc = await officeText('docx', bytes('notes.docx'));
    expect(doc).toContain('These words sit inside a content control');
    expect(doc).toContain('  b) Book the room');
    expect(doc).toContain('| Friday | Climb | ₹400 |');
  });
  it('hands out a picture by its number', async () => {
    const pic = await officePicture('pptx', bytes('real.pptx'), 0);
    expect(pic?.mime).toBe('image/png');
    expect([...pic!.bytes.slice(1, 4)]).toEqual([0x50, 0x4e, 0x47]);
    expect(await officePicture('pptx', bytes('real.pptx'), 99)).toBeNull();
  });
  it('says why a file will not open', async () => {
    const old = new Uint8Array(600);
    old.set([0xd0, 0xcf, 0x11, 0xe0]);
    expect(await officePreview('docx', old)).toMatchObject({ kind: 'unreadable', reason: expect.stringContaining('password-protected') });
    expect(await officePreview('xlsx', new TextEncoder().encode('not a zip at all, only words'))).toMatchObject({ kind: 'unreadable', reason: expect.stringContaining('damaged') });
    // A Word file called .pptx
    expect(await officePreview('pptx', bytes('notes.docx'))).toMatchObject({ kind: 'unreadable' });
    const half = bytes('real.pptx').slice(0, 20_000);
    expect(await officePreview('pptx', half)).toMatchObject({ kind: 'unreadable' });
  });
  it('finds no part that is not there', async () => {
    expect(await new Zip(bytes('real.pptx')).xml('ppt/../../secret.xml')).toBeNull();
  });
  it.each([
    [1234.5, '#,##0.00', '1,234.50'], [0.125, '0.0%', '12.5%'], [-5, '"₹"#,##0;[Red]-"₹"#,##0', '-₹5'], [7, '000', '007'], [1.5, '0.##', '1.5'], [1234567, '#,##0,"K"', '1,235K'],
    [3, '[$€-407] #,##0.00', '€ 3.00'], [0, '0;-0;"nil"', 'nil'], [46025, 'd mmm yyyy', '3 Jan 2026'], [46025.5868, 'h:mm AM/PM', '2:05 PM'], [1.25, '[h]:mm', '30:00'], [2, 'General', '2'], [5, '"CO2" 0', 'CO2 5'],
  ])('writes %s in %s as Excel does', (v, f, want) => expect(shown(v, f)).toBe(want));
  it('reads a CSV however it was written', () => {
    const s = csvSheet('\ufeffCity;Note\r\n"Hampi; old";"say ""hi"""\r\n\r\nCoorg;x', 'a.csv');
    expect(s.header).toEqual(['City', 'Note']);
    expect(s.rows).toEqual([['Hampi; old', 'say "hi"'], ['Coorg', 'x']]);
  });
});
