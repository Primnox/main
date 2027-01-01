/* What you said, told from the answer, and folded when it is long (app/LongMessage.tsx, useFold.ts, desk.css). jsdom lays
   nothing out, so a height is given to everything. */
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { LINES, LongMessage } from '../src/app/LongMessage';
import { reveal } from '../src/app/useFold';

let height = 0;
beforeEach(() => Object.defineProperty(HTMLElement.prototype, 'scrollHeight', { configurable: true, get: () => height }));
afterEach(() => void Reflect.deleteProperty(HTMLElement.prototype, 'scrollHeight'));
const show = (text = 'A letter\nof many lines') => render(<PrimnoxFluentProvider><LongMessage text={text} /></PrimnoxFluentProvider>);
const button = (name: string) => screen.queryByRole('button', { name });
const folded = () => button('Show all')?.getAttribute('aria-expanded') === 'false';

describe('a long message of yours', () => {
  it('shows its first lines, and all of it when asked', () => {
    height = LINES * 26 * 3;
    show();
    expect(folded()).toBe(true);
    expect(screen.getByText(/of many lines/)).toBeTruthy(); // all of its words stay in the page, to copy and to read out
    fireEvent.click(button('Show all')!);
    fireEvent.click(button('Show less')!);
    expect(folded()).toBe(true);
  });
  it('isn’t folded for the sake of a line or two', () => {
    height = LINES * 20 + 30; // without the app's stylesheet a line is Fluent's own 20 px
    show();
    expect(button('Show all')).toBeNull();
  });
  it('opens before search goes to words in it, and can be folded again afterwards', () => {
    height = LINES * 26 * 3;
    const { container } = show();
    const box = container.querySelector('.pnx-you-words')!.parentElement!;
    act(() => {
      reveal(container.querySelector('.pnx-you-words')!.firstChild);
      expect(box.style.maxHeight).toBe('none'); // at once: the place of the words is measured right after
    });
    expect(button('Show less')).toBeTruthy();
    expect(box.style.maxHeight).toBe('');
    fireEvent.click(button('Show less')!);
    expect(folded()).toBe(true);
  });
});

it('what you said is no heading of the answer above it: it has a tile, and the size of the text', () => {
  const css = readFileSync(resolve(__dirname, '../src/styles/desk.css'), 'utf8');
  expect(/\n\.pnx-you \{[^}]*background: color-mix\(in oklab, var\(--pnx-marker-given/.test(css)).toBe(true);
  expect(Number(/\n\.pnx-you \.pnx-you-words \{[^}]*font-size: calc\((\d+)px/.exec(css)![1])).toBe(17);
  expect(css).toMatch(/forced-colors: active\) \{[^}]*\.pnx-you/);
});
