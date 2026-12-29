import { describe, expect, it, vi } from 'vitest';
import {
  TESTER_PROFILE_NAME,
  claimTesterKey,
  fetchTesterStatus,
  fetchTesterUsage,
  limitMessage,
  testerKeyError,
  type TesterUsage,
} from './testerCredit';

const NOW = Date.UTC(2026, 11, 13, 12, 0);
const usage = (over: Partial<TesterUsage> = {}): TesterUsage => ({
  fiveHour: { usedUsd: 0.05, limitUsd: 0.15 },
  week: { usedUsd: 0.1, limitUsd: 0.4 },
  month: { usedUsd: 0.2, limitUsd: 1, resetsAt: Date.UTC(2027, 0, 1) },
  pausedUntil: null,
  pausedWindow: null,
  ...over,
});

describe('beta credit limits', () => {
  it('reads the figures, sending the sign-in token', async () => {
    const f = vi.fn(
      async () =>
        new Response(
          JSON.stringify({
            five_hour: { used_usd: 0.16, limit_usd: 0.15 },
            week: { used_usd: 0.2, limit_usd: 0.4 },
            month: { used_usd: 0.3, limit_usd: 1, resets_at: 1 },
            paused_until: 5,
            paused_window: 'five_hour',
          }),
        ),
    );
    const u = await fetchTesterUsage({ base: 'https://api.example', accessToken: async () => 'tok', fetchImpl: f as never });
    expect(u?.fiveHour.usedUsd).toBe(0.16);
    expect(u?.pausedWindow).toBe('five_hour');
    const [url, init] = f.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe('https://api.example/model-key/usage');
    expect((init.headers as Record<string, string>).authorization).toBe('Bearer tok');
  });

  it('says that a reply waits for a break to end, and until when, without amounts', () => {
    expect(limitMessage(usage({ pausedUntil: NOW + 3_600_000, pausedWindow: 'five_hour' }), NOW, 'en-US')).toMatch(
      /^Your AI credits are taking a break\. They start again at \d[^$]*$/,
    );
    expect(limitMessage(usage({ pausedUntil: NOW + 3 * 86_400_000, pausedWindow: 'week' }), NOW, 'en-US')).toMatch(
      /^Your AI credits are taking a break\. They start again \w{3} [^$]*$/,
    );
    expect(limitMessage(usage({ month: { usedUsd: 1, limitUsd: 1, resetsAt: Date.UTC(2027, 0, 1) } }), NOW, 'en-US')).toBe(
      'Your AI credits are taking a break. They start again on January 1.',
    );
    expect(limitMessage(usage(), NOW, 'en-US')).toBeNull();
  });

  it('says that an admin paused them, and gives no date: the year 3000 stands for "until they say so"', () => {
    expect(limitMessage(usage({ pausedUntil: Date.UTC(3000, 0, 1), pausedWindow: 'manual' }), NOW, 'en-US')).toBe(
      'Your AI credits are taking a break. They start again when the Primnox team turns them back on.',
    );
  });
});

const deps = (fetchImpl: unknown) => ({
  base: 'https://api.example',
  accessToken: async () => 'tok',
  fetchImpl: fetchImpl as typeof fetch,
});

describe('Primnox beta credit in the browser', () => {
  it('reads whether this person is a tester, sending their sign-in token', async () => {
    const f = vi.fn(async () => new Response(JSON.stringify({ eligible: true, issued: false, limit_usd: 1 }), { status: 200 }));
    expect(await fetchTesterStatus(deps(f))).toEqual({ eligible: true, issued: false, limitUsd: 1 });
    const [url, init] = f.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe('https://api.example/model-key');
    expect((init.headers as Record<string, string>).authorization).toBe('Bearer tok');
  });

  it('no server configured means no beta credit, without a request', async () => {
    const f = vi.fn();
    expect(await fetchTesterStatus({ ...deps(f), base: '' })).toBeNull();
    expect(f).not.toHaveBeenCalled();
  });

  it('a failed status read is treated as no beta credit', async () => {
    const f = vi.fn(async () => {
      throw new TypeError('Failed to fetch');
    });
    expect(await fetchTesterStatus(deps(f))).toBeNull();
  });

  it('claiming returns an OpenRouter profile ready to save, on a cheap default model', async () => {
    const f = vi.fn(async () => new Response(JSON.stringify({ key: 'sk-or-v1-abc', limit_usd: 1 }), { status: 200 }));
    const p = await claimTesterKey(deps(f), { replace: false });
    expect(p).toMatchObject({ name: TESTER_PROFILE_NAME, provider: 'openrouter', apiKey: 'sk-or-v1-abc' });
    expect(p.model).toBeTruthy();
    expect(p.note).toBe('Paid by Primnox.');
    const [, init] = f.mock.calls[0] as unknown as [string, RequestInit];
    expect(init.method).toBe('POST');
    expect(JSON.parse(init.body as string)).toEqual({ replace: false });
  });

  it('a refusal becomes a plain sentence, not "status 429"', async () => {
    const f = vi.fn(async () => new Response(JSON.stringify({ error: 'too_many_replacements' }), { status: 429 }));
    await expect(claimTesterKey(deps(f), { replace: true })).rejects.toThrow(testerKeyError('too_many_replacements'));
    expect(testerKeyError('too_many_replacements')).not.toMatch(/429|too_many/);
  });
});
