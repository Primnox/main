/* A file the backend couldn't read: the event names the conversation but no
   turn (it was uploaded before any turn existed), so the fold must keep it
   anyway, or the composer chip says "ready" for a file that never will be. */
import { describe, expect, it } from 'vitest';
import { emptyState, reduce } from '../src/lib/crs';

const failed = (conversation: string, assetId: string, reason: string) => ({
  sequence: 5, ts: 1, scope: 'conversation' as const, conversation_id: conversation, turn_id: null,
  kind: 'asset.failed', payload: { asset_id: assetId, reason, name: 'minutes.pdf' },
});

describe('asset.failed', () => {
  it('is kept for the open conversation, with its reason', () => {
    const s = reduce({ ...emptyState(), id: 'c1' }, failed('c1', 'a1', 'the file is damaged'));
    expect(s.failedAssets).toEqual({ a1: 'the file is damaged' });
    expect(s.cursor).toBe(5);
  });

  it('is ignored for another conversation', () => {
    const s = reduce({ ...emptyState(), id: 'c1' }, failed('c2', 'a1', 'x'));
    expect(s.failedAssets ?? {}).toEqual({});
  });
});
