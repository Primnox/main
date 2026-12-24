/* A card while it is written, its buttons, and a card where a tile can't go. */
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { FluentProvider, webDarkTheme } from '@fluentui/react-components';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cardsInWords, cardsSoFar, readCards, tidyCards } from '../src/app/cards';
import { MarkdownMessage } from '../src/app/MarkdownMessage';
import { SayContext } from '../src/app/ReplyCards';
import { markdownToPlain } from '../src/app/plainText';
import { speakable } from '../src/app/speech';
import { chatAsMarkdown } from '../src/lib/exportChat';

afterEach(cleanup);
const CARD = '{"title": "Dentist", "big": "Fri 10:00", "text": "Bring the form.", "rows": [["Where", "MG Road"]], "list": [{"text": "Pay", "done": true}, "Call"], "bars": [["Food", 8000, "₹8,000"]], "drawing": "health", "buttons": ["Move it", "Directions"]}';
const WORDS = '**Dentist: Fri 10:00**\n\nBring the form.\n\n- Where: MG Road\n- [x] Pay\n- Call\n- Food: ₹8,000';
const fence = (body: string, name = 'cards') => `\`\`\`${name}\n${body}\n\`\`\``;
const reply = (text: string, streaming = false, say: ((t: string) => unknown) | null = null) => (
  <FluentProvider theme={webDarkTheme}>
    <SayContext.Provider value={say as never}><MarkdownMessage text={text} streaming={streaming} /></SayContext.Provider>
  </FluentProvider>
);
const tiles = () => [...document.querySelectorAll<HTMLElement>('.pnx-card:not(.pnx-card-ghost)')].map((t) => t.getAttribute('aria-label'));
const ghosts = () => document.querySelectorAll('.pnx-card-ghost').length;

describe('while it is written', () => {
  it('shows each card of a list as it is done, and never its JSON', () => {
    const text = `Three:\n\n${fence(`[${['A', 'B', 'C'].map((t) => `{"title": "${t}", "rows": [{"name": "x", "price": 1}], "buttons": ["Pick ${t}"]}`).join(', ')}]`)}\n\nDone.`;
    const { rerender } = render(reply('', true));
    const seen: string[] = [];
    for (let i = 1; i <= text.length; i += 3) {
      rerender(reply(text.slice(0, i), true));
      seen.push(`${tiles().join('')}${'·'.repeat(ghosts())}`);
      expect(document.body.textContent).not.toMatch(/[{}[\]]|"title"/);
    }
    expect([...new Set(seen)]).toEqual(['', '·', 'A·', 'AB·', 'ABC·', 'ABC']);
    rerender(reply(text));
    expect([tiles(), ghosts()]).toEqual([['A', 'B', 'C'], 0]);
  });
  it('makes no room for a ninth, which is not shown', () => {
    render(reply(`\`\`\`cards\n[${Array.from({ length: 8 }, (_, i) => `{"title": "${i}"}, `).join('')}{"title": "ni`, true));
    expect([tiles().length, ghosts()]).toEqual([8, 0]);
  });
  it('knows a list in "cards" and cards one after another', () => {
    expect(cardsSoFar('{"cards": [{"title": "A"}, {"ti')).toEqual({ whole: '{"cards": [{"title": "A"}]}', more: true });
    expect(cardsSoFar('{"title": "A"}\n{"title": "B')).toEqual({ whole: '{"title": "A"}', more: true });
    expect(cardsSoFar('{"title": "A", "rows": [{"a": 1}, {"b')).toBeNull();
    expect(cardsSoFar('[{"title": "a } ] b"}, {')).toMatchObject({ whole: '[{"title": "a } ] b"}]' });
  });
  it('keeps what there is of one that was cut off, wherever that was', () => {
    for (let i = 14; i <= CARD.length; i++) {
      const cards = readCards(CARD.slice(0, i));
      if (i > 19) expect(cards?.[0].title, CARD.slice(0, i)).toBe('Dentist');
    }
    expect(readCards(CARD.slice(0, 95))![0]).toMatchObject({ big: 'Fri 10:00', text: 'Bring the form.' });
    expect(readCards('[{"title": "A"}, {"title": "B", "big')!.map((c) => c.title)).toEqual(['A', 'B']);
    for (const no of ['', '{', '[', '{"ti', 'plain words', '}]', '"']) expect(readCards(no), no).toBeNull();
  });
});

describe('a fence not quite right', () => {
  const card = () => [tiles(), document.querySelector('pre')];
  it('is still a card, and what comes after it is not part of it', () => {
    for (const text of [`\`\`\`cards ${CARD}\n\`\`\`\n\nSee you there.`, `\`\`\`cards\n${CARD}\`\`\`\n\nSee you there.`, `\`\`\`Card\n${CARD}\n\`\`\`\nSee you there.`, `\`\`\`\n${CARD}\n\`\`\`\nSee you there.`]) {
      render(reply(text));
      expect(card(), text).toEqual([['Dentist'], null]);
      expect(screen.getByText('See you there.').closest('.pnx-cards')).toBeNull();
      cleanup();
    }
  });
  it('is a card with no fence at all when the reply is nothing else', () => {
    render(reply(CARD));
    expect(card()).toEqual([['Dentist'], null]);
    cleanup();
    render(reply(CARD.slice(0, 60), true));
    expect(ghosts()).toBe(1);
  });
  it('leaves other JSON and other code alone', () => {
    for (const text of ['{"name": "primnox", "version": 2}', fence('{"title": "x", "id": 4}', 'json'), fence('[{"title": "a", "big": 1, "id": 2}]', 'json'), 'I like cards.', fence('cards = [1]', 'python')]) {
      expect(tidyCards(text), text).toBe(text);
      expect(cardsInWords(text), text).toBe(text);
    }
  });
});

describe('its buttons', () => {
  const press = async (name: string) => { await act(async () => { fireEvent.click(screen.getByRole('button', { name })); }); };
  const off = () => screen.getAllByRole<HTMLButtonElement>('button').filter((b) => b.disabled).map((b) => b.textContent);
  it('marks what was sent, and lets the others be pressed', async () => {
    const say = vi.fn(async () => true);
    render(reply(fence(CARD), false, say));
    await press('Move it');
    expect(off()).toEqual(['Move it']);
    await press('Directions');
    expect(say.mock.calls.flat()).toEqual(['Move it', 'Directions']);
  });
  it('sends once however fast it is pressed', async () => {
    let done = (_: boolean) => {};
    const say = vi.fn(() => new Promise<boolean>((r) => { done = r; }));
    render(reply(fence(CARD), false, say));
    for (let i = 0; i < 4; i++) fireEvent.click(screen.getByRole('button', { name: 'Move it' }));
    fireEvent.click(screen.getByRole('button', { name: 'Directions' }));
    expect(say).toHaveBeenCalledTimes(1);
    await act(async () => done(true));
    expect(off()).toEqual(['Move it']);
  });
  it('can be pressed again when it did not go', async () => {
    for (const say of [async () => false, async () => { throw new Error('offline'); }]) {
      render(reply(fence(CARD), false, say));
      await press('Move it');
      expect(off()).toEqual([]);
      cleanup();
    }
  });
});

describe('where a tile can’t go', () => {
  const said = `Here:\n\n${fence(CARD)}\n\nAnything else?`;
  it('is its words', () => {
    expect(cardsInWords(said)).toBe(`Here:\n\n${WORDS}\n\nAnything else?`);
    expect(cardsInWords(fence(CARD, 'json'))).toBe(WORDS);
    expect(cardsInWords(CARD)).toBe(WORDS);
    expect(chatAsMarkdown('Teeth', [{ userText: 'when', assistantText: said }])).toBe(`# Teeth\n\n## You\n\nwhen\n\n## Primnox\n\nHere:\n\n${WORDS}\n\nAnything else?\n`);
    expect(markdownToPlain(`${said}\n\n${fence('x = 1', 'python')}`)).toBe('Here:\n\nDentist: Fri 10:00\nBring the form.\nWhere: MG Road\n☑ Pay\n• Call\nFood: ₹8,000\n\nAnything else?\n\nx = 1');
  });
  it('is read aloud without its marks', () => {
    const aloud = speakable(`${said}\n\n${fence('x = 1', 'python')}`);
    expect(aloud).toContain('Done: Pay');
    expect(aloud).toContain('(A code block.)');
    expect(aloud).not.toMatch(/[☑☐{}"*]/);
    expect(speakable(fence(CARD, 'json'))).toContain('Fri 10:00');
  });
});
