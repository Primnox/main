import { beforeEach, describe, expect, it } from 'vitest';
import { act, renderHook } from '@testing-library/react';
import { noteReplyEvent, resetReplyMarks, seenReply, useReplyMarks } from '../src/app/data/replyMarks';
import { dayMarks, dayName } from '../src/lib/dayMarks';
import { replyTitle } from '../src/lib/replyTitle';
import { wordsIn } from '../src/app/GlobalSearch';

const ev = (kind: string, conversation_id = 'a') => ({ kind, conversation_id });

describe('marks on chats in the sidebar', () => {
  beforeEach(() => act(() => resetReplyMarks()));
  it('shows a chat writing after you leave it, then that its reply is new, until you look', () => {
    const { result } = renderHook(() => useReplyMarks());
    act(() => noteReplyEvent(ev('turn.created'), 'a'));
    expect(result.current.get('a')).toBe('writing');
    act(() => noteReplyEvent(ev('turn.completed'), 'b'));
    expect(result.current.get('a')).toBe('new');
    act(() => seenReply('a', false));
    expect(result.current.size).toBe(0);
  });
  it('says nothing about a reply you watched or stopped', () => {
    const { result } = renderHook(() => useReplyMarks());
    act(() => { noteReplyEvent(ev('token'), 'a'); noteReplyEvent(ev('turn.completed'), 'a'); });
    expect(result.current.size).toBe(0);
    act(() => { noteReplyEvent(ev('token'), 'b'); noteReplyEvent(ev('turn.cancelled'), 'b'); });
    expect(result.current.size).toBe(0);
  });
  it('keeps the mark of a chat opened while it is still writing', () => {
    const { result } = renderHook(() => useReplyMarks());
    act(() => { noteReplyEvent(ev('token'), 'b'); seenReply('a', true); });
    expect(result.current.get('a')).toBe('writing');
    // Its end was never heard of (the connection dropped): opening it finds out.
    act(() => seenReply('a', false));
    expect(result.current.size).toBe(0);
  });
});

describe('days in a chat', () => {
  const now = new Date(2026, 11, 16, 9, 0);
  const at = (d: number, h = 12, m = 11, y = 2026) => new Date(y, m, d, h).getTime();
  it('names a day by how long ago it was', () => {
    expect(dayName(at(16, 1), now)).toBe('Today');
    expect(dayName(at(15, 23), now)).toBe('Yesterday');
    expect(dayName(at(12), now)).toBe(new Intl.DateTimeFormat(undefined, { weekday: 'long' }).format(at(12)));
    expect(dayName(at(1), now)).toMatch(/1/);
    expect(dayName(at(1, 12, 0, 2025), now)).toMatch(/2025/);
  });
  it('marks where the day changes, and nothing in a chat from one day', () => {
    const t = (id: string, createdAt: number) => ({ id, createdAt });
    expect(dayMarks([t('a', at(16, 1)), t('b', at(16, 2))], now).size).toBe(0);
    expect([...dayMarks([t('a', at(15)), t('b', at(15, 13)), t('c', at(16, 1))], now)]).toEqual([['a', 'Yesterday'], ['c', 'Today']]);
  });
});

it('names a saved reply by its heading, else the question', () => {
  expect(replyTitle('```md\n# not this\n```\n\n## **Tides** explained\ntext', 'q')).toBe('Tides explained');
  expect(replyTitle('plain words', 'what is a tide?')).toBe('what is a tide?');
  expect(replyTitle('x', 'y'.repeat(200))).toHaveLength(80);
});

it('looks inside the chat for words that are there', () => {
  expect(wordsIn('…the Blue Whale is big…', 'blue whale')).toBe('blue whale');
  expect(wordsIn('…the whale is blue…', 'blue whale')).toBe('whale');
  expect(wordsIn('nothing here', 'zebra')).toBeUndefined();
});
