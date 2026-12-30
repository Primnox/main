/* Engine v2 (src/web/engine): the desktop routes on sealed, cached, synced
 * records. Devices share one in-memory server and live hub, as browsers share
 * Render and Supabase Realtime. Each check that the engine is fast is a
 * measured count: requests, rows, decryptions. */
import { describe, expect, it } from 'vitest';
import type { StreamEvent } from '../../web/client/src/model';
import { WebBackend } from '../src/web/backend';
import { Engine, nextBatch } from '../src/web/engine/engine';
import { HttpFail, MemoryLiveHub, MemoryRecordsApi, memoryCache, type Cache, type RecordsApi } from '../src/web/engine/io';
import { openRecord, sealRecord } from '../src/web/engine/seal';
import { memoryKV, type ProfileRow } from '../src/web/store';

const API = 'https://backend.primnox.invalid';
const MODEL: ProfileRow = {
  name: 'OpenRouter',
  base_url: 'https://openrouter.ai/api/v1',
  api_type: 'openai',
  model: 'openrouter/auto',
  kind: 'cloud',
  api_key: 'sk-or-test',
};

const newKey = () => crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);

/** A model that says `reply` a word at a time, `gapMs` apart. */
function router(reply: string, gapMs = 0) {
  return {
    async *stream(): AsyncGenerator<StreamEvent> {
      for (const w of reply.split(/(?<= )/)) {
        if (gapMs) await new Promise((r) => setTimeout(r, gapMs));
        yield { type: 'token', text: w } as StreamEvent;
      }
      yield { type: 'done', finishReason: 'stop' } as StreamEvent;
    },
  };
}

type World = { dek: CryptoKey; api: MemoryRecordsApi; hub: MemoryLiveHub };
const world = async (): Promise<World> => ({ dek: await newKey(), api: new MemoryRecordsApi(), hub: new MemoryLiveHub() });

async function device(
  w: World,
  opts: { cache?: Cache; api?: RecordsApi; reply?: string; gapMs?: number; batchMs?: number; startedOver?: () => Promise<boolean>; onStartedOver?: () => void } = {},
) {
  let keys = { profiles: [MODEL], active: MODEL.name as string | null };
  const engine = new Engine({
    dek: w.dek,
    api: opts.api ?? w.api,
    live: w.hub.channel(),
    cache: opts.cache ?? memoryCache(),
    kv: memoryKV(),
    keys: { load: () => keys, save: async (profiles, active) => void (keys = { profiles, active }) },
    batchMs: opts.batchMs ?? 5,
    startedOver: opts.startedOver,
    onStartedOver: opts.onStartedOver,
  });
  const backend = new WebBackend({ store: engine, router: router(opts.reply ?? 'Hello there friend', opts.gapMs), flushMs: 5 });
  const seen: { kind: string; payload: any; conversation_id: string | null }[] = [];
  backend.bus.attach({ deliver: (e: any) => seen.push(e) } as any);
  const call = async (method: string, path: string, body?: unknown) => {
    const r = await backend.handle(method, new URL(API + path), body);
    if (r.status !== 200) throw new Error(`${method} ${path} → ${r.status} ${JSON.stringify(r.json)}`);
    return r.json as any;
  };
  return { engine, backend, call, seen };
}

const settle = async (...engines: Engine[]) => {
  for (let i = 0; i < 4; i++) {
    await new Promise((r) => setTimeout(r, 30));
    for (const e of engines) await e.settle();
  }
};

async function chat(d: Awaited<ReturnType<typeof device>>, text: string) {
  const conv = await d.call('POST', '/conversations', {});
  await d.call('POST', `/conversations/${conv.id}/turns`, { text });
  return conv.id as string;
}

describe('engine v2', () => {
  it('an exchange is two rows and two requests, sealed', async () => {
    const w = await world();
    // Requests are counted here: on a busy machine 5 ms was too short to gather a new chat's two rows.
    const a = await device(w, { batchMs: 100 });
    await a.call('GET', '/health');
    const putsBefore = w.api.puts;
    const id = await chat(a, 'Plan a weekend in Lisbon');
    await settle(a.engine);

    const h = await a.call('GET', `/conversations/${id}/history`);
    expect(h.turns[0]).toMatchObject({ status: 'completed', assistant_message: { text: 'Hello there friend' } });
    // The new chat: its row and its turn's row. Nothing per token.
    expect([...w.api.rows.values()].map((r) => r.kind).sort()).toEqual(['conv', 'turn']);
    // The turn and the chat's title go in one request, the finished turn in a second (one, when the reply is instant).
    expect(w.api.puts - putsBefore).toBeLessThanOrEqual(2);
    const onServer = JSON.stringify([...w.api.rows.values()]);
    for (const secret of ['Lisbon', 'Hello there', 'sk-or']) expect(onServer).not.toContain(secret);
  });

  it('another device sees the chat, and the reply stream in, live', async () => {
    const w = await world();
    const a = await device(w, { reply: 'one two three four five six', gapMs: 8 });
    const b = await device(w);
    await Promise.all([a.call('GET', '/health'), b.call('GET', '/health')]);
    const id = await chat(a, 'Count to six');
    await settle(a.engine, b.engine);

    const list = (await b.call('GET', '/conversations')).conversations;
    expect(list.map((c: any) => [c.id, c.title])).toEqual([[id, 'Count to six']]);
    const kinds = b.seen.filter((e) => e.conversation_id === id).map((e) => e.kind);
    expect(kinds[0]).toBe('turn.created');
    expect(kinds).toContain('token');
    expect(kinds.at(-1)).toBe('turn.completed');
    const streamed = b.seen.filter((e) => e.kind === 'token' && e.conversation_id === id).map((e) => e.payload.text).join('');
    expect('one two three four five six'.startsWith(streamed)).toBe(true);
    expect(b.seen.some((e) => e.kind === 'conversation.titled')).toBe(true);
    // a never hears its own turn back as news.
    expect(a.seen.filter((e) => e.kind === 'turn.created')).toHaveLength(1);
  });

  it('rename, pin and delete reach the other device; a delete takes its turns off the server', async () => {
    const w = await world();
    const a = await device(w);
    const b = await device(w);
    await Promise.all([a.call('GET', '/health'), b.call('GET', '/health')]);
    const keep = await chat(a, 'Keep me');
    const drop = await chat(a, 'Delete me');
    await settle(a.engine, b.engine);
    await a.call('PATCH', `/conversations/${keep}`, { title: 'Renamed', pinned: true });
    await a.call('DELETE', `/conversations/${drop}`);
    await settle(a.engine, b.engine);

    const list = (await b.call('GET', '/conversations')).conversations;
    expect(list.map((c: any) => c.title)).toEqual(['Renamed']);
    expect(list[0].pinned_at).toBeTruthy();
    expect([...w.api.rows.values()].filter((r) => r.conversation_id === drop).map((r) => [r.kind, r.deleted])).toEqual([['conv', true]]);
  });

  it('an artifact syncs to the other device, sealed, and its deletion follows', async () => {
    const w = await world();
    const a = await device(w, { reply: 'Here.\n<artifact title="Lisbon plan" kind="markdown">\n# Day one\n</artifact>' });
    const b = await device(w);
    await Promise.all([a.call('GET', '/health'), b.call('GET', '/health')]);
    const id = await chat(a, 'Plan a weekend in Lisbon');
    await settle(a.engine, b.engine);

    const [art] = (await b.call('GET', '/artifacts')).artifacts;
    expect(art).toMatchObject({ title: 'Lisbon plan', kind: 'markdown', conversation_id: id, current_version: 1 });
    expect((await b.call('GET', `/artifacts/${art.id}`)).content).toBe('# Day one');
    expect(w.api.rows.has(`set_${art.id}`)).toBe(true);
    expect(JSON.stringify([...w.api.rows.values()])).not.toContain('Day one');

    await a.call('DELETE', `/artifacts/${art.id}`);
    await settle(a.engine, b.engine);
    expect((await b.call('GET', '/artifacts')).artifacts).toEqual([]);
  });

  it('opens from this browser’s cache with the server unreachable', async () => {
    const w = await world();
    const cache = memoryCache();
    const a = await device(w, { cache });
    const id = await chat(a, 'Remember this');
    await settle(a.engine);
    a.engine.close();

    const down: RecordsApi = { put: () => Promise.reject(new TypeError('Failed to fetch')), sync: () => Promise.reject(new TypeError('Failed to fetch')) };
    const again = await device(w, { cache, api: down });
    const list = (await again.call('GET', '/conversations')).conversations;
    expect(list.map((c: any) => c.title)).toEqual(['Remember this']);
    const h = await again.call('GET', `/conversations/${id}/history`);
    expect(h.turns[0].assistant_message.text).toBe('Hello there friend');
  });

  it('writes made offline wait in the outbox, across a reload, and go when the server is back', async () => {
    const w = await world();
    const cache = memoryCache();
    let up = false;
    const flaky: RecordsApi = {
      put: (rows) => (up ? w.api.put(rows) : Promise.reject(new TypeError('Failed to fetch'))),
      sync: (after) => (up ? w.api.sync(after) : Promise.reject(new TypeError('Failed to fetch'))),
    };
    const a = await device(w, { cache, api: flaky });
    const id = await chat(a, 'Written on a train');
    await settle(a.engine);
    expect(w.api.rows.size).toBe(0);
    expect(cache.state.outbox.length).toBeGreaterThan(0);
    a.engine.close();

    up = true;
    const again = await device(w, { cache, api: flaky });
    await again.call('GET', '/health');
    await settle(again.engine);
    expect([...w.api.rows.keys()]).toContain(id);
    expect(cache.state.outbox).toHaveLength(0);
  });

  it('decrypts titles at open and a chat’s turns only when it’s opened', async () => {
    const w = await world();
    const a = await device(w);
    for (let i = 0; i < 20; i++) {
      const id = await chat(a, `Chat ${i}`);
      for (let j = 0; j < 3; j++) await a.call('POST', `/conversations/${id}/turns`, { text: `more ${j}` });
    }
    await settle(a.engine);
    expect(w.api.rows.size).toBe(20 + 20 * 4);

    const b = await device(w);
    await b.call('GET', '/health');
    await settle(b.engine);
    expect((await b.call('GET', '/conversations')).conversations).toHaveLength(20);
    const opened = b.engine.stats.decrypted;
    expect(opened).toBeLessThanOrEqual(20);
    const one = (await b.call('GET', '/conversations')).conversations[0].id;
    expect((await b.call('GET', `/conversations/${one}/history`)).turns).toHaveLength(4);
    expect(b.engine.stats.decrypted - opened).toBe(4);
  });

  it('long text is deflated before sealing; a body can’t be moved to another row', async () => {
    const dek = await newKey();
    const long = { text: 'The quick brown fox jumps over the lazy dog. '.repeat(200) };
    const sealed = await sealRecord(dek, 'turn', 'turn_aaaa', long);
    expect(sealed.startsWith('2.')).toBe(true);
    expect(sealed.length).toBeLessThan(JSON.stringify(long).length / 4);
    expect(await openRecord(dek, 'turn', 'turn_aaaa', sealed)).toEqual(long);
    await expect(openRecord(dek, 'turn', 'turn_bbbb', sealed)).rejects.toThrow();
    const short = await sealRecord(dek, 'conv', 'conv_aaaa', { title: 'Hi' });
    expect(short.startsWith('1.')).toBe(true);
  });

  it('an incognito chat never reaches the server, the cache or another device', async () => {
    const w = await world();
    const cache = memoryCache();
    const a = await device(w, { cache });
    const b = await device(w);
    await Promise.all([a.call('GET', '/health'), b.call('GET', '/health')]);
    const conv = await a.call('POST', '/conversations', { incognito: true });
    await a.call('POST', `/conversations/${conv.id}/turns`, { text: 'Secret' });
    await settle(a.engine, b.engine);
    expect(w.api.rows.size).toBe(0);
    expect(cache.state.rows).toHaveLength(0);
    expect(b.seen.some((e) => e.conversation_id === conv.id)).toBe(false);
    expect((await a.call('GET', `/conversations/${conv.id}/history`)).turns[0].assistant_message.text).toBe('Hello there friend');
  });

  it('opens 2,000 chats from cache fast', async () => {
    const w = await world();
    const cache = memoryCache();
    const rows = [];
    for (let i = 0; i < 2000; i++) {
      const id = `conv_${String(i).padStart(6, '0')}-bench`;
      rows.push({ id, kind: 'conv' as const, conversation_id: id, seq: i * 11 + 1, ts: i, deleted: false, body: await sealRecord(w.dek, 'conv', id, { title: `Chat ${i}`, created_at: i, pinned_at: null, archived_at: null, folder_id: null, memory_off: false }) });
      for (let j = 0; j < 10; j++) {
        const tid = `turn_${String(i).padStart(6, '0')}-${j}`;
        rows.push({ id: tid, kind: 'turn' as const, conversation_id: id, seq: i * 11 + 2 + j, ts: i, deleted: false, body: '1.AAAAAAAAAAAAAAAA.AAAA' });
      }
    }
    await cache.save(rows, [], 22_000, []);
    const silent: RecordsApi = { put: async () => ({ head: 22_000 }), sync: async () => ({ records: [], head: 22_000, more: false }) };
    const d = await device(w, { cache, api: silent });
    await d.call('GET', '/health');
    expect(d.engine.conversations.size).toBe(2000);
    expect(d.engine.stats.decrypted).toBe(2000); // titles only, not the 20,000 turns
    console.info(`[bench] opened 2,000 chats / 22,000 rows from cache in ${d.engine.stats.openMs} ms`);
    expect(d.engine.stats.openMs).toBeLessThan(3000);
  });
});

describe('an account whose storage is full', () => {
  it('says so at once, still deletes, and saves what waited once there is room', async () => {
    const w = await world();
    let full = false;
    const api: RecordsApi = {
      put: async (rows) => {
        if (full && !rows.every((r) => r.deleted)) throw new HttpFail(507);
        return w.api.put(rows);
      },
      sync: (after) => w.api.sync(after),
    };
    const d = await device(w, { api });
    const told: [boolean, boolean | undefined][] = [];
    (d.engine as any).d.onSaving = (ok: boolean, f?: boolean) => told.push([ok, f]);
    const old = await d.call('POST', '/conversations', { title: 'Old' });
    await d.engine.flush();
    full = true;
    const fresh = await d.call('POST', '/conversations', { title: 'New' });
    await d.engine.flush();
    expect(told.at(-1)).toEqual([false, true]);
    expect(w.api.rows.has(fresh.id)).toBe(false);

    await d.call('DELETE', `/conversations/${old.id}`);
    await d.engine.flush();
    expect(w.api.rows.get(old.id)?.deleted).toBe(true);

    full = false;
    await d.engine.flush();
    expect(w.api.rows.has(fresh.id)).toBe(true);
    expect(told.at(-1)![0]).toBe(true);
  });
});

describe('what goes to the server at once', () => {
  const row = (id: string, chars: number) => ({ id, kind: 'turn' as const, conversation_id: 'conv_a', seq: 0, ts: 1, deleted: false, body: 'x'.repeat(chars) });

  it('is under the 256 KB the server keeps room for, and nothing is left out or sent twice', () => {
    const rows = Array.from({ length: 160 }, (_, i) => row(`turn_${i}`, 12_000));
    const sent: string[] = [];
    let left = rows;
    while (left.length) {
      const batch = nextBatch(left);
      expect(JSON.stringify({ records: batch }).length).toBeLessThan(256 * 1024);
      sent.push(...batch.map((r) => r.id));
      left = left.slice(batch.length);
    }
    expect(sent).toEqual(rows.map((r) => r.id));
  });

  it('sends a record bigger than that by itself, and at most 200 small ones', () => {
    expect(nextBatch([row('turn_big', 900_000), row('turn_b', 10)]).map((r) => r.id)).toEqual(['turn_big']);
    expect(nextBatch([row('turn_a', 10), row('turn_big', 900_000)]).map((r) => r.id)).toEqual(['turn_a']);
    expect(nextBatch(Array.from({ length: 500 }, (_, i) => row(`turn_${i}`, 10)))).toHaveLength(200);
    expect(nextBatch([])).toEqual([]);
  });
});

describe('what is remembered', () => {
  const texts = (d: Awaited<ReturnType<typeof device>>) => d.call('GET', '/memories').then((r) => r.memories.map((m: { text: string }) => m.text).sort());

  it('is on the person’s other browser, and two that each learn something keep both', async () => {
    const w = await world();
    const [a, b] = [await device(w), await device(w)];
    await a.call('POST', '/memories', { text: 'Is vegetarian' });
    await b.call('POST', '/memories', { text: 'Has a dog named Biscuit' });
    await settle(a.engine, b.engine);
    expect(await texts(a)).toEqual(['Has a dog named Biscuit', 'Is vegetarian']);
    expect(await texts(b)).toEqual(await texts(a));
    // A browser that signs in for the first time has it too.
    const c = await device(w);
    await c.call('GET', '/memories');
    await settle(c.engine);
    expect(await texts(c)).toEqual(await texts(a));
  });

  it('forgotten on one it is forgotten on the other, and erased there is no word of it', async () => {
    const w = await world();
    const [a, b] = [await device(w), await device(w)];
    const { id } = await a.call('POST', '/memories', { text: 'Has a cat named Miso' });
    await settle(a.engine, b.engine);
    await b.call('DELETE', `/memories/${id}`);
    await settle(a.engine, b.engine);
    expect(await texts(a)).toEqual([]);
    expect((await a.call('GET', '/memories/forgotten')).forgotten).toHaveLength(1);
    await a.call('DELETE', '/memories/forgotten');
    await settle(a.engine, b.engine);
    expect((await b.call('GET', '/memories/forgotten')).forgotten).toEqual([]);
    expect(w.api.rows.get(`set_${id}`)?.body ?? null).toBeNull();
  });

  it('leaves the browser sealed, as the chats do', async () => {
    const w = await world();
    const a = await device(w);
    await a.call('POST', '/memories', { text: 'Has a cat named Miso' });
    await settle(a.engine);
    const kept = JSON.stringify([...w.api.rows.values()]);
    expect(kept).toContain('set_mem_');
    expect(kept).not.toMatch(/Miso|cat named/);
  });
});

describe('the account was started over in another browser', () => {
  /** What the server does on DELETE /vault: nothing is left, and the count begins again. */
  const startOver = async (w: World) => {
    w.api.rows.clear();
    w.api.head = 0;
    w.dek = await newKey();
  };
  const titles = async (d: Awaited<ReturnType<typeof device>>) => ((await d.call('GET', '/conversations')).conversations as { id: string }[]).map((c) => c.id);

  it('a browser that still has the old copy lets go of it and sees the new chats', async () => {
    const w = await world();
    const cache = memoryCache();
    const before = await device(w, { cache });
    for (const text of ['one', 'two', 'three']) await chat(before, text);
    await settle(before.engine);
    await before.engine.sync();
    await before.engine.persist();
    before.engine.close();
    expect(cache.state.cursor).toBeGreaterThan(3);

    await startOver(w);
    const elsewhere = await device(w);
    const fresh = await chat(elsewhere, 'new');
    await settle(elsewhere.engine);
    expect(w.api.head).toBeLessThan(cache.state.cursor);

    // With the old place in the count kept, it asked for what came after it, and never saw this chat.
    const again = await device(w, { cache });
    await settle(again.engine);
    expect(await titles(again)).toEqual([fresh]);
    expect([...w.api.rows.values()].every((r) => r.id !== before.engine.conversations.keys().next().value)).toBe(true);
  });

  it.each([['gone back', false], ['already past the old place', true]])('one that is open is told when the count has %s, and sends nothing more', async (_, past) => {
    const w = await world();
    let over = 0;
    const cache = memoryCache();
    const open = await device(w, { cache, startedOver: async () => true, onStartedOver: () => over++ });
    await chat(open, 'one');
    await settle(open.engine);
    const head = w.api.head;
    await startOver(w);
    if (past) w.api.head = head;
    const elsewhere = await device(w);
    await chat(elsewhere, 'new');
    await settle(elsewhere.engine);
    if (!past) w.api.head = Math.min(w.api.head, head - 1);
    await open.engine.sync();
    expect(over).toBe(1);
    expect((await cache.load()).rows).toEqual([]);
    const puts = w.api.puts;
    await open.engine.flush();
    expect(w.api.puts).toBe(puts);
  });

  it('one damaged record costs nothing else, and is asked about once', async () => {
    const w = await world();
    const cache = memoryCache();
    let asked = 0;
    const d = await device(w, { cache, startedOver: async () => (asked++, false) });
    const kept = await chat(d, 'one');
    await settle(d.engine);
    for (const id of ['conv_damaged1', 'conv_damaged2']) {
      await w.api.put([{ id, kind: 'conv', conversation_id: id, seq: 0, ts: 1, deleted: false, body: `2.${'A'.repeat(16)}.QUJD` }]);
      await d.engine.sync();
    }
    expect(asked).toBe(1);
    await d.engine.persist();
    d.engine.close();
    const again = await device(w, { cache });
    expect(await titles(again)).toEqual([kept]);
  });

  it('a server put back from an older copy is read again from its start, and nothing here is lost', async () => {
    const w = await world();
    const d = await device(w, { startedOver: async () => false });
    const kept = await chat(d, 'one');
    await settle(d.engine);
    w.api.head -= 1;
    await d.engine.sync();
    expect(await titles(d)).toEqual([kept]);
  });
});
