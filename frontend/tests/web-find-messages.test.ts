/* Search message by message on the web (src/web/findMessages.ts): the same answers as the desktop's. */
import { expect, it } from 'vitest';
import type { MessageQuery } from '../src/lib/crs';
import { findMessages, type ChatToSearch } from '../src/web/findMessages';
import type { TurnRow } from '../src/web/store';

const turn = (n: number, asked: string, answered: string, over: Partial<TurnRow> = {}): TurnRow => ({
  turn_id: `t${n}`, conversation_id: 'c', seq: n, status: 'completed', retry_of: null, error: null,
  user_message: { text: asked, created_at: n * 1000 } as TurnRow['user_message'], assistant_message: { text: answered, created_at: n * 1000 + 1 } as TurnRow['user_message'], ...over,
});
const chats: ChatToSearch[] = [
  { id: 'a', title: 'Trip', archived: false, pinned: true, turns: [turn(1, 'Which train goes to Hampi?', 'The night train, see https://irctc.co.in'), turn(2, 'Book it', 'Here is how.', { assets: [{ id: 'f', name: 'train-map.png', kind: 'image' }] })] },
  { id: 'b', title: 'Garden', archived: true, pinned: false, turns: [turn(3, 'tomatoes?', 'A train of thought: February.'), turn(4, 'tomatoes?', '```js\nmarch()\n```', { retry_of: 't3' })] },
];
const ask = (over: Partial<MessageQuery> = {}) => {
  const got = findMessages(chats, { q: '', kinds: [], places: null, has: [], pinned: false, sort: 'new', offset: 0, ...over });
  return [got.total, got.results.map((r) => `${r.turn_id}${r.role[0]}`).join(' ')];
};

it('finds every message, newest first, a file by its name, and nothing that was replaced', () => {
  expect(ask({ q: 'train' })).toEqual([3, 't2u t1a t1u']);
  expect(ask({ q: 'train', sort: 'old' })).toEqual([3, 't1u t1a t2u']);
  expect(ask({ q: 'TRAIN hampi' })).toEqual([1, 't1u']);
  expect(ask({ q: '"night train"' })).toEqual([1, 't1a']);
});

it('goes by who, where, with what and when', () => {
  expect(ask({ q: 'train', who: 'me' })).toEqual([2, 't2u t1u']);
  expect(ask({ places: ['b'] })).toEqual([2, 't4a t4u']);
  expect(ask({ places: [] })).toEqual([0, '']);
  expect(ask({ kinds: ['code'] })).toEqual([0, '']);
  expect(ask({ has: ['link'] })).toEqual([1, 't1a']);
  expect(ask({ has: ['image'] })).toEqual([1, 't2u']);
  expect(ask({ has: ['code'] })).toEqual([1, 't4a']);
  expect(ask({ pinned: true })[0]).toBe(4);
  expect(ask({ after: 2000, before: 4000 })).toEqual([2, 't2a t2u']);
});
