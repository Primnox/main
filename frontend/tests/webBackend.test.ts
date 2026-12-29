import { describe, expect, it, vi } from 'vitest';
import type { StreamEvent } from '../../web/client/src/model';
import { WEB_API, WebBackend, checkpointGap, toModelProfile } from '../src/web/backend';
import { FakeSocket } from '../src/web/bus';
import { memoryKV, type ChatStore } from '../src/web/store';

/** A model that yields the given events, pausing `gapMs` between them. */
function fakeRouter(events: StreamEvent[], gapMs = 0) {
  const seen: { messages: unknown[] }[] = [];
  return {
    seen,
    async *stream(req: { messages: unknown[]; signal?: AbortSignal }) {
      seen.push({ messages: req.messages });
      for (const e of events) {
        if (gapMs) await new Promise((r) => setTimeout(r, gapMs));
        if (req.signal?.aborted) return;
        yield e;
      }
    },
  };
}

const KEYED = { name: 'OpenRouter', base_url: 'https://openrouter.ai/api/v1', api_type: 'openai', model: 'm', api_key: 'k' };

async function call(b: WebBackend, method: string, path: string, body?: unknown) {
  return b.handle(method, new URL(WEB_API + path), body);
}

async function settle(b: WebBackend, cid: string) {
  for (let i = 0; i < 200; i++) {
    const { json } = await call(b, 'GET', `/conversations/${cid}/history`);
    const turns = (json as { turns: { status: string }[] }).turns;
    if (turns.length && turns.every((t) => ['completed', 'failed', 'cancelled'].includes(t.status))) return json as any;
    await new Promise((r) => setTimeout(r, 5));
  }
  throw new Error('turn never finished');
}

describe('the in-page web backend', () => {
  it('creates a chat, streams a reply, and the history read has it', async () => {
    const router = fakeRouter([
      { type: 'token', text: 'Hel' },
      { type: 'token', text: 'lo' },
      { type: 'done', finishReason: 'stop' },
    ]);
    const b = new WebBackend({ kv: memoryKV(), router: router as never, flushMs: 1 });
    await call(b, 'POST', '/models', KEYED);
    const { json: conv } = await call(b, 'POST', '/conversations', { title: 'New Chat' });
    const cid = (conv as { id: string }).id;

    const { status, json: turn } = await call(b, 'POST', `/conversations/${cid}/turns`, { text: 'hi there' });
    expect(status).toBe(200);
    expect(turn).toMatchObject({ status: 'queued', user_message: { text: 'hi there' } });

    const h = await settle(b, cid);
    expect(h.turns[0]).toMatchObject({ status: 'completed', assistant_message: { text: 'Hello' } });
    // A "New Chat" is named after its first message.
    const { json: list } = await call(b, 'GET', '/conversations');
    expect((list as any).conversations[0]).toMatchObject({ id: cid, title: 'hi there', turn_count: 1 });
  });

  it('keeps margin notes with their reply, copies them on, and never sends one to the model', async () => {
    const router = fakeRouter([{ type: 'token', text: 'Take the train.' }, { type: 'done', finishReason: 'stop' }]);
    const b = new WebBackend({ kv: memoryKV(), router: router as never, flushMs: 1 });
    await call(b, 'POST', '/models', KEYED);
    const cid = ((await call(b, 'POST', '/conversations', {})).json as { id: string }).id;
    await call(b, 'POST', `/conversations/${cid}/turns`, { text: 'how?' });
    const tid = (await settle(b, cid)).turns[0].turn_id as string;
    const place = { at: 9, size: 5, of: 15 };
    const said = async (id: string) => ((await call(b, 'GET', `/conversations/${id}/margin-notes`)).json as any).notes.map((n: any) => n.text);

    const { status, json: note } = await call(b, 'POST', `/turns/${tid}/margin-notes`, { ...place, text: ' ask zanzibar ' });
    expect(status).toBe(200);
    expect(note).toMatchObject({ ...place, text: 'ask zanzibar', turn_id: tid });
    await call(b, 'PATCH', `/margin-notes/${(note as any).id}`, { text: 'ask zanzibar again' });
    expect(await said(cid)).toEqual(['ask zanzibar again']);
    expect((await call(b, 'POST', `/turns/${tid}/margin-notes`, { ...place, text: ' ' })).status).toBe(400);
    expect((await call(b, 'POST', `/turns/${tid}/margin-notes`, { at: 14, size: 5, of: 15, text: 'x' })).status).toBe(400);

    const on = ((await call(b, 'POST', `/turns/${tid}/fork`)).json as any).conversation_id;
    expect(await said(on)).toEqual(['ask zanzibar again']);
    await call(b, 'POST', `/conversations/${cid}/turns`, { text: 'and back?' });
    await settle(b, cid);
    expect(JSON.stringify(router.seen)).not.toContain('zanzibar');

    await call(b, 'DELETE', `/margin-notes/${(note as any).id}`);
    expect(await said(cid)).toEqual([]);
    expect((await call(b, 'DELETE', `/margin-notes/${(note as any).id}`)).status).toBe(404);
  });

  it('saves the words of a reply from the first one, so an early refresh loses none of note', async () => {
    let go = () => {};
    const waiting = new Promise<void>((r) => (go = r));
    const router = {
      async *stream(): AsyncGenerator<StreamEvent> {
        yield { type: 'token', text: 'first words' };
        await waiting;
        yield { type: 'done', finishReason: 'stop' };
      },
    };
    const b = new WebBackend({ kv: memoryKV(), router: router as never, flushMs: 1 });
    const saved: (string | undefined)[] = [];
    (b as unknown as { store: ChatStore }).store.checkpointTurn = async (t) => void saved.push(t.assistant_message?.text);
    await call(b, 'POST', '/models', KEYED);
    const cid = ((await call(b, 'POST', '/conversations', {})).json as { id: string }).id;
    await call(b, 'POST', `/conversations/${cid}/turns`, { text: 'hi' });
    await vi.waitFor(() => expect(saved).toEqual(['first words']), { timeout: 500 });
    go();
    await settle(b, cid);

    // Soon at first, then settling at once a second, however long the reply is.
    expect([0, 100, 600, 1200, 5000, 600_000].map(checkpointGap)).toEqual([100, 100, 300, 600, 1000, 1000]);
  });

  it('sends earlier turns to the model as history, oldest first', async () => {
    const router = fakeRouter([{ type: 'token', text: 'ok' }, { type: 'done', finishReason: 'stop' }]);
    const b = new WebBackend({ kv: memoryKV(), router: router as never, flushMs: 1 });
    await call(b, 'POST', '/models', KEYED);
    const cid = ((await call(b, 'POST', '/conversations', {})).json as { id: string }).id;
    await call(b, 'POST', `/conversations/${cid}/turns`, { text: 'first' });
    await settle(b, cid);
    await call(b, 'POST', `/conversations/${cid}/turns`, { text: 'second' });
    await settle(b, cid);
    expect(router.seen[1]!.messages).toEqual([
      { role: 'user', content: 'first' },
      { role: 'assistant', content: 'ok' },
      { role: 'user', content: 'second' },
    ]);
  });

  it('a refused reply on the beta credit names the spent limit and when it frees up', async () => {
    const router = fakeRouter([{ type: 'error', code: 'provider_auth', message: '401', retryable: false } as StreamEvent]);
    const usage = {
      fiveHour: { usedUsd: 0.16, limitUsd: 0.15 },
      week: { usedUsd: 0.16, limitUsd: 0.4 },
      month: { usedUsd: 0.16, limitUsd: 1, resetsAt: Date.UTC(2027, 0, 1) },
      pausedUntil: Date.now() + 3_600_000,
      pausedWindow: 'five_hour' as const,
    };
    const b = new WebBackend({ kv: memoryKV(), router: router as never, flushMs: 1, testerUsage: async () => usage });
    await call(b, 'POST', '/models', { ...KEYED, name: 'Primnox beta credit' });
    const { json: conv } = await call(b, 'POST', '/conversations', { title: 'New Chat' });
    const cid = (conv as { id: string }).id;
    await call(b, 'POST', `/conversations/${cid}/turns`, { text: 'hi' });
    const h = await settle(b, cid);
    expect(h.turns[0].status).toBe('failed');
    expect(h.turns[0].error).toMatchObject({ code: 'usage_limit', retryable: false });
    expect(h.turns[0].error.message).toMatch(/^Your AI credits are taking a break\. They start again at /);
    expect(h.turns[0].error.message).not.toContain('$');
    // Settings › Account says the same, with no figures either.
    expect((await call(b, 'GET', '/web/beta-credit')).json).toEqual({ has: true, paused_until: usage.pausedUntil, request: null, can_ask: false, in_use: true });
  });

  /** Somebody on AI credits whose saved key is turned down. `then`: what asking for a new one gives. */
  const onDeadKey = async (then: (b: () => WebBackend) => Promise<string | null>, usage: object | null = null) => {
    const keys: string[] = [];
    let b!: WebBackend;
    const router = {
      async *stream(req: { profile: { apiKey: string } }): AsyncGenerator<StreamEvent> {
        keys.push(req.profile.apiKey);
        if (req.profile.apiKey === 'dead') yield { type: 'error', code: 'provider_auth', message: '401', retryable: false };
        else yield* [{ type: 'token', text: 'Hello' }, { type: 'done', finishReason: 'stop' }] as StreamEvent[];
      },
    };
    const claimCredit = vi.fn(() => then(() => b));
    const stats: { status: string }[] = [];
    b = new WebBackend({ kv: memoryKV(), router: router as never, flushMs: 1, claimCredit, testerUsage: async () => usage as never, reportTurn: (x) => void stats.push(x) });
    await call(b, 'POST', '/models', { ...KEYED, name: 'Primnox beta credit', api_key: 'dead' });
    const cid = ((await call(b, 'POST', '/conversations', { title: 'New Chat' })).json as { id: string }).id;
    await call(b, 'POST', `/conversations/${cid}/turns`, { text: 'hi' });
    return { turn: (await settle(b, cid)).turns[0], keys, claimCredit, stats };
  };

  it('goes on with the new key after an admin gave a fresh one, in a page that was open all along', async () => {
    const { turn, keys, claimCredit, stats } = await onDeadKey(async (b) => {
      await call(b(), 'POST', '/models', { ...KEYED, name: 'Primnox beta credit', api_key: 'new' });
      return null;
    });
    expect(turn).toMatchObject({ status: 'completed', assistant_message: { text: 'Hello' } });
    expect([keys, claimCredit.mock.calls]).toEqual([['dead', 'new'], [['dead']]]);
    expect(stats.map((x) => x.status)).toEqual(['completed']); // one reply, counted once
  });

  it('asks for a new key once, and never tells somebody on AI credits to check an API key', async () => {
    const { turn, keys, claimCredit } = await onDeadKey(async () => null);
    expect([turn.status, keys, claimCredit.mock.calls.length]).toEqual(['failed', ['dead'], 1]);
    expect(turn.error.message).toBe('Your AI credits didn’t work just now. Try again in a minute, or pick another model.');
    const why = 'Your AI credits couldn’t be set up: OpenRouter turned down the request. The Primnox team can see why; try again later.';
    expect((await onDeadKey(async () => why)).turn.error.message).toBe(why);
  });

  it('says that an admin paused them, and asks for no new key', async () => {
    const spent = { usedUsd: 0, limitUsd: 1 };
    const { turn, claimCredit } = await onDeadKey(async () => null, { fiveHour: spent, week: spent, month: { ...spent, resetsAt: 0 }, pausedUntil: Date.UTC(3000, 0, 1), pausedWindow: 'manual' });
    expect(turn.error).toMatchObject({ code: 'usage_limit', message: 'Your AI credits are taking a break. They start again when the Primnox team turns them back on.' });
    expect(claimCredit).not.toHaveBeenCalled();
  });

  it('a refused reply on someone’s own key still says to check the key', async () => {
    const router = fakeRouter([{ type: 'error', code: 'provider_auth', message: '401', retryable: false } as StreamEvent]);
    const b = new WebBackend({ kv: memoryKV(), router: router as never, flushMs: 1, testerUsage: async () => null });
    await call(b, 'POST', '/models', KEYED);
    const { json: conv } = await call(b, 'POST', '/conversations', { title: 'New Chat' });
    const cid = (conv as { id: string }).id;
    await call(b, 'POST', `/conversations/${cid}/turns`, { text: 'hi' });
    const h = await settle(b, cid);
    expect(h.turns[0].error.message).toMatch(/turned down the API key/);
    expect((await call(b, 'GET', '/web/beta-credit')).json).toEqual({ has: false, paused_until: null, request: null, can_ask: false, in_use: true });
  });

  it('fails a turn with a sentence when no model is set up', async () => {
    const b = new WebBackend({ kv: memoryKV(), router: fakeRouter([]) as never });
    const cid = ((await call(b, 'POST', '/conversations', {})).json as { id: string }).id;
    await call(b, 'POST', `/conversations/${cid}/turns`, { text: 'hello' });
    const h = await settle(b, cid);
    expect(h.turns[0]).toMatchObject({ status: 'failed', error: { code: 'provider_auth', retryable: false } });
    expect(h.turns[0].error.message).toMatch(/Settings/);
  });

  it('stops a reply and keeps what had arrived', async () => {
    const router = fakeRouter(
      [
        { type: 'token', text: 'part ' },
        { type: 'token', text: 'more ' },
        { type: 'token', text: 'and more' },
        { type: 'done', finishReason: 'stop' },
      ],
      15,
    );
    const b = new WebBackend({ kv: memoryKV(), router: router as never, flushMs: 1 });
    await call(b, 'POST', '/models', KEYED);
    const cid = ((await call(b, 'POST', '/conversations', {})).json as { id: string }).id;
    const turn = (await call(b, 'POST', `/conversations/${cid}/turns`, { text: 'go' })).json as { turn_id: string };
    await new Promise((r) => setTimeout(r, 25));
    await call(b, 'DELETE', `/turns/${turn.turn_id}`);
    const h = await settle(b, cid);
    expect(h.turns[0].status).toBe('cancelled');
    expect(h.turns[0].assistant_message.text.startsWith('part')).toBe(true);
    expect(h.turns[0].assistant_message.text).not.toContain('and more');
  });

  it('keeps chats across a reload (same storage, new backend)', async () => {
    const kv = memoryKV();
    const router = fakeRouter([{ type: 'token', text: 'saved' }, { type: 'done', finishReason: 'stop' }]);
    const a = new WebBackend({ kv, router: router as never, flushMs: 1 });
    await call(a, 'POST', '/models', KEYED);
    const cid = ((await call(a, 'POST', '/conversations', {})).json as { id: string }).id;
    await call(a, 'POST', `/conversations/${cid}/turns`, { text: 'remember me' });
    await settle(a, cid);

    const b = new WebBackend({ kv, router: router as never });
    const { json } = await call(b, 'GET', `/conversations/${cid}/history`);
    expect((json as any).turns[0].assistant_message.text).toBe('saved');
    expect(((await call(b, 'GET', '/models')).json as any).profiles[0]).toMatchObject({ name: 'OpenRouter', has_key: true });
  });

  it('never writes an incognito chat to storage', async () => {
    const kv = memoryKV();
    const router = fakeRouter([{ type: 'token', text: 'x' }, { type: 'done', finishReason: 'stop' }]);
    const a = new WebBackend({ kv, router: router as never, flushMs: 1 });
    await call(a, 'POST', '/models', KEYED);
    const cid = ((await call(a, 'POST', '/conversations', { incognito: true })).json as { id: string }).id;
    await call(a, 'POST', `/conversations/${cid}/turns`, { text: 'secret' });
    await settle(a, cid);
    expect(await kv.get(`turns:${cid}`)).toBeUndefined();
    expect(((await kv.get('conversations')) as unknown[]).length).toBe(0);
  });

  it('answers a route it does not have with a sentence, not a crash', async () => {
    const b = new WebBackend({ kv: memoryKV(), router: fakeRouter([]) as never });
    const { status, json } = await call(b, 'GET', '/code/sessions');
    expect(status).toBe(501);
    expect((json as { detail: string }).detail).toMatch(/desktop app/);
  });

  it('the socket replays missed events for the open chat, then says sync.complete', async () => {
    const router = fakeRouter([{ type: 'token', text: 'hi' }, { type: 'done', finishReason: 'stop' }]);
    const b = new WebBackend({ kv: memoryKV(), router: router as never, flushMs: 1 });
    await call(b, 'POST', '/models', KEYED);
    const cid = ((await call(b, 'POST', '/conversations', {})).json as { id: string }).id;
    await call(b, 'POST', `/conversations/${cid}/turns`, { text: 'q' });
    await settle(b, cid);

    const got: any[] = [];
    const s = new FakeSocket(b.bus);
    s.onmessage = (m) => got.push(JSON.parse(m.data));
    await new Promise((r) => setTimeout(r, 0));
    s.send(JSON.stringify({ type: 'hello', last_event_seen: 0, conversations: [cid] }));
    await new Promise((r) => setTimeout(r, 10));
    expect(got.map((e) => e.kind)).toEqual(
      expect.arrayContaining(['turn.created', 'token', 'turn.completed', 'sync.complete']),
    );
    expect(got.at(-1).kind).toBe('sync.complete');
    const seqs = got.filter((e) => e.sequence != null).map((e) => e.sequence);
    expect(seqs).toEqual([...seqs].sort((x, y) => x - y));
  });

  it('maps desktop profiles onto the web provider adapters', () => {
    const base = { name: 'x', model: 'm', kind: 'cloud', api_key: 'k' };
    expect(toModelProfile({ ...base, base_url: 'https://openrouter.ai/api/v1', api_type: 'openai' }).provider).toBe('openrouter');
    expect(toModelProfile({ ...base, base_url: 'https://api.anthropic.com', api_type: 'anthropic' }).provider).toBe('anthropic');
    expect(toModelProfile({ ...base, base_url: 'https://api.groq.com/openai/v1', api_type: 'openai' }).provider).toBe('groq');
    const other = toModelProfile({ ...base, base_url: 'https://api.example.com/v1', api_type: 'openai' });
    expect(other).toMatchObject({ provider: 'openrouter', baseUrl: 'https://api.example.com/v1' });
  });
});

describe('install', () => {
  it('answers the backend address and passes every other fetch through, relative ones too', async () => {
    const { install } = await import('../src/web/backend');
    const realFetch = window.fetch;
    const realWS = window.WebSocket;
    const passed: string[] = [];
    window.fetch = (async (input: RequestInfo | URL) => {
      passed.push(String(input));
      return new Response('ok');
    }) as typeof fetch;
    try {
      install(new WebBackend({ kv: memoryKV() }));
      const r = await fetch(`${WEB_API}/health`);
      expect((await r.json()).web).toBe(true);
      await fetch('/fonts/inter.woff2');
      await fetch('https://openrouter.ai/api/v1/models');
      expect(passed).toEqual(['/fonts/inter.woff2', 'https://openrouter.ai/api/v1/models']);
    } finally {
      window.fetch = realFetch;
      window.WebSocket = realWS;
    }
  });
});
