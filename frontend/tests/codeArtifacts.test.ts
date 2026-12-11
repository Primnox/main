/* A page, document or diagram made in a Code session shows as a card in that
   session's transcript, live and when the session is reopened. */
import { describe, expect, it } from 'vitest';
import { emptyCode, foldCode, mergeHistory } from '../src/app/code/codeFold';

const ev = (kind: string, payload: object, seq: number) =>
  ({ kind, sequence: seq, turn_id: 't1', payload, ts: seq }) as never;

describe('artifacts in a Code session', () => {
  it('shows a card when one is made, and moves its version when it changes', () => {
    let s = foldCode(emptyCode(), ev('turn.created', { user_message: { text: 'make a page' } }, 1));
    s = foldCode(s, ev('artifact.created', { artifact_id: 'a1', title: 'Page', kind: 'html', version: 1 }, 2));
    s = foldCode(s, ev('artifact.updated', { artifact_id: 'a1', title: 'Page', kind: 'html', version: 2 }, 3));
    const cards = s.turns[0].items.filter((i) => i.k === 'artifact');
    expect(cards).toEqual([{ k: 'artifact', id: 'a1', title: 'Page', kind: 'html', language: null, version: 2 }]);
  });

  it('ignores a rename, which changes no content', () => {
    let s = foldCode(emptyCode(), ev('turn.created', {}, 1));
    s = foldCode(s, ev('artifact.updated', { artifact_id: 'a1', title: 'New', kind: 'html', version: 1, change: 'renamed' }, 2));
    expect(s.turns[0].items.some((i) => i.k === 'artifact')).toBe(false);
  });

  it('brings the cards back for a turn read from history', () => {
    const s = mergeHistory(emptyCode(), [
      { turn_id: 't9', status: 'completed', user_message: { text: 'hi' }, artifacts: [{ id: 'a9', title: 'Calc', kind: 'html', version: 1 }] },
    ]);
    expect(s.turns[0].items).toContainEqual({ k: 'artifact', id: 'a9', title: 'Calc', kind: 'html', language: null, version: 1 });
  });
});
