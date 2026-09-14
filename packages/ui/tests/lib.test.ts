/* The pure modules. Cheap enough to cover properly, so they are covered
   properly — including the branches nothing in the UI exercises on a good day. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, renderHook } from '@testing-library/react';
import { STATUS_COPY } from '../src/lib/status';
import { groupByDay } from '../src/lib/groupByDay';
import { classifyError, recoveryMessage } from '../src/lib/error_classifier';
import { formatElapsed, useElapsed } from '../src/lib/useElapsed';
import { TERMINAL, type TurnStatus } from '../src/types';
import { makeError } from './fixtures';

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

describe('groupByDay', () => {
  const DAY = 86_400_000;
  const startOfToday = () => {
    const n = new Date();
    return new Date(n.getFullYear(), n.getMonth(), n.getDate()).getTime();
  };

  it('returns nothing for an empty list', () => {
    expect(groupByDay([])).toEqual([]);
  });

  it('buckets a row from today under Today', () => {
    const [[label, rows]] = groupByDay([{ id: 'a', updated_at: startOfToday() + 60_000 }]);
    expect(label).toBe('Today');
    expect(rows).toHaveLength(1);
  });

  it('puts a row exactly at midnight in Today, not Yesterday', () => {
    /* The boundary is `>=`, so the first millisecond of today belongs to it.
       An off-by-one here silently files this morning's work under Yesterday. */
    expect(groupByDay([{ updated_at: startOfToday() }])[0][0]).toBe('Today');
  });

  it('puts the millisecond before midnight in Yesterday', () => {
    expect(groupByDay([{ updated_at: startOfToday() - 1 }])[0][0]).toBe('Yesterday');
  });

  it('walks every bucket in order regardless of input order', () => {
    const t = startOfToday();
    const rows = [
      { id: 'earlier', updated_at: t - 400 * DAY },
      { id: 'today', updated_at: t + 1000 },
      { id: 'month', updated_at: t - 20 * DAY },
      { id: 'yesterday', updated_at: t - 1 },
      { id: 'week', updated_at: t - 3 * DAY },
    ];
    expect(groupByDay(rows).map(([label]) => label)).toEqual([
      'Today', 'Yesterday', 'Previous 7 days', 'Previous 30 days', 'Earlier',
    ]);
  });

  it('preserves list order inside a bucket', () => {
    const t = startOfToday() + 1000;
    const rows = [{ id: 'first', updated_at: t }, { id: 'second', updated_at: t }];
    expect(groupByDay(rows)[0][1].map(r => r.id)).toEqual(['first', 'second']);
  });

  it('omits buckets that have no rows', () => {
    const labels = groupByDay([{ updated_at: startOfToday() + 1 }]).map(([l]) => l);
    expect(labels).toEqual(['Today']);
  });

  it('falls back to created_at when updated_at is absent', () => {
    expect(groupByDay([{ created_at: startOfToday() + 1 }])[0][0]).toBe('Today');
  });

  it('files a row with no timestamp at all under Earlier', () => {
    expect(groupByDay([{ id: 'x' }])[0][0]).toBe('Earlier');
  });

  it('files a zero timestamp under Earlier rather than 1970', () => {
    expect(groupByDay([{ updated_at: 0 }])[0][0]).toBe('Earlier');
  });
});

describe('classifyError', () => {
  it('classifies a rate limit from the code', () => {
    const c = classifyError(makeError({ code: '429', message: 'Too many requests' }));
    expect(c.category).toBe('rate_limited');
    expect(c.retryable).toBe(true);
    expect(c.fallbackable).toBe(true);
    expect(c.suggestedWait).toBe(5000);
  });

  it('classifies an auth failure and offers a key action', () => {
    const c = classifyError(makeError({ code: '401', message: 'Groq API: invalid api key' }));
    expect(c.category).toBe('auth_failed');
    expect(c.severity).toBe('critical');
    expect(c.retryable).toBe(false);
    expect(c.actionable).toBe(true);
    expect(c.actionLabel).toBe('Update API Key');
    expect(c.context?.provider).toBe('Groq');
  });

  it('classifies an auth failure from the message when there is no code', () => {
    const c = classifyError({ message: 'Your API key has expired' });
    expect(c.category).toBe('auth_failed');
  });

  it('classifies a missing capability and suggests an alternative', () => {
    const c = classifyError(makeError({ code: '', message: 'model claude-opus not available' }));
    expect(c.category).toBe('capability_missing');
    expect(c.context?.availableAlternatives).toBe('Claude Sonnet');
  });

  it('classifies quota exhaustion with a billing link', () => {
    const c = classifyError(makeError({ code: '', message: 'insufficient credit on this account' }));
    expect(c.category).toBe('quota_exceeded');
    expect(c.actionLabel).toBe('Add Credits');
    expect(c.actionUrl).toBeTruthy();
  });

  it('classifies a sandbox permission denial and is not fallbackable', () => {
    const c = classifyError(makeError({ code: '', message: 'permission denied' }));
    expect(c.category).toBe('permission_denied');
    expect(c.fallbackable).toBe(false);
    expect(c.actionLabel).toBe('Grant Permission');
  });

  it('classifies a timeout from the code and suggests a longer wait', () => {
    const c = classifyError(makeError({ code: '504', message: 'gateway' }));
    expect(c.category).toBe('timeout');
    expect(c.suggestedWait).toBe(10000);
  });

  it('classifies a tool failure as retryable', () => {
    const c = classifyError(makeError({ code: '', message: 'Traceback (most recent call last)' }));
    expect(c.category).toBe('tool_failed');
    expect(c.retryable).toBe(true);
  });

  it('classifies a transient network error', () => {
    const c = classifyError(makeError({ code: '', message: 'connection refused' }));
    expect(c.category).toBe('transient');
    expect(c.suggestedWait).toBe(3000);
  });

  it('classifies a cancellation from the code as info, not an error', () => {
    const c = classifyError(makeError({ code: 'cancelled', message: 'stopped' }));
    expect(c.category).toBe('cancelled');
    expect(c.severity).toBe('info');
    expect(c.retryable).toBe(false);
  });

  it('falls back to unknown and carries the original code through', () => {
    const c = classifyError(makeError({ code: 'weird_thing', message: 'Something odd happened' }));
    expect(c.category).toBe('unknown');
    expect(c.severity).toBe('error');
    expect(c.message).toBe('Something odd happened');
    expect(c.context?.originalCode).toBe('weird_thing');
  });

  it('inherits retryable from the error when it cannot classify', () => {
    expect(classifyError(makeError({ code: 'zzz', message: 'odd', retryable: false })).retryable)
      .toBe(false);
    expect(classifyError(makeError({ code: 'zzz', message: 'odd', retryable: true })).retryable)
      .toBe(true);
  });

  it('gives an empty message a readable fallback rather than rendering blank', () => {
    expect(classifyError(makeError({ code: 'zzz', message: '' })).message)
      .toBe('An unknown error occurred.');
  });

  it('keeps only the first line of a multi-line error', () => {
    const c = classifyError(makeError({
      code: '401',
      message: 'invalid api key\n  at provider.py:44\n  at runtime.py:12',
    }));
    expect(c.message).not.toContain('provider.py');
  });

  it('collapses a very long auth message to a fixed sentence', () => {
    const c = classifyError(makeError({ code: '401', message: `unauthorized ${'x'.repeat(200)}` }));
    expect(c.message).toBe('API key is invalid or expired.');
  });

  it('accepts a bare { message } with no code or retryable field', () => {
    const c = classifyError({ message: 'plain failure' });
    expect(c.category).toBe('unknown');
    expect(c.retryable).toBe(false);
  });
});

describe('recoveryMessage', () => {
  it('counts the retry for a transient failure when one is supplied', () => {
    const c = classifyError(makeError({ code: '', message: 'connection refused' }));
    expect(recoveryMessage(c, { retry: 2 })).toContain('(2/3)');
  });

  it('omits the counter when no retry number is known', () => {
    const c = classifyError(makeError({ code: '', message: 'connection refused' }));
    expect(recoveryMessage(c)).not.toContain('/3');
  });

  it('names the provider on a rate limit when one is supplied', () => {
    const c = classifyError(makeError({ code: '429', message: 'slow down' }));
    expect(recoveryMessage(c, { provider: 'Groq' })).toContain('Groq');
  });

  it('passes the classified message through for an actionable category', () => {
    const c = classifyError(makeError({ code: '401', message: 'invalid api key' }));
    expect(recoveryMessage(c)).toBe(c.message);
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
