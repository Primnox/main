/* Artifacts on the web (src/web/artifacts.ts, backend.ts): the reply is
 * converted as it streams, then the desktop's panel routes read the result. */
import { describe, expect, it } from 'vitest';
import type { StreamEvent } from '../../web/client/src/model';
import { WEB_API, WebBackend } from '../src/web/backend';
import { memoryKV } from '../src/web/store';
import { ArtifactStream, fit, kindOf, MAX_RECORD_BYTES, bytesOf, type ArtifactRec } from '../src/web/artifacts';

const call = (b: WebBackend, method: string, path: string, body?: unknown) => b.handle(method, new URL(WEB_API + path), body);

/** Feeds the text in uneven pieces, as a model streams it. */
function feed(text: string, size = 3) {
  const closed: any[] = [];
  const opened: any[] = [];
  const s = new ArtifactStream({ open: (a) => opened.push(a), close: (b) => closed.push(b) });
  let shown = '';
  for (let i = 0; i < text.length; i += size) shown += s.push(text.slice(i, i + size));
  shown += s.end();
  return { shown, closed, opened };
}

describe('reading artifacts out of a reply', () => {
  it('takes the tagged part out, whatever the chunk sizes', () => {
    const reply = 'Here you go.\n<artifact title="Clock" kind="html">\n<p>12:00</p>\n</artifact>\nIt shows the time.';
    for (const size of [1, 2, 5, 7, 1000]) {
      const { shown, closed, opened } = feed(reply, size);
      expect(shown).toBe('Here you go.\nIt shows the time.');
      expect(opened).toEqual([{ title: 'Clock', kind: 'html' }]);
      expect(closed).toEqual([{ attrs: { title: 'Clock', kind: 'html' }, content: '<p>12:00</p>', closed: true }]);
    }
  });

  it('leaves text that only looks like a tag, and code fences around the content', () => {
    expect(feed('a < b and <art is fine').shown).toBe('a < b and <art is fine');
    const { closed } = feed('<artifact title="x" kind="code" language="python">\n```python\nprint(1)\n```\n</artifact>');
    expect(closed[0].content).toBe('print(1)');
    expect(closed[0].attrs.language).toBe('python');
  });

  it('a reply cut off inside an artifact still keeps it, marked unfinished', () => {
    const { shown, closed } = feed('Sure:\n<artifact title="Doc" kind="markdown">\n# Title\nHalf');
    expect(shown).toBe('Sure:\n');
    expect(closed[0]).toMatchObject({ content: '# Title\nHalf', closed: false });
  });

  it('two artifacts in one reply', () => {
    const { closed } = feed('<artifact title="A" kind="svg"><svg/></artifact> and <artifact title="B" kind="mermaid">graph TD; a-->b</artifact>');
    expect(closed.map((b) => b.attrs.title)).toEqual(['A', 'B']);
  });

  it('a missing or odd kind is worked out from the content', () => {
    expect(kindOf({}, '<svg viewBox="0 0 1 1"></svg>')).toBe('svg');
    expect(kindOf({}, '<!DOCTYPE html><html></html>')).toBe('html');
    expect(kindOf({}, 'flowchart LR\n a --> b')).toBe('mermaid');
    expect(kindOf({ kind: 'react' }, 'x')).toBe('html');
    expect(kindOf({ language: 'rust' }, 'fn main() {}')).toBe('code');
    expect(kindOf({}, '# Notes')).toBe('markdown');
  });

  it('a long history drops its oldest versions to fit one record, never the current one', () => {
    const big = 'x'.repeat(150_000);
    const a: ArtifactRec = {
      id: 'art_1', conversation_id: 'conv_1', title: 't', kind: 'markdown', language: null, created_at: 1, updated_at: 1,
      versions: [1, 2, 3, 4].map((v) => ({ version: v, content: big + v, summary: null, turn_id: null, created_at: v })),
    };
    const f = fit(a);
    expect(bytesOf(JSON.stringify(f))).toBeLessThanOrEqual(MAX_RECORD_BYTES);
    expect(f.versions.map((v) => v.version)).toEqual([3, 4]);
  });
});

/** A model that answers with these replies, in order, and remembers the system prompt. */
function model(replies: string[]) {
  const systems: string[] = [];
  return {
    systems,
    async *stream(req: { system?: string }) {
      systems.push(req.system ?? '');
      const r = replies.shift() ?? 'ok';
      for (let i = 0; i < r.length; i += 4) yield { type: 'token', text: r.slice(i, i + 4) } as StreamEvent;
      yield { type: 'done', finishReason: 'stop' } as StreamEvent;
    },
  };
}

async function chat(replies: string[], incognito = false) {
  const m = model(replies);
  const b = new WebBackend({ kv: memoryKV(), router: m as never, flushMs: 1 });
  const events: any[] = [];
  b.bus.subscribe?.((e: any) => events.push(e));
  await call(b, 'POST', '/models', { name: 'Mine', base_url: 'https://openrouter.ai/api/v1', api_type: 'openai', model: 'x/y', api_key: 'k' });
  const cid = ((await call(b, 'POST', '/conversations', { title: 'New Chat', incognito })).json as any).id;
  return { b, m, cid, events };
}

async function ask(b: WebBackend, cid: string, text: string) {
  await call(b, 'POST', `/conversations/${cid}/turns`, { text });
  for (let i = 0; i < 300; i++) {
    const turns = ((await call(b, 'GET', `/conversations/${cid}/history`)).json as any).turns;
    const last = turns[turns.length - 1];
    if (last && ['completed', 'failed', 'cancelled'].includes(last.status)) return last;
    await new Promise((r) => setTimeout(r, 5));
  }
  throw new Error('no answer');
}

describe('an artifact in a reply', () => {
  it('is made, carded on the turn, and listed; the reply keeps only its words', async () => {
    const { b, m, cid } = await chat(['I made a counter.\n<artifact title="Counter" kind="html">\n<button>+1</button>\n</artifact>']);
    const turn = await ask(b, cid, 'make me a counter page');
    expect(m.systems[0]).toContain('<artifact title=');
    expect(turn.assistant_message.text).toBe('I made a counter.\n');
    expect(turn.artifacts).toHaveLength(1);
    expect(turn.artifacts[0]).toMatchObject({ title: 'Counter', kind: 'html', version: 1 });
    const id = turn.artifacts[0].id;
    const full = (await call(b, 'GET', `/artifacts/${id}`)).json as any;
    expect(full).toMatchObject({ title: 'Counter', kind: 'html', version: 1, content: '<button>+1</button>', conversation_id: cid });
    const list = (await call(b, 'GET', `/artifacts?conversation_id=${cid}`)).json as any;
    expect(list.artifacts.map((a: any) => a.id)).toEqual([id]);
  });

  it('the next reply sees it, and rewriting it by id makes version 2', async () => {
    const { b, m, cid } = await chat(['<artifact title="Note" kind="markdown">\n# One\n</artifact>', '']);
    const first = await ask(b, cid, 'write a note');
    const id = first.artifacts[0].id;
    // The second reply is written now that the id is known.
    (m as any).stream = (async function* (this: any, req: { system?: string }) {
      m.systems.push(req.system ?? '');
      yield { type: 'token', text: `Done.\n<artifact id="${id}" summary="second heading">\n# One\n# Two\n</artifact>` } as StreamEvent;
      yield { type: 'done', finishReason: 'stop' } as StreamEvent;
    }).bind(m);
    const second = await ask(b, cid, 'add a second heading');
    expect(m.systems[1]).toContain(`<artifact id="${id}"`);
    expect(m.systems[1]).toContain('# One');
    expect(second.artifacts[0]).toMatchObject({ id, version: 2 });
    const full = (await call(b, 'GET', `/artifacts/${id}`)).json as any;
    expect(full.content).toBe('# One\n# Two');
    expect(full.versions.map((v: any) => [v.version, v.summary])).toEqual([[1, null], [2, 'second heading']]);
  });

  it('the panel: rename, edit, restore, duplicate, saved page data, delete', async () => {
    const { b, cid } = await chat(['<artifact title="Page" kind="html">v1</artifact>']);
    const id = (await ask(b, cid, 'page')).artifacts[0].id;
    expect(((await call(b, 'PATCH', `/artifacts/${id}`, { title: 'Home' })).json as any).title).toBe('Home');
    expect((await call(b, 'PUT', `/artifacts/${id}/content`, { content: 'v2' })).json).toEqual({ version: 2, unchanged: false });
    expect((await call(b, 'PUT', `/artifacts/${id}/content`, { content: 'v2' })).json).toEqual({ version: 2, unchanged: true });
    expect((await call(b, 'POST', `/artifacts/${id}/restore`, { version: 1 })).json).toEqual({ id, version: 3 });
    expect(((await call(b, 'GET', `/artifacts/${id}`)).json as any).content).toBe('v1');
    expect(((await call(b, 'GET', `/artifacts/${id}?version=2`)).json as any).content).toBe('v2');
    const copy = (await call(b, 'POST', `/artifacts/${id}/duplicate`)).json as any;
    expect(copy).toMatchObject({ title: 'Home (copy)', current_version: 1 });
    await call(b, 'PUT', `/artifacts/${id}/data`, { data: { todos: '[1,2]' } });
    expect((await call(b, 'GET', `/artifacts/${id}/data`)).json).toEqual({ data: { todos: '[1,2]' } });
    expect((await call(b, 'GET', `/artifacts/${id}/export?format=docx`)).status).toBe(400);
    await call(b, 'DELETE', `/artifacts/${id}`);
    expect((await call(b, 'GET', `/artifacts/${id}`)).status).toBe(404);
  });

  it('a small change sends only the change; one that does not fit is asked for again, whole, once', async () => {
    const { b, m, cid } = await chat(['<artifact title="Page" kind="html">\n<h1>Hi</h1>\n<button>Go</button>\n</artifact>']);
    const id = (await ask(b, cid, 'page')).artifacts[0].id;
    const now = async () => ((await call(b, 'GET', `/artifacts/${id}`)).json as any);
    const says = (...replies: string[]) => {
      let i = 0;
      m.stream = async function* () {
        yield { type: 'token', text: replies[i++] ?? 'extra' } as StreamEvent;
        yield { type: 'done', finishReason: 'stop' } as StreamEvent;
      } as never;
      return () => i;
    };
    const edit = (from: string, to: string) => `Done.\n<artifact id="${id}" summary="green">\n<edit>\n<old>${from}</old>\n<new>${to}</new>\n</edit>\n</artifact>`;
    let calls = says(edit('<button>Go</button>', '<button class="g">Go</button>'));
    expect((await ask(b, cid, 'green')).artifacts[0]).toMatchObject({ id, version: 2 });
    expect(await now()).toMatchObject({ content: '<h1>Hi</h1>\n<button class="g">Go</button>', summary: 'green' });
    expect(calls()).toBe(1);
    calls = says(edit('<button>Gone</button>', 'x'), `<artifact id="${id}" summary="whole">\n<h1>New</h1>\n</artifact>`);
    await ask(b, cid, 'again');
    expect(calls()).toBe(2);
    expect(await now()).toMatchObject({ version: 3, content: '<h1>New</h1>' });
    calls = says(edit('nope', 'x'), edit('nope', 'y'), 'never');
    const t = await ask(b, cid, 'and again');
    expect(calls()).toBe(2);
    expect(t.assistant_message.text).toContain('didn\u2019t fit');
    expect((await now()).version).toBe(3);
  });

  it('deleting the chat deletes its artifacts', async () => {
    const { b, cid } = await chat(['<artifact title="A" kind="markdown">a</artifact>']);
    const id = (await ask(b, cid, 'a')).artifacts[0].id;
    await call(b, 'DELETE', `/conversations/${cid}`);
    expect((await call(b, 'GET', `/artifacts/${id}`)).status).toBe(404);
  });

  it('an incognito chat is not told about artifacts and keeps none', async () => {
    const { b, m, cid } = await chat(['<artifact title="A" kind="markdown">a</artifact>'], true);
    const turn = await ask(b, cid, 'a');
    expect(m.systems[0]).not.toContain('<artifact');
    expect(turn.artifacts ?? []).toHaveLength(0);
    expect(((await call(b, 'GET', '/artifacts')).json as any).artifacts).toHaveLength(0);
  });
});

describe('a whole page in a code block, without the tags', () => {
  const page = `<!DOCTYPE html>\n<html><head><title>Tip splitter</title></head><body>${'<p>row</p>\n'.repeat(90)}</body></html>`;
  /** The reply pushed in pieces of `n` characters. */
  const read = (reply: string, n: number) => {
    const s = new ArtifactStream();
    let shown = '';
    for (let i = 0; i < reply.length; i += n) shown += s.push(reply.slice(i, i + n));
    return { shown: shown + s.end(), blocks: s.blocks };
  };
  it.each([1, 2, 3, 7, 50, 100_000])('becomes an artifact named by its title, in pieces of %i', (n) => {
    const r = read(`Sure!\n\n\`\`\`html\n${page}\n\`\`\`\n\nEnjoy.`, n);
    expect(r.blocks).toEqual([{ attrs: { kind: 'html', title: 'Tip splitter' }, content: page, closed: true }]);
    expect(r.shown.replace(/\s+/g, ' ')).toBe('Sure! Enjoy.');
  });
  it.each([1, 2, 3, 7, 50, 100_000])('short examples and other code are shown exactly as written, in pieces of %i', (n) => {
    for (const reply of [
      'So:\n\n```html\n<!doctype html><html><body>Hi</body></html>\n```\n\nThat is all.',
      '```python\nprint("<html>")\n```\n\nand `x` and ```js\nlet a = `b`;\n```',
      'Use ```` ``` ```` for a fence.\n\n```',
      '```html\n<div>part of a page</div>\n```',
      '```html\n<!doctype html><html>unfinished',
    ]) {
      const r = read(reply, n);
      expect(r.shown).toBe(reply);
      expect(r.blocks).toEqual([]);
    }
  });
  it('cut off half-way: kept, and marked unfinished', () => {
    const r = read(`\`\`\`html\n${page.slice(0, 900)}`, 20);
    expect(r.blocks).toMatchObject([{ closed: false, attrs: { kind: 'html' } }]);
  });
});
