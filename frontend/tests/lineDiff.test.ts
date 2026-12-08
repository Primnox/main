import { describe, expect, it } from 'vitest';
import { diffCounts, lineDiff } from '../src/app/lineDiff';

describe('lineDiff', () => {
  it('keeps shared lines and marks what changed', () => {
    const d = lineDiff('a\nb\nc', 'a\nB\nc\nd');
    expect(d).toEqual([
      { kind: 'same', text: 'a' },
      { kind: 'del', text: 'b' },
      { kind: 'add', text: 'B' },
      { kind: 'same', text: 'c' },
      { kind: 'add', text: 'd' },
    ]);
    expect(diffCounts(d)).toEqual({ added: 2, removed: 1 });
  });

  it('finds the common run in the middle', () => {
    const d = lineDiff('x\n1\n2\n3\ny', 'z\n1\n2\n3\nw');
    expect(d.filter((l) => l.kind === 'same').map((l) => l.text)).toEqual(['1', '2', '3']);
  });

  it('says nothing changed for equal text', () => {
    expect(diffCounts(lineDiff('same\ntext', 'same\ntext'))).toEqual({ added: 0, removed: 0 });
  });
});
