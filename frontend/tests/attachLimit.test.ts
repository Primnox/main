import { describe, expect, it } from 'vitest';
import { MAX_ATTACHMENTS, withinAttachLimit } from '../src/lib/attachLimit';

const files = (n: number) => Array.from({ length: n }, (_, i) => `f${i}`);

describe('withinAttachLimit', () => {
  it('takes everything while there is room', () => {
    expect(withinAttachLimit(files(3), 5)).toEqual({ take: files(3), leftOut: 0, message: null });
  });
  it('takes up to the limit and says how many were left out', () => {
    const r = withinAttachLimit(files(10), MAX_ATTACHMENTS - 4);
    expect(r.take).toHaveLength(4);
    expect(r.leftOut).toBe(6);
    expect(r.message).toMatch(/4 were attached and 6 left out/);
  });
  it('takes nothing when the message is full', () => {
    const r = withinAttachLimit(files(2), MAX_ATTACHMENTS);
    expect(r.take).toEqual([]);
    expect(r.message).toMatch(/already has 20/);
  });
  it('says "was" for one file', () => {
    expect(withinAttachLimit(files(2), MAX_ATTACHMENTS - 1).message).toMatch(/1 was attached/);
  });
});
