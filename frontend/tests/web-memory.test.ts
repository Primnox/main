/* Primnox Web's memory (src/web/memory): what is said in one chat is known in the next, and what must not be kept isn't. */
import { describe, expect, it, vi } from 'vitest';
import { WEB_API, WebBackend } from '../src/web/backend';
import { memoryKV, WebStore, type KV } from '../src/web/store';
import { CHECK, SYSTEM } from '../src/web/memory/shared';
import { forPrompt, nameIn, sameFact, type Fact } from '../src/web/memory/store';

const KEYED = { name: 'Mine', base_url: 'https://api.example.com/v1', api_type: 'openai', model: 'm', api_key: 'k' };
type Asked = { system: string; user: string };

/** A model that answers a chat with "Sure.", finds these facts in one that is read, and calls all but `refuses` right. */
function model(facts: Record<string, [string, string][]>, { refuses = '', down = false }: { refuses?: string; down?: boolean } = {}) {
  const asked: Asked[] = [];
  const it = {
    asked,
    down,
    chats: () => asked.filter((a) => !a.system.startsWith('You keep the few') && a.system !== CHECK),
    reads: () => asked.filter((a) => a.system.startsWith('You keep the few')),
    async *stream(req: { system: string; messages: { content: string }[] }) {
      const user = req.messages[req.messages.length - 1]!.content;
      asked.push({ system: req.system, user });
      if (req.system.startsWith(SYSTEM.slice(0, 60)) || req.system === CHECK) {
        if (it.down) {
          yield { type: 'error', code: 'provider_unreachable', message: '', retryable: true };
          return;
        }
        if (req.system === CHECK) {
          const lines = user.split('Written down of PERSON:\n')[1]!.split('\n');
          yield { type: 'token', text: JSON.stringify({ lines: lines.map((l) => ({ line: l[0], really: '', right: !(refuses && l.includes(refuses)) })) }) };
        } else {
          const found = Object.entries(facts).filter(([said]) => user.includes(said)).flatMap(([, f]) => f);
          yield { type: 'token', text: `Here:\n\`\`\`json\n${JSON.stringify({ facts: found.map(([text, said]) => ({ text, said })) })}\n\`\`\`` };
        }
      } else yield { type: 'token', text: 'Sure.' };
      yield { type: 'done', finishReason: 'stop' };
    },
  };
  return it;
}

async function setUp(m: ReturnType<typeof model>, kv: KV = memoryKV(), quietMs = 100_000) {
  const b = new WebBackend({ kv, router: m as never, flushMs: 1, quietMs });
  const call = async (method: string, path: string, body?: unknown) => (await b.handle(method, new URL(WEB_API + path), body)) as { status: number; json: any };
  await call('POST', '/models', KEYED);
  const events: { kind: string; turn_id: string | null; payload: any }[] = [];
  const emit = b.bus.emit.bind(b.bus);
  b.bus.emit = ((cid: string, tid: string, kind: string, payload: unknown) => { events.push({ kind, turn_id: tid, payload }); return emit(cid, tid, kind, payload as never); }) as never;
  const chat = async (over: object = {}) => (await call('POST', '/conversations', { title: 'New Chat', ...over })).json.id as string;
  const say = async (cid: string, text: string) => {
    const { json } = await call('POST', `/conversations/${cid}/turns`, { text });
    await vi.waitFor(async () => {
      const h = (await call('GET', `/conversations/${cid}/history`)).json;
      if (h.turns.some((t: { status: string }) => !['completed', 'failed'].includes(t.status))) throw new Error('writing');
    });
    await new Promise((r) => setTimeout(r, 5));
    return json.turn_id as string;
  };
  const read = async (cid: string) => { b.memory.readNow(cid); await b.memory.settled(); };
  const known = async () => ((await call('GET', '/memories')).json.memories as Fact[]).filter((f) => !f.superseded_by).map((f) => f.text).sort();
  return { b, call, chat, say, read, known, events };
}
const DINNER = "suggest a quick dinner, i'm vegetarian and my wife hates mushrooms";
const DINNER_FACTS: [string, string][] = [['Is vegetarian.', "i'm vegetarian"], ['Wife hates mushrooms.', 'my wife hates mushrooms']];

describe('without being asked', () => {
  it('what is said in one chat is known in the next, and shown under the reply it came from', async () => {
    const m = model({ 'quick dinner': DINNER_FACTS });
    const w = await setUp(m);
    const first = await w.chat();
    const turn = await w.say(first, DINNER);
    await w.read(first);
    expect(await w.known()).toEqual(['Is vegetarian.', 'Wife hates mushrooms.']);
    expect(w.events.filter((e) => e.kind === 'memory.written').map((e) => [e.turn_id, e.payload.text])).toEqual([[turn, 'Is vegetarian.'], [turn, 'Wife hates mushrooms.']]);
    expect((await w.call('GET', `/conversations/${first}/remembered`)).json.remembered).toHaveLength(2);
    await w.say(await w.chat(), 'lunch ideas?');
    expect(m.chats().pop()!.system).toContain('- Is vegetarian.\n- Wife hates mushrooms.');
  });

  it('a chat is read when it has gone quiet, or when they write in another', async () => {
    const m = model({ 'quick dinner': DINNER_FACTS });
    const w = await setUp(m, memoryKV(), 20);
    await w.say(await w.chat(), DINNER);
    await vi.waitFor(async () => expect(await w.known()).toHaveLength(2));
    const n = model({ lisbon: [['Lives in Lisbon.', 'i live in lisbon']] });
    const v = await setUp(n);
    await v.say(await v.chat(), 'i live in lisbon, which plug do i need in london');
    expect(n.reads()).toHaveLength(0);
    await v.say(await v.chat(), 'and what is a mutex');
    await v.b.memory.settled();
    expect(await v.known()).toEqual(['Lives in Lisbon.']);
  });

  it('the chat they go to next knows it already, a second later', async () => {
    const m = model({ 'quick dinner': DINNER_FACTS });
    const w = await setUp(m);
    await w.say(await w.chat(), DINNER);
    await w.say(await w.chat(), 'and what about lunch?');
    expect(m.chats().pop()!.system).toContain('- Is vegetarian.');
    // One with nothing of theirs in it holds nobody up, and leaves no mark.
    const n = model({});
    const v = await setUp(n);
    await v.say(await v.chat(), 'what is a mutex');
    await v.say(await v.chat(), 'and a semaphore?');
    await v.b.memory.settled();
    expect(n.reads()).toHaveLength(0);
    expect(v.b.store.memoryMark.through).toEqual({});
  });

  it('is read once, and only what is new', async () => {
    const m = model({ 'quick dinner': DINNER_FACTS, violin: [['Plays the violin.', 'i play the violin']] });
    const w = await setUp(m);
    const cid = await w.chat();
    await w.say(cid, DINNER);
    await w.read(cid);
    await w.read(cid);
    expect(m.reads()).toHaveLength(1);
    await w.say(cid, 'thanks. i play the violin btw, any easy pieces?');
    await w.read(cid);
    expect(m.reads()[1]!.user).not.toContain('PERSON: suggest');
    expect(m.reads()[1]!.user).toContain('- Is vegetarian.');
    expect(await w.known()).toHaveLength(3);
  });

  it('a chat about nothing of theirs costs nothing', async () => {
    const m = model({});
    const w = await setUp(m);
    for (const t of ['what’s the capital of peru', 'write a story about a man who lives in Oslo', 'translate to french: my name is Paul']) {
      const cid = await w.chat();
      await w.say(cid, t);
      await w.read(cid);
    }
    expect(m.reads()).toHaveLength(0);
  });

  it('keeps nothing the second look doubts, nobody said, or that is sensitive', async () => {
    const m = model({ boat: [['Lives in Lisbon.', 'i live in lisbon'], ['Owns a boat.', 'i own a boat'], ['Has a dog named Rex.', 'i own a boat'], ['Has diabetes.', 'i have diabetes']] }, { refuses: 'boat' });
    const w = await setUp(m);
    const cid = await w.chat();
    await w.say(cid, 'i live in lisbon and i own a boat. i have diabetes, what can i eat on it?');
    await w.read(cid);
    expect(await w.known()).toEqual(['Lives in Lisbon.']);
  });

  it('a model that isn’t there loses nothing: the chat is read another time', async () => {
    const m = model({ 'quick dinner': DINNER_FACTS }, { down: true });
    const w = await setUp(m);
    const cid = await w.chat();
    await w.say(cid, DINNER);
    await w.read(cid);
    expect(await w.known()).toEqual([]);
    m.down = false;
    await w.b.memory.open_(); // as when the page is opened again
    await w.b.memory.settled();
    expect(await w.known()).toHaveLength(2);
  });
});

describe('a chat that came from the person’s PC (backend sync/)', () => {
  /** As the PC writes it. */
  const fromPc = async (w: Awaited<ReturnType<typeof setUp>>, over: object = {}) => {
    const cid = await w.chat();
    const at = Date.now();
    (await w.b.store.turnsOf(cid)).push({
      turn_id: 'turn_pc1', conversation_id: cid, seq: 3, status: 'completed', retry_of: null, origin: 'pc', error: null,
      user_message: { text: DINNER, partial: false, blocks: [], created_at: at },
      assistant_message: { text: 'Pasta.', partial: false, blocks: [], created_at: at }, ...over,
    });
    return cid;
  };

  it('isn’t read a second time, what is said here after it is', async () => {
    const m = model({ 'quick dinner': DINNER_FACTS, 'live in pune': [['Lives in Pune.', 'i live in pune']] });
    const w = await setUp(m);
    const cid = await fromPc(w);
    await w.read(cid);
    expect(m.reads()).toEqual([]);
    await w.say(cid, 'what is on this weekend? i live in pune');
    await w.read(cid);
    expect(await w.known()).toEqual(['Lives in Pune.']);
    expect(m.reads()[0]!.user).not.toContain('vegetarian');
  });

  it('goes on with everything that was said in it, after its last message', async () => {
    const m = model({});
    const w = await setUp(m);
    const cid = await fromPc(w, {
      said: [{ question: 'For how many?', text: 'Two', created_at: 1 }, { question: null, text: 'And quick', created_at: 2 }],
      assets: [{ id: `asset_${'a'.repeat(32)}`, name: 'pantry.pdf', kind: 'pdf', sent: true }],
    });
    const seen: any[] = [];
    const stream = m.stream.bind(m);
    m.stream = async function* (req: any) { seen.push(req); yield* stream(req); } as never;
    await w.say(cid, 'something else');
    const first = seen.find((q) => q.messages.length > 1).messages[0].content;
    expect(first).toContain('(You asked: "For how many?" I said: "Two")');
    expect(first).toContain('(While you worked I added: "And quick")');
    expect(first).toContain('pantry.pdf was attached here, on the person\'s PC');
    expect((await w.b.store.turnsOf(cid)).map((t) => t.seq)).toEqual([3, 4]);
    const gone = await w.call('GET', `/assets/asset_${'a'.repeat(32)}`);
    expect(gone.json.detail).toMatch(/^That file is on your PC/);
  });

  it('holds to memory switched off for its project', async () => {
    const m = model({ 'quick dinner': DINNER_FACTS });
    const w = await setUp(m);
    w.b.store.folders.set('folder_1', { id: 'folder_1', name: 'Private', created_at: 1, instructions: '', memory_off: true });
    const cid = await w.chat();
    await w.call('PATCH', `/conversations/${cid}`, { folder_id: 'folder_1' });
    await w.say(cid, DINNER);
    await w.read(cid);
    expect(await w.known()).toEqual([]);
    expect((await w.call('GET', '/folders')).json.folders[0].memory_off).toBe(1);
  });
});

describe('where nothing is to be remembered', () => {
  it('not from incognito, with memory paused or noticing off, nor told there', async () => {
    const m = model({ 'quick dinner': DINNER_FACTS });
    const w = await setUp(m);
    await w.call('POST', '/memories', { text: 'Lives in Pune' });
    const secret = await w.chat({ incognito: true });
    await w.say(secret, DINNER);
    await w.read(secret);
    expect(m.chats().pop()!.system).not.toContain('Pune');
    await w.call('PATCH', '/tunables', { tunables: { 'memory.notice': 0 } });
    const cid = await w.chat();
    await w.say(cid, DINNER);
    await w.read(cid);
    expect(m.chats().pop()!.system).toContain('Pune');
    await w.call('PATCH', '/tunables', { tunables: { 'memory.notice': 1, 'memory.paused': 1 } });
    await w.say(cid, `again: ${DINNER}`);
    await w.read(cid);
    expect(m.chats().pop()!.system).not.toContain('Pune');
    expect(m.reads()).toHaveLength(0);
    expect((await w.call('POST', '/memories', { text: 'Is tall' })).status).toBe(400);
  });

  it('“don’t save this” takes out what was noticed in that chat, and nothing more of it is kept', async () => {
    const m = model({ 'quick dinner': DINNER_FACTS });
    const w = await setUp(m);
    await w.call('POST', '/memories', { text: 'Lives in Pune' });
    const cid = await w.chat();
    await w.say(cid, DINNER);
    await w.read(cid);
    expect(await w.known()).toHaveLength(3);
    await w.say(cid, "actually don't save this");
    await w.say(cid, DINNER);
    await w.read(cid);
    expect(await w.known()).toEqual(['Lives in Pune']);
  });

  it('somebody else at the keyboard is told nothing of the owner, and nothing is learned of them', async () => {
    const m = model({ 'quick dinner': DINNER_FACTS });
    const w = await setUp(m);
    await w.call('POST', '/memories', { text: 'Lives in Pune' });
    const cid = await w.chat();
    await w.say(cid, 'hi, this is his sister');
    await w.say(cid, DINNER);
    await w.read(cid);
    expect(m.chats().every((a) => !a.system.includes('Pune'))).toBe(true);
    expect(await w.known()).toEqual(['Lives in Pune']);
  });
});

describe('remember and forget, in a chat', () => {
  it('what they ask for is kept at once, also when it isn’t about themselves', async () => {
    const m = model({ 'release day': [['Release day is Thursday.', 'our release day is Thursday']] });
    const w = await setUp(m);
    await w.say(await w.chat(), 'remember that our release day is Thursday');
    await w.b.memory.settled();
    expect(await w.known()).toEqual(['Release day is Thursday.']);
    expect(m.chats()[0]!.system).toContain('Primnox keeps it itself');
  });
  it('and in their own words when the model has none', async () => {
    const w = await setUp(model({}));
    await w.say(await w.chat(), 'Remember: the spare key is with Tom');
    await w.b.memory.settled();
    expect(await w.known()).toEqual(['Asked to remember: “the spare key is with Tom”']);
  });
  it('a password isn’t, and the model says so', async () => {
    const m = model({});
    const w = await setUp(m);
    await w.say(await w.chat(), 'remember my wifi password is sun5hine!');
    await w.b.memory.settled();
    expect(await w.known()).toEqual([]);
    expect(m.chats()[0]!.system).toContain('a password or access key');
  });
  it('“remember to buy milk” is a task and not a fact', async () => {
    const m = model({});
    const w = await setUp(m);
    await w.say(await w.chat(), 'remember to buy milk');
    await w.b.memory.settled();
    expect(m.reads()).toHaveLength(0);
  });
  it('“forget my job” takes that and nothing else, before the reply is written', async () => {
    const m = model({});
    const w = await setUp(m);
    for (const text of ['Works at Zoho as a designer', 'Has a dog named Biscuit', 'Lives in Pune']) await w.call('POST', '/memories', { text });
    await w.say(await w.chat(), 'forget where i work');
    expect(m.chats().pop()!.system).not.toContain('- Works at Zoho as a designer\n- ');
    expect(await w.known()).toEqual(['Has a dog named Biscuit', 'Lives in Pune']);
    await w.say(await w.chat(), 'forget about my dog');
    expect(await w.known()).toEqual(['Lives in Pune']);
    await w.say(await w.chat(), 'forget the second paragraph');
    await w.say(await w.chat(), 'forget it');
    expect(await w.known()).toEqual(['Lives in Pune']);
    const { forgotten } = (await w.call('GET', '/memories/forgotten')).json;
    expect(forgotten).toHaveLength(2);
  });
  it('“call me Alex” is what Home says, and “forget my name” takes it back', async () => {
    const m = model({ 'call me Alex': [['Prefers to be called Alex.', 'call me Alex']] });
    const w = await setUp(m);
    const cid = await w.chat();
    await w.say(cid, 'call me Alex please. what is a monad');
    await w.read(cid);
    expect((await w.call('GET', '/settings')).json.stored['person.name']).toBe('Alex');
    await w.say(cid, 'forget my name');
    expect((await w.call('GET', '/settings')).json.stored['person.name']).toBe('');
    expect(await w.known()).toEqual([]);
  });
});

describe('the Memory screen', () => {
  it('lists, finds, changes, forgets, puts back and erases', async () => {
    const w = await setUp(model({}));
    await w.call('POST', '/memories', { text: 'Lives in Delhi' });
    expect((await w.call('POST', '/memories', { text: 'lives in delhi' })).json.stored).toBe(false);
    await w.call('POST', '/memories', { text: 'Lives in Pune' }); // one home: the new one takes its place
    expect(await w.known()).toEqual(['Lives in Pune']);
    const old = (await w.call('GET', '/memories')).json.memories.find((f: Fact) => f.superseded_by);
    await w.call('PATCH', `/memories/${old.id}`, { restore: true });
    expect(await w.known()).toEqual(['Lives in Delhi']);
    await w.call('PATCH', `/memories/${old.id}`, { text: 'Lives in New Delhi' });
    expect((await w.call('GET', '/memories?q=new')).json.memories).toHaveLength(1);
    await w.call('DELETE', `/memories/${old.id}`);
    expect((await w.call('GET', '/memories')).json.stats.forgotten).toBe(1);
    await w.call('DELETE', `/memories/forgotten/${old.id}`);
    expect((await w.call('GET', '/memories/forgotten')).json.forgotten).toEqual([]);
    expect((await w.call('POST', '/memories', { text: 'Card 4111 1111 1111 1111' })).status).toBe(400);
  });
  it('is there again after a reload, and what was forgotten a month ago is erased', async () => {
    const kv = memoryKV();
    const w = await setUp(model({}), kv);
    await w.call('POST', '/memories', { text: 'Lives in Pune' });
    const id = (await w.call('POST', '/memories', { text: 'Has a cat' })).json.id;
    await w.call('DELETE', `/memories/${id}`);
    const store = new WebStore(kv);
    await store.load();
    await store.saveMemory({ ...store.memories.get(id)!, deleted_at: Date.now() - 31 * 86_400_000 });
    const again = await setUp(model({}), kv);
    await again.b.memory.open_();
    expect(await again.known()).toEqual(['Lives in Pune']);
    expect(JSON.stringify(await kv.get('memories'))).not.toContain('cat');
  });
});

it('a second dog, job or language takes nobody’s place', async () => {
  const w = await setUp(model({}));
  for (const text of ['Has a dog named Rex', 'Has a dog named Bella', 'Works at Zoho', 'Works at a bakery', 'Speaks Tamil', 'Speaks Hindi']) await w.call('POST', '/memories', { text });
  expect(await w.known()).toHaveLength(6);
});

it('tells the same fact from another, and reads a name only where they said it', () => {
  expect(sameFact('Lives in Pune.', 'lives in pune')).toBe(true);
  expect(sameFact('Has 2 cats', 'Has 3 cats')).toBe(false);
  expect(nameIn('Name is Meera.', "hey, i'm Meera", '')).toBe('Meera');
  expect(nameIn('Name is Meera.', "hey, i'm Meera", 'Mimi')).toBeNull();
  expect(nameIn('Goes by Rex.', 'my dog is Rex', '')).toBeNull();
});

it('the block for the model grows at its end, so what stands before it stays as it was', () => {
  const fact = (n: number): Fact => ({ id: `mem_${n}`, text: `Fact ${n}`, provenance: 'explicit', conversation_id: null, turn_id: null, created_at: n, updated_at: n, deleted_at: null, superseded_by: null });
  const [three, four] = [[1, 2, 3], [1, 2, 3, 4]].map((ns) => forPrompt(ns.map(fact)));
  expect(four!.startsWith(three!)).toBe(true);
  expect(forPrompt([])).toBe('');
});
