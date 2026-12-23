/* The chat you asked for last is the one you get, whatever finishes first. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, renderHook } from '@testing-library/react';
import { api } from '../src/lib/crs';
import { useChat } from '../src/app/data/useChat';

const later = () => {
  let done!: (v: unknown) => void;
  return { answer: new Promise((r) => (done = r)) as never, done: (v: unknown) => act(async () => done(v)) };
};
const OLD = { conversations: [{ id: 'old', title: 'Old', turn_count: 3 }], folders: [] };
const written = { turns: [], head: 3, incognito: false, gone: false };

beforeEach(() => {
  vi.stubGlobal('WebSocket', class { static OPEN = 1; send() {} close() {} } as unknown as typeof WebSocket);
  vi.spyOn(api, 'history').mockResolvedValue(written as never);
  vi.spyOn(api, 'createConversation').mockResolvedValue({ id: 'new' } as never);
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('as the app starts', () => {
  it('New chat pressed before the list is there is not taken back by the last chat', async () => {
    vi.spyOn(api, 'listConversations').mockResolvedValue(OLD as never);
    const { result } = renderHook(() => useChat());
    await act(async () => void (await result.current.newChat()));
    await act(async () => result.current.openFirst('old'));
    expect(result.current.state.id).toBe('new');
    expect(api.history).not.toHaveBeenCalled();
  });

  it('with nothing pressed it opens the chat its address names, or a new one', async () => {
    vi.spyOn(api, 'listConversations').mockResolvedValue(OLD as never);
    const named = renderHook(() => useChat());
    await act(async () => named.result.current.openFirst('old'));
    expect(named.result.current.state.id).toBe('old');
    const plain = renderHook(() => useChat());
    await act(async () => plain.result.current.openFirst());
    expect(plain.result.current.state.id).toBe('new');
  });
});

it('a chat picked while a new one is still being made stays open', async () => {
  vi.spyOn(api, 'listConversations').mockResolvedValue(OLD as never);
  const made = later();
  vi.spyOn(api, 'createConversation').mockReturnValue(made.answer);
  const { result } = renderHook(() => useChat());
  act(() => void result.current.newChat());
  await act(async () => result.current.openConversation('old'));
  expect(result.current.state.id).toBe('old');
  await made.done({ id: 'new' });
  expect(result.current.state.id).toBe('old');
});
