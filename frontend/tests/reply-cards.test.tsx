import { readFileSync } from 'node:fs';
import { fireEvent, render, screen } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { describe, expect, it, vi } from 'vitest';
import { apart, CALM, hex, LOUD, NIGHT, palette, PALETTES, PAPER } from '../src/app/cardColours';
import { FONT_NAMES, fontStyle } from '../src/app/cardFonts';
import { cardsAsText, isCardJson, MAX_CARDS, PATTERNS, readCards, THEMES } from '../src/app/cards';
import { markdownToPlain } from '../src/app/plainText';
import { ReplyCards, SayContext } from '../src/app/ReplyCards';
import { speakable } from '../src/app/speech';
import { COLOURS, INK } from '../src/app/desk/colours';
import * as said from '../src/web/cardsPrompt';

const dentist = JSON.stringify({ title: 'Dentist', big: 'Fri 10:00', colour: 'amber', drawing: 'calendar', rows: [['Where', 'MG Road']], list: [{ text: 'Bring the form', done: false }], buttons: ['Move it to 11', 'What should I bring?'] });
const show = (source: string, streaming = false, say?: (t: string) => void) =>
  render(<FluentProvider theme={webLightTheme}><SayContext.Provider value={say ?? null}><ReplyCards source={source} streaming={streaming} /></SayContext.Provider></FluentProvider>);

describe('reading the cards a model writes', () => {
  it('takes one card, a list, or {cards: []}', () => {
    expect(readCards(dentist)).toHaveLength(1);
    expect(readCards(`[${dentist},${dentist}]`)).toHaveLength(2);
    expect(readCards(`{"cards":[${dentist}]}`)).toHaveLength(1);
  });
  it('is nothing for what is not a card', () => {
    for (const s of ['', '[]', '{}', 'null', '3', '"x"', '[null, 4]', '{"title":{}}']) expect(readCards(s)).toBeNull();
  });
  it('keeps to its own colours, drawings and sizes whatever is asked', () => {
    const [c] = readCards(JSON.stringify({ title: 'x'.repeat(500), colour: 'url(http://x.test)', drawing: '../../etc', buttons: ['a', 'a', 'b', 'c', 'd', 'e'], bars: [['ok', '₹1,200'], ['no', 'many'], ['minus', -4]], rows: { A: 1 } }))!;
    expect(c.title).toHaveLength(90);
    expect(c.colours.card).toBe(COLOURS[0]);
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
    for (const theme of THEMES) expect(one({ theme, big: '7', rows: [['A', '3'], ['B', '1']] }).theme).toBe(theme);
    for (const theme of [undefined, 'hologram', '<b>', 7]) expect(one({ theme }).theme).toBe('plain');
    expect(one({ theme: 'Ticket' }).theme).toBe('ticket');
  });
  it('is a score only when its figures fit side by side', () => {
    expect(one({ theme: 'score', rows: [['Goa', '3']] }).theme).toBe('plain');
    expect(one({ theme: 'score', rows: [['A', '1'], ['B', '2'], ['C', '3'], ['D', '4'], ['E', '5']] }).theme).toBe('plain');
    expect(one({ theme: 'score', rows: [['Goa', 'a long sentence about it'], ['B', '1']] }).theme).toBe('plain');
  });
  it('wears a colour of its own unless one is asked for', () => {
    expect(one({ theme: 'score', rows: [['A', '3'], ['B', '1']] })).toMatchObject({ colours: { card: NIGHT, ink: PAPER }, drawing: null });
    expect(one({ theme: 'receipt', colour: '#0B3D2E' }).colours.card).toBe('#0B3D2E');
  });
  it('knows every theme, palette, font, pattern and drawing the model is told of, and tells it of every one', () => {
    const told = (all: string, from: string, to: string) => { expect(all).toContain(from); return all.slice(all.indexOf(from) + from.length, all.indexOf(to, all.indexOf(from))); };
    const names = (s: string) => s.replace(/\([^)]*\)/g, '').split(/,| or /).map((x) => x.trim()).filter(Boolean);
    const [calm, loud, free] = ['calm', 'loud', 'surprise'].map(said.cardsPrompt);
    for (const all of [calm, loud, free]) {
      expect(names(told(all, 'theme, when one suits:', all === free ? '; and dress' : '; palette,'))).toEqual([...THEMES]);
      for (const d of names(told(all, 'of the subject:', '. Most card'))) expect(one({ drawing: d }).drawing, d).toBe(d === 'none' ? null : d);
    }
    expect(names(told(calm, 'each card: one of', ' (or your own').replace('deep ones,', ''))).toEqual(Object.keys(CALM));
    expect(names(told(loud, 'each card: one of', ' (or your own'))).toEqual(Object.keys(LOUD));
    for (const n of Object.keys(PALETTES)) expect(one({ palette: n }).colours, n).toMatchObject({ card: PALETTES[n][0].toUpperCase(), ink: PALETTES[n][1].toUpperCase(), accent: PALETTES[n][2].toUpperCase() });
    expect(Object.keys(CALM).filter((n) => n in LOUD)).toEqual([]);
    // Calm keeps to the app's own faces and flat tiles.
    expect(names(told(calm, '; font:', '; drawing,')).flatMap((x) => FONT_NAMES.filter((f) => x.startsWith(`${f} `)))).toEqual(['clean', 'editorial', 'mono', 'handwritten']);
    expect(calm).not.toContain('pattern');
    for (const all of [loud, free]) {
      for (const f of names(told(all, 'font, for the feel:', '; pattern'))) expect(one({ font: f }).font, f).toBe(f);
      const patterns = told(all, '; pattern behind it,', all === loud ? '; drawing' : '. Choose');
      expect(names(patterns.slice(patterns.indexOf(':') + 1))).toEqual([...PATTERNS]);
    }
  });
  it('draws a pattern behind the words, but where there are lines already', () => {
    for (const p of PATTERNS) expect(one({ pattern: p }).pattern).toBe(p);
    expect([one({ pattern: 'sunburst' }).pattern, one({ pattern: 'Polka dots' }).pattern, one({ pattern: 'url(x)' }).pattern, one({}).pattern]).toEqual(['rays', 'dots', null, null]);
    expect((['note', 'postcard', 'receipt', 'ticket'] as const).map((theme) => one({ theme, pattern: 'dots' }).pattern)).toEqual([null, null, null, 'dots']);
    const { container } = show(JSON.stringify({ title: 'x', pattern: 'waves' }));
    expect(container.querySelector('.pnx-card-pattern')).toMatchObject({ dataset: { pattern: 'waves' } });
    expect(container.querySelector('.pnx-card-pattern')!.getAttribute('aria-hidden')).toBe('true');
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

describe('the colours of a card, which are the model\u2019s to choose', () => {
  it('reads a colour however it is written, and nothing else', () => {
    for (const v of ['#0b3d2e', '0B3D2E', ' #0B3D2EFF ', 'rgb(11, 61, 46)', 'rgba(11 61 46 / 50%)']) expect(hex(v), v).toBe('#0B3D2E');
    expect(hex('#fc0')).toBe('#FFCC00');
    expect([hex('Navy'), hex('forest green'), hex('deep-navy blue')]).toEqual(['#1B2A52', '#1D5038', '#1B2A52']);
    for (const v of ['url(http://x.test)', 'var(--x)', '#12', 'red; background: url(x)', 'constructor', '', 7, null, {}, 'linear-gradient(red, blue)', 'the colour of a long summer evening by the sea in red']) expect(hex(v), String(v)).toBeNull();
  });
  it('takes all three, by name or as a set', () => {
    const wanted = { card: '#0B3D2E', ink: '#F4E9CD', accent: '#F2A541' };
    const as = (c: object) => readCards(JSON.stringify({ title: 'x', ...c }))![0].colours;
    expect(as({ colour: '#0B3D2E', ink: '#F4E9CD', accent: '#F2A541' })).toMatchObject(wanted);
    expect(as({ palette: ['#0B3D2E', '#F4E9CD', '#F2A541'] })).toMatchObject(wanted);
    expect(as({ colours: { card: '#0B3D2E', ink: '#F4E9CD', accent: '#F2A541' } })).toMatchObject(wanted);
    expect(isCardJson(JSON.stringify({ title: 'x', colour: '#0B3D2E', ink: '#F4E9CD', accent: '#F2A541' }))).toBe(true);
  });
  it('has palettes ready to wear, each of which can be read', () => {
    for (const [name, [card, ink, accent]] of Object.entries(PALETTES)) {
      expect(apart(card, ink), `${name}: words`).toBeGreaterThan(5.5);
      expect(apart(card, accent), `${name}: accent`).toBeGreaterThan(name in CALM ? 4 : 2.9);
    }
    const as = (c: object) => readCards(JSON.stringify({ title: 'x', ...c }))![0].colours;
    const [card, ink, accent] = PALETTES.pine;
    for (const c of [{ palette: 'pine' }, { palette: ' Pine ' }, { colour: 'pine' }]) expect(as(c)).toMatchObject({ card, ink, accent });
    // A name that is no palette may still be a colour, and nonsense is neither.
    expect(as({ palette: 'navy' }).card).toBe('#1B2A52');
    expect(as({ palette: 'constructor' }).card).toBe(COLOURS[0]);
  });
  it('keeps the calm ones one family: nothing louder than the desk\u2019s own five', () => {
    // How far a colour is from grey, as a share of the most it could be at its lightness.
    const loud = (c: string) => { const v = [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16)); return (Math.max(...v) - Math.min(...v)) / 255; };
    const most = Math.max(...COLOURS.map(loud));
    for (const [name, [card]] of Object.entries(CALM)) expect(loud(card), name).toBeLessThanOrEqual(most);
  });
  it('leaves them exactly as they were picked, whatever they are', () => {
    for (const [card, ink, accent] of [['#0B3D2E', '#F4E9CD', '#F2A541'], ['#FF5A36', '#FFF3E2', '#2B0F0A'], ['#FFFFFF', '#FFFFFF', '#FFFFCC'], ['#808080', '#7F7F7F', '#818181'], ['#000000', '#000000', '#000000']])
      expect(palette(card, ink, accent)).toMatchObject({ card, ink, accent });
  });
  it('fills in only what was left out, with something that shows', () => {
    for (const card of ['#FFFFFF', '#FF5A36', '#808080', '#0B3D2E', '#000000']) {
      const p = palette(card, null, null);
      expect(p.card).toBe(card);
      expect(apart(p.ink, card), card).toBeGreaterThan(3.9);
      expect(p.accent).toBe(p.ink);
    }
    expect(palette('#0B3D2E', '#F4E9CD', null).accent).toBe('#F4E9CD');
  });
  it('gives one the colour of the page an edge', () => {
    expect([palette('#000000', null, null).edge, palette('#FFFFFF', null, null).edge, palette('#0B3D2E', null, null).edge]).toEqual([true, true, false]);
  });
  it('draws with them, and puts nothing else in the page', () => {
    const { container } = show(JSON.stringify({ title: 'Deep water', colour: '#0B3D2E', ink: '#F4E9CD', accent: '#F2A541', buttons: ['Go'] }), false, () => undefined);
    const css = container.querySelector('.pnx-card')!.getAttribute('style')!;
    expect(css).toContain('--pnx-accent: #F2A541');
    expect(css).toMatch(/background-color: rgb\(11, 61, 46\)/);
    expect(show('{"title":"x","colour":"red;background:url(http://x.test)"}').container.innerHTML).not.toContain('x.test');
  });
});

describe('odd cards', () => {
  const card = (c: object) => show(JSON.stringify(c)).container.querySelector<HTMLElement>('.pnx-card')!;
  it('runs its words as their language does, and keeps the tile as it is', () => {
    const arabic = card({ title: 'عيد ميلاد ميرا', big: '٣ مارس', theme: 'ticket' });
    expect(arabic.querySelector('.pnx-card-words')!.getAttribute('dir')).toBe('rtl');
    expect(arabic.dataset.script).toBe('other');
    const hindi = card({ title: 'मीरा का जन्मदिन' });
    expect([hindi.querySelector('.pnx-card-words')!.getAttribute('dir'), hindi.dataset.script]).toEqual(['ltr', 'other']);
    // Mostly Hindi with a word of ours, figures alone, and nothing but a face: set as ours are.
    for (const title of ['Meera का जन्मदिन', '₹1,250', '🎉']) expect(card({ title }).dataset.script, title).toBeUndefined();
  });
  it('knows its longest word, so a long figure is made to fit and not broken', () => {
    const w = (big: string) => card({ big }).querySelector<HTMLElement>('.pnx-card-big')!.style.getPropertyValue('--w');
    expect([w('₹1,23,45,678.90'), w('3 March'), w('👨‍👩‍👧‍👦')]).toEqual(['15', '5', '7']);
  });
  it('shows nothing for nothing, and something for a little', () => {
    const { container } = show(JSON.stringify({ title: 'x', bars: [['Zero', 0], ['Tiny', 0.001], ['Huge', 9e7]] }));
    expect([...container.querySelectorAll<HTMLElement>('.pnx-card-bars i > i')].map((x) => x.style.width)).toEqual(['0px', '2%', '100%']);
  });
  it('draws no picture where the words need the room', () => {
    const art = (c: object) => !!card({ title: 'x', big: '7', drawing: 'food', ...c }).querySelector('.pnx-card-art');
    expect([art({}), art({ theme: 'page' }), art({ theme: 'receipt' }), art({ theme: 'note' }), art({ theme: 'note', list: ['a'] })]).toEqual([true, false, false, true, false]);
  });
  it('is no page off a calendar without a day on it', () => {
    expect(card({ title: 'Only a title', theme: 'page' }).dataset.theme).toBeUndefined();
  });
});

describe('the fonts of a card', () => {
  const font = (c: object) => readCards(JSON.stringify({ title: 'x', ...c }))![0].font;
  it('is a pair it knows, a note by hand, and else the app\u2019s own', () => {
    for (const f of FONT_NAMES) expect(font({ font: f })).toBe(f);
    expect([font({}), font({ theme: 'note' }), font({ theme: 'note', font: 'clean' }), font({ font: 'Comic Sans' }), font({ font: 'x; } body { display: none' })]).toEqual(['clean', 'handwritten', 'clean', 'clean', 'clean']);
  });
  it('falls back to the app\u2019s own for a letter one lacks', () => {
    for (const f of FONT_NAMES.filter((x) => x !== 'clean')) expect((fontStyle(f) as Record<string, string>)['--pnx-head'], f).toMatch(/, var\(--fontFamilyBase\)$/);
    expect(fontStyle('clean')).toEqual({});
  });
  it('is worn by the card', () => {
    const { container } = show(JSON.stringify({ title: 'High score', big: '48,200', font: 'mono' }));
    const card = container.querySelector('.pnx-card')!;
    expect(card.getAttribute('data-font')).toBe('mono');
    expect(card.getAttribute('style')).toContain('Geist Mono');
    expect(show(dentist).container.querySelector('.pnx-card')!.hasAttribute('data-font')).toBe(false);
  });
});

it('the web says what the desktop says', () => {
  const py = readFileSync('../backend/primnox2/context/cards.py', 'utf8').replace(/\r\n/g, '\n');
  for (const name of ['ABOUT', 'CALM', 'LOUD', 'SURPRISE', 'REST', 'POURED', 'LIQUID'] as const) expect(said[name], name).toBe(new RegExp(`^${name} = """([\\s\\S]*?)"""`, 'm').exec(py)![1]);
  expect([said.cardsPrompt('off'), said.cardsPrompt('off', 'liquid'), said.cardsPrompt(undefined)]).toEqual(['', '', said.cardsPrompt('calm')]);
  expect([said.cardsPrompt('loud', 'liquid').trim().endsWith(said.LIQUID.trim()), said.cardsPrompt('calm', 'flat') === said.cardsPrompt('calm', 'x')]).toEqual([true, true]);
});
