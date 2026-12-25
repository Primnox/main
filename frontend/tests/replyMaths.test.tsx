/* Bugs other chat apps have had with model replies: the \( \) maths most
 * models write, "~5" ranges struck through, and maths that starts with a digit
 * mistaken for a price. */
import { beforeAll, describe, expect, it } from 'vitest';
import { render } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { MarkdownMessage } from '../src/app/MarkdownMessage';
import { richMarkdown } from '../src/app/richMarkdown';

// Fetched on their own (richMarkdown.ts); tests/rich-markdown.test.tsx has what is shown before.
beforeAll(() => richMarkdown.preload());

const show = (text: string) =>
  render(<PrimnoxFluentProvider><MarkdownMessage text={text} /></PrimnoxFluentProvider>).container;
const maths = (text: string) => show(text).querySelectorAll('.katex').length;

describe('maths in a reply', () => {
  it('renders \\( \\) inline maths', () => {
    expect(maths('The area is \\(\\pi r^2\\) here.')).toBe(1);
  });
  it('renders \\[ \\] display maths', () => {
    expect(show('So:\n\n\\[\nx = \\frac{-b}{2a}\n\\]\n\nDone.').querySelectorAll('.katex-display').length).toBe(1);
  });
  it('renders maths that starts with a number', () => {
    expect(maths('It takes $2^n$ steps, or $2 \\times n$ at best.')).toBe(2);
  });
  it('still reads prices as prices', () => {
    expect(maths('Starter ($12/mo), Pro ($20/mo), or $5-$10 a day.')).toBe(0);
  });
  it('leaves code alone', () => {
    const c = show('Use `\\(a\\)` or:\n\n```\n\\[ b \\]\n```');
    expect(c.querySelectorAll('.katex').length).toBe(0);
    expect(c.textContent).toContain('\\(a\\)');
    expect(c.textContent).toContain('\\[ b \\]');
  });
});

describe('tildes', () => {
  it('does not strike through "about" numbers', () => {
    expect(show('Pick 1~3 items, then 4~6 more.').querySelector('del')).toBeNull();
  });
  it('still strikes through with two', () => {
    expect(show('~~old~~ new').querySelector('del')).not.toBeNull();
  });
});
