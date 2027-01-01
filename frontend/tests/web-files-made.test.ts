import { afterEach, describe, expect, it, vi } from 'vitest';
import type { StreamEvent } from '../../web/client/src/model';
import { WEB_API, WebBackend } from '../src/web/backend';
import { Files, madeKind, memoryBlobs } from '../src/web/files';
import { partsFor, safeName, type Job, type Made } from '../src/web/python';
import { FILES_PROMPT, ScriptStream, namedIn } from '../src/web/python/script';
import { httpMachineApi, onMachine, type MachineApi } from '../src/web/python/machine';
import { askWhere, hearAsking, nowAsking } from '../src/web/python/where';
import { memoryKV } from '../src/web/store';

/* Files a reply makes on Primnox Web: the script in it, what is run, what is kept, and what is said when it goes wrong. What runs it for real is
   tried in a browser (tests/python-box.mjs). */

const bytes = (s: string) => new TextEncoder().encode(s);
const KEYED = { name: 'OpenRouter', base_url: 'https://openrouter.ai/api/v1', api_type: 'openai', model: 'm', api_key: 'k' };

function chat(replies: string[], maker: (job: Job) => Promise<Made>, over: Record<string, unknown> = {}) {
  const asked: { system: string; messages: { role: string; content: string }[] }[] = [];
  const router = {
    async *stream(req: { system: string; messages: { role: string; content: string }[]; signal?: AbortSignal }): AsyncGenerator<StreamEvent> {
      asked.push({ system: req.system, messages: structuredClone(req.messages) });
      const text = replies[Math.min(asked.length, replies.length) - 1]!;
      for (let i = 0; i < text.length; i += 7) yield { type: 'token', text: text.slice(i, i + 7) } as StreamEvent;
      yield { type: 'done', finishReason: 'stop' } as StreamEvent;
    },
  };
  const jobs: Job[] = [];
  const b = new WebBackend({
    kv: memoryKV(), router: router as never, flushMs: 0, files: new Files(memoryBlobs(), () => dek),
    maker: async (j) => {
      jobs.push({ ...j, files: j.files.map((f) => ({ ...f })) });
      return maker(j);
    },
    ...over,
  } as never);
  const call = async (method: string, path: string, body?: unknown) => (await b.handle(method, new URL(WEB_API + path), body)).json as any;
  const events: { kind: string; payload: any }[] = [];
  const bus = (b as any).bus;
  const emit = bus.emit.bind(bus);
  bus.emit = (cid: string, tid: string, kind: string, payload: any) => (events.push({ kind, payload }), emit(cid, tid, kind, payload));
  return {
    asked, jobs, events, call, b,
    async start(incognito = false) {
      await call('POST', '/models', { ...KEYED, activate: true });
      return (await call('POST', '/conversations', { title: 'x', incognito })).id as string;
    },
    async say(cid: string, text: string, asset_ids?: string[]) {
      await call('POST', `/conversations/${cid}/turns`, { text, asset_ids });
      for (let i = 0; i < 400; i++) {
        const t = (await call('GET', `/conversations/${cid}/history`)).turns.at(-1);
        if (['completed', 'failed', 'cancelled'].includes(t.status)) return t;
        await new Promise((r) => setTimeout(r, 5));
      }
      throw new Error('never ended');
    },
  };
}
const dek = await crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
const ok = (...names: string[]): Made => ({ ok: true, why: '', out: '', leftOut: 0, files: names.map((name) => ({ name, data: bytes(name) })) });
const SCRIPT = "from primnox_docs import Report\nr = Report('water.pdf')\nr.save()";
const reply = (code = SCRIPT) => `Here is your PDF.\n\n<make-files>\n${code}\n</make-files>\nIt has one page.`;

describe('a reply that makes files', () => {
  it('shows its words and the files, and never the script', async () => {
    const c = chat([reply()], async () => ok('water.pdf'));
    const t = await c.say(await c.start(), 'A PDF about water');
    expect(t.status).toBe('completed');
    expect(t.assistant_message.text).toBe('Here is your PDF.\n\nIt has one page.');
    expect(t.assets).toEqual([{ id: expect.stringMatching(/^asset_/), name: 'water.pdf', kind: 'pdf', sent: false }]);
    expect(c.jobs).toHaveLength(1);
    expect(c.jobs[0]!.code).toBe(SCRIPT);
    expect(c.events.filter((e) => e.kind === 'token').map((e) => e.payload.text).join('')).not.toMatch(/make-files|primnox_docs/);
    expect(c.events.filter((e) => e.kind.startsWith('tool.') || e.kind === 'asset.ready').map((e) => [e.kind, e.payload.name, e.payload.status])).toEqual([
      ['tool.call', 'make_files', undefined], ['asset.ready', 'water.pdf', undefined], ['tool.result', 'make_files', 'success']]);
    const got = await c.b.handle('GET', new URL(`${WEB_API}/assets/${t.assets[0].id}/download`), undefined);
    expect(await got.raw!.text()).toBe('water.pdf');
    expect((await c.call('GET', '/assets')).assets?.[0] ?? (await c.call('GET', '/assets'))[0]).toMatchObject({ original_name: 'water.pdf', source: 'tool_output' });
  });

  it('is asked to mend its script once, and what it says then isn’t shown twice', async () => {
    let n = 0;
    const c = chat([reply('raise 1'), `Sorry! Fixed:\n${reply()}`], async () => (n++ ? ok('water.pdf') : { ok: false, why: 'The script ended with an error.', out: 'TypeError: exceptions must derive', files: [], leftOut: 0 }));
    const t = await c.say(await c.start(), 'A PDF');
    expect(t.assistant_message.text).toBe('Here is your PDF.\n\nIt has one page.');
    expect(t.assets).toHaveLength(1);
    const again = c.asked[1]!.messages.slice(-2);
    expect(again[0]!.content).toContain('<make-files>\nraise 1\n</make-files>');
    // One step for the person, which says it goes on and ends well.
    expect(c.events.filter((e) => e.kind.startsWith('tool.')).map((e) => [e.kind, e.payload.step ?? e.payload.status])).toEqual([['tool.call', undefined], ['tool.step', 'Trying once more'], ['tool.result', 'success']]);
    expect(again[1]!.content).toMatch(/No file was made\. The script ended with an error\. It printed:\nTypeError/);
  });

  it.each([
    ['twice', [reply('raise 1')], { ok: false, why: 'The script ended with an error.', out: '', files: [], leftOut: 0 }, /The file couldn’t be made\. The script ended with an error\./, 2],
    ['and saves nothing', [reply('print(1)')], { ok: true, why: '', out: '1', files: [], leftOut: 0 }, /it saved nothing/, 2],
    ['and then writes none', [reply('raise 1'), 'I can’t do that here.'], { ok: false, why: 'The script ended with an error.', out: '', files: [], leftOut: 0 }, /couldn’t be made/, 1],
  ])('says so when it goes wrong %s', async (_n, replies, result, said, runs) => {
    const c = chat(replies, async () => result as Made);
    const t = await c.say(await c.start(), 'A PDF');
    expect(t.status).toBe('completed');
    expect(t.assistant_message.text).toMatch(said);
    expect(t.assets ?? []).toEqual([]);
    expect(c.jobs).toHaveLength(runs);
    expect(c.events.filter((e) => e.kind === 'tool.result').map((e) => e.payload.status)).toEqual(['error']);
  });

  it('that stops in the middle of its script runs none of it, and is asked for a shorter one', async () => {
    const c = chat(['Here:\n<make-files>\nfrom docx import', reply()], async () => ok('water.pdf'));
    const t = await c.say(await c.start(), 'A PDF');
    expect(c.jobs).toHaveLength(1);
    expect(c.asked[1]!.messages.at(-1)!.content).toMatch(/write a shorter one/);
    expect(t.assets).toHaveLength(1);
  });

  it('says a browser that can’t run Python in words', async () => {
    const quiet = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
    const c = chat([reply()], async () => Promise.reject(new Error('WebAssembly.Module blew up at 0x1f')));
    const t = await c.say(await c.start(), 'A PDF');
    expect(t.assistant_message.text).toMatch(/this browser didn’t start the part that makes it/);
    expect(t.assistant_message.text).not.toMatch(/WebAssembly|0x/);
    expect(c.asked).toHaveLength(1);
    quiet.mockRestore();
  });

  it('gets the files it names, and no others of the chat', async () => {
    const c = chat([reply("import pandas as pd\nt = pd.read_csv('sales.csv')\nt.to_excel('sales.xlsx')")], async () => ok('sales.xlsx'));
    const cid = await c.start();
    const add = async (name: string, text: string) => {
      const f = new FormData();
      f.set('file', new File([text], name, { type: 'text/csv' }));
      f.set('conversation_id', cid);
      return (await c.call('POST', '/assets', f)).id as string;
    };
    const ids = [await add('sales.csv', 'a,b\n1,2\n'), await add('salaries.csv', 'secret\n')];
    await c.say(cid, 'to excel', ids);
    expect(c.jobs[0]!.files.map((f) => [f.name, new TextDecoder().decode(f.data)])).toEqual([['sales.csv', 'a,b\n1,2\n']]);
  });

  it('can be changed: the model sees the script it wrote, and the file it made', async () => {
    const c = chat([reply(), reply("Report('water.pdf', theme='ocean')")], async () => ok('water.pdf'));
    const cid = await c.start();
    await c.say(cid, 'A PDF');
    await c.say(cid, 'Make it blue');
    const seen = c.asked[1]!.messages.map((m) => m.content).join('\n');
    expect(seen).toContain(`<make-files>\n${SCRIPT}\n</make-files>`);
    expect(seen).toContain('[The file water.pdf was made in answer to this.');
    expect(c.jobs[1]!.files.map((f) => f.name)).toEqual(['water.pdf']);
  });

  it('isn’t offered in an incognito chat, or where files can’t be kept', async () => {
    const c = chat(['Hi'], async () => ok());
    await c.say(await c.start(true), 'A PDF');
    expect(c.asked[0]!.system).not.toContain('make-files');
    const d = chat(['Hi'], async () => ok(), { files: undefined });
    await d.say(await d.start(), 'A PDF');
    expect(d.asked[0]!.system).not.toContain('make-files');
    const e = chat(['Hi'], async () => ok());
    await e.say(await e.start(), 'A PDF');
    expect(e.asked[0]!.system).toContain(FILES_PROMPT);
  });
});

describe('a document of the web saved as Word or slides', () => {
  it('goes through the desktop’s own code, and says when it can’t', async () => {
    let fails = false;
    const c = chat(['Hi'], async () => (fails ? Promise.reject(new Error('no')) : { ...ok(), files: [{ name: 'made', data: bytes('PK') }] }));
    const cid = await c.start();
    const a = await c.call('POST', `/conversations/${cid}/artifacts`, { title: 'Plan', kind: 'markdown', content: '# Plan' });
    const get = (f: string) => c.b.handle('GET', new URL(`${WEB_API}/artifacts/${a.id}/export?format=${f}`), undefined);
    expect(await (await get('pptx')).raw!.text()).toBe('PK');
    expect(Object.keys(c.jobs[0]!.modules!)).toContain('primnox2/artifacts/export.py');
    expect(JSON.parse(new TextDecoder().decode(c.jobs[0]!.files[0]!.data))).toEqual({ title: 'Plan', content: '# Plan', format: 'pptx' });
    fails = true;
    const quiet = vi.spyOn(console, 'warn').mockImplementation(() => undefined);
    expect(await get('docx')).toMatchObject({ status: 503, json: { detail: expect.stringMatching(/couldn’t make the Word file/) } });
    quiet.mockRestore();
  });
});

describe('the script in a reply', () => {
  const split = (text: string, size: number) => {
    const s = new ScriptStream();
    let shown = '';
    for (let i = 0; i < text.length; i += size) shown += s.push(text.slice(i, i + size));
    return { shown: shown + s.end(), scripts: s.scripts, cut: s.cut };
  };
  it.each([1, 2, 3, 5, 11, 1000])('is taken out whatever pieces it comes in (%i)', (size) => {
    expect(split('A\n<make-files>\n```python\nx = "<b>"\n```\n</make-files>\nB <make', size)).toEqual({ shown: 'A\nB <make', scripts: ['x = "<b>"'], cut: false });
    expect(split('A <Make-Files>x', size)).toEqual({ shown: 'A ', scripts: [], cut: true });
    expect(split('a < b and <make-file> no', size)).toEqual({ shown: 'a < b and <make-file> no', scripts: [], cut: false });
  });
  it.each([1, 2, 3, 5, 11, 1000])('is found in DeepSeek’s own notation too (%i)', (size) => {
    const call = '<｜DSML｜ invoke name="make-files">\n<｜DSML｜ parameter name="script" string="true">x = 1 <2\nprint("</p>")\n</｜DSML｜ parameter>\n</｜DSML｜ invoke>';
    const want = { shown: 'Here:\nDone.', scripts: ['x = 1 <2\nprint("</p>")'], cut: false };
    expect(split(`Here:\n${call}\nDone.`, size)).toEqual(want);
    expect(split(`Here:\n<｜DSML｜ function_calls>\n${call}\n</｜DSML｜ function_calls>\nDone.`, size)).toEqual(want);
    expect(split(`Here:\n<|DSML|calls>${call.replace(/｜/g, '|').replace('make-files', 'make_files')}</|DSML|calls>\nDone.`, size)).toEqual(want);
    // The end of the call never came, but the end of the script did.
    expect(split(`Here:\n${call.slice(0, call.lastIndexOf('<'))}`, size)).toEqual({ ...want, shown: 'Here:\n' });
    expect(split(`Here:\n${call.slice(0, 90)}`, size)).toEqual({ shown: 'Here:\n', scripts: [], cut: true });
    // Begun in one way and ended in the other.
    expect(split('A\n<make-files>\nx = 1\n</｜DSML｜ parameter>\n</｜DSML｜ invoke>\nB', size)).toEqual({ shown: 'A\nB', scripts: ['x = 1'], cut: false });
    // Words that only look like it stay as they are.
    expect(split('f <| g, a <| D and 2 <｜ x', size)).toEqual({ shown: 'f <| g, a <| D and 2 <｜ x', scripts: [], cut: false });
  });
  it('is given files by their names, once each, and all of them when it looks around', () => {
    const files = [{ name: 'a.csv', n: 2 }, { name: 'a.csv', n: 1 }, { name: 'b?.csv', n: 3 }];
    expect(namedIn("open('a.csv')", files, safeName)).toEqual([files[0]]);
    expect(namedIn("open('b.csv')", files, safeName)).toEqual([files[2]]);
    expect(namedIn("glob.glob('*.csv')", files, safeName)).toEqual([files[0], files[2]]);
  });
});

describe('what is fetched for a script', () => {
  const of = (code: string, words = '') => [...new Set(partsFor(code, words).map((p) => p.of))].filter((x) => x !== 'engine').sort();
  it('is what it imports, and no more', () => {
    expect(of('print(1)')).toEqual([]);
    expect(of("from primnox_docs import Doc\nDoc('a.docx')")).toEqual(['lxml', 'python-docx', 'typing-extensions']);
    expect(of("from primnox_docs import Report\nReport('a.pdf').text('₹5')")).toEqual(['charset-normalizer', 'font:other', 'pillow', 'reportlab', 'uharfbuzz']);
    expect(of("from primnox_docs import Report\nReport('a.pdf').text('पानी')")).toContain('font:Devanagari');
    expect(of("from primnox_docs import Report\nReport('a.pdf')", 'నీరు')).toContain('font:Telugu');
    expect(of('  import os, pandas as pd')).toContain('pandas');
    expect(of('from matplotlib import pyplot as plt')).toContain('matplotlib');
  });
  it('has a kind by its name', () => {
    expect(['a.pdf', 'a.docx', 'a.png', 'a.csv', 'a.zip', 'a.xyz'].map((n) => madeKind(n).kind)).toEqual(['pdf', 'docx', 'image', 'text', 'other', 'other']);
  });
  it('and its name is only a name', () => {
    expect(['../../x.pdf', 'a\u0000b.txt', '  ', '..', 'प्रगति.csv'].map(safeName)).toEqual(['x.pdf', 'ab.txt', 'file', 'file', 'प्रगति.csv']);
  });
});

describe('on Primnox’s computer', () => {
  const b64 = (t: string) => btoa(t);
  const answer = (over: object = {}) => ({ ok: true, why: '', out: '', files: [{ name: 'water.pdf', data: b64('from Lambda') }], left_out: 0, too_large: false, ...over });
  const slips: string[] = [];
  const chats: string[] = [];
  const machine = (on = true): MachineApi => ({ on: async () => on, slip: async (sha256, chat) => (slips.push(sha256), chats.push(chat), { url: 'https://lambda.test/x', headers: { authorization: 'AWS4 x', 'x-amz-tenant-id': 't' } }) });
  const lambda = (reply: () => Response | Promise<Response>) => {
    const sent: { url: string; init: RequestInit }[] = [];
    const real = globalThis.fetch;
    vi.stubGlobal('fetch', async (url: string, init: RequestInit) => (String(url).startsWith('https://lambda.test') ? (sent.push({ url: String(url), init }), reply()) : real(url, init)));
    return sent;
  };
  const quiet = () => vi.spyOn(console, 'warn').mockImplementation(() => undefined);
  const text = async (c: ReturnType<typeof chat>, t: any) => (await c.b.handle('GET', new URL(`${WEB_API}/assets/${t.assets[0].id}/download`), undefined)).raw!.text();
  afterEach(() => vi.unstubAllGlobals());

  it('asks once before anything goes there, keeps the answer, and sends exactly what was signed', async () => {
    const sent = lambda(() => Response.json(answer()));
    const c = chat([reply()], async () => ok('browser.pdf'), { machine: machine() });
    let asked = 0;
    const stop = hearAsking(() => {
      if (!nowAsking()) return;
      asked++;
      expect(sent).toHaveLength(0);
      nowAsking()!.answer('primnox');
    });
    const cid = await c.start();
    const t = await c.say(cid, 'A PDF');
    expect(await text(c, t)).toBe('from Lambda');
    await c.say(cid, 'Another');
    stop();
    expect([asked, sent.length, c.jobs.length]).toEqual([1, 2, 0]);
    expect(sent[0]!.init.headers).toEqual({ authorization: 'AWS4 x', 'x-amz-tenant-id': 't' });
    const print = [...new Uint8Array(await crypto.subtle.digest('SHA-256', sent[0]!.init.body as unknown as BufferSource))].map((x) => x.toString(16).padStart(2, '0')).join('');
    expect(slips.at(-2)).toBe(print);
    expect(JSON.parse(new TextDecoder().decode(sent[0]!.init.body as unknown as Uint8Array))).toEqual({ code: SCRIPT, files: [] });
    expect(await c.call('GET', '/web/files/where')).toEqual({ on: true, where: 'primnox' });
    // Each chat has a machine of its own, and keeps it.
    const other = (await c.call('POST', '/conversations', { title: 'y' })).id as string;
    await c.say(other, 'A PDF');
    expect(chats.slice(-3)).toEqual([cid, cid, other]);
  });

  it('sends nothing for somebody who chose the browser, or who nobody asked', async () => {
    const sent = lambda(() => Response.json(answer()));
    const c = chat([reply()], async () => ok('water.pdf'), { machine: machine() });
    const cid = await c.start();
    await c.say(cid, 'A PDF');                                     // no dialog there to ask
    expect(await c.call('GET', '/web/files/where')).toEqual({ on: true, where: null });
    await c.call('PUT', '/web/files/where', { where: 'browser' });
    await c.say(cid, 'A PDF');
    expect([sent.length, c.jobs.length]).toEqual([0, 2]);
  });

  it.each([
    ['Lambda is full', () => new Response('{}', { status: 429 })],
    ['it broke there', () => Response.json({ errorMessage: 'x' }, { headers: { 'x-amz-function-error': 'Unhandled' } })],
    ['the line is down', () => Promise.reject(new TypeError('Failed to fetch'))],
    ['the files are too large for it', () => Response.json(answer({ ok: false, files: [], too_large: true }))],
    ['it answers nonsense', () => new Response('<html>')],
  ])('the browser makes them when %s', async (_n, r) => {
    const warned = quiet();
    lambda(r as () => Response);
    const c = chat([reply()], async () => ok('water.pdf'), { machine: machine() });
    const cid = await c.start();
    await c.call('PUT', '/web/files/where', { where: 'primnox' });
    const t = await c.say(cid, 'A PDF');
    expect(await text(c, t)).toBe('water.pdf');
    expect(c.jobs).toHaveLength(1);
    warned.mockRestore();
  });

  it('an error in the script is the script’s: it is written again, and not run in the browser too', async () => {
    let n = 0;
    lambda(() => Response.json(n++ ? answer() : answer({ ok: false, why: 'The script ended with an error.', out: 'NameError: x', files: [] })));
    const c = chat([reply('raise 1'), reply()], async () => ok('browser.pdf'), { machine: machine() });
    const cid = await c.start();
    await c.call('PUT', '/web/files/where', { where: 'primnox' });
    const t = await c.say(cid, 'A PDF');
    expect([await text(c, t), c.jobs.length]).toEqual(['from Lambda', 0]);
    expect(c.asked[1]!.messages.at(-1)!.content).toContain('NameError: x');
  });

  it('isn’t asked for what Lambda can’t take, and stops when the person does', async () => {
    const api = machine();
    const before = slips.length;
    expect(await onMachine({ code: 'x', files: [{ name: 'a', data: new Uint8Array(4_500_000) }] }, 'c', api, safeName)).toBeNull();
    expect(slips.length).toBe(before);
    const a = new AbortController();
    const going = onMachine({ code: 'x', files: [], signal: a.signal }, 'c', api, safeName, ((_u: string, i: RequestInit) => new Promise((_d, no) => i.signal!.addEventListener('abort', () => no(new Error('x'))))) as typeof fetch);
    await new Promise((d) => setTimeout(d, 30));
    a.abort();
    await expect(going).rejects.toMatchObject({ name: 'AbortError' });
    // Stopped before it went: then it doesn't go.
    const gone = vi.fn();
    await expect(onMachine({ code: 'x', files: [], signal: a.signal }, 'c', api, safeName, gone as unknown as typeof fetch)).rejects.toMatchObject({ name: 'AbortError' });
    expect(gone).not.toHaveBeenCalled();
  });

  it('whether there is one is asked now and then, and no answer means no', async () => {
    let n = 0;
    const api = httpMachineApi('https://s', async () => 't', (async () => (n++, Response.json({ on: true }))) as typeof fetch);
    expect([await api.on(), await api.on(), n]).toEqual([true, true, 1]);
    expect(await httpMachineApi('https://s', async () => 't', (async () => new Response('', { status: 404 })) as typeof fetch).on()).toBe(false);
  });

  it('two replies at once are one question, and a stopped one leaves it to the other', async () => {
    let shows = 0;
    const stop = hearAsking(() => void (nowAsking() && shows++));
    const a = new AbortController();
    const one = askWhere(a.signal);
    const two = askWhere();
    a.abort();
    expect(await one).toBeNull();
    expect(nowAsking()).not.toBeNull();
    nowAsking()!.answer('browser');
    expect([await two, nowAsking(), shows]).toEqual(['browser', null, 1]);
    stop();
  });
});
