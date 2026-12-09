import { describe, expect, it, vi } from 'vitest';
import { TESTER_PROFILE_NAME, claimTesterKey, fetchTesterStatus, hasTesterProfile, testerKeyError } from './testerCredit';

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
    expect(p.note).toContain('$1');
    const [, init] = f.mock.calls[0] as unknown as [string, RequestInit];
    expect(init.method).toBe('POST');
    expect(JSON.parse(init.body as string)).toEqual({ replace: false });
  });

  it('a refusal becomes a plain sentence, not "status 429"', async () => {
    const f = vi.fn(async () => new Response(JSON.stringify({ error: 'too_many_replacements' }), { status: 429 }));
    await expect(claimTesterKey(deps(f), { replace: true })).rejects.toThrow(testerKeyError('too_many_replacements'));
    expect(testerKeyError('too_many_replacements')).not.toMatch(/429|too_many/);
  });

  it('knows whether the vault already holds the beta key', () => {
    expect(hasTesterProfile([{ name: TESTER_PROFILE_NAME, provider: 'openrouter' }])).toBe(true);
    expect(hasTesterProfile([{ name: 'My OpenRouter', provider: 'openrouter' }])).toBe(false);
  });
});
