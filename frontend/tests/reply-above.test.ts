import { describe, expect, it } from 'vitest';
import { waitsForReplyAbove } from '../src/app/views/ChatView';

/* Tracker 2.7: the engine answers one message of a conversation at a time,
   and a message waiting behind another says so. */
const t = (status: string) => ({ status });

describe('waitsForReplyAbove', () => {
  it('a queued message under a reply still writing is waiting for it', () => {
    expect(waitsForReplyAbove([t('completed'), t('streaming'), t('queued')], 2)).toBe(true);
  });
  it('two queued behind one: both wait', () => {
    const turns = [t('thinking'), t('queued'), t('queued')];
    expect(waitsForReplyAbove(turns, 1)).toBe(true);
    expect(waitsForReplyAbove(turns, 2)).toBe(true);
  });
  it('queued with everything above finished is not waiting for a reply', () => {
    expect(waitsForReplyAbove([t('completed'), t('failed'), t('cancelled'), t('queued')], 3)).toBe(false);
  });
  it('the first message of a chat waits for nothing above it', () => {
    expect(waitsForReplyAbove([t('queued')], 0)).toBe(false);
  });
  it('a turn already working is not described as waiting', () => {
    expect(waitsForReplyAbove([t('streaming'), t('building_context')], 1)).toBe(false);
  });
  it('an index past the end is not a crash', () => {
    expect(waitsForReplyAbove([], 3)).toBe(false);
  });
});
