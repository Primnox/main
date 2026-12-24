/* A model is told the names and shapes, and then writes "boarding pass" and "₹12k". */
import { describe, expect, it } from 'vitest';
import { amount, readBar, readItem, readRow, say } from '../src/app/cardWords';
import { hex, PALETTES } from '../src/app/cardColours';
import { FONT_NAMES } from '../src/app/cardFonts';
import { readCards, THEMES } from '../src/app/cards';

const one = (c: object) => readCards(JSON.stringify({ title: 'x', ...c }))![0];

it('drops the marks a chat’s text has, and keeps the words', () => {
  for (const [wrote, means] of [
    ['**Dentist**', 'Dentist'], ['`10:00`', '10:00'], ['Bring the *form* and _the card_.', 'Bring the form and the card.'], ['# Saturday', 'Saturday'], ['[the map](http://x.test/a)', 'the map'],
    ['Be <b>early</b>,<br>by ten', 'Be early, by ten'], ['~~₹900~~ ₹750', '₹900 ₹750'], ['__MG Road__', 'MG Road'],
    // And what only looks like a mark.
    ['2 * 3 * 4', '2 * 3 * 4'], ['snake_case_name', 'snake_case_name'], ['5 < 6 > 4', '5 < 6 > 4'], ['a*', 'a*'], ['f(x)[0]', 'f(x)[0]'], ['#1 pick', '#1 pick'],
  ]) expect(say(wrote, 200), wrote).toBe(means);
  expect(say('word '.repeat(50), 20)).toBe('word word word…');
});

it('takes a row in any of its shapes', () => {
  for (const [wrote, means] of [
    [['Thali', '₹960'], ['Thali', '₹960']], [{ name: 'Thali', price: '₹960' }, ['Thali', '₹960']], [{ item: 'Fry', amount: 540 }, ['Fry', '540']], [{ dish: 'Kadhi', rupees: 150 }, ['Kadhi', '150']],
    ['Thali: ₹960', ['Thali', '₹960']], ['Leaves 9:30: platform 6', ['Leaves 9:30', 'platform 6']], ['Fri – Goa', ['Fri', 'Goa']], ['At 9:30', ['At 9:30', '']], [['Thali', '3', '₹960'], ['Thali', '3 · ₹960']], [7, ['7', '']], [null, ['', '']],
  ] as [unknown, [string, string]][]) expect(readRow(wrote), JSON.stringify(wrote)).toEqual(means);
  expect(one({ rows: 'From: Vasco\nTo: Hampi' }).rows).toEqual([['From', 'Vasco'], ['To', 'Hampi']]);
  expect(one({ rows: { From: 'Vasco', Seat: 32 } }).rows).toEqual([['From', 'Vasco'], ['Seat', '32']]);
});

it('takes a list in any of its', () => {
  for (const [wrote, means] of [
    ['- [x] Pay', { text: 'Pay', done: true }], ['[ ] Pack', { text: 'Pack', done: false }], ['☑ Pay', { text: 'Pay', done: true }], ['• Call', { text: 'Call' }], ['1. Go', { text: '1. Go' }], ['Call - then go', { text: 'Call - then go' }],
    [{ item: 'Towels', checked: true }, { text: 'Towels', done: true }], [{ title: 'Cash', completed: false }, { text: 'Cash', done: false }], [{ label: 'Hat' }, { text: 'Hat' }],
  ] as [unknown, object][]) expect(readItem(wrote), JSON.stringify(wrote)).toEqual(means);
  expect(one({ list: 'Sunscreen\n\nTowels, two' }).list).toEqual([{ text: 'Sunscreen' }, { text: 'Towels, two' }]);
});

it('reads an amount for what it is worth', () => {
  for (const [wrote, worth] of [
    [12000, 12000], ['₹12k', 12000], ['₹8,000', 8000], ['₹1,50,000', 150000], ['1.5 lakh', 150000], ['₹2 cr', 2e7], ['$3.2M', 3.2e6], ['Rs. 450', 450], ['45%', 45], ['1h 30m', 1.5], ['90 min', 1.5], ['2 hours', 2], ['120 m', 120], ['-5', -5], ['−5°', -5], ['.5', 0.5], ['3-4', 3],
  ] as [unknown, number][]) expect(amount(wrote), String(wrote)).toBeCloseTo(worth, 6);
  for (const none of ['many', '', null, {}, true]) expect(amount(none), String(none)).toBeNaN();
  expect(readBar({ name: 'Rent', amount: '₹12k' })).toEqual({ label: 'Rent', value: 12000, shown: '₹12k' });
  expect(one({ bars: { Rent: 12000, Food: '₹8k' } }).bars.map((b) => b.value)).toEqual([12000, 8000]);
});

it('knows a theme, a font and a drawing by another name', () => {
  const theme = (t: unknown) => one({ theme: t, big: '7', rows: [['A', '1'], ['B', '2']] }).theme;
  for (const [wrote, means] of [['boarding pass', 'ticket'], ['Boarding-Pass', 'ticket'], ['Bill', 'receipt'], ['sticky_note', 'note'], ['calendar page', 'page'], ['a quote card', 'poster'], ['scoreboard', 'score'], ['Postcard!', 'postcard'], ['hologram', 'plain'], ['constructor', 'plain']]) expect(theme(wrote), wrote).toBe(means);
  for (const [wrote, means] of [['serif', 'editorial'], ['Monospace', 'mono'], ['handwriting', 'handwritten'], ['sans-serif', 'clean'], ['Comic Sans MS', 'clean']]) expect(one({ font: wrote }).font, wrote).toBe(means);
  for (const [wrote, means] of [['airplane', 'travel'], ['Food icon', 'food'], ['a cup of coffee', 'food'], ['light bulb', 'idea'], ['birthday cake', 'people'], ['none', null], ['quasar', 'lines']]) expect(one({ drawing: wrote }).drawing, String(wrote)).toBe(means);
});

it('finds a palette however it is given, and a colour before a palette', () => {
  const [card, ink, accent] = PALETTES.pine;
  for (const palette of ['pine', 'Pine palette', ['pine'], { name: 'pine' }]) expect(one({ palette }).colours, JSON.stringify(palette)).toMatchObject({ card, ink, accent });
  expect(one({ theme: 'pine' }).colours.card).toBe(card);
  expect(one({ palette: ['#112233', '#ddeeff'] }).colours).toMatchObject({ card: '#112233', ink: '#DDEEFF', accent: '#DDEEFF' });
  expect(one({ palette: ['navy', 'cream', 'gold'] }).colours).toMatchObject({ card: hex('navy'), ink: hex('cream'), accent: hex('gold') });
  expect(one({ colour: 'navy' }).colours.card).toBe(hex('navy'));
});

it('takes one button where a list belongs, and other words for title and text', () => {
  expect(one({ buttons: 'Yes, book it' }).buttons).toEqual(['Yes, book it']);
  expect(one({ buttons: [{ title: 'Yes', action: 'book' }, { label: '**No**' }] }).buttons).toEqual(['Yes', 'No']);
  expect(readCards('{"heading":"Dentist","description":"Friday"}')![0]).toMatchObject({ title: 'Dentist', text: 'Friday' });
  expect(one({ big: null, text: null, rows: null, list: null, bars: null, buttons: null, drawing: null, palette: null, font: null, theme: null })).toMatchObject({ theme: 'plain', font: 'clean', rows: [], list: [], bars: [], buttons: [] });
});

describe('whatever it is given', () => {
  it('is a card or nothing, and quickly', () => {
    let seed = 7;
    const r = (n: number) => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed % n; };
    const bits: (() => unknown)[] = [() => null, () => true, () => r(9) - 4, () => 1e308, () => '', () => '*_`[]()<>#|-:;\u202e\u0000'.repeat(r(40)), () => 'क्ष'.repeat(r(30)), () => ['ticket', 'pine', 'food', '#fff', 'serif', '₹12k', 'page'][r(7)], () => 'x'.repeat(r(900)), () => [], () => ({}), () => ({ text: { text: 1 } }), () => [[[[]]]], () => ({ __proto__: { a: 1 }, constructor: 'x' })];
    const any = (deep = 0): unknown => (deep < 2 && r(3) === 0 ? Array.from({ length: r(5) }, () => any(deep + 1)) : bits[r(bits.length)]());
    const keys = ['title', 'theme', 'palette', 'colour', 'ink', 'accent', 'font', 'drawing', 'big', 'text', 'rows', 'list', 'bars', 'buttons'];
    const began = performance.now();
    for (let i = 0; i < 4000; i++) {
      const source = JSON.stringify(Object.fromEntries(keys.filter(() => r(3)).map((k) => [k, any()])));
      for (const c of readCards(source) ?? []) {
        expect([...THEMES, 'plain'], source).toContain(c.theme);
        expect(FONT_NAMES, source).toContain(c.font);
        for (const v of [c.colours.card, c.colours.ink, c.colours.accent, c.colours.on]) expect(v, source).toMatch(/^#[0-9a-f]{6}$/i);
        expect(c.rows.flat().concat(c.buttons, c.title, c.big, c.text).every((x) => typeof x === 'string'), source).toBe(true);
        expect(c.bars.every((b) => Number.isFinite(b.value) && b.value >= 0), source).toBe(true);
      }
    }
    expect(performance.now() - began).toBeLessThan(8000);
  });
  it('is not held up by a text made to hold it up', () => {
    for (const evil of ['*'.repeat(50_000), '_a'.repeat(30_000), '['.repeat(50_000), '**a'.repeat(20_000), '<b'.repeat(30_000), '`'.repeat(50_001), `${'a: '.repeat(20_000)}`, '1,'.repeat(40_000)]) {
      const began = performance.now();
      one({ title: evil, text: evil, rows: [evil], list: [evil], bars: [['a', evil]], theme: evil, font: evil, palette: evil, drawing: evil });
      expect(performance.now() - began, evil.slice(0, 6)).toBeLessThan(400);
    }
  });
});
