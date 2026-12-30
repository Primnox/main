import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, renderHook } from '@testing-library/react';
import { useState } from 'react';
import { resetDraftStore, usePersistedDraft, flushDrafts } from '../src/app/data/draftStore';

/* Drafts survive a restart (tracker 3.8). The edge cases are all about never
   saving a draft under the wrong conversation, or wiping one by accident. */

let stored: Record<string, string>;
let puts: { id: string; text: string }[];

beforeEach(() => {
  resetDraftStore();
  stored = { c1: 'kept in c1', c2: 'kept in c2' };
  puts = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method === 'PUT') {
      const id = decodeURIComponent(url.split('/drafts/')[1]);
      puts.push({ id, text: JSON.parse(String(init.body)).text });
      return new Response('{"kept":true}', { status: 200 });
    }
    return new Response(JSON.stringify({ drafts: stored }), { status: 200 });
  }));
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

function useComposer(initialId: string | null, incognito = false, initialDraft = '') {
  const [id, setId] = useState(initialId);
  const [draft, setDraft] = useState(initialDraft);
  usePersistedDraft(id, incognito, draft, setDraft);
  return { id, setId, draft, setDraft };
}
const settle = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });

describe('drafts kept across restarts', () => {
  it('an empty box gets the stored draft back when the conversation opens', async () => {
    const h = renderHook(() => useComposer('c1'));
    await settle();
    expect(h.result.current.draft).toBe('kept in c1');
  });

  it('text already in the box wins over the stored draft, and is saved', async () => {
    const h = renderHook(() => useComposer('c1', false, 'typed before it loaded'));
    await settle();
    expect(h.result.current.draft).toBe('typed before it loaded');
    flushDrafts();
    expect(puts).toEqual([{ id: 'c1', text: 'typed before it loaded' }]);
  });

  it('opening a conversation saves nothing, so the stored draft is not wiped', async () => {
    delete stored.c1;
    renderHook(() => useComposer('c1'));
    await settle();
    flushDrafts();
    expect(puts).toEqual([]);
  });

  it('switching conversations never saves one draft under the other', async () => {
    const h = renderHook(() => useComposer('c1'));
    await settle();
    act(() => h.result.current.setDraft('edited c1'));
    act(() => h.result.current.setId('c2'));       // box still shows c1's text on this render
    act(() => h.result.current.setDraft(''));      // what the chat view does next
    await settle();
    flushDrafts();
    expect(puts.filter((p) => p.id === 'c2' && p.text === 'edited c1')).toEqual([]);
    expect(h.result.current.draft).toBe('kept in c2');
  });

  it('typing saves after a pause; clearing the box removes the draft', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
    const h = renderHook(() => useComposer('c1'));
    await act(async () => { await vi.runAllTimersAsync(); });
    act(() => h.result.current.setDraft('a'));
    act(() => h.result.current.setDraft('ab'));
    await act(async () => { await vi.advanceTimersByTimeAsync(700); });
    expect(puts).toEqual([{ id: 'c1', text: 'ab' }]);   // one write for the burst
    act(() => h.result.current.setDraft(''));
    await act(async () => { await vi.advanceTimersByTimeAsync(700); });
    expect(puts.at(-1)).toEqual({ id: 'c1', text: '' });
  });

  it('what was typed just before closing is saved when the app says that it closes', async () => {
    const h = renderHook(() => useComposer('c1'));
    await settle();
    act(() => h.result.current.setDraft('one last thought'));
    window.dispatchEvent(new Event('primnox:closing'));             // src-tauri/src/closing.rs SAY_IT
    expect(puts).toEqual([{ id: 'c1', text: 'one last thought' }]);
  });

  it('an incognito chat neither reads nor writes', async () => {
    const h = renderHook(() => useComposer('c1', true));
    await settle();
    act(() => h.result.current.setDraft('secret'));
    flushDrafts();
    expect(h.result.current.draft).toBe('secret');
    expect(puts).toEqual([]);
  });

  it('a backend that is down leaves the composer working', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch'); }));
    const h = renderHook(() => useComposer('c1'));
    await settle();
    act(() => h.result.current.setDraft('still typing'));
    flushDrafts();
    await settle();
    expect(h.result.current.draft).toBe('still typing');
  });
});
