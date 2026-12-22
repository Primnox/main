import { afterEach, describe, expect, it, vi } from 'vitest';
import { PrimnoxClient } from './client';
import { SessionStore } from './auth/session';
import { MockAuthClient } from './auth/supabase';
import { MockTransport } from './runtime/transport';
import { MockRealtimeSource } from './runtime/realtime';
import { LocalStore } from './storage/idb';
import { ModelRouter } from './model';
import type { ModelRequest, Provider, ProviderId, StreamEvent } from './model';
import { turnsOf } from './runtime/reducer';

// in-memory /vault endpoint; everything else 404s
function mockVaultServer(opts: { refuseWrites?: boolean } = {}) {
  let stored: unknown = null;
  let refuse = opts.refuseWrites ?? false;
  globalThis.fetch = vi.fn(async (url: string | URL, init?: RequestInit) => {
    const u = String(url);
    const method = init?.method ?? 'GET';
    if (u.endsWith('/vault') && method === 'GET') {
      return new Response(JSON.stringify(stored), { status: 200 });
    }
    if (u.endsWith('/vault') && method === 'POST') {
      if (refuse) throw new TypeError('Failed to fetch'); // CORS / offline
      stored = JSON.parse(init!.body as string);
      return new Response('{}', { status: 200 });
    }
    if (u.endsWith('/vault') && method === 'DELETE') {
      stored = null;
      return new Response('{}', { status: 200 });
    }
    return new Response('nope', { status: 404 });
  }) as typeof fetch;
  return {
    reset: () => (stored = null),
    allowWrites: () => (refuse = false),
    stored: () => stored,
  };
}

function make() {
  const auth = new SessionStore(new MockAuthClient());
  const transport = new MockTransport();
  const realtime = new MockRealtimeSource();
  transport.pipeTo(realtime); // appended rows fan out like Supabase Realtime
  const store = new LocalStore();
  const client = new PrimnoxClient({
    config: { renderApiBase: 'https://render.test', githubAppSlug: 'primnox-data', systemPrompt: 'sys' },
    auth,
    transport,
    realtime,
    store,
  });
  // deterministic router
  (client as unknown as { router: ModelRouter }).router = new ModelRouter({
    providers: {
      openrouter: {
        id: 'openrouter',
        defaultBaseUrl: '',
        async *stream(_r: ModelRequest) {
          yield { type: 'token', text: 'Hel' } as StreamEvent;
          yield { type: 'token', text: 'lo' } as StreamEvent;
          yield { type: 'usage', inputTokens: 4, outputTokens: 2 } as StreamEvent;
          yield { type: 'done', finishReason: 'stop' } as StreamEvent;
        },
      } as Provider,
    } as Record<ProviderId, Provider>,
  });
  return { client, auth, transport, realtime, store };
}

afterEach(() => vi.restoreAllMocks());

describe('PrimnoxClient', () => {
  it('creates a vault, returns a recovery phrase, and reports unlocked', async () => {
    mockVaultServer();
    const { client, auth } = make();
    await client.init();
    await auth.signInWithPassword('a@b.co', 'pw');
    await client.refreshVault();
    expect(client.getSnapshot().vault).toBe('no-vault');

    const { mnemonic } = await client.createVault('correct horse battery staple');
    expect(mnemonic.trim().split(/\s+/)).toHaveLength(24);
    expect(client.getSnapshot().vault).toBe('unlocked');
  });

  it('persists the vault so a second client can unlock it', async () => {
    mockVaultServer();
    const a = make();
    await a.client.init();
    await a.auth.signInWithPassword('a@b.co', 'pw');
    await a.client.refreshVault();
    await a.client.createVault('passphrase-1');

    const b = make();
    await b.client.init();
    await b.auth.signInWithPassword('a@b.co', 'pw');
    await b.client.refreshVault();
    expect(b.client.getSnapshot().vault).toBe('locked');
    await b.client.unlock('passphrase-1');
    expect(b.client.getSnapshot().vault).toBe('unlocked');
    await expect(b.client.unlock('wrong')).rejects.toThrow();
  });

  /* Regression: a create whose save fails must leave NOTHING behind — not on
     the server, not in the device cache, not in memory. Caching first meant the
     retry (a different DEK) disagreed with whichever attempt eventually
     reached the server, and the user was told the vault was corrupt. */
  it('a create whose save fails leaves no vault anywhere', async () => {
    const server = mockVaultServer({ refuseWrites: true });
    const { client, auth, store } = make();
    await client.init();
    await auth.signInWithPassword('a@b.co', 'pw');
    await client.refreshVault();

    await expect(client.createVault('first-attempt')).rejects.toThrow();
    expect(client.getSnapshot().vault).toBe('no-vault');
    expect(server.stored()).toBeNull();
    expect(await store.get('vaultBlob')).toBeUndefined();

    // the retry with a different passphrase is the one that sticks
    server.allowWrites();
    await client.createVault('second-attempt');
    expect(client.getSnapshot().vault).toBe('unlocked');

    const b = make();
    await b.client.init();
    await b.auth.signInWithPassword('a@b.co', 'pw');
    await b.client.refreshVault();
    await expect(b.client.unlock('first-attempt')).rejects.toThrow();
    await b.client.unlock('second-attempt');
    expect(b.client.getSnapshot().vault).toBe('unlocked');
  });

  it('forgetVault clears the server and drops back to first-run', async () => {
    const server = mockVaultServer();
    const { client, auth, store } = make();
    await client.init();
    await auth.signInWithPassword('a@b.co', 'pw');
    await client.refreshVault();
    await client.createVault('pp');
    expect(server.stored()).not.toBeNull();

    await client.forgetVault();
    expect(server.stored()).toBeNull();
    expect(await store.get('vaultBlob')).toBeUndefined();
    expect(client.getSnapshot().vault).toBe('no-vault');

    // and a fresh vault can be built right after
    await client.createVault('brand-new');
    expect(client.getSnapshot().vault).toBe('unlocked');
  });

  it('forgetVault keeps the vault, and says so, when the server could not delete it', async () => {
    mockVaultServer();
    const { client, auth, store } = make();
    await client.init();
    await auth.signInWithPassword('a@b.co', 'pw');
    await client.refreshVault();
    await client.createVault('pp');
    const works = globalThis.fetch;
    const answers: [() => Promise<Response>, RegExp][] = [
      [async () => new Response(JSON.stringify({ error: 'Some of your data couldn’t be deleted.' }), { status: 500 }), /Some of your data/],
      [async () => new Response('{"error":"internal"}', { status: 500 }), /Nothing was deleted.*try again/],
      [async () => { throw new TypeError('Failed to fetch'); }, /Nothing was deleted.*try again/],
    ];
    for (const [answer, said] of answers) {
      globalThis.fetch = answer as typeof fetch;
      await expect(client.forgetVault()).rejects.toThrow(said);
      expect(client.getSnapshot().vault).toBe('unlocked');
      expect(await store.get('vaultBlob')).toBeDefined();
    }
    globalThis.fetch = works;
    await client.forgetVault();
    expect(client.getSnapshot().vault).toBe('no-vault');
  });

  it('stores a provider key in the vault and uses it to run a turn', async () => {
    mockVaultServer();
    const { client, auth, transport } = make();
    await client.init();
    await auth.signInWithPassword('a@b.co', 'pw');
    await client.refreshVault();
    await client.createVault('pp');

    // no key yet
    let res = await client.send('conv_1', 'hi');
    expect(res).toMatchObject({ ok: false, error: { code: 'provider_auth' } });

    await client.saveProfile({ name: 'OR', provider: 'openrouter', model: 'anthropic/claude-3.5-sonnet', apiKey: 'sk-or-1' });
    res = await client.send('conv_1', 'hello there');
    expect(res).toMatchObject({ ok: true, text: 'Hello' });

    // the turn log folded into the runtime store via the feed
    const [t] = turnsOf(client.runtime.getState(), 'conv_1');
    expect(t!.assistantText).toBe('Hello');
    expect(t!.status).toBe('completed');

    // a model.egress audit fact was logged (counts only)
    expect(transport.rows.some((r) => r.kind === 'model.egress')).toBe(true);
  });

  /* Regression: only the replay cursor was saved, not the chats. A reload
     replayed the events after the cursor into an empty store, so every earlier
     chat vanished from the list. */
  it('a reload brings back the chats from before it', async () => {
    mockVaultServer();
    const a = make();
    await a.client.init();
    await a.auth.signInWithPassword('a@b.co', 'pw');
    await a.client.refreshVault();
    await a.client.createVault('pp');
    await a.client.saveProfile({ name: 'OR', provider: 'openrouter', model: 'm', apiKey: 'sk-or-1' });
    await a.client.activateProfile(a.client.listProfiles()[0]!.id);
    expect(await a.client.send('conv_1', 'before the reload')).toMatchObject({ ok: true });

    // Same browser storage and the same server; a fresh page.
    const realtime = new MockRealtimeSource();
    a.transport.pipeTo(realtime);
    const b = new PrimnoxClient({
      config: { renderApiBase: 'https://render.test', githubAppSlug: 'primnox-data', systemPrompt: 'sys' },
      auth: a.auth,
      transport: a.transport,
      realtime,
      store: a.store,
    });
    await b.init();
    await b.refreshVault();
    await b.unlock('pp');
    const [t] = turnsOf(b.runtime.getState(), 'conv_1');
    expect(t?.userText).toBe('before the reload');
    expect(t?.assistantText).toBe('Hello');
  });

  it('a rename, pin and delete reach another device, sealed', async () => {
    mockVaultServer();
    const a = make();
    await a.client.init();
    await a.auth.signInWithPassword('a@b.co', 'pw');
    await a.client.refreshVault();
    await a.client.createVault('pp');
    await a.client.setConversationMeta('conv_1', { title: 'Trip plans', pinned: true });
    await a.client.setConversationMeta('conv_2', { title: 'Old', deleted: true });

    const row = a.transport.rows.find((r) => r.kind === 'conversation.meta')!;
    expect(JSON.stringify(row.payload_ct)).not.toContain('Trip plans');

    const realtime = new MockRealtimeSource();
    a.transport.pipeTo(realtime);
    const b = new PrimnoxClient({
      config: { renderApiBase: 'https://render.test', githubAppSlug: 'primnox-data', systemPrompt: 'sys' },
      auth: a.auth,
      transport: a.transport,
      realtime,
      store: a.store,
    });
    await b.init();
    await b.refreshVault();
    await b.unlock('pp');
    const convs = b.runtime.getState().conversations;
    expect(convs['conv_1']!.meta).toMatchObject({ title: 'Trip plans', pinned: true });
    expect(convs['conv_2']!.meta.deleted).toBe(true);
  });

  it('a turn keeps the id it was given and the turn it retries', async () => {
    mockVaultServer();
    const { client, auth } = make();
    await client.init();
    await auth.signInWithPassword('a@b.co', 'pw');
    await client.refreshVault();
    await client.createVault('pp');
    await client.saveProfile({ name: 'OR', provider: 'openrouter', model: 'm', apiKey: 'sk-or-1' });
    await client.send('conv_1', 'first', { turnId: 'turn_00000000-aaaa' });
    await client.send('conv_1', 'first again', { turnId: 'turn_00000000-bbbb', retryOf: 'turn_00000000-aaaa' });
    const turns = turnsOf(client.runtime.getState(), 'conv_1');
    expect(turns.map((t) => [t.id, t.retryOf])).toEqual([
      ['turn_00000000-aaaa', null],
      ['turn_00000000-bbbb', 'turn_00000000-aaaa'],
    ]);
  });

  it('replaceProfiles keeps ids by name and saves the list in one write', async () => {
    const server = mockVaultServer();
    const { client, auth } = make();
    await client.init();
    await auth.signInWithPassword('a@b.co', 'pw');
    await client.refreshVault();
    await client.createVault('pp');
    const [first] = await client.replaceProfiles(
      [{ name: 'A', provider: 'openrouter', model: 'm1', apiKey: 'k1' }],
      'A',
    );
    const writes = (globalThis.fetch as ReturnType<typeof vi.fn>).mock.calls.length;
    const next = await client.replaceProfiles(
      [
        { name: 'A', provider: 'openrouter', model: 'm2', apiKey: 'k1' },
        { name: 'B', provider: 'anthropic', model: 'c', apiKey: 'sk-second-secret-key' },
      ],
      'B',
    );
    expect((globalThis.fetch as ReturnType<typeof vi.fn>).mock.calls.length).toBe(writes + 1);
    expect(next[0]!.id).toBe(first!.id);
    expect(next[0]!.model).toBe('m2');
    expect(client.listProfiles().find((p) => p.id === client.activeProfileId())?.name).toBe('B');
    expect(JSON.stringify(server.stored())).not.toContain('sk-second-secret-key');
  });

  it('the provider key survives a lock / unlock cycle', async () => {
    mockVaultServer();
    const { client, auth } = make();
    await client.init();
    await auth.signInWithPassword('a@b.co', 'pw');
    await client.refreshVault();
    await client.createVault('pp');
    await client.saveProfile({ name: 'OR', provider: 'openrouter', model: 'm', apiKey: 'sk-or-9' });

    client.lock();
    expect(client.getSnapshot().vault).toBe('locked');
    await client.unlock('pp');
    expect(client.listProfiles().map((k) => k.apiKey)).toEqual(['sk-or-9']);
  });

  it('cancel() aborts an in-flight turn', async () => {
    mockVaultServer();
    const { client, auth, transport } = make();
    // a slow router that yields, waits, then yields more
    (client as unknown as { router: ModelRouter }).router = new ModelRouter({
      providers: {
        openrouter: {
          id: 'openrouter',
          defaultBaseUrl: '',
          async *stream() {
            yield { type: 'token', text: 'start ' } as StreamEvent;
            await new Promise((r) => setTimeout(r, 20));
            yield { type: 'token', text: 'end' } as StreamEvent;
          },
        } as Provider,
      } as Record<ProviderId, Provider>,
    });
    await client.init();
    await auth.signInWithPassword('a@b.co', 'pw');
    await client.refreshVault();
    await client.createVault('pp');
    await client.saveProfile({ name: 'OR', provider: 'openrouter', model: 'm', apiKey: 'k' });

    const p = client.send('conv_1', 'go', {
      onEvent: (e) => {
        if (e.type === 'token') {
          const [t] = turnsOf(client.runtime.getState(), 'conv_1');
          if (t) client.cancel(t.id);
        }
      },
    });
    const res = await p;
    expect(res).toMatchObject({ ok: false, cancelled: true });
    expect(transport.cancelled.length).toBe(1);
  });
});
