import Fastify, { type FastifyInstance } from 'fastify';
import { beforeEach, describe, expect, it } from 'vitest';
import { MAX_OBJECT_BYTES, emptyR2Folder, measureR2, presign, r2FromEnv, registerFileLinks, type R2Config } from './r2.js';
import { Room } from './room.js';

const ME = '11111111-1111-1111-1111-111111111111';
const R2: R2Config = { accountId: 'acct', accessKeyId: 'id', secretAccessKey: 'shh-secret', bucket: 'files' };
const NOW = new Date('2026-12-22T10:00:00Z');

async function server(r2: R2Config | null, room?: Room): Promise<FastifyInstance> {
  const app = Fastify();
  app.register(async (r) => {
    r.addHook('preHandler', async (req) => { req.principal = { userId: ME }; });
    registerFileLinks(r, r2, room, () => NOW);
  });
  await app.ready();
  return app;
}

describe('links to files in R2', () => {
  let app: FastifyInstance;
  beforeEach(async () => { app = await server(R2); });
  const ask = (id: string, payload: object) => app.inject({ method: 'POST', url: `/files/${id}/link`, payload });

  it('signs as AWS’s published example does', () => {
    // docs.aws.amazon.com/AmazonS3/latest/API/sigv4-query-string-auth.html
    const url = presign({
      method: 'GET', host: 'examplebucket.s3.amazonaws.com', path: '/test.txt', region: 'us-east-1', expires: 86400,
      accessKeyId: 'AKIAIOSFODNN7EXAMPLE', secretAccessKey: 'wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY', now: new Date('2013-05-24T00:00:00Z'),
    });
    expect(url).toContain('X-Amz-Signature=aeeed9bbccd4d02ee5c0109b86d86835f995330da4c265957d157751f604d404');
  });

  it('opens only the signed-in person’s own folder, for a few minutes, and keeps the key here', async () => {
    const res = await ask('asset_0001-aaaa', { action: 'get', user_id: 'someone-else' });
    const url = new URL(res.json().url);
    expect(url.origin + url.pathname).toBe(`https://acct.r2.cloudflarestorage.com/files/${ME}/asset_0001-aaaa`);
    expect(url.searchParams.get('X-Amz-Expires')).toBe('300');
    expect(res.headers['cache-control']).toBe('no-store');
    expect(res.body).not.toContain('shh-secret');
  });

  it('a link for one thing doesn’t do another, and an upload’s size is part of it', async () => {
    const sig = async (body: object) => new URL((await ask('asset_0001', body)).json().url).searchParams;
    const [get, del, small, big] = [await sig({ action: 'get' }), await sig({ action: 'delete' }), await sig({ action: 'put', size: 10 }), await sig({ action: 'put', size: 11 })];
    expect(new Set([get, del, small, big].map((q) => q.get('X-Amz-Signature'))).size).toBe(4);
    expect(small.get('X-Amz-SignedHeaders')).toBe('content-length;host');
  });

  it('refuses other folders, odd requests and files that are too big, in sentences', async () => {
    for (const id of ['..%2Fsomeone%2Fasset_1', 'asset_1%2F..%2Fx', 'asset_', 'plain']) expect((await ask(id, { action: 'get' })).statusCode, id).toBe(400);
    expect((await ask('asset_1', { action: 'list' })).statusCode).toBe(400);
    for (const size of [undefined, 0, -1, 1.5, '10']) expect((await ask('asset_1', { action: 'put', size })).statusCode, String(size)).toBe(400);
    const big = await ask('asset_1', { action: 'put', size: MAX_OBJECT_BYTES + 1 });
    expect([big.statusCode, big.json().error]).toEqual([413, 'That file is too big. Files can be up to 20 MB.']);
  });

  it('is off without its settings, and won’t start half set up', async () => {
    const off = await server(r2FromEnv({}));
    expect((await off.inject({ method: 'POST', url: '/files/asset_1/link', payload: { action: 'get' } })).statusCode).toBe(503);
    expect(() => r2FromEnv({ R2_BUCKET: 'files' })).toThrow('R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY');
  });

  it('adds up a folder page by page, asking only about that person', async () => {
    const asked: URL[] = [];
    const page = (sizes: number[], next = '') =>
      new Response(`<ListBucketResult>${sizes.map((n) => `<Contents><Key>k</Key><Size>${n}</Size></Contents>`).join('')}${next && `<NextContinuationToken>${next}</NextContinuationToken>`}</ListBucketResult>`);
    const used = await measureR2(R2, () => NOW, (async (url: string) => {
      asked.push(new URL(url));
      return asked.length === 1 ? page([100, 20], 'a&amp;b=') : page([3]);
    }) as unknown as typeof fetch)(ME);
    expect(used).toBe(123);
    expect(asked.map((u) => [u.pathname, u.searchParams.get('prefix'), u.searchParams.get('continuation-token')])).toEqual([['/files', `${ME}/`, null], ['/files', `${ME}/`, 'a&b=']]);
    // Signed in alphabetical order, or R2 refuses it.
    const names = [...asked[1]!.searchParams.keys()].filter((k) => k !== 'X-Amz-Signature');
    expect(names).toEqual([...names].sort());
  });

  it('starting over deletes every file of theirs, over all the pages, and nobody else’s', async () => {
    const page = (keys: string[], more = '') => new Response(`<R>${keys.map((k) => `<Contents><Key>${k}</Key><Size>1</Size></Contents>`).join('')}${more && `<NextContinuationToken>${more}</NextContinuationToken>`}</R>`);
    const gone: string[] = [];
    const r2 = (refuses = '') => (async (address: string, init?: RequestInit) => {
      const url = new URL(address);
      if (init?.method !== 'DELETE') return url.searchParams.get('continuation-token') ? page([`${ME}/asset_3`, 'someone-else/asset_9']) : page([`${ME}/asset_1`, `${ME}/asset_2`], 'next');
      expect(url.searchParams.get('X-Amz-Signature')).toMatch(/^[0-9a-f]{64}$/);
      if (refuses && url.pathname.endsWith(refuses)) return new Response('', { status: 500 });
      gone.push(url.pathname);
      return new Response(null, { status: 204 });
    }) as unknown as typeof fetch;
    expect(await emptyR2Folder(R2, ME, () => NOW, r2())).toBe(3);
    expect(gone.sort()).toEqual([1, 2, 3].map((n) => `/files/${ME}/asset_${n}`));
    // One that stays is said, and the others are deleted all the same.
    gone.length = 0;
    await expect(emptyR2Folder(R2, ME, () => NOW, r2('asset_2'))).rejects.toThrow('R2 kept 1 of 3');
    expect(gone).toHaveLength(2);
    await expect(emptyR2Folder(R2, '', () => NOW, r2())).rejects.toThrow('not a user id');
  });

  it('stops signing uploads for a full account, and says so when R2 can’t be asked', async () => {
    const put = (a: FastifyInstance, size: number) => a.inject({ method: 'POST', url: '/files/asset_1/link', payload: { action: 'put', size } });
    const full = await server(R2, new Room(1000, async () => 900));
    expect((await put(full, 100)).statusCode).toBe(200);
    const no = await put(full, 100);
    expect([no.statusCode, no.json().error]).toEqual([507, 'Your file storage is full. Delete files you don’t need to make room.']);
    expect((await full.inject({ method: 'POST', url: '/files/asset_1/link', payload: { action: 'delete' } })).statusCode).toBe(200);
    const down = await server(R2, new Room(1000, async () => { throw new Error('no'); }));
    expect((await put(down, 1)).statusCode).toBe(502);
  });
});
