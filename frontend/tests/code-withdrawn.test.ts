import { describe, expect, it } from 'vitest';
import { emptyCode, foldCode } from '../src/app/code/codeFold';

/* A reply the runtime took back ("Done, the tests pass." with nothing run) stayed in the session, with the true
   answer stuck to its last word: "put them in.I looked at it too" (2026-12-23). */
const play = (...events: [string, object][]) =>
  events.reduce((s, [kind, payload], i) => foldCode(s, { kind, payload, turn_id: 't', conversation_id: 'c', sequence: i + 1, ts: 1 } as never),
    foldCode(emptyCode(), { kind: 'turn.created', payload: { user_message: { text: 'go' } }, turn_id: 't', conversation_id: 'c', sequence: 0, ts: 1 } as never)).turns[0].items;
const words = (items: ReturnType<typeof play>) => items.map((it) => (it.k === 'text' ? it.text.trim() : it.k));
const step: [string, object][] = [['tool.call', { job_id: 'j', name: 'code_write', arguments: { path: 'a.py' } }], ['tool.result', { job_id: 'j', name: 'code_write', status: 'success', summary: 'ok' }]];

describe('a reply taken back', () => {
  it('goes, and what comes after it stands alone', () => {
    expect(words(play(...step, ['token', { text: 'Done, the ' }], ['token', { text: 'tests pass.' }],
      ['reply.withdrawn', { text: 'Done, the tests pass.', keep: '' }], ['token', { text: 'One test fails.' }]))).toEqual(['tool', 'One test fails.']);
  });
  it('leaves what was said before it, and the words that stay', () => {
    expect(words(play(['token', { text: 'I will look first.\n\n' }], ['token', { text: 'All done.' }], ['reply.withdrawn', { text: 'All done.' }]))).toEqual(['I will look first.']);
    expect(words(play(['token', { text: 'Reading it. read(a.py)' }], ['reply.withdrawn', { text: 'Reading it. read(a.py)', keep: 'Reading it.' }]))).toEqual(['Reading it.']);
  });
  it('never takes the same words from before a step', () => {
    expect(words(play(['token', { text: 'Done.' }], ...step, ['reply.withdrawn', { text: 'Done.' }]))).toEqual(['Done.', 'tool']);
  });
});
