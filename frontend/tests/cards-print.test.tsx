/* A chat with cards on paper: words in ink on white, in every style. The page has none of the app's stylesheet, so what a
 * card carries on itself is all there is of it. */
import { cleanup, render } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { StyleContext, type AppStyle } from '../src/app/appStyle';
import { MarkdownMessage } from '../src/app/MarkdownMessage';
import { chatAsPage } from '../src/app/printChat';
import { SayContext } from '../src/app/ReplyCards';

vi.mock('../src/app/liquid/engine', async (own) => ({ ...(await own<object>()), canPour: () => true, liquid: () => ({ stop() {}, rest() {}, resize() {}, touch() {} }) }));
globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;
globalThis.IntersectionObserver ??= class { observe() {} unobserve() {} disconnect() {} } as never;
afterEach(cleanup);
// Deep, so its own words are pale; a drawing, a pattern and a button, none of which are for paper.
const card = (theme: string) => ({ theme, title: 'Dentist', big: 'Fri 10:00', text: 'Bring the form.', palette: 'night', pattern: 'dots', drawing: 'health', rows: [['Where', 'MG Road'], ['Seat', '12']], list: [{ text: 'Pay', done: true }], bars: [['Food', 8000, '₹8,000']], buttons: ['Move it to 11'] });
function printed(way: AppStyle, cards: unknown) {
  const { container } = render(
    <PrimnoxFluentProvider><StyleContext.Provider value={way}><SayContext.Provider value={async () => true}>
      <div data-turn="t"><MarkdownMessage turnId="t" text={`Before.\n\n\`\`\`cards\n${JSON.stringify(cards)}\n\`\`\`\n\nAfter.`} /></div>
    </SayContext.Provider></StyleContext.Provider></PrimnoxFluentProvider>,
  );
  expect(container.querySelectorAll('.pnx-card').length).toBeGreaterThan(0);
  return new DOMParser().parseFromString(chatAsPage('Chat', [{ id: 't', userText: 'When?' }], container), 'text/html');
}

describe('cards on paper', () => {
  for (const way of ['flat', 'poured', 'liquid'] as const)
    it(`are their words in ink, ${way}`, () => {
      const page = printed(way, ['ticket', 'receipt', 'note', 'page', 'poster', 'score', 'postcard', 'plain'].map(card));
      const cards = [...page.querySelectorAll<HTMLElement>('.pnx-card')];
      expect(cards).toHaveLength(8);
      for (const c of cards) {
        for (const w of ['Dentist', 'Fri 10:00', 'Bring the form.', 'MG Road', 'Done: Pay', '₹8,000']) expect(c.textContent).toContain(w);
        expect(c.style.color).toBe('');
        expect(c.style.backgroundColor).toBe('');
        expect(c.style.borderLeftColor).not.toBe('');
      }
      // Nothing of the picture: a cloned canvas is blank, and as tall as the card with the drop's room.
      expect(page.querySelectorAll('canvas, svg, button, .pnx-card-pattern, .pnx-card-stamp')).toHaveLength(0);
      expect(page.body.textContent).toMatch(/Before\.[\s\S]*After\./);
    });
  it('and one is kept on one page', () => {
    expect(printed('liquid', card('plain')).querySelector('style')!.textContent).toMatch(/\.pnx-card\{[^}]*color:#1b1b1f[^}]*break-inside:avoid/);
  });
});
