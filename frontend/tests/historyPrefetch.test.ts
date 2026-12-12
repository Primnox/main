import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../src/lib/crs';

describe('history prefetch', () => {
  const calls: string[] = [];
  beforeEach(() => {
    calls.length = 0;
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      calls.push(url);
      return new Response(JSON.stringify({ turns: [], head: 0 }), { status: 200, headers: { 'Content-Type': 'application/json' } });
    }));
  });
  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it('opening right after hovering reads the history once', async () => {
    api.prefetchHistory('c1');
    await api.history('c1');
    expect(calls.filter((u) => u.includes('/c1/history'))).toHaveLength(1);
  });

  it('a prefetch is used only once', async () => {
    api.prefetchHistory('c2');
    await api.history('c2');
    await api.history('c2');
    expect(calls.filter((u) => u.includes('/c2/history'))).toHaveLength(2);
  });

  it('a stale prefetch is read again', async () => {
    vi.useFakeTimers();
    api.prefetchHistory('c3');
    vi.advanceTimersByTime(5000);
    await api.history('c3');
    expect(calls.filter((u) => u.includes('/c3/history'))).toHaveLength(2);
  });
});
