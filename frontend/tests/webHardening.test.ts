/* What the browser stress run of December 2026 broke (qa/web), kept as fast checks. */
import { describe, expect, it, vi } from 'vitest';
import type { StreamEvent } from '../../web/client/src/model';
import { parseSSE } from '../../web/client/src/model/sse';
import { makeOpenAICompatProvider } from '../../web/client/src/model/providers/openai-compat';
import { WebBackend } from '../src/web/backend';
import { Engine } from '../src/web/engine/engine';
import { HttpFail, MemoryLiveHub, MemoryRecordsApi, memoryCache, type RecordsApi, type Row } from '../src/web/engine/io';
import { memoryKV, type ProfileRow, type TurnRow } from '../src/web/store';

const API = 'https://backend.primnox.invalid';
const MODEL: ProfileRow = { name: 'M', base_url: 'https://openrouter.ai/api/v1', api_type: 'openai', model: 'm', kind: 'cloud', api_key: 'k' };
const say = (...t: string[]): StreamEvent[] => [...t.map((text) => ({ type: 'token', text }) as StreamEvent), { type: 'done', finishReason: 'stop' }];

async function device(events: StreamEvent[] | ((asked: string) => StreamEvent[]), over: { api?: RecordsApi; server?: MemoryRecordsApi; dek?: CryptoKey; hub?: MemoryLiveHub } = {}) {
  const dek = over.dek ?? (await crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']));
  const server = over.server ?? new MemoryRecordsApi();
  const sent: { role: string; content: string }[][] = [];
  const engine = new Engine({
    dek, api: over.api ?? server, live: (over.hub ?? new MemoryLiveHub()).channel(), cache: memoryCache(), kv: memoryKV(), batchMs: 1,
    keys: { load: () => ({ profiles: [MODEL], active: 'M' }), save: async () => undefined },
  });
  const router = {
    async *stream(req: { messages: { role: string; content: string }[] }) {
      sent.push(structuredClone(req.messages));
      yield* typeof events === 'function' ? events(req.messages.at(-1)!.content) : events;
    },
  };
  const backend = new WebBackend({ store: engine, router: router as never, flushMs: 1 });
  const call = async (method: string, path: string, body?: unknown) => (await backend.handle(method, new URL(API + path), body)) as { status: number; json: any };
  const ask = async (cid: string, text: string) => {
    await call('POST', `/conversations/${cid}/turns`, { text });
    await vi.waitFor(async () => expect(['completed', 'failed']).toContain((await call('GET', `/conversations/${cid}/history`)).json.turns.at(-1).status));
  };
  const newChat = async () => (await call('POST', '/conversations', {})).json.id as string;
  const turns = async (cid: string) => (await call('GET', `/conversations/${cid}/history`)).json.turns as TurnRow[];
  return { engine, call, ask, newChat, turns, server, sent, dek };
}

describe('saving', () => {
  it('one record the server refuses does not hold back the others, and stays here', async () => {
    const server = new MemoryRecordsApi();
    let bad = '';
    const api: RecordsApi = {
      sync: (a) => server.sync(a),
      put: async (rows: Row[]) => {
        if (rows.some((r) => r.id === bad)) throw new HttpFail(400);
        return server.put(rows);
      },
    };
    const d = await device(say('ok'), { api, server });
    const a = await d.newChat();
    bad = a;
    await d.ask(a, 'first');
    const b = await d.newChat();
    await d.ask(b, 'second');
    await d.engine.settle();
    expect([...server.rows.keys()]).toContain(b);
    expect([...server.rows.keys()]).not.toContain(a);
    expect(d.engine.conversations.has(a)).toBe(true);
  });

  it('turns away a message too long to store, before asking the model', async () => {
    const d = await device(say('ok'));
    const r = await d.call('POST', `/conversations/${await d.newChat()}/turns`, { text: 'x'.repeat(400_001) });
    expect(r.status).toBe(400);
    expect(JSON.stringify(r.json)).toContain('too long');
    expect(d.sent).toHaveLength(0);
  });

  it('a reply checkpointed in this browser never goes to the server', async () => {
    const d = await device(say('ok'));
    const c = await d.newChat();
    await d.ask(c, 'hi');
    await d.engine.settle();
    const puts = d.server.puts;
    await d.engine.checkpointTurn({ ...(await d.engine.turnsOf(c))[0]!, status: 'streaming' });
    await d.engine.settle();
    expect(d.server.puts).toBe(puts);
  });
});

describe('a reply left behind by a closed page', () => {
  const left = (cid: string, over: Partial<TurnRow> = {}): TurnRow => ({
    turn_id: 'turn_left1', conversation_id: cid, seq: 1, status: 'streaming', retry_of: null, error: null, origin: localStorage.getItem('primnox.device') ?? 'x',
    user_message: { text: 'q', partial: false, blocks: [], created_at: Date.now() },
    assistant_message: { text: 'half an ans', partial: true, blocks: [], created_at: Date.now() }, ...over,
  });

  it('is ended with its words and a way to try again', async () => {
    const d = await device(say('ok'));
    const c = await d.newChat();
    await d.engine.saveTurn(left(c));
    const [t] = await d.turns(c);
    expect(t).toMatchObject({ status: 'failed', error: { code: 'interrupted', retryable: true }, assistant_message: { text: 'half an ans' } });
  });

  it('is left alone while another device may still be writing it, and Stop is passed on', async () => {
    const hub = new MemoryLiveHub();
    const d = await device(say('ok'), { hub });
    const c = await d.newChat();
    await d.engine.saveTurn(left(c, { origin: 'another-device' }));
    expect((await d.turns(c))[0]!.status).toBe('streaming');
    const heard = vi.fn();
    hub.channel().subscribe(heard);
    await d.call('DELETE', '/turns/turn_left1');
    await vi.waitFor(() => expect(heard).toHaveBeenCalled());
  });
});

describe('what the person is told', () => {
  const told = async (ev: StreamEvent[]) => {
    const d = await device(ev);
    const c = await d.newChat();
    await d.ask(c, 'q');
    return (await d.turns(c))[0]!;
  };
  it('never raw program text', async () => {
    for (const [code, message] of [['provider_unreachable', 'TypeError: Failed to fetch'], ['internal', '{"error":{"message":"bad","code":400}}'], ['provider_quota', '{"error":"402"}']] as const) {
      const t = await told([{ type: 'error', code, message, retryable: false }]);
      expect(t.error!.message).not.toMatch(/[{}]|TypeError|fetch/);
      expect(t.error!.message).toMatch(/\.$/);
    }
  });
  it('a chat too long for the model is named as that', async () => {
    expect((await told([{ type: 'error', code: 'internal', message: '{"error":{"message":"maximum context length is 8192 tokens"}}', retryable: false }])).error!.message).toContain('too long');
  });
  it('an empty answer is a failure with Retry, and a length stop says it stops early', async () => {
    expect((await told([{ type: 'done', finishReason: 'stop' }])).error).toMatchObject({ code: 'empty_reply', retryable: true });
    const cut = await told([{ type: 'token', text: 'abc' }, { type: 'done', finishReason: 'length' }]);
    expect(cut.assistant_message!.blocks).toMatchObject([{ type: 'notice', code: 'reply_cut_off' }]);
  });
});

describe('finding and editing', () => {
  it('search finds words inside messages, with the words around them', async () => {
    const d = await device(say('the xylophone is a percussion instrument'));
    await d.ask(await d.newChat(), 'tell me something');
    const { conversations } = (await d.call('GET', '/search?q=XYLOPHONE')).json;
    expect(conversations).toHaveLength(1);
    expect(conversations[0].snippet).toContain('xylophone is a percussion');
    expect((await d.call('GET', '/search?q=nowhere')).json.conversations).toHaveLength(0);
  });

  it('editing an older message opens a new chat with what came before it', async () => {
    const d = await device(say('ok'));
    const c = await d.newChat();
    for (const t of ['one', 'two', 'three']) await d.ask(c, t);
    const r = await d.call('POST', `/turns/${(await d.turns(c))[1]!.turn_id}/branch`, { text: 'two again' });
    expect(r.status).toBe(200);
    await vi.waitFor(async () => expect((await d.turns(r.json.conversation_id)).at(-1)!.status).toBe('completed'));
    expect((await d.turns(r.json.conversation_id)).map((t) => t.user_message.text)).toEqual(['one', 'two again']);
    expect(await d.turns(c)).toHaveLength(3);
    expect(d.sent.at(-1)!.filter((m) => m.role === 'user').map((m) => m.content)).toEqual(['one', 'two again']);
  });

  it('a thumbs up is kept', async () => {
    const d = await device(say('ok'));
    const c = await d.newChat();
    await d.ask(c, 'q');
    const id = (await d.turns(c))[0]!.turn_id;
    await d.call('PUT', `/turns/${id}/feedback`, { rating: 1 });
    expect((await d.call('GET', `/conversations/${c}/feedback`)).json.feedback[id]).toEqual({ rating: 1, reason: null });
  });
});

describe('the model’s stream', () => {
  const run = async (frames: string[]) => {
    const enc = new TextEncoder();
    vi.stubGlobal('fetch', async () => new Response(new ReadableStream({ start(c) { frames.forEach((f) => c.enqueue(enc.encode(`data: ${f}\n\n`))); c.close(); } }), { status: 200 }));
    const out: StreamEvent[] = [];
    for await (const e of makeOpenAICompatProvider({ id: 'openrouter', defaultBaseUrl: 'https://x.test' }).stream({ messages: [], profile: { provider: 'openrouter', model: 'm', apiKey: 'k' } })) out.push(e);
    vi.unstubAllGlobals();
    return out.at(-1)!;
  };
  const word = '{"choices":[{"delta":{"content":"hi"}}]}';
  it('that just ends is not a finished answer; one that says it is done is', async () => {
    expect(await run([word])).toMatchObject({ type: 'error', code: 'provider_unreachable' });
    expect(await run([word, '[DONE]'])).toMatchObject({ type: 'done' });
  });
  it('with an error inside it is an error', async () => {
    expect(await run([word, '{"error":{"code":502,"message":"gone"}}'])).toMatchObject({ type: 'error', retryable: true });
  });
  it('that goes silent is given up on', async () => {
    const hung = new ReadableStream<Uint8Array>({ start() {} });
    await expect((async () => { for await (const _ of parseSSE(hung, undefined, 20)); })()).rejects.toThrow('quiet');
  });
});
