import { describe, expect, it } from 'vitest';
import {
  FIVE_HOURS_MS,
  WEEK_MS,
  checkKey,
  evaluate,
  freesAt,
  nextMonthStart,
  spentWithin,
  type LimitDeps,
  type LiveKey,
  type Sample,
} from './tester-limits.js';

const H = 3_600_000;
const T0 = Date.UTC(2026, 11, 13, 12, 0, 0);
const LIMITS = { fiveHourUsd: 0.15, weekUsd: 0.4, monthUsd: 1 };

describe('spending windows', () => {
  it('counts only what was spent inside the window', () => {
    const s: Sample[] = [
      { at: T0, usd: 0 },
      { at: T0 + 1 * H, usd: 0.05 },
      { at: T0 + 6 * H, usd: 0.1 },
    ];
    expect(spentWithin(s, T0 + 6 * H, FIVE_HOURS_MS)).toBeCloseTo(0.05);
    expect(spentWithin(s, T0 + 6 * H, WEEK_MS)).toBeCloseTo(0.1);
  });

  it('is over at the limit and says when the oldest spend ages out', () => {
    const s: Sample[] = [
      { at: T0, usd: 0 },
      { at: T0 + 1 * H, usd: 0.1 },
      { at: T0 + 2 * H, usd: 0.16 },
    ];
    const ev = evaluate(s, T0 + 2 * H, LIMITS);
    expect(ev.over).toBe('five_hour');
    // Under 0.15 once the 0.10 step (at +1h) is out of the window: +6h.
    expect(ev.until).toBe(T0 + 1 * H + FIVE_HOURS_MS);
    expect(freesAt(s, FIVE_HOURS_MS, 0.15)).toBe(T0 + 1 * H + FIVE_HOURS_MS);
  });

  it('the weekly window wins when it keeps the key off longer', () => {
    const s: Sample[] = [{ at: T0, usd: 0 }];
    for (let d = 1; d <= 4; d++) s.push({ at: T0 + d * 24 * H, usd: d * 0.1 });
    const ev = evaluate(s, T0 + 4 * 24 * H, LIMITS);
    expect(ev.over).toBe('week');
    expect(ev.until).toBe(T0 + 24 * H + WEEK_MS);
  });

  it('a limit of 0 switches that window off', () => {
    const s: Sample[] = [
      { at: T0, usd: 0 },
      { at: T0 + H, usd: 5 },
    ];
    expect(evaluate(s, T0 + H, { fiveHourUsd: 0, weekUsd: 0, monthUsd: 0 }).over).toBeNull();
  });

  it('the month resets on the first, UTC', () => {
    expect(nextMonthStart(T0)).toBe(Date.UTC(2027, 0, 1));
  });
});

describe('the month, per person', () => {
  const D = (day: number, month = 11) => Date.UTC(2026, month, day, 12);
  const roomy = { fiveHourUsd: 10, weekUsd: 10, monthUsd: 1 };

  it('counts only this calendar month', () => {
    const s: Sample[] = [
      { at: D(28, 10), usd: 0 },
      { at: D(30, 10), usd: 0.9 },
      { at: D(10), usd: 1.2 },
    ];
    expect(evaluate(s, D(10), roomy).month.usedUsd).toBeCloseTo(0.3);
    expect(evaluate(s, D(10), roomy).over).toBeNull();
  });

  it('is over at $1 across every key the person had, until the next month starts', () => {
    // Spent on three keys in turn (each a fresh $1 at OpenRouter): the person's total is what counts.
    const s: Sample[] = [
      { at: D(1), usd: 0 },
      { at: D(3), usd: 0.4 },
      { at: D(12), usd: 0.8 },
      { at: D(14), usd: 1.05 },
    ];
    const ev = evaluate(s, D(14), roomy);
    expect(ev.over).toBe('month');
    expect(ev.until).toBe(Date.UTC(2027, 0, 1));
  });
});

function fake(opts: { usage: number[]; retired?: number }) {
  let now = T0;
  const samples: Sample[] = [];
  const calls: Array<[string, boolean]> = [];
  const key: LiveKey = {
    id: 'k1',
    userId: 'u1',
    keyHash: 'h1',
    pausedUntil: null,
    pausedWindow: null,
    usageUsd: 0,
    monthUsd: 0,
    monthLimitUsd: 1,
    checkedAt: null,
  };
  const usage = [...opts.usage];
  const deps: LimitDeps = {
    limits: LIMITS,
    now: () => now,
    activeKeys: async () => [key],
    othersUsd: async () => opts.retired ?? 0,
    samples: async (_u, since) => {
      const before = samples.filter((s) => s.at < since);
      return [...before.slice(-1), ...samples.filter((s) => s.at >= since)];
    },
    addSample: async (_u, at, usd) => {
      samples.push({ at, usd });
    },
    saveKey: async (_id, v) => {
      key.pausedUntil = v.pausedUntil;
      key.pausedWindow = v.pausedWindow;
      key.checkedAt = v.checkedAt;
    },
    openrouter: {
      usage: async () => ({ usd: usage.length > 1 ? usage.shift()! : usage[0]!, monthUsd: 0 }),
      setDisabled: async (h, d) => {
        calls.push([h, d]);
      },
    },
  };
  return { deps, key, calls, samples, advance: (ms: number) => (now += ms) };
}

describe('checking a key', () => {
  it('pauses a key once its 5-hour window is spent, once, then resumes it', async () => {
    const f = fake({ usage: [0, 0.16, 0.16, 0.16] });
    await checkKey(f.deps, f.key);
    f.advance(H);
    const st = await checkKey(f.deps, f.key);
    expect(st.pausedWindow).toBe('five_hour');
    expect(st.pausedUntil).toBe(T0 + H + FIVE_HOURS_MS);
    f.advance(H);
    await checkKey(f.deps, f.key); // still over: no second disable
    expect(f.calls).toEqual([['h1', true]]);
    f.advance(5 * H);
    const later = await checkKey(f.deps, f.key);
    expect(later.pausedUntil).toBeNull();
    expect(f.calls).toEqual([
      ['h1', true],
      ['h1', false],
    ]);
  });

  it('counts a replaced key’s spend: windows are per person', async () => {
    // 0.10 on the retired key, 0.06 on the new one.
    const f = fake({ usage: [0, 0.06], retired: 0.1 });
    f.samples.push({ at: T0 - H, usd: 0 });
    await checkKey(f.deps, f.key);
    f.advance(H);
    const st = await checkKey(f.deps, f.key);
    expect(st.fiveHour.usedUsd).toBeCloseTo(0.16);
    expect(st.pausedWindow).toBe('five_hour');
  });

  it('a re-added person’s new key starts at $0 at OpenRouter, but their month carries on', async () => {
    // $0.95 spent this month on keys since retired; $0.06 on the new one.
    const f = fake({ usage: [0, 0.06], retired: 0.95 });
    f.samples.push({ at: Date.UTC(2026, 11, 2), usd: 0 });
    await checkKey(f.deps, f.key);
    f.advance(H);
    const st = await checkKey(f.deps, f.key);
    expect(st.month.usedUsd).toBeCloseTo(1.01);
    expect(st.pausedWindow).toBe('month');
    expect(st.pausedUntil).toBe(Date.UTC(2027, 0, 1));
  });

  it('an admin’s pause holds the key off whatever the windows say, until lifted', async () => {
    const f = fake({ usage: [0, 0, 0] });
    f.key.manualPause = true;
    const st = await checkKey(f.deps, f.key);
    expect(st.pausedWindow).toBe('manual');
    expect(f.calls).toEqual([['h1', true]]);
    f.key.manualPause = false;
    f.advance(H);
    expect((await checkKey(f.deps, f.key)).pausedUntil).toBeNull();
    expect(f.calls).toEqual([
      ['h1', true],
      ['h1', false],
    ]);
  });

  it('a person’s own limits replace the defaults', async () => {
    const f = fake({ usage: [0, 0.3] });
    f.key.limits = { fiveHourUsd: 0.5, monthUsd: 5 };
    await checkKey(f.deps, f.key);
    f.advance(H);
    const st = await checkKey(f.deps, f.key);
    expect(st.pausedUntil).toBeNull(); // 0.30 is under their 0.50, though over the 0.15 default
    expect(st.fiveHour.limitUsd).toBe(0.5);
    expect(st.month.limitUsd).toBe(5);
  });

  it('raises OpenRouter’s cap where a raised month never got there, and leaves the others alone', async () => {
    const { deps, key } = fake({ usage: [0.01] });
    const set: Array<[string, number]> = [];
    let cap: number | null = 1;
    deps.openrouter.usage = async () => ({ usd: 0.01, monthUsd: 0, capUsd: cap });
    deps.openrouter.setLimit = async (h, usd) => {
      set.push([h, usd]);
      cap = usd;
    };
    await checkKey(deps, key);
    expect(set).toEqual([]); // $1 and $1
    key.limits = { monthUsd: 5 };
    await checkKey(deps, key);
    await checkKey(deps, key);
    expect(set).toEqual([['h1', 5]]); // once: then it holds
    key.limits = { monthUsd: 0.5 };
    cap = null; // OpenRouter didn't say
    await checkKey(deps, key);
    expect(set).toHaveLength(1);

    key.limits = { monthUsd: 9 };
    cap = 5;
    deps.openrouter.setLimit = async () => {
      throw new Error('down');
    };
    await expect(checkKey(deps, key)).resolves.toMatchObject({ month: { limitUsd: 9 } }); // the check itself goes on
  });

  it('records a sample only when the total moved', async () => {
    const f = fake({ usage: [0.02, 0.02, 0.03] });
    await checkKey(f.deps, f.key);
    f.advance(60_000);
    await checkKey(f.deps, f.key);
    f.advance(60_000);
    await checkKey(f.deps, f.key);
    expect(f.samples.map((s) => s.usd)).toEqual([0.02, 0.03]);
  });
});
