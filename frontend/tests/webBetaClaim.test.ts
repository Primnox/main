/* Session.claimBetaCredit: who gets a beta credit key, and when it's replaced. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { SessionStore } from '../../web/client/src/auth/session';
import { MockAuthClient } from '../../web/client/src/auth/supabase';
import { TESTER_PROFILE_NAME } from '../../web/client/src/model/testerCredit';
import { Session, memoryVaultApi } from '../src/web/engine/session';

const realFetch = globalThis.fetch;
afterEach(() => {
  globalThis.fetch = realFetch;
});

/** A server where the person is eligible; `issued` says whether a live key exists. */
function server(issued: boolean) {
  const posts: unknown[] = [];
  globalThis.fetch = vi.fn(async (url: string, init?: RequestInit) => {
    if (String(url).endsWith('/model-key') && (init?.method ?? 'GET') === 'GET')
      return new Response(JSON.stringify({ eligible: true, issued, limit_usd: 1 }), { status: 200 });
    posts.push(JSON.parse(String(init?.body)));
    return new Response(JSON.stringify({ key: `sk-or-v1-fresh${posts.length}`, limit_usd: 1 }), { status: 200 });
  }) as unknown as typeof fetch;
  return posts;
}

async function open() {
  const auth = new SessionStore(new MockAuthClient({ userId: 'u1', email: 'me@example.test', accessToken: 't', expiresAt: Math.floor(Date.now() / 1000) + 3600 }));
  await auth.init();
  const s = new Session(auth, memoryVaultApi(), { renderApiBase: 'https://srv.test', betaEscrow: false });
  await s.init();
  await s.createStandard();
  return s;
}

const beta = (key: string) => ({ name: TESTER_PROFILE_NAME, base_url: 'https://openrouter.ai/api/v1', api_type: 'openai' as const, model: 'm', kind: 'openrouter', api_key: key });
const own = { name: 'My key', base_url: 'https://api.example/v1', api_type: 'openai' as const, model: 'x', kind: 'openai', api_key: 'mine' };

describe('beta credit keys', () => {
  it('a first-run tester gets one and starts on it', async () => {
    server(false);
    const s = await open();
    await s.claimBetaCredit();
    expect(s.loadKeys().active).toBe(TESTER_PROFILE_NAME);
    expect(s.loadKeys().profiles[0]!.api_key).toBe('sk-or-v1-fresh1');
  });

  it('a saved key that was switched off (role removed, then given back) is replaced; their chosen model stays', async () => {
    const posts = server(false);
    const s = await open();
    await s.saveKeys([beta('sk-or-v1-dead'), own], 'My key');
    await s.claimBetaCredit();
    expect(posts).toEqual([{ replace: false }]);
    const keys = s.loadKeys();
    expect(keys.profiles.find((p) => p.name === TESTER_PROFILE_NAME)!.api_key).toBe('sk-or-v1-fresh1');
    expect(keys.active).toBe('My key');
  });

  it('a saved key that is still live is left alone', async () => {
    const posts = server(true);
    const s = await open();
    await s.saveKeys([beta('sk-or-v1-live')], TESTER_PROFILE_NAME);
    await s.claimBetaCredit();
    expect(posts).toEqual([]);
    expect(s.loadKeys().profiles[0]!.api_key).toBe('sk-or-v1-live');
  });

  it('someone using only their own key gets nothing pushed on them', async () => {
    const posts = server(false);
    const s = await open();
    await s.saveKeys([own], 'My key');
    await s.claimBetaCredit();
    expect(posts).toEqual([]);
  });
});

describe('the one model for saved beta keys', () => {
  it('a beta key saved on an earlier default (a fixed model, the Auto Router, Jev) moves onto DeepSeek; one the person changed stays', async () => {
    server(true);
    const s = await open();
    await s.saveKeys([{ ...beta('sk-or-v1-live'), model: 'google/gemini-2.5-flash-lite' }], TESTER_PROFILE_NAME);
    await s.claimBetaCredit();
    expect(s.loadKeys().profiles[0]!.model).toBe('deepseek/deepseek-v4.1-flash-1214');

    for (const earlier of ['openrouter/auto', 'typesafe/jev-router']) {
      const u = await open();
      await u.saveKeys([{ ...beta('sk-or-v1-live'), model: earlier }], TESTER_PROFILE_NAME);
      await u.claimBetaCredit();
      expect(u.loadKeys().profiles[0]!.model).toBe('deepseek/deepseek-v4.1-flash-1214');
    }

    const t = await open();
    await t.saveKeys([{ ...beta('sk-or-v1-live'), model: 'anthropic/claude-haiku' }], TESTER_PROFILE_NAME);
    await t.claimBetaCredit();
    expect(t.loadKeys().profiles[0]!.model).toBe('anthropic/claude-haiku');
  });
});
