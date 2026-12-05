import { describe, expect, it } from 'vitest';
import { QUOTE_MAX, quoteForReply } from '../src/lib/quote';

describe('quoteForReply', () => {
  it('quotes each line and leaves a blank line for the question', () => {
    expect(quoteForReply('first\nsecond')).toBe('> first\n> second\n\n');
  });
  it('keeps paragraph breaks inside the quote, squeezed to one', () => {
    expect(quoteForReply('a\n\n\n\nb')).toBe('> a\n>\n> b\n\n');
  });
  it('returns nothing for a blank selection', () => {
    expect(quoteForReply('   \n ')).toBe('');
  });
  it('cuts a long selection at a word, with an ellipsis', () => {
    const q = quoteForReply('word '.repeat(QUOTE_MAX));
    expect(q.length).toBeLessThan(QUOTE_MAX + 10);
    expect(q.trimEnd().endsWith('word…')).toBe(true);
  });
});
