import { describe, expect, it } from 'vitest';
import { healStreaming } from '../src/app/markdownText';

describe('healStreaming', () => {
  it('closes an open bold', () => {
    expect(healStreaming('This is **important')).toBe('This is **important**');
  });
  it('closes an open code span, and ignores asterisks inside it', () => {
    expect(healStreaming('Run `npm **run')).toBe('Run `npm **run`');
  });
  it('closes an open strikethrough', () => {
    expect(healStreaming('Not ~~this')).toBe('Not ~~this~~');
  });
  it('leaves finished markers alone', () => {
    const done = 'A **bold** word and `code` and ~~gone~~.';
    expect(healStreaming(done)).toBe(done);
  });
  it('leaves an open code fence alone', () => {
    const open = 'Here:\n\n```ts\nconst a = **b';
    expect(healStreaming(open)).toBe(open);
  });
  it('only touches the last paragraph', () => {
    expect(healStreaming('First **odd\n\nSecond **open')).toBe('First **odd\n\nSecond **open**');
  });
  it('does not mistake a bullet for bold', () => {
    const list = '* one\n* two';
    expect(healStreaming(list)).toBe(list);
  });
  it('handles empty text', () => {
    expect(healStreaming('')).toBe('');
  });
});
