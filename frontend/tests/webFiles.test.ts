import { describe, expect, it } from 'vitest';
import type { StreamEvent } from '../../web/client/src/model';
import { WEB_API, WebBackend } from '../src/web/backend';
import { Files, kindOf, memoryBlobs, openFile, r2Blobs, sealFile, supabaseBlobs } from '../src/web/files';
import { memoryKV } from '../src/web/store';

const KEYED = { name: 'OpenRouter', base_url: 'https://openrouter.ai/api/v1', api_type: 'openai', model: 'm', api_key: 'k' };
const call = (b: WebBackend, method: string, path: string, body?: unknown) => b.handle(method, new URL(WEB_API + path), body);
const dekP = crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);

function router() {
  const seen: { messages: { role: string; content: string; attachments?: unknown[] }[] }[] = [];
  const events: StreamEvent[] = [{ type: 'token', text: 'ok' }, { type: 'done', finishReason: 'stop' }];
  return {
    seen,
    async *stream(req: { messages: never[] }) {
      seen.push({ messages: structuredClone(req.messages) });
      for (const e of events) yield e;
    },
  };
}

async function setup() {
  const dek = await dekP;
  const blobs = memoryBlobs();
  const r = router();
  const b = new WebBackend({ kv: memoryKV(), router: r as never, flushMs: 1, files: new Files(blobs, () => dek) });
  await call(b, 'POST', '/models', KEYED);
  const { json } = await call(b, 'POST', '/conversations', { title: 'New Chat' });
  return { b, r, blobs, dek, cid: (json as { id: string }).id };
}

const upload = (b: WebBackend, file: File, cid?: string) => {
  const fd = new FormData();
  fd.append('file', file);
  if (cid) fd.append('conversation_id', cid);
  return call(b, 'POST', '/assets', fd);
};

async function settle(b: WebBackend, cid: string) {
  for (let i = 0; i < 200; i++) {
    const { json } = await call(b, 'GET', `/conversations/${cid}/history`);
    const turns = (json as { turns: { status: string }[] }).turns;
    if (turns.length && turns.every((t) => ['completed', 'failed', 'cancelled'].includes(t.status))) return json as any;
    await new Promise((r) => setTimeout(r, 5));
  }
  throw new Error('turn never finished');
}

describe('Primnox Web attachments', () => {
  it('only ciphertext is stored, bound to the file id', async () => {
    const dek = await dekP;
    const plain = new TextEncoder().encode('a secret note');
    const sealed = await sealFile(dek, 'asset_a', plain);
    expect(new TextDecoder().decode(sealed)).not.toContain('secret');
    expect(new TextDecoder().decode(await openFile(dek, 'asset_a', sealed))).toBe('a secret note');
    // Moved onto another file's id, it doesn't open.
    await expect(openFile(dek, 'asset_b', sealed)).rejects.toThrow();
  });

  it('knows what a model can read', () => {
    expect(kindOf('a.png', 'image/png')).toEqual({ kind: 'image', mime: 'image/png' });
    expect(kindOf('paper.pdf', '')).toEqual({ kind: 'pdf', mime: 'application/pdf' });
    expect(kindOf('main.py', '')).toMatchObject({ kind: 'text' });
    expect(kindOf('notes.md', 'text/markdown')).toMatchObject({ kind: 'text' });
    expect(kindOf('deck.pptx', 'application/vnd.openxmlformats-officedocument.presentationml.presentation')).toMatchObject({ kind: 'pptx' });
    expect(kindOf('budget.xlsm', '')).toMatchObject({ kind: 'xlsx' });
    expect(kindOf('old.doc', 'application/msword')).toBeNull();
  });

  it('uploads, lists and downloads a file; the bytes come back as they went in', async () => {
    const { b, blobs, cid } = await setup();
    const { status, json } = await upload(b, new File(['hello file'], 'hello.txt', { type: 'text/plain' }), cid);
    expect(status).toBe(200);
    const row = json as { id: string; original_name: string; kind: string; status: string };
    expect(row).toMatchObject({ original_name: 'hello.txt', kind: 'text', status: 'ready' });
    expect(blobs.size()).toBe(1);

    const { json: list } = await call(b, 'GET', '/assets');
    expect((list as any).assets.map((a: any) => a.id)).toEqual([row.id]);

    const dl = await call(b, 'GET', `/assets/${row.id}/download`);
    expect(dl.raw).toBeInstanceOf(Response);
    expect(await dl.raw!.text()).toBe('hello file');
    expect(dl.raw!.headers.get('content-disposition')).toContain('attachment');

    const { json: preview } = await call(b, 'GET', `/assets/${row.id}/preview`);
    expect(preview).toMatchObject({ kind: 'text', text: 'hello file' });
  });

  it('sends a picture to the model as an attachment and a text file as text, and keeps them on retry', async () => {
    const { b, r, cid } = await setup();
    const img = (await upload(b, new File([new Uint8Array([137, 80, 78, 71])], 'cat.png', { type: 'image/png' }), cid)).json as any;
    const txt = (await upload(b, new File(['line one'], 'notes.txt', { type: 'text/plain' }), cid)).json as any;

    const { json: turn } = await call(b, 'POST', `/conversations/${cid}/turns`, { text: 'look', asset_ids: [img.id, txt.id] });
    const h = await settle(b, cid);
    expect(h.turns[0].assets).toEqual([
      { id: img.id, name: 'cat.png', kind: 'image', bytes: 4 },
      { id: txt.id, name: 'notes.txt', kind: 'text', bytes: 8 },
    ]);
    const sent = r.seen[0]!.messages.at(-1)!;
    expect(sent.content).toContain('look');
    expect(sent.content).toContain('line one');
    expect(sent.attachments).toEqual([{ type: 'image', mime: 'image/png', data: 'iVBORw==' }]);

    await call(b, 'POST', `/turns/${(turn as any).turn_id}/retry`, {});
    await settle(b, cid);
    expect(r.seen[1]!.messages.at(-1)!.attachments).toHaveLength(1);

    // Sent in a chat: it stays with that chat.
    const { json: del } = await call(b, 'DELETE', `/assets/${img.id}`);
    expect(del).toEqual({ deleted: false });
  });

  it('takes a picture with no words, names the chat after it, and never sends the model an empty message', async () => {
    const { b, r, cid } = await setup();
    const img = (await upload(b, new File([new Uint8Array([137, 80, 78, 71])], 'cat on roof.png', { type: 'image/png' }), cid)).json as any;
    const { status, json: turn } = await call(b, 'POST', `/conversations/${cid}/turns`, { text: '', asset_ids: [img.id] });
    expect(status).toBe(200);
    const h = await settle(b, cid);
    expect(h.turns[0]).toMatchObject({ status: 'completed', user_message: { text: '' }, assets: [{ id: img.id }] });
    const asked = '(I sent this file with no words: "cat on roof.png".)';
    expect(r.seen[0]!.messages.at(-1)).toMatchObject({ role: 'user', content: asked, attachments: [{ type: 'image' }] });
    expect(((await call(b, 'GET', '/conversations')).json as any).conversations[0].title).toBe('cat on roof');

    // In the history of the next message, and asked again: the same.
    await call(b, 'POST', `/conversations/${cid}/turns`, { text: 'and now?' });
    await settle(b, cid);
    expect(r.seen[1]!.messages.filter((m) => m.role === 'user').map((m) => m.content)).toEqual([asked, 'and now?']);
    expect((await call(b, 'POST', `/turns/${(turn as any).turn_id}/retry`, {})).status).toBe(200);
    await settle(b, cid);

    const empty = await call(b, 'POST', `/conversations/${cid}/turns`, { text: '  ' });
    expect(empty.status).toBe(400);
    expect(JSON.stringify(empty.json)).toContain('Type a message or attach a file first.');
  });

  it('removes an unsent file for good', async () => {
    const { b, blobs, cid } = await setup();
    const row = (await upload(b, new File(['x'], 'x.txt', { type: 'text/plain' }), cid)).json as any;
    expect(blobs.size()).toBe(1);
    expect(await call(b, 'DELETE', `/assets/${row.id}`)).toMatchObject({ json: { deleted: true } });
    expect(blobs.size()).toBe(0);
    expect(((await call(b, 'GET', '/assets')).json as any).assets).toEqual([]);
  });

  it('refuses what it cannot read, files over 20 MB, and incognito chats, in sentences', async () => {
    const { b, cid } = await setup();
    const odd = await upload(b, new File(['x'], 'old.ppt', { type: 'application/vnd.ms-powerpoint' }), cid);
    expect(odd.status).toBe(400);
    expect(JSON.stringify(odd.json)).toContain('Save it as .pptx, then add it again');
    const zip = await upload(b, new File(['x'], 'all.zip', { type: 'application/zip' }), cid);
    expect(JSON.stringify(zip.json)).toContain('can read Word, Excel and PowerPoint files');

    const big = await upload(b, new File([new Uint8Array(20 * 1024 * 1024 + 1)], 'big.txt', { type: 'text/plain' }), cid);
    expect(JSON.stringify(big.json)).toContain('over 20 MB');

    const { json } = await call(b, 'POST', '/conversations', { title: 'New Chat', incognito: true });
    const inc = await upload(b, new File(['x'], 'x.txt', { type: 'text/plain' }), (json as any).id);
    expect(inc.status).toBe(400);
    expect(JSON.stringify(inc.json)).toContain('Incognito');
  });

  it('empties the person’s own folder there, a list at a time, and says when it couldn’t', async () => {
    const there = Array.from({ length: 1003 }, (_, i) => `asset_${i}`);
    let refuse = false;
    const seen: string[] = [];
    const fake = (async (url: string, init: RequestInit) => {
      const body = JSON.parse(String(init.body)) as { prefix?: string; limit?: number; prefixes?: string[] };
      seen.push(`${init.method} ${url}`);
      if (init.method === 'POST') return Response.json(body.prefix === 'u1' ? there.slice(0, body.limit).map((name) => ({ name })) : []);
      if (refuse) return new Response('', { status: 500 });
      for (const p of body.prefixes!) there.splice(there.indexOf(p.replace(/^u1\//, '')), 1);
      return Response.json(body.prefixes!.map((name) => ({ name }))); // Supabase names what went
    }) as unknown as typeof fetch;
    const s = supabaseBlobs({ url: 'https://x.supabase.co/', anonKey: 'anon', userId: () => 'u1', accessToken: async () => 't', fetchImpl: fake });
    refuse = true;
    await expect(s.empty()).rejects.toThrow('storage delete 500');
    expect(there).toHaveLength(1003);
    refuse = false;
    await s.empty();
    expect(there).toEqual([]);
    expect(new Set(seen)).toEqual(new Set(['POST https://x.supabase.co/storage/v1/object/list/attachments', 'DELETE https://x.supabase.co/storage/v1/object/attachments']));
  });

  it('talks to Supabase Storage inside the person’s own folder', async () => {
    const calls: { url: string; method: string; auth: string | null }[] = [];
    const fake = (async (url: string, init?: RequestInit) => {
      const h = new Headers(init?.headers);
      calls.push({ url, method: init?.method ?? 'GET', auth: h.get('authorization') });
      return new Response(new Uint8Array([1, 2, 3]), { status: 200 });
    }) as unknown as typeof fetch;
    const s = supabaseBlobs({ url: 'https://x.supabase.co/', anonKey: 'anon', userId: () => 'u1', accessToken: async () => 't', fetchImpl: fake });
    await s.put('asset_1', new Uint8Array([9]));
    await s.get('asset_1');
    await s.del('asset_1');
    expect(calls.map((c) => `${c.method} ${c.url}`)).toEqual([
      'POST https://x.supabase.co/storage/v1/object/attachments/u1/asset_1',
      'GET https://x.supabase.co/storage/v1/object/authenticated/attachments/u1/asset_1',
      'DELETE https://x.supabase.co/storage/v1/object/attachments/u1/asset_1',
    ]);
    expect(calls.every((c) => c.auth === 'Bearer t')).toBe(true);
  });

  it('a file from before the switch opens also when R2 gives an answer no page can read', async () => {
    const fake = (async (url: string) => {
      if (url.startsWith('https://api.test/')) return Response.json({ url: 'https://r2.test/x?signed' });
      throw new TypeError('Failed to fetch');
    }) as unknown as typeof fetch;
    const old = memoryBlobs();
    await old.put('asset_old', new Uint8Array([7]));
    const s = r2Blobs({ api: 'https://api.test/', accessToken: async () => 't', old, fetchImpl: fake });
    expect([...(await s.get('asset_old'))]).toEqual([7]);
    // Nowhere to be found: no connection is what is said, not that the file is gone.
    await expect(s.get('asset_other')).rejects.toThrow('Failed to fetch');
  });

  it('talks to R2 through a link from the server, and never shows R2 the sign-in', async () => {
    const calls: { line: string; auth: string | null; body: unknown }[] = [];
    const stored = new Set(['asset_new']);
    const fake = (async (url: string, init?: RequestInit) => {
      calls.push({ line: `${init?.method ?? 'GET'} ${url}`, auth: new Headers(init?.headers).get('authorization'), body: init?.body });
      if (url.startsWith('https://api.test/')) return Response.json({ url: `https://r2.test/${url.split('/')[4]}?signed` });
      return new Response(new Uint8Array([1]), { status: stored.has(url.split(/[/?]/)[3]!) || init?.method ? 200 : 404 });
    }) as unknown as typeof fetch;
    const old = memoryBlobs();
    await old.put('asset_old', new Uint8Array([7]));
    const s = r2Blobs({ api: 'https://api.test/', accessToken: async () => 't', old, fetchImpl: fake });

    await s.put('asset_new', new Uint8Array([9, 9]));
    expect(calls.map((c) => [c.line, c.auth])).toEqual([
      ['POST https://api.test/files/asset_new/link', 'Bearer t'],
      ['PUT https://r2.test/asset_new?signed', null],
    ]);
    expect(JSON.parse(calls[0]!.body as string)).toEqual({ action: 'put', size: 2 });

    expect([...(await s.get('asset_new'))]).toEqual([1]);
    // Kept before the switch: found where it was, and gone from there when deleted.
    expect([...(await s.get('asset_old'))]).toEqual([7]);
    await s.del('asset_old');
    expect(old.size()).toBe(0);
    await expect(s.get('asset_old')).rejects.toThrow('no longer stored');
  });

  it('a sent file stays with its chat, and can go once every chat with it is deleted', async () => {
    const { b, blobs, cid } = await setup();
    const { json } = await upload(b, new File(['the plan'], 'plan.txt', { type: 'text/plain' }), cid);
    const id = (json as { id: string }).id;
    await call(b, 'POST', `/conversations/${cid}/turns`, { text: 'Read this', asset_ids: [id] });
    await settle(b, cid);
    const other = ((await call(b, 'POST', '/conversations', { title: 'Second' })).json as { id: string }).id;
    await call(b, 'POST', `/conversations/${other}/turns`, { text: 'And here', asset_ids: [id] });
    await settle(b, other);

    const remove = async () => (await call(b, 'DELETE', `/assets/${id}`)).json;
    expect(await remove()).toEqual({ deleted: false });
    await call(b, 'DELETE', `/conversations/${cid}`);
    expect(await remove()).toEqual({ deleted: false }); // the second chat still has it
    await call(b, 'DELETE', `/conversations/${other}`);
    expect(blobs.size()).toBe(1); // deleting a chat keeps its files, as on desktop
    expect(await remove()).toEqual({ deleted: true });
    expect(blobs.size()).toBe(0);
  });

  it('says the storage is full, from either place files are kept', async () => {
    const dek = await dekP;
    const full = /storage is full\. Delete files you don.t need in the Library/;
    const supabase = supabaseBlobs({
      url: 'https://x.supabase.co', anonKey: 'anon', userId: () => 'u1', accessToken: async () => 't',
      fetchImpl: (async () => Response.json({ statusCode: '403', message: 'new row violates row-level security policy' }, { status: 400 })) as unknown as typeof fetch,
    });
    const r2 = r2Blobs({ api: 'https://api.test', accessToken: async () => 't', fetchImpl: (async () => Response.json({}, { status: 507 })) as unknown as typeof fetch });
    for (const where of [supabase, r2]) {
      const b = new WebBackend({ kv: memoryKV(), router: router() as never, files: new Files(where, () => dek) });
      const res = await upload(b, new File(['x'], 'x.txt', { type: 'text/plain' }));
      expect(res.status).toBe(507);
      expect((res.json as { detail: string }).detail).toMatch(full);
      expect(((await call(b, 'GET', '/assets')).json as { assets: unknown[] }).assets).toEqual([]);
    }
  });
});
