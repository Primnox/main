import { readFileSync } from 'node:fs';
import { fireEvent, render, screen } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { describe, expect, it, vi } from 'vitest';
import { cardsAsText, isCardJson, MAX_CARDS, readCards } from '../src/app/cards';
import { markdownToPlain } from '../src/app/plainText';
import { ReplyCards, SayContext } from '../src/app/ReplyCards';
import { speakable } from '../src/app/speech';
import { COLOURS } from '../src/app/desk/colours';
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

it('the web says what the desktop says', () => {
  const py = /PROMPT = """([\s\S]*?)"""/.exec(readFileSync('../backend/primnox2/context/cards.py', 'utf8').replace(/\r\n/g, '\n'))![1];
  expect(CARDS_PROMPT.trim()).toBe(py);
});
