import { readFileSync, readdirSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { agreed, carried, changesOf, findPlace, placeOf, readProposal, readRemarks, refused, stillThere, withChange, wordSteps } from '../src/lib/remarks';
import { openSheet } from '../src/lib/openFile';
import { readSheet, worker } from '../src/lib/sheetDoc';

const DOC = '# Trip\n\nWe leave at 6.\n\n- tent\n- rope\n\nCome back Sunday.\n';

describe('suggested changes', () => {
  it('finds each, and yes or no to all of them ends in one text or the other', () => {
    const text = '# The trip\n\nWe leave at 7.\n\n- tent\n- rope\n\nBring water.\n\nCome back Sunday.\n';
    const p = { base: DOC, text };
    const list = changesOf(p);
    expect(list.map((c) => [c.was.join(), c.now.join()])).toEqual([['# Trip', '# The trip'], ['We leave at 6.', 'We leave at 7.'], ['', 'Bring water.']]);
    let [yes, no, doc] = [p, p, DOC];
    for (const c of [...list].reverse()) {
      doc = withChange(doc, c)!;
      yes = agreed(yes, c);
      no = refused(no, c);
    }
    expect(doc).toBe(text);
    expect(yes.base).toBe(text);
    expect(no.text).toBe(DOC);
  });
  it('one at a time, in any order', () => {
    let p = { base: DOC, text: DOC.replace('6.', '7.').replace('\n\nCome back Sunday.', '') };
    const [time, gone] = changesOf(p);
    p = refused(p, gone!);
    expect(p.text).toBe(DOC.replace('6.', '7.'));
    p = agreed(p, time!);
    expect(p.base).toBe(p.text);
  });
  it('is put into a document that has moved on, and says when it can’t be', () => {
    const p = { base: DOC, text: DOC.replace('6.', '7.') };
    const later = `Note.\n\n${DOC}`;
    expect(withChange(later, changesOf(p)[0]!)).toBe(later.replace('6.', '7.'));
    expect(carried(p, later)).toEqual({ base: later, text: later.replace('6.', '7.') });
    const other = DOC.replace('6.', '9.');
    expect(withChange(other, changesOf(p)[0]!)).toBeNull();
    expect(carried(p, other)).toBe(p);
  });
  it('works on an empty document, and shows words', () => {
    const p = { base: '', text: 'Hello\n' };
    expect(withChange('', changesOf(p)[0]!)).toBe('Hello\n');
    expect(wordSteps('We leave at 6.', 'We all leave at 7.').filter((w) => w.k !== '=').map((w) => w.k + w.t)).toEqual(['+all ', '-6', '+7']);
  });
});

describe('comments', () => {
  it('finds the same words again, and knows when they are gone', () => {
    const root = document.createElement('div');
    root.innerHTML = '<p>one <b>two</b> three</p><p>one two</p>';
    const r = document.createRange();
    r.selectNodeContents(root.children[1]!);
    const place = placeOf(root, r)!;
    expect(place).toEqual({ k: 'words', quote: 'one two', nth: 1 });
    root.insertAdjacentHTML('afterbegin', '<p>new</p>');
    expect(findPlace(root, place)!.startContainer.parentElement).toBe(root.children[2]);
    root.lastElementChild!.remove();
    expect(findPlace(root, place)!.toString()).toBe('one two');
    root.innerHTML = '<p>else</p>';
    expect(findPlace(root, place)).toBeNull();
  });
  it('reads what was kept, and nothing from what is broken', () => {
    expect(readRemarks('[{"id":"a","text":"x"},{"id":1}]')).toEqual([{ id: 'a', text: 'x', at: 0, replies: [] }]);
    expect([readRemarks('{'), readProposal('{'), readProposal('{"base":"a","text":"a"}')]).toEqual([[], null, null]);
    expect(stillThere('sheet', '{"sheets":[{"name":"A"}]}', { k: 'cells', sheet: 'B', ref: 'A1' })).toBe(false);
  });
});

describe('a spreadsheet from the computer', () => {
  const dir = 'tests/fixtures/office';
  for (const name of readdirSync(dir).filter((f) => f.endsWith('.xlsx'))) it(`opens ${name}`, async () => {
    const made = await openSheet(name, new Uint8Array(readFileSync(`${dir}/${name}`)));
    const f = readSheet(made.content);
    const w = worker(f);
    expect(f.sheets.length).toBeGreaterThan(0);
    const bad = f.sheets.flatMap((s) => Object.keys(s.cells).filter((k) => { const m = /^([A-Z]+)(\d+)$/.exec(k)!; const c = [...m[1]!].reduce((n, x) => n * 26 + x.charCodeAt(0) - 64, 0); return w.show(s.name, Number(m[2]), c).bad === '#ERROR!'; }));
    expect(bad).toEqual([]);
  });
  it('a CSV, whose words never become formulas', async () => {
    const made = await openSheet('a.csv', new TextEncoder().encode('Name;Cost\r\nBus;1,200\r\n=HYPERLINK("x");3\r\n'));
    const f = readSheet(made.content);
    expect(made.title).toBe('a');
    const w = worker(f);
    expect([w.show('a', 2, 2).num, w.show('a', 3, 1).text]).toEqual([true, '=HYPERLINK("x")']);
  });
  it('says what is wrong with a file it can’t open', async () => {
    await expect(openSheet('a.pdf', new Uint8Array(3))).rejects.toThrow('Choose an Excel');
    await expect(openSheet('a.xlsx', new Uint8Array(30))).rejects.toThrow();
  });
});
