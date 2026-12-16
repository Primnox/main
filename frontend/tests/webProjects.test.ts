import { describe, expect, it } from 'vitest';
import { WEB_API, WebBackend } from '../src/web/backend';
import { memoryKV } from '../src/web/store';

async function start(kv = memoryKV()) {
  const systems: string[] = [];
  const router = {
    async *stream(req: { system: string }) {
      systems.push(req.system);
      yield { type: 'token', text: 'ok' };
      yield { type: 'done', finishReason: 'stop' };
    },
  };
  const b = new WebBackend({ kv, router: router as never, flushMs: 1 });
  const call = async (method: string, path: string, body?: unknown) => (await b.handle(method, new URL(WEB_API + path), body)) as { status: number; json: any };
  await call('POST', '/models', { name: 'P', base_url: 'https://api.openai.com/v1', api_type: 'openai', model: 'm', api_key: 'k' });
  const chat = async (body: object = {}) => (await call('POST', '/conversations', body)).json.id as string;
  const ask = async (cid: string, text: string) => {
    await call('POST', `/conversations/${cid}/turns`, { text });
    for (let i = 0; i < 200; i++) {
      const { turns } = (await call('GET', `/conversations/${cid}/history`)).json;
      if (turns.every((t: any) => t.status === 'completed')) return turns;
      await new Promise((r) => setTimeout(r, 5));
    }
    throw new Error('never finished');
  };
  const list = async () => (await call('GET', '/conversations')).json as { conversations: any[]; folders: any[] };
  return { b, call, chat, ask, list, systems };
}

describe('projects on the web', () => {
  it('makes one, files a chat in it, and gives its chats its instructions', async () => {
    const t = await start();
    const f = (await t.call('POST', '/folders', { name: '  Exam prep ' })).json;
    expect(f.name).toBe('Exam prep');
    await t.call('PATCH', `/folders/${f.id}`, { instructions: 'Explain with short examples.' });
    const inside = await t.chat();
    await t.call('PATCH', `/conversations/${inside}`, { folder_id: f.id });
    await t.ask(inside, 'hi');
    await t.ask(await t.chat(), 'hi');
    expect(t.systems[0]).toContain('Explain with short examples.');
    expect(t.systems[1]).not.toContain('Explain with short examples.');
    expect((await t.list()).folders).toMatchObject([{ name: 'Exam prep', conversation_count: 1, instructions: 'Explain with short examples.' }]);
  });

  it('keeps them after a reload', async () => {
    const kv = memoryKV();
    const t = await start(kv);
    await t.call('POST', '/folders', { name: 'Trip' });
    expect((await (await start(kv)).list()).folders.map((f) => f.name)).toEqual(['Trip']);
  });

  it('deletes a project without its chats, and never loses one to a project that is gone', async () => {
    const t = await start();
    const f = (await t.call('POST', '/folders', { name: 'Old' })).json;
    const cid = await t.chat();
    await t.call('PATCH', `/conversations/${cid}`, { folder_id: f.id });
    // Deleted on another device: only the list of projects has changed here so far.
    t.b.store.settings['web.folders'] = [];
    expect((await t.list()).conversations.find((c) => c.id === cid).folder_id).toBeNull();
    const g = (await t.call('POST', '/folders', { name: 'New' })).json;
    await t.call('PATCH', `/conversations/${cid}`, { folder_id: g.id });
    expect((await t.call('DELETE', `/folders/${g.id}`)).status).toBe(200);
    const after = await t.list();
    expect(after.folders).toEqual([]);
    expect(after.conversations.find((c) => c.id === cid).folder_id).toBeNull();
  });

  it('refuses in sentences', async () => {
    const t = await start();
    const bad = await t.call('POST', '/folders', { name: ' ' });
    expect(bad.status).toBe(400);
    const gone = await t.call('PATCH', '/folders/folder_nope', { name: 'x' });
    expect(gone.status).toBe(404);
    expect(gone.json.detail).not.toContain('folder_nope');
    const f = (await t.call('POST', '/folders', { name: 'P' })).json;
    expect((await t.call('PATCH', `/folders/${f.id}`, { instructions: 'x'.repeat(8001) })).status).toBe(400);
    const hidden = await t.chat({ incognito: true });
    expect((await t.call('PATCH', `/conversations/${hidden}`, { folder_id: f.id })).status).toBe(400);
  });

  it('says so, and keeps what was there, when saving fails', async () => {
    const t = await start();
    await t.call('POST', '/folders', { name: 'Kept' });
    t.b.store.saveSettings = () => Promise.reject(new Error('offline'));
    const r = await t.call('POST', '/folders', { name: 'Lost' });
    expect(r.status).toBe(503);
    expect((await t.list()).folders.map((f) => f.name)).toEqual(['Kept']);
  });
});
