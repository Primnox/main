import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it, vi } from 'vitest';
import { WEB_API, WebBackend } from '../src/web/backend';
import { KEEP, LOOK_AGAIN, MOST_ASKED, RULES, cleanName, due, firstWordsOf, nothingYet, script } from '../src/web/naming';
import { memoryKV } from '../src/web/store';

/* What a chat is called in the list, on the web. The PC's side is backend/tests/test_smart_titles.py. */

const pc = readFileSync(resolve(process.cwd(), '../backend/primnox2/chat/titles.py'), 'utf8').replace(/\r\n/g, '\n');
const between = (a: string, b: string) => pc.slice(pc.indexOf(a) + a.length, pc.indexOf(b, pc.indexOf(a) + a.length));

describe('the PC and the web name alike', () => {
  it('ask in the same words, at the same times', () => {
    expect(RULES).toBe(between('RULES = """', '"""'));
    expect(KEEP).toBe(between('KEEP = """', '"""'));
    expect(between('LOOK_AGAIN = (', ')')).toBe(LOOK_AGAIN.join(', '));
    expect(Number(between('MOST_ASKED = ', ' '))).toBe(MOST_ASKED);
  });
  it('take the same words for nothing said', () => {
    for (const w of between('NOTHING_YET = frozenset("""', '"""').split(/\s+/)) expect(nothingYet([w]), w).toBe(true);
  });
  it('the app switches it on', () => {
    const start = readFileSync(resolve(process.cwd(), 'src/web/start.ts'), 'utf8');
    expect(start.match(/new WebBackend\(/g)!.length).toBe(start.match(/names: true/g)!.length);
  });
});

describe('what comes back', () => {
  it.each([
    ['"Vite out of memory."', 'Vite out of memory'], ['Name: Goa trip budget\nIt fits.', 'Goa trip budget'], ['**Rain haiku**', 'Rain haiku'],
    ['बहन की शादी का भाषण', 'बहन की शादी का भाषण'], ['-', null], ['—', null], ['', null], [null, null], ['Call 98765 43210 back', null], ['Mail to ravi@example.com', null], ['x'.repeat(300), null],
  ])('%j is %j', (raw, name) => expect(cleanName(raw)).toBe(name));
  it.each([['hi', true], ['Hey there!!', true], ['what’s up', true], ['ok thanks 👍', true], ['नमस्ते', true], ['hi, my wifi is slow', false], ['2+2?', false], ['मौसम', false]])('%j says nothing yet: %s', (said, nothing) =>
    expect(nothingYet([said])).toBe(nothing));
  it('the first words are known for what they are, wherever they were cut', () => {
    const first = 'my login form posts twice when I press enter,\nand I cannot see why it does';
    expect(firstWordsOf('my login form posts twice when I press ente…', first)).toBe(true);
    expect(firstWordsOf('hi', 'hi')).toBe(true);
    expect(firstWordsOf('Login form', first)).toBe(false);
  });
  it('a long chat is shown by how it began and how it stands', () => {
    const words = script(Array.from({ length: 40 }, (_, n) => ({ who: n % 2 ? 'primnox' as const : 'person' as const, words: `line ${n} ${'x'.repeat(2000)}` })), 'Old name');
    expect(words).toContain('line 0 ');
    expect(words).toContain('line 39 ');
    expect(words).not.toContain('line 10 ');
    expect(words).toContain('Its name now: Old name');
    expect(words.length).toBeLessThan(5000);
  });
  it('is asked for again as the chat grows, and never over the person’s own', () => {
    expect([2, 3, 4, 5].map((n) => due('model', 1, n))).toEqual([false, false, true, true]);
    expect(due('model', 4, 9)).toBe(false);
    expect(due('words', 0, 40)).toBe(true);
    expect(due('words', 40, 41)).toBe(false);
    expect([1, 4, 10, 25, 60].some((n) => due('person', 0, n))).toBe(false);
  });
});

describe('a chat in Primnox Web', () => {
  const KEYED = { name: 'OpenRouter', base_url: 'https://openrouter.ai/api/v1', api_type: 'openai', model: 'm', api_key: 'k' };
  const call = async (b: WebBackend, method: string, path: string, body?: unknown) => b.handle(method, new URL(WEB_API + path), body);
  const title = async (b: WebBackend, id: string) => ((await call(b, 'GET', '/conversations')).json as any).conversations.find((c: any) => c.id === id).title as string;

  async function open(names: (asked: string) => string | null, settings?: Record<string, number>) {
    const asked: string[] = [];
    const router = {
      async *stream(req: { system: string; messages: { content: string }[] }) {
        if (req.system !== RULES) {
          yield { type: 'token', text: 'Here is what to do.' };
          yield { type: 'done', finishReason: 'stop' };
          return;
        }
        asked.push(req.messages[0]!.content);
        const name = names(req.messages[0]!.content);
        if (name === null) yield { type: 'error', code: 'rate_limit', message: '', retryable: true };
        else yield { type: 'token', text: name };
      },
    };
    const b = new WebBackend({ kv: memoryKV(), router: router as never, flushMs: 1, names: true });
    await call(b, 'POST', '/models', KEYED);
    if (settings) await call(b, 'PATCH', '/tunables', { tunables: settings });
    const id = ((await call(b, 'POST', '/conversations', {})).json as { id: string }).id;
    const say = async (text: string) => {
      const before = ((await call(b, 'GET', `/conversations/${id}/history`)).json as any).turns.length;
      await call(b, 'POST', `/conversations/${id}/turns`, { text });
      await vi.waitFor(async () => {
        const turns = ((await call(b, 'GET', `/conversations/${id}/history`)).json as any).turns;
        expect(turns.length).toBe(before + 1);
        expect(turns.every((t: any) => t.status === 'completed')).toBe(true);
      });
      await new Promise((r) => setTimeout(r, 10));
    };
    return { b, id, say, asked };
  }

  it('has its first words, and then a name', async () => {
    const { b, id, say, asked } = await open(() => 'Biryani for six');
    await say('how do i make biryani for 6 ppl');
    await vi.waitFor(async () => expect(await title(b, id)).toBe('Biryani for six'));
    await say('what raita goes with it');
    expect(asked).toHaveLength(1);
  });

  it('that began with a greeting isn’t asked about until there is something in it', async () => {
    const { b, id, say, asked } = await open(() => 'Biryani for six');
    await say('hi');
    expect(asked).toHaveLength(0);
    expect(await title(b, id)).toBe('hi');
    await say('how do i make biryani');
    await vi.waitFor(async () => expect(await title(b, id)).toBe('Biryani for six'));
  });

  it('keeps the name the person gave it', async () => {
    const { b, id, say, asked } = await open(() => 'Biryani for six');
    await say('hi');
    await call(b, 'PATCH', `/conversations/${id}`, { title: 'Sunday' });
    for (const t of ['how do i make biryani', 'and raita', 'and phirni']) await say(t);
    expect(asked).toHaveLength(0);
    expect(await title(b, id)).toBe('Sunday');
  });

  it('is looked at again at its fourth reply, with its name in front of the model', async () => {
    const { b, id, say, asked } = await open((a) => (a.includes('visa') ? 'Schengen visa' : 'Rain haiku'));
    for (const t of ['one haiku about rain', 'nice', 'now a visa for france']) await say(t);
    expect(asked).toHaveLength(1);
    await say('how much bank balance for the visa');
    await vi.waitFor(async () => expect(await title(b, id)).toBe('Schengen visa'));
    expect(asked[1]).toContain('Its name now: Rain haiku');
  });

  it('has another chance when the model didn’t answer', async () => {
    let down = true;
    const { b, id, say } = await open(() => (down ? null : 'Biryani for six'));
    await say('how do i make biryani');
    expect(await title(b, id)).toBe('how do i make biryani');
    down = false;
    await say('for six');
    await vi.waitFor(async () => expect(await title(b, id)).toBe('Biryani for six'));
  });

  it('switched off, nobody is asked, and Auto rename still works', async () => {
    const { b, id, say, asked } = await open(() => 'Biryani for six', { 'chat.smart_titles': 0 });
    await say('how do i make biryani');
    expect(asked).toHaveLength(0);
    await call(b, 'PATCH', `/conversations/${id}`, { title: 'asdf' });
    expect((await call(b, 'POST', `/conversations/${id}/name`)).json).toEqual({ id, title: 'Biryani for six' });
    expect(asked[0]).not.toContain('Its name now');
  });

  it('Auto rename says why not', async () => {
    const { b, id } = await open(() => null);
    expect((await call(b, 'POST', `/conversations/${id}/name`)).status).toBe(409);
    const secret = ((await call(b, 'POST', '/conversations', { incognito: true })).json as any).id;
    expect(JSON.stringify((await call(b, 'POST', `/conversations/${secret}/name`)).json)).toContain('incognito');
  });
});
