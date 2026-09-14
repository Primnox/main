import { describe, expect, it } from 'vitest';
import { diffLines, diffStats } from '../src/lib/line-diff';

describe('diffLines', () => {
  it('marks nothing when the texts are the same', () => {
    const rows = diffLines('a\nb', 'a\nb');
    expect(rows.every((r) => r.type === 'same')).toBe(true);
    expect(rows.map((r) => r.text)).toEqual(['a', 'b']);
  });

  it('reports an inserted line in place, not as a rewrite of everything after it', () => {
    const rows = diffLines('one\nthree', 'one\ntwo\nthree');
    expect(rows).toEqual([
      { type: 'same', text: 'one', oldLine: 1, newLine: 1 },
      { type: 'added', text: 'two', oldLine: null, newLine: 2 },
      { type: 'same', text: 'three', oldLine: 2, newLine: 3 },
    ]);
  });

  it('shows a changed line as a removal followed by an addition', () => {
    const rows = diffLines('title\nold body', 'title\nnew body');
    expect(rows.map((r) => [r.type, r.text])).toEqual([
      ['same', 'title'],
      ['removed', 'old body'],
      ['added', 'new body'],
    ]);
  });

  it('handles an empty side', () => {
    expect(diffLines('', 'x').map((r) => r.type)).toEqual(['added']);
    expect(diffLines('x', '').map((r) => r.type)).toEqual(['removed']);
  });

  it('ignores the difference between CRLF and LF line endings', () => {
    expect(diffLines('a\r\nb', 'a\nb').every((r) => r.type === 'same')).toBe(true);
  });
});

describe('diffStats', () => {
  it('counts additions and removals', () => {
    expect(diffStats(diffLines('a\nb\nc', 'a\nB\nc\nd'))).toEqual({ added: 2, removed: 1 });
  });
});
