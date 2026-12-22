/* Long code blocks open folded with a way to see all of it; short ones don't. */
import { describe, expect, it } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { CodeBlock, FOLD_AT } from '../src/app/CodeBlock';

const lines = (n: number) => Array.from({ length: n }, (_, i) => `line_${i + 1} = ${i}`).join('\n');
const show = (code: string) => render(<PrimnoxFluentProvider><CodeBlock language="python" code={code} /></PrimnoxFluentProvider>);

describe('code block folding', () => {
  it('leaves a block at the threshold open', () => {
    show(lines(FOLD_AT));
    expect(screen.queryByRole('button', { name: /Show all/ })).toBeNull();
  });

  it('folds a longer block, unfolds and folds again, and still copies all of it', () => {
    show(lines(FOLD_AT + 10));
    const all = screen.getByRole('button', { name: `Show all ${FOLD_AT + 10} lines` });
    // Every line is in the DOM while folded: the fold only hides, so search
    // in the page and selecting by hand still reach the end.
    expect(screen.getByText(`line_${FOLD_AT + 10}`, { exact: false })).toBeTruthy();
    fireEvent.click(all);
    fireEvent.click(screen.getByRole('button', { name: 'Show less' }));
    expect(screen.getByRole('button', { name: /Show all/ })).toBeTruthy();
  });

  it('is a Tab stop only when a line runs past its edge', () => {
    const { container, unmount } = show('short = 1');
    expect(container.querySelector('pre')!.hasAttribute('tabindex')).toBe(false);
    unmount();
    const width = Object.getOwnPropertyDescriptor(Element.prototype, 'scrollWidth')!;
    Object.defineProperty(Element.prototype, 'scrollWidth', { configurable: true, get: () => 900 });
    try {
      show('a_very_long_line = 1');
      expect(screen.getByRole('group', { name: 'python, wider than the chat' }).tabIndex).toBe(0);
    } finally {
      Object.defineProperty(Element.prototype, 'scrollWidth', width);
    }
  });
});
