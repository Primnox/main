/* The web build signed in: the desktop interface's routes backed by web/client's
 * encrypted runtime (src/web/sync.ts). Two "devices" share one in-memory
 * server, the way two browsers share Render and Supabase. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { PrimnoxClient } from '../../web/client/src/client';
import { SessionStore } from '../../web/client/src/auth/session';
import { MockAuthClient } from '../../web/client/src/auth/supabase';
import { MockTransport } from '../../web/client/src/runtime/transport';
import { MockRealtimeSource } from '../../web/client/src/runtime/realtime';
import { LocalStore } from '../../web/client/src/storage/idb';
import { ModelRouter, type ModelRequest, type Provider, type ProviderId, type StreamEvent } from '../../web/client/src/model';
import { WebBackend } from '../src/web/backend';
import { memoryKV } from '../src/web/store';
import { syncFrom } from '../src/web/sync';

const API = 'https://backend.primnox.invalid';

function vaultServer() {
  let stored: unknown = null;
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string | URL, init?: RequestInit) => {
      const u = String(url);
      const method = init?.method ?? 'GET';
      if (u.endsWith('/vault') && method === 'GET') return new Response(JSON.stringify(stored), { status: 200 });
      if (u.endsWith('/vault') && method === 'POST') {
        stored = JSON.parse(init!.body as string);
        return new Response('{}', { status: 200 });
      }
      return new Response('{}', { status: 404 });
    }),
  );
}

/** Replies "Hello there", one word at a time. */
function replyRouter() {
  return new ModelRouter({
    providers: {
      openrouter: {
        id: 'openrouter',
        defaultBaseUrl: '',
        async *stream(_r: ModelRequest) {
          for (const w of ['Hello', ' there']) yield { type: 'token', text: w } as StreamEvent;
          yield { type: 'done', finishReason: 'stop' } as StreamEvent;
        },
      } as Provider,
    } as Record<ProviderId, Provider>,
  });
}

const server = () => {
  const transport = new MockTransport();
  const realtime = new MockRealtimeSource();
  transport.pipeTo(realtime);
  return { transport, realtime };
};

async function device(s: ReturnType<typeof server>, opts: { create?: boolean; kv?: ReturnType<typeof memoryKV> } = {}) {
  const auth = new SessionStore(new MockAuthClient());
  const client = new PrimnoxClient({
    config: { renderApiBase: 'https://render.test', githubAppSlug: 'primnox-data', systemPrompt: 'sys' },
    auth,
    transport: s.transport,
    realtime: s.realtime,
    store: new LocalStore(),
  });
  (client as unknown as { router: ModelRouter }).router = replyRouter();
  await client.init();
  await auth.signInWithPassword('a@b.co', 'pw');
  await client.refreshVault();
  if (opts.create) await client.createVault('passphrase');
  else await client.unlock('passphrase');
  const kv = opts.kv ?? memoryKV();
  const backend = new WebBackend({ kv, sync: syncFrom(client), flushMs: 5 });
  const call = async (method: string, path: string, body?: unknown) => {
    const r = await backend.handle(method, new URL(API + path), body);
    if (r.status !== 200) throw new Error(`${method} ${path} → ${r.status} ${JSON.stringify(r.json)}`);
    return r.json as any;
  };
  return { client, backend, call, kv };
}

const settle = async () => {
  for (let i = 0; i < 20; i++) await new Promise((r) => setTimeout(r, 10));
};

async function addModel(call: (m: string, p: string, b?: unknown) => Promise<any>) {
  await call('POST', '/models', {
    name: 'OpenRouter',
    base_url: 'https://openrouter.ai/api/v1',
    api_type: 'openai',
    kind: 'cloud',
    model: 'openrouter/auto',
    api_key: 'sk-or-test',
    activate: true,
  });
}

afterEach(() => vi.unstubAllGlobals());

describe('Primnox Web, signed in', () => {
  it('a chat is sealed into the account and reads back as desktop history', async () => {
    vaultServer();
    const s = server();
    const a = await device(s, { create: true });
    await addModel(a.call);
    const conv = await a.call('POST', '/conversations', {});
    await a.call('POST', `/conversations/${conv.id}/turns`, { text: 'Plan a trip to Lisbon' });
    await settle();

    const h = await a.call('GET', `/conversations/${conv.id}/history`);
    expect(h.turns).toHaveLength(1);
    expect(h.turns[0]).toMatchObject({
      status: 'completed',
      user_message: { text: 'Plan a trip to Lisbon' },
      assistant_message: { text: 'Hello there' },
    });
    // The server holds only ciphertext: neither the question, the reply nor the title.
    const onServer = JSON.stringify(s.transport.rows);
    expect(onServer).not.toContain('Lisbon');
    expect(onServer).not.toContain('Hello there');
    expect(s.transport.rows.some((r) => r.kind === 'conversation.meta')).toBe(true);
  });

  it('keys go to the vault, never to this browser’s storage', async () => {
    vaultServer();
    const s = server();
    const a = await device(s, { create: true });
    await addModel(a.call);
    expect(a.client.listProfiles().map((p) => [p.name, p.apiKey])).toEqual([['OpenRouter', 'sk-or-test']]);
    expect(await a.kv.get('profiles')).toBeUndefined();
    const models = await a.call('GET', '/models');
    expect(models.profiles[0]).toMatchObject({ name: 'OpenRouter', has_key: true, active: true });
  });

  it('another device sees the chat, its title, and the reply as it arrives', async () => {
    vaultServer();
    const s = server();
    const a = await device(s, { create: true });
    await addModel(a.call);
    const b = await device(s);
    const seen: { kind: string; payload: any }[] = [];
    b.backend.bus.attach({ deliver: (e: any) => seen.push(e) } as any);

    const conv = await a.call('POST', '/conversations', {});
    await a.call('POST', `/conversations/${conv.id}/turns`, { text: 'What is a good name for a cat' });
    await settle();

    const list = await b.call('GET', '/conversations');
    expect(list.conversations.map((c: any) => c.title)).toEqual(['What is a good name for a cat']);
    const kinds = seen.map((e) => e.kind);
    expect(kinds).toContain('turn.created');
    expect(kinds).toContain('turn.completed');
    expect(kinds).toContain('conversation.titled');
    const done = seen.find((e) => e.kind === 'turn.completed')!;
    expect(done.payload.assistant_message.text).toBe('Hello there');
    // a's own turn isn't announced twice on a
    const aSeen: string[] = [];
    a.backend.bus.attach({ deliver: (e: any) => aSeen.push(e.kind) } as any);
    await a.call('POST', `/conversations/${conv.id}/turns`, { text: 'Another' });
    await settle();
    expect(aSeen.filter((k) => k === 'turn.created')).toHaveLength(1);
  });

  it('rename, pin and delete reach the other device', async () => {
    vaultServer();
    const s = server();
    const a = await device(s, { create: true });
    await addModel(a.call);
    const b = await device(s);
    const keep = await a.call('POST', '/conversations', {});
    await a.call('POST', `/conversations/${keep.id}/turns`, { text: 'Keep me' });
    const drop = await a.call('POST', '/conversations', {});
    await a.call('POST', `/conversations/${drop.id}/turns`, { text: 'Delete me' });
    await settle();

    await a.call('PATCH', `/conversations/${keep.id}`, { title: 'Renamed', pinned: true });
    await a.call('DELETE', `/conversations/${drop.id}`);
    await settle();

    const list = (await b.call('GET', '/conversations')).conversations;
    expect(list.map((c: any) => c.title)).toEqual(['Renamed']);
    expect(list[0].pinned_at).toBeTruthy();
  });

  it('a reload lists every chat again, from the account', async () => {
    vaultServer();
    const s = server();
    const a = await device(s, { create: true });
    await addModel(a.call);
    const conv = await a.call('POST', '/conversations', {});
    await a.call('POST', `/conversations/${conv.id}/turns`, { text: 'Before reload' });
    await settle();

    const again = await device(s);
    const list = (await again.call('GET', '/conversations')).conversations;
    expect(list.map((c: any) => c.id)).toEqual([conv.id]);
    const h = await again.call('GET', `/conversations/${conv.id}/history`);
    expect(h.turns[0].assistant_message.text).toBe('Hello there');
  });

  it('an incognito chat never reaches the account', async () => {
    vaultServer();
    const s = server();
    const a = await device(s, { create: true });
    await addModel(a.call);
    const before = s.transport.rows.length;
    const conv = await a.call('POST', '/conversations', { incognito: true });
    // Its reply streams from this page's own router (the injected default would
    // call a real provider), so give the backend's local path one too.
    (a.backend as unknown as { router: ModelRouter }).router = replyRouter();
    await a.call('POST', `/conversations/${conv.id}/turns`, { text: 'Secret' });
    await settle();
    expect(s.transport.rows.length).toBe(before);
    const h = await a.call('GET', `/conversations/${conv.id}/history`);
    expect(h.turns[0].assistant_message.text).toBe('Hello there');
  });
});
