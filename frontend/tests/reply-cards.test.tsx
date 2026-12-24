import { readFileSync } from 'node:fs';
import { fireEvent, render, screen } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { describe, expect, it, vi } from 'vitest';
import { CARD_COLOURS, cardsAsText, isCardJson, MAX_CARDS, NIGHT, PAPER, readCards, THEMES } from '../src/app/cards';
import { markdownToPlain } from '../src/app/plainText';
import { ReplyCards, SayContext } from '../src/app/ReplyCards';
import { speakable } from '../src/app/speech';
import { COLOURS, INK } from '../src/app/desk/colours';
import { CARDS_PROMPT } from '../src/web/cardsPrompt';

const dentist = JSON.stringify({ title: 'Dentist', big: 'Fri 10:00', colour: 'amber', drawing: 'calendar', rows: [['Where', 'MG Road']], list: [{ text: 'Bring the form', done: false }], buttons: ['Move it to 11', 'What should I bring?'] });
const show = (source: string, streaming = false, say?: (t: string) => void) =>
  render(<FluentProvider theme={webLightTheme}><SayContext.Provider value={say ?? null}><ReplyCards source={source} streaming={streaming} /></SayContext.Provider></FluentProvider>);

describe('reading the cards a model writes', () => {
  it('takes one card, a list, or {cards: []}', () => {
    expect(readCards(dentist)).toHaveLength(1);
    expect(readCards(`[${dentist},${dentist}]`)).toHaveLength(2);
    expect(readCards(`{"cards":[${dentist}]}`)).toHaveLength(1);
  });
  it('is nothing until it is whole, and for what is not a card', () => {
    for (const s of [dentist.slice(0, -4), '', '[]', '{}', 'null', '3', '"x"', '[null, 4]', '{"title":{}}']) expect(readCards(s)).toBeNull();
  });
  it('keeps to its own colours, drawings and sizes whatever is asked', () => {
    const [c] = readCards(JSON.stringify({ title: 'x'.repeat(500), colour: 'url(http://x.test)', drawing: '../../etc', buttons: ['a', 'a', 'b', 'c', 'd', 'e'], bars: [['ok', '₹1,200'], ['no', 'many'], ['minus', -4]], rows: { A: 1 } }))!;
    expect(c.title).toHaveLength(90);
    expect(c.colour).toBe(COLOURS[0]);
    expect(c.drawing).toBe('lines');
    expect(c.buttons).toEqual(['a', 'b', 'c']);
    expect(c.bars).toEqual([{ label: 'ok', value: 1200, shown: '₹1,200' }]);
    expect(c.rows).toEqual([['A', '1']]);
    expect(readCards(JSON.stringify(Array(40).fill({ title: 'x' })))).toHaveLength(MAX_CARDS);
  });
  it.each([
    ['a comma too many', '{"title": "Dentist", "big": "10:00",}'],
    ['a list with one too', '[{"title": "Dentist", "big": "10:00"},]'],
    ['no list around them', '{"title": "Dentist", "big": "10:00"}\n{"title": "B"}'],
    ['notes', '{\n  // the visit\n  "title": "Dentist", /* when */ "big": "10:00"\n}'],
    ['curly quotes', '{“title”: “Dentist”, “big”: “10:00”}'],
    ['Python', "{'title': 'Dentist', 'big': '10:00', 'list': [{'text': 'Bring Asha\\'s form', 'done': False}], 'text': None}"],
    ['bare names', '{title: "Dentist", big: "10:00"}'],
    ['words before it', 'Here:\n{"title": "Dentist", "big": "10:00"}'],
  ])('reads %s', (_, source) => {
    expect(readCards(source)![0]).toMatchObject({ title: 'Dentist', big: '10:00' });
  });
  it('mends nothing inside a text', () => {
    expect(readCards('{"title": "a // b, } True: \\"x\\"", "text": "two\nlines",}')![0]).toMatchObject({ title: 'a // b, } True: "x"', text: 'two lines' });
    expect(readCards("{'title': 'Asha's day', 'text': 'It's on'}")![0]).toMatchObject({ title: "Asha's day", text: "It's on" });
  });
  it('knows a card under the name json, and leaves other JSON as code', () => {
    expect(isCardJson('{"title": "Dentist", "big": "10:00", "colour": "amber"}')).toBe(true);
    expect(isCardJson('{"cards": [{"title": "A", "buttons": ["Go"]}]}')).toBe(true);
    for (const s of ['{"title": "Dune", "author": "Herbert"}', '{"title": "Dune", "text": "x"}', '{"color": "red", "size": 3, "title": "Shirt"}', '[]', '{"cards": 52}']) expect(isCardJson(s), s).toBe(false);
  });
  it('says the same in words, where a tile cannot go', () => {
    const words = 'Dentist: Fri 10:00\nWhere: MG Road\n☐ Bring the form';
    expect(cardsAsText(dentist)).toBe(words);
    expect(markdownToPlain(`Booked.\n\n\`\`\`cards\n${dentist}\n\`\`\``)).toBe(`Booked.\n\n${words}`);
    expect(speakable(`\`\`\`cards\n${dentist}\n\`\`\``)).toContain('Fri 10:00');
    expect(speakable('```js\nlet a\n```')).toContain('A code block');
  });
});

describe('a card in a reply', () => {
  it('sends what its button says, once', () => {
    const say = vi.fn();
    show(dentist, false, say);
    const b = screen.getByRole('button', { name: 'Move it to 11' });
    fireEvent.click(b);
    fireEvent.click(b);
    fireEvent.click(screen.getByRole('button', { name: 'What should I bring?' }));
    expect(say.mock.calls).toEqual([['Move it to 11']]);
  });
  it('has no buttons where nothing can be sent', () => {
    show(dentist);
    expect(screen.getByText('Fri 10:00')).toBeInTheDocument();
    expect(screen.queryByRole('button')).toBeNull();
  });
  it('gives a plan the whole width, and only a plan', () => {
    const { container } = show(JSON.stringify([{ title: 'Saturday', rows: [['7:30', 'Golconda Fort, before the sun gets strong']] }, { title: 'Cost', rows: [['Food', '₹900']] }]));
    expect([...container.querySelectorAll('.pnx-card')].map((c) => c.hasAttribute('data-wide'))).toEqual([true, false]);
  });
  it('never becomes HTML', () => {
    const { container } = show('{"title":"<img src=x onerror=alert(1)>","text":"[a](http://x.test)"}');
    expect(container.querySelector('img, a')).toBeNull();
  });
  it('shows its shape while it is written, and its words if it is broken', () => {
    const { unmount } = show('{"title":"Den', true);
    expect(screen.getByRole('status', { name: 'Making a card' })).toBeInTheDocument();
    unmount();
    const { container } = show('{"title":"Den');
    expect(container.textContent).toContain('"title"');
  });
});

describe('what a card is shaped like', () => {
  const one = (c: object) => readCards(JSON.stringify({ title: 'x', ...c }))![0];
  it('is a theme it knows, or the plain tile', () => {
    for (const theme of THEMES) expect(one({ theme, rows: [['A', '3'], ['B', '1']] }).theme).toBe(theme);
    for (const theme of [undefined, 'hologram', '<b>', 7]) expect(one({ theme }).theme).toBe('plain');
    expect(one({ theme: 'Ticket' }).theme).toBe('ticket');
  });
  it('is a score only when its figures fit side by side', () => {
    expect(one({ theme: 'score', rows: [['Goa', '3']] }).theme).toBe('plain');
    expect(one({ theme: 'score', rows: [['A', '1'], ['B', '2'], ['C', '3'], ['D', '4'], ['E', '5']] }).theme).toBe('plain');
    expect(one({ theme: 'score', rows: [['Goa', 'a long sentence about it'], ['B', '1']] }).theme).toBe('plain');
  });
  it('wears a colour of its own unless one is asked for', () => {
    expect(one({ theme: 'score', rows: [['A', '3'], ['B', '1']] })).toMatchObject({ colour: NIGHT, dark: true, drawing: null });
    expect(one({ theme: 'receipt', colour: 'moss' })).toMatchObject({ colour: CARD_COLOURS.moss, dark: false });
    expect([one({ colour: 'pink' }).colour, one({ colour: 'black' }).dark]).toEqual([CARD_COLOURS.rose, true]);
  });
  it('can be read: every colour is at least 6:1 under its words', () => {
    const light = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)).reduce((n, v, i) => n + v * [0.2126, 0.7152, 0.0722][i], 0);
    const ratio = (a: string, b: string) => { const [x, y] = [light(a), light(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
    for (const [name, c] of Object.entries(CARD_COLOURS)) expect(ratio(c, c === NIGHT ? PAPER : INK), name).toBeGreaterThan(6);
  });
  it('knows every theme, colour and drawing the model is told of', () => {
    const told = (from: string, to: string) => CARDS_PROMPT.slice(CARDS_PROMPT.indexOf(from) + from.length, CARDS_PROMPT.indexOf(to));
    const names = (s: string) => s.replace(/\([^)]*\)/g, '').split(/,| or /).map((x) => x.trim()).filter(Boolean);
    expect(names(told('theme, when one suits:', '; colour,'))).toEqual([...THEMES]);
    expect(names(told('to suit the mood:', '; drawing,'))).toEqual(Object.keys(CARD_COLOURS));
    for (const d of names(told('of the subject:', '. Most card'))) expect(one({ drawing: d }).drawing, d).toBe(d === 'none' ? null : d);
  });
  it.each(THEMES)('draws a %s with everything on it, and nothing on it', (theme) => {
    const { container } = show(JSON.stringify({ theme, title: 'Dinner', big: '₹1,800', text: 'For three.', rows: [['Thali', '₹960'], ['Fry', '₹540']], list: [{ text: 'Pay Ravi', done: true }], bars: [['Food', 3]], buttons: ['Split it'], drawing: 'food' }), false, () => undefined);
    const card = container.querySelector('.pnx-card')!;
    expect(card.getAttribute('data-theme')).toBe(theme);
    for (const said of ['Dinner', '₹1,800', 'For three.', 'Thali', '₹960', 'Pay Ravi', 'Split it']) expect(card.textContent).toContain(said);
    expect(show(JSON.stringify({ theme, title: 'Only this' })).container.textContent).toContain('Only this');
  });
  it('is said the same in words whatever its shape', () => {
    expect(cardsAsText(JSON.stringify({ theme: 'receipt', title: 'Dinner', big: '₹1,800', rows: [['Thali', '₹960']] }))).toBe('Dinner: ₹1,800\nThali: ₹960');
  });
});

it('the web says what the desktop says', () => {
  const py = /PROMPT = """([\s\S]*?)"""/.exec(readFileSync('../backend/primnox2/context/cards.py', 'utf8').replace(/\r\n/g, '\n'))![1];
  expect(CARDS_PROMPT.trim()).toBe(py);
});
