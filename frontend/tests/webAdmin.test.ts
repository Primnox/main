import { afterEach, describe, expect, it, vi } from 'vitest';
import { WEB_API, WebBackend } from '../src/web/backend';
import { httpAdminApi, memoryAdminApi } from '../src/web/admin';
import { httpCredits } from '../src/web/beta';
import { httpDevicesApi } from '../src/web/devices';
import { memoryKV } from '../src/web/store';

afterEach(() => vi.unstubAllGlobals());

const call = (b: WebBackend, method: string, path: string, body?: unknown) => b.handle(method, new URL(WEB_API + path), body);

describe('the admin dashboard’s calls', () => {
  it('says who I am, lists people, and gives and removes roles', async () => {
    const account = { email: () => 'Boss@Example.com', signOut: async () => undefined };
    const b = new WebBackend({ kv: memoryKV(), account, admin: memoryAdminApi(() => 'Boss@Example.com') });
    expect((await call(b, 'GET', '/web/admin/me')).json).toEqual({ role: 'admin', email: 'boss@example.com' });
    expect((await call(b, 'PUT', `/web/admin/people/${encodeURIComponent('new@example.com')}`, { role: 'beta_tester' })).status).toBe(200);
    const { json } = await call(b, 'GET', '/web/admin/people');
    expect((json as any).people.map((p: any) => [p.email, p.role])).toEqual([
      ['boss@example.com', 'admin'],
      ['new@example.com', 'beta_tester'],
    ]);
    await call(b, 'PUT', `/web/admin/people/${encodeURIComponent('new@example.com')}`, { role: null });
    expect(((await call(b, 'GET', '/web/admin/people')).json as any).people).toHaveLength(1);
  });

  it('a refusal comes back as the server’s sentence', async () => {
    const b = new WebBackend({ kv: memoryKV(), admin: memoryAdminApi(() => 'boss@example.com') });
    const out = await call(b, 'PUT', `/web/admin/people/${encodeURIComponent('boss@example.com')}`, { role: 'manager' });
    expect(out.status).toBe(403);
    expect(JSON.stringify(out.json)).toContain('your own admin role');
  });

  it('without an account there is no role and nothing to list', async () => {
    const b = new WebBackend({ kv: memoryKV() });
    expect((await call(b, 'GET', '/web/admin/me')).json).toEqual({ role: null, email: null });
    expect((await call(b, 'GET', '/web/admin/people')).status).toBe(404);
  });

  it('no answer is said as that: never as “no role”, and never in the browser’s words', async () => {
    const down = { status: 503, words: 'Primnox’s server didn’t answer. Check your connection, then try again.' };
    const ended = { status: 401, words: 'Your sign-in has ended. Sign in again.' };
    for (const [why, want] of [[new TypeError('Failed to fetch'), down], [new DOMException('signal timed out', 'TimeoutError'), down], [new Error('session expired'), ended]] as const) {
      vi.stubGlobal('fetch', vi.fn(async () => { throw why; }));
      const token = async () => 'tok';
      const b = new WebBackend({ kv: memoryKV(), admin: httpAdminApi('https://srv', token), devices: httpDevicesApi('https://srv', token), credits: httpCredits('https://srv', token) });
      for (const [method, path] of [['GET', '/web/admin/me'], ['GET', '/web/admin/people'], ['GET', '/web/devices'], ['POST', '/web/beta-credit/request']] as const) {
        const out = await call(b, method, path, method === 'POST' ? { note: 'x' } : undefined);
        expect([path, out.status, (out.json as any).detail]).toEqual([path, want.status, want.words]);
      }
    }
    // A no from the server itself keeps its number and its words.
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ error: 'You’ve asked already. The answer will appear here.' }), { status: 409 })));
    const b = new WebBackend({ kv: memoryKV(), credits: httpCredits('https://srv', async () => 'tok') });
    const out = await call(b, 'POST', '/web/beta-credit/request', {});
    expect([out.status, (out.json as any).detail]).toEqual([409, 'You’ve asked already. The answer will appear here.']);
  });

  it('talks to Primnox’s server as the signed-in person', async () => {
    const seen: { url: string; method: string; auth: string | null; body: unknown }[] = [];
    const f = (async (url: string, init?: RequestInit) => {
      seen.push({ url, method: init?.method ?? 'GET', auth: new Headers(init?.headers).get('authorization'), body: init?.body ? JSON.parse(String(init.body)) : undefined });
      if (init?.method === 'PUT') return new Response(JSON.stringify({ error: 'Managers can add and remove beta testers.' }), { status: 403 });
      return new Response(JSON.stringify({ role: 'manager', people: [] }), { status: 200 });
    }) as unknown as typeof fetch;
    const api = httpAdminApi('https://srv.test', async () => 'tok', f);
    expect(await api.me()).toBe('manager');
    await expect(api.setRole('a@b.co', 'admin')).rejects.toThrow('Managers can add and remove beta testers.');
    expect(seen.map((s) => `${s.method} ${s.url}`)).toEqual(['GET https://srv.test/admin/me', 'PUT https://srv.test/admin/people/a%40b.co']);
    expect(seen[1]!.body).toEqual({ role: 'admin' });
    expect(seen.every((s) => s.auth === 'Bearer tok')).toBe(true);
  });
});

import { createVault } from '../../web/client/src/crypto';
import { STANDARD_PASSPHRASE } from '../src/web/engine/session';
import { sealRecord } from '../src/web/engine/seal';
import { OWN_PASSPHRASE, openChats } from '../src/web/adminChats';
import { TESTER_PROFILE_NAME } from '../../web/client/src/model/testerCredit';
import type { SealedChats } from '../src/web/admin';

const cheap = { alg: 'argon2id', m: 1024, t: 1, p: 1 } as const;
async function sealedChats(passphrase: string): Promise<SealedChats> {
  const { dek, blob } = await createVault(passphrase, cheap);
  const conv = await sealRecord(dek, 'conv', 'conv_abc', { title: 'Trip plans', created_at: 1000 });
  const turn = await sealRecord(dek, 'turn', 'turn_one', {
    turn_id: 'turn_one',
    conversation_id: 'conv_abc',
    seq: 1,
    status: 'completed',
    retry_of: null,
    user_message: { text: 'Where should I go?', partial: false, blocks: [], created_at: 2000 },
    assistant_message: { text: 'Lisbon.', partial: false, blocks: [], created_at: 2100 },
    error: null,
    model: 'm1',
  });
  return {
    vault: { kdf: blob.kdf, wrapped_dek: blob.wrappedDek, key_version: blob.keyVersion },
    records: [
      { id: 'conv_abc', kind: 'conv', conversation_id: 'conv_abc', seq: 1, ts: 1, deleted: false, body: conv },
      { id: 'turn_one', kind: 'turn', conversation_id: 'conv_abc', seq: 2, ts: 2, deleted: false, body: turn },
    ],
  };
}

describe('the full dashboard', () => {
  it('opens a standard account’s chats in the admin’s browser', async () => {
    const chats = await openChats(await sealedChats(STANDARD_PASSPHRASE));
    expect(chats).toEqual([
      {
        id: 'conv_abc',
        title: 'Trip plans',
        created_at: 1000,
        turns: [{ id: 'turn_one', at: 2000, question: 'Where should I go?', answer: 'Lisbon.', status: 'completed', model: 'm1', error: null }],
      },
    ]);
  });

  it('can’t open an account with its own passphrase, and says so', async () => {
    await expect(openChats(await sealedChats('their own secret phrase'))).rejects.toThrow(OWN_PASSPHRASE);
  });

  it('an invitation gives the role and emails a sign-in link; a mail refusal still keeps the role', async () => {
    const sent: string[] = [];
    const admin = memoryAdminApi(() => 'boss@example.com');
    let fail = false;
    const b = new WebBackend({
      kv: memoryKV(),
      admin,
      sendSignInLink: async (e) => {
        if (fail) throw new Error('For security purposes, you can only request this after 52 seconds.');
        sent.push(e);
      },
    });
    expect((await call(b, 'POST', '/web/admin/invite', { email: 'New@Example.com', role: 'beta_tester' })).json).toEqual({
      email: 'new@example.com',
      role: 'beta_tester',
      sent: true,
    });
    expect(sent).toEqual(['new@example.com']);
    fail = true;
    const out = await call(b, 'POST', '/web/admin/invite', { email: 'two@example.com', role: 'beta_tester' });
    expect(out.status).toBe(503);
    expect(JSON.stringify(out.json)).toContain('has the role');
    expect((await admin.people()).map((p) => p.email)).toContain('two@example.com');
  });

  it('credit changes and a fresh key go through; the log records them', async () => {
    const b = new WebBackend({ kv: memoryKV(), admin: memoryAdminApi(() => 'boss@example.com') });
    await call(b, 'PUT', `/web/admin/people/${encodeURIComponent('t@example.com')}`, { role: 'beta_tester' });
    expect((await call(b, 'PUT', `/web/admin/people/${encodeURIComponent('t@example.com')}/credit`, { paused: true, limits: { month_usd: 2 } })).status).toBe(200);
    expect((await call(b, 'POST', `/web/admin/people/${encodeURIComponent('t@example.com')}/fresh-key`)).status).toBe(200);
    const { json } = await call(b, 'GET', `/web/admin/people/${encodeURIComponent('t@example.com')}`);
    expect((json as any).person).toMatchObject({ paused: true, limits: { month_usd: 2 } });
    const log = ((await call(b, 'GET', '/web/admin/log')).json as any).log.map((l: any) => l.action);
    expect(log).toEqual(['credit.fresh_key', 'credit.changed', 'role.given']);
  });

  it('reports how beta-credit replies went, with no text, and nothing for other keys', async () => {
    const stats: any[] = [];
    const router = {
      async *stream() {
        yield { type: 'token' as const, text: 'hello' };
        yield { type: 'usage' as const, inputTokens: 12, outputTokens: 3 };
        yield { type: 'done' as const, finishReason: 'stop' };
      },
    };
    const b = new WebBackend({ kv: memoryKV(), router: router as never, flushMs: 1, reportTurn: (s) => stats.push(s) });
    const beta = { name: TESTER_PROFILE_NAME, base_url: 'https://openrouter.ai/api/v1', api_type: 'openai', model: 'deepseek/deepseek-v4.1-flash-1214', api_key: 'k' };
    const own = { name: 'Mine', base_url: 'https://x.test/v1', api_type: 'openai', model: 'mine', api_key: 'k2' };
    await call(b, 'POST', '/models', own);
    await call(b, 'POST', '/models', beta);
    const cid = ((await call(b, 'POST', '/conversations', { title: 'New Chat' })).json as any).id;
    await call(b, 'POST', `/conversations/${cid}/turns`, { text: 'a private question', model_profile: TESTER_PROFILE_NAME });
    await call(b, 'POST', `/conversations/${cid}/turns`, { text: 'another', model_profile: 'Mine' });
    for (let i = 0; i < 100 && stats.length < 1; i++) await new Promise((r) => setTimeout(r, 5));
    await new Promise((r) => setTimeout(r, 30));
    expect(stats).toHaveLength(1);
    // Every message on the beta profile goes to its one model.
    expect(stats[0]).toMatchObject({ model: 'deepseek/deepseek-v4.1-flash-1214', input_tokens: 12, output_tokens: 3, status: 'completed', error_code: null });
    expect(JSON.stringify(stats)).not.toContain('private');
  });

  /* An incognito reply on AI credits went up with the account it was from, as any other did (2026-12-31). */
  it('counts an incognito reply apart, with nothing of whose it was, and not at all once that is off', async () => {
    const stats: unknown[] = [];
    const counted: unknown[] = [];
    const router = {
      async *stream() {
        yield { type: 'token' as const, text: 'hello' };
        yield { type: 'usage' as const, inputTokens: 12, outputTokens: 3 };
        yield { type: 'done' as const, finishReason: 'stop' };
      },
    };
    const b = new WebBackend({ kv: memoryKV(), router: router as never, flushMs: 1, reportTurn: (s) => stats.push(s), countIncognito: (c) => counted.push(c) });
    await call(b, 'POST', '/models', { name: 'Mine', base_url: 'https://x.test/v1', api_type: 'openai', model: 'my-own-name', api_key: 'k2' });
    await call(b, 'POST', '/models', { name: TESTER_PROFILE_NAME, base_url: 'https://openrouter.ai/api/v1', api_type: 'openai', model: 'deepseek/flash', api_key: 'k' });
    const cid = ((await call(b, 'POST', '/conversations', { title: 'Incognito', incognito: true })).json as any).id;
    const say = async (text: string, model_profile: string, n: number) => {
      await call(b, 'POST', `/conversations/${cid}/turns`, { text, model_profile });
      for (let i = 0; i < 100 && counted.length < n; i++) await new Promise((r) => setTimeout(r, 5));
      await new Promise((r) => setTimeout(r, 20));
    };
    await say('a private question', TESTER_PROFILE_NAME, 1);
    await say('another', 'Mine', 2);
    expect(counted).toEqual([
      { place: 'web', model: 'deepseek/flash', status: 'completed', first_reply: true, first_token_ms: expect.any(Number), total_ms: expect.any(Number) },
      { place: 'web', model: 'other', status: 'completed', first_reply: false, first_token_ms: expect.any(Number), total_ms: expect.any(Number) },
    ]);
    await call(b, 'PATCH', '/settings', { settings: { 'privacy.count_incognito': 'off' } });
    await say('a third', TESTER_PROFILE_NAME, 3);
    expect(counted).toHaveLength(2);
    expect(stats).toEqual([]);
  });

  it('opens the docs through a one-use ticket from Primnox’s server', async () => {
    const seen: { url: string; method: string; auth: string | null }[] = [];
    const f = (async (url: string, init?: RequestInit) => {
      seen.push({ url, method: init?.method ?? 'GET', auth: new Headers(init?.headers).get('authorization') });
      return new Response(JSON.stringify({ path: '/docs/enter?t=abc.def' }), { status: 200 });
    }) as typeof fetch;
    const b = new WebBackend({ kv: memoryKV(), admin: httpAdminApi('https://srv.test', async () => 'tok', f) });
    const out = await call(b, 'POST', '/web/admin/docs');
    expect(out.json).toEqual({ url: 'https://srv.test/docs/enter?t=abc.def' });
    expect(seen).toEqual([{ url: 'https://srv.test/docs/ticket', method: 'POST', auth: 'Bearer tok' }]);
  });

  it('a tester asking for the docs gets the server’s refusal in words', async () => {
    const f = (async () => new Response(JSON.stringify({ error: 'The docs are for Primnox’s admins and managers.' }), { status: 403 })) as typeof fetch;
    const b = new WebBackend({ kv: memoryKV(), admin: httpAdminApi('https://srv.test', async () => 'tok', f) });
    const out = await call(b, 'POST', '/web/admin/docs');
    expect(out.status).toBe(403);
    expect(JSON.stringify(out.json)).toContain('admins and managers');
  });
});
