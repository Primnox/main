/* The pure modules. Cheap enough to cover properly, so they are covered
   properly — including the branches nothing in the UI exercises on a good day. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, renderHook } from '@testing-library/react';
import { STATUS_COPY } from '../src/lib/status';
import { formatElapsed, useElapsed } from '../src/lib/useElapsed';
import { TERMINAL, type TurnStatus } from '../src/types';

describe('STATUS_COPY', () => {
  const NON_TERMINAL: TurnStatus[] = [
    'queued', 'building_context', 'thinking', 'streaming', 'tool_running', 'awaiting_input',
  ];

  it('has copy for every non-terminal status', () => {
    /* These are the statuses TurnBlock renders a LiveStatus for. A missing one
       falls through to the raw status key — 'building_context' shown to a user. */
    for (const status of NON_TERMINAL) {
      expect(STATUS_COPY[status], status).toBeTruthy();
    }
  });

  it('distinguishes thinking from streaming', () => {
    expect(STATUS_COPY.thinking).not.toBe(STATUS_COPY.streaming);
  });

  it('has no copy for terminal statuses', () => {
    for (const status of TERMINAL) {
      expect(STATUS_COPY[status], status).toBeUndefined();
    }
  });
});

describe('formatElapsed', () => {
  it('renders seconds under a minute', () => {
    expect(formatElapsed(0)).toBe('0s');
    expect(formatElapsed(8)).toBe('8s');
    expect(formatElapsed(59)).toBe('59s');
  });

  it('switches to minutes at exactly 60', () => {
    expect(formatElapsed(60)).toBe('1m 00s');
  });

  it('zero-pads the seconds past a minute', () => {
    expect(formatElapsed(64)).toBe('1m 04s');
    expect(formatElapsed(3599)).toBe('59m 59s');
  });

  it('keeps counting past an hour rather than wrapping', () => {
    expect(formatElapsed(3600)).toBe('60m 00s');
  });
});

describe('useElapsed', () => {
  /* Exercised through a probe rather than renderHook: the hook's contract is
     "a number a user can trust is still moving", and the thing worth pinning
     is that it starts at the real age and advances on a real timer. */
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it('reports 0 for a missing timestamp', () => {
    expect(renderHook(() => useElapsed(0, true)).result.current).toBe(0);
  });

  it('reports the age of an already-open turn on first render', () => {
    const started = Date.now() - 42_000;
    expect(renderHook(() => useElapsed(started, true)).result.current).toBe(42);
  });

  it('advances while live', async () => {
    /* `since` is captured once, outside the render callback: the callback re-runs
       on every render, so an inline `Date.now()` would move the origin forward
       with the clock and the count would sit at 0 forever. */
    const since = Date.now();
    const { result } = renderHook(() => useElapsed(since, true));
    expect(result.current).toBe(0);
    await act(async () => { vi.advanceTimersByTime(3000); });
    expect(result.current).toBe(3);
  });

  it('stops advancing once the turn is no longer live', async () => {
    const since = Date.now();
    const { result, rerender } = renderHook(
      ({ live }: { live: boolean }) => useElapsed(since, live),
      { initialProps: { live: true } },
    );
    await act(async () => { vi.advanceTimersByTime(2000); });
    expect(result.current).toBe(2);

    rerender({ live: false });
    await act(async () => { vi.advanceTimersByTime(30_000); });
    /* The interval is cleared, so the frozen value is whatever it last read —
       what matters is that it did not keep climbing on a finished turn. */
    expect(result.current).toBe(2);
  });

  it('never reports a negative age for a timestamp in the future', () => {
    expect(renderHook(() => useElapsed(Date.now() + 10_000, false)).result.current).toBe(0);
  });
});
