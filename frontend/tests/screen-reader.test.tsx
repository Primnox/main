import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, render, screen } from '@testing-library/react';
import { FinishAnnouncer, endedSay } from '../src/app/finishAnnounce';
import { WorkLine } from '../src/app/WorkLine';

/* Tracker 2.8: a reply's words are never announced as they stream; its end
   is announced once. */
const T = (id: string, status: string) => ({ id, status });

describe('endedSay', () => {
  const was = (...p: [string, string][]) => new Map(p);
  it('running → completed / failed / cancelled', () => {
    expect(endedSay(was(['a', 'streaming']), [T('a', 'completed')])).toBe('Reply finished.');
    expect(endedSay(was(['a', 'thinking']), [T('a', 'failed')])).toBe('Reply failed.');
    expect(endedSay(was(['a', 'queued']), [T('a', 'cancelled')])).toBe('Reply stopped.');
  });
  it('already finished when first seen (an opened chat) is not news', () => {
    expect(endedSay(new Map(), [T('a', 'completed')])).toBeNull();
  });
  it('still running is not news', () => {
    expect(endedSay(was(['a', 'thinking']), [T('a', 'streaming')])).toBeNull();
  });
  it('finished staying finished is not news again', () => {
    expect(endedSay(was(['a', 'completed']), [T('a', 'completed')])).toBeNull();
  });
  it('two ending at once: the newest is said', () => {
    expect(endedSay(was(['a', 'streaming'], ['b', 'queued']), [T('a', 'completed'), T('b', 'cancelled')])).toBe('Reply stopped.');
  });
});

describe('FinishAnnouncer', () => {
  afterEach(() => vi.useRealTimers());
  it('says it once in a polite status region, then clears', () => {
    vi.useFakeTimers();
    const { rerender } = render(<FinishAnnouncer turns={[T('a', 'streaming')]} scope="c1" />);
    const region = screen.getByRole('status');
    expect(region).toHaveAttribute('aria-live', 'polite');
    expect(region.textContent).toBe('');
    rerender(<FinishAnnouncer turns={[T('a', 'completed')]} scope="c1" />);
    expect(region.textContent).toBe('Reply finished.');
    act(() => {
      vi.advanceTimersByTime(4100);
    });
    expect(region.textContent).toBe('');
  });
  it('switching to another conversation announces nothing', () => {
    const { rerender } = render(<FinishAnnouncer turns={[T('a', 'streaming')]} scope="c1" />);
    rerender(<FinishAnnouncer turns={[T('x', 'completed')]} scope="c2" />);
    expect(screen.getByRole('status').textContent).toBe('');
  });
  it('a chat opened with finished replies announces nothing', () => {
    render(<FinishAnnouncer turns={[T('a', 'completed'), T('b', 'failed')]} scope="c1" />);
    expect(screen.getByRole('status').textContent).toBe('');
  });
});

describe('nothing counts out loud', () => {
  it('the working line, in Chat and in Code, keeps its seconds out of the status region', () => {
    const { container } = render(<WorkLine mark={null} label="Running the tests…" secs={42} note="2/5" />);
    // Only the words are a live region; the timer sits beside it, hidden.
    const status = container.querySelector('[role="status"]')!;
    expect(status.textContent).toBe('Running the tests…');
    const time = container.querySelector('.pnx-work-time')!;
    expect(time.textContent).toBe('42s · 2/5');
    expect(time.getAttribute('aria-hidden')).toBe('true');
    expect(status.contains(time)).toBe(false);
    // Both draw it with this one component.
    for (const view of ['ChatView', 'CodeView']) {
      expect(readFileSync(resolve(__dirname, `../src/app/views/${view}.tsx`), 'utf8')).toMatch(/<WorkLine\b/);
    }
  });
});
