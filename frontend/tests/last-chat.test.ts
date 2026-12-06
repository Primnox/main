import { afterEach, describe, expect, it, vi } from 'vitest';
import { chatToOpen, rememberChat, rememberedChat } from '../src/app/lastChat';

/* Tracker 5.5: launch reopens the chat last open, not just the newest. */
const rows = [
  { id: 'old', updated_at: 100 },
  { id: 'new', updated_at: 300 },
  { id: 'mid', updated_at: 200 },
  { id: 'secret', updated_at: 999, incognito: true },
];

describe('chatToOpen', () => {
  it('the remembered chat, even when another is newer', () => {
    expect(chatToOpen(rows, 'old')?.id).toBe('old');
  });
  it('remembered one deleted or archived (not in the list) → the newest', () => {
    expect(chatToOpen(rows, 'gone')?.id).toBe('new');
  });
  it('nothing remembered → the newest, by activity not list order', () => {
    expect(chatToOpen(rows, null)?.id).toBe('new');
  });
  it('never an incognito chat, remembered or newest', () => {
    expect(chatToOpen(rows, 'secret')?.id).toBe('new');
  });
  it('no chats at all → nothing (a new chat is made)', () => {
    expect(chatToOpen([], 'old')).toBeUndefined();
  });
  it('a missing updated_at counts as oldest, not a crash', () => {
    expect(chatToOpen([{ id: 'a' }, { id: 'b', updated_at: 1 }], null)?.id).toBe('b');
  });
});

describe('remembering', () => {
  afterEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });
  it('keeps the id across a reload', () => {
    rememberChat('c1', false);
    expect(rememberedChat()).toBe('c1');
  });
  it('an incognito chat is never written, and does not replace the last one', () => {
    rememberChat('c1', false);
    rememberChat('secret', true);
    expect(rememberedChat()).toBe('c1');
  });
  it('no id writes nothing', () => {
    rememberChat(null, false);
    rememberChat('', false);
    expect(rememberedChat()).toBeNull();
  });
  it('blocked storage is not a crash either way', () => {
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('blocked');
    });
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('blocked');
    });
    expect(() => rememberChat('c1', false)).not.toThrow();
    expect(rememberedChat()).toBeNull();
  });
});
