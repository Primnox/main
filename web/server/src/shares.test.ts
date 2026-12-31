import { readFileSync } from 'node:fs';
import Fastify from 'fastify';
import pg from 'pg';
import { afterAll, beforeAll, beforeEach, describe, expect, it } from 'vitest';
import { MOST_BYTES, MOST_SHARES, Shares, parseShare, registerOpenShares, registerShares } from './shares.js';

const ID = 'A'.repeat(22);
const KEY = 'k'.repeat(43);
const body = { v: 1, alg: 'A256GCM', iv: 'AAAAAAAAAAAAAAAA', ct: 'aGVsbG8=' };
const good = { id: ID, conversation_id: 'conv_1', body, days: 30 };

describe('what may be shared', () => {
  it('is something sealed, as the app seals it', async () => {
    // As web/client/src/crypto/aead.ts writes it down.
    const key = await crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, ['encrypt']);
    const iv = crypto.getRandomValues(new Uint8Array(12));
    const ct = Buffer.from(await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, key, Buffer.from('{"title":"Pune"}'))).toString('base64');
    const sealed = { v: 1, alg: 'A256GCM', iv: Buffer.from(iv).toString('base64'), ct };
    expect(parseShare({ ...good, body: sealed })).toEqual({ ...good, body: JSON.stringify(sealed) });
    expect(parseShare({ ...good, days: null, key: KEY })).toEqual({ ...good, days: null, body: JSON.stringify(body) }); // a key sent along is not even looked at
  });
  it.each([
    [{ ...good, body: '<h1>My shop</h1>' }], [{ ...good, body: { ...body, ct: '<script>' } }], [{ ...good, body: { ...body, note: 'My shop' } }], [{ ...good, body: { ...body, iv: 'short' } }],
    [{ ...good, id: 'short' }], [{ ...good, id: '../../../etc/passwd....' }], [{ ...good, conversation_id: "x' or 1=1" }], [{ ...good, days: 3650 }], [{ ...good, days: undefined }], [null], ['x'],
  ])('and nothing else: %j', (raw) => expect(typeof parseShare(raw)).toBe('string'));
  it('and not without end', () => expect(parseShare({ ...good, body: { ...body, ct: 'A'.repeat(MOST_BYTES) } })).toMatch(/too long/));
});

describe('the answers', () => {
  const app = (rows: Record<string, unknown>[] | Error, now?: () => number) => {
    const asked: [string, unknown[]][] = [];
    const f = Fastify();
    const shares = new Shares({
      query: async (sql, args = []) => {
        asked.push([sql, args]);
        if (rows instanceof Error) throw rows;
        return { rows, rowCount: rows.length };
      },
    });
    registerOpenShares(f, shares, 3, now);
    f.register(async (r) => {
      r.addHook('onRequest', async (req) => void ((req as any).principal = { userId: 'u1' }));
      registerShares(r, shares);
    });
    return { f, asked };
  };
  const noTable = Object.assign(new Error('no'), { code: '42P01' });

  it('give the sealed copy to anybody, kept nowhere on the way, and slow somebody who tries many', async () => {
    const { f } = app([{ body: JSON.stringify(body) }], () => 0);
    const r = await f.inject(`/shares/${ID}`);
    expect([r.statusCode, r.json(), r.headers['cache-control'], r.headers['x-robots-tag']]).toEqual([200, { body }, 'no-store', 'noindex']);
    await f.inject(`/shares/${ID}`);
    await f.inject(`/shares/${ID}`);
    expect((await f.inject(`/shares/${ID}`)).statusCode).toBe(429);
  });
  it('are the same for one that never was, is over or was stopped', async () => {
    const { f, asked } = app([]);
    const [a, b] = [await f.inject(`/shares/${ID}`), await f.inject('/shares/nonsense')];
    expect([a.statusCode, b.statusCode, a.body === b.body]).toEqual([404, 404, true]);
    expect(asked).toHaveLength(1);
  });
  it('are sentences before the migration was run', async () => {
    const { f } = app(noTable);
    expect((await f.inject(`/shares/${ID}`)).statusCode).toBe(404);
    expect((await f.inject('/shares')).json()).toEqual({ shares: [] });
    expect((await f.inject({ method: 'POST', url: '/shares', payload: good })).json().error).toMatch(/isn’t switched on yet/);
    expect((await f.inject({ method: 'DELETE', url: '/shares/of/conv_1' })).statusCode).toBe(200);
  });
  it('change a link only for something sealed, and say when there is none', async () => {
    const { f, asked } = app([]);
    const put = (payload: object) => f.inject({ method: 'PUT', url: `/shares/${ID}`, payload });
    expect((await put({ body: '<h1>My shop</h1>' })).statusCode).toBe(400);
    expect(asked).toHaveLength(0);
    expect((await put({ body })).json().error).toMatch(/Make a new one/);
    expect(asked[0]![1]).toEqual(['u1', ID, JSON.stringify(body)]);
  });
  it('take a key only from a whole link, when it is reported', async () => {
    const { f, asked } = app([]);
    expect((await f.inject({ method: 'POST', url: `/shares/${ID}/report`, payload: { key: 'x' } })).statusCode).toBe(400);
    expect((await f.inject({ method: 'POST', url: `/shares/${ID}/report`, payload: { key: KEY } })).statusCode).toBe(200);
    expect(asked).toHaveLength(1);
  });
});

const url = process.env.PRIMNOX_TEST_PG;
describe.skipIf(!url)('in a real database', () => {
  const db = new pg.Client({ connectionString: url });
  const shares = new Shares({ query: (sql, args) => db.query(sql, args as unknown[]) });
  const [A, B] = ['00000000-0000-0000-0000-00000000000a', '00000000-0000-0000-0000-00000000000b'];
  const id = (n: number) => String(n).padStart(22, '0');
  const make = (user: string, n: number, chat = 'conv_1', days: number | null = 30) => shares.make(user, { id: id(n), conversation_id: chat, body: JSON.stringify(body), days });
  beforeAll(async () => {
    const sql = readFileSync(new URL('../../supabase/migrations/0020_shared_chats.sql', import.meta.url), 'utf8');
    await db.connect();
    await db.query(sql.match(/create table if not exists public\.\w+ \([\s\S]*?\n\);/)![0].replace('create table if not exists public.', 'create temp table '));
  });
  afterAll(() => db.end());
  beforeEach(() => db.query('truncate chat_shares'));

  it('makes, opens, lists and stops a person’s own, and nobody else’s', async () => {
    expect(await make(A, 1)).toEqual({ id: id(1), expires_at: expect.stringMatching(/^\d{4}-/) });
    expect(await make(A, 2, 'conv_2', null)).toEqual({ id: id(2), expires_at: null });
    expect(await make(B, 1)).toBe('taken');
    expect(JSON.parse((await shares.open(id(1)))!)).toEqual(body);
    expect((await shares.mine(A)).map((s) => s.conversation_id).sort()).toEqual(['conv_1', 'conv_2']);
    expect(await shares.mine(B)).toEqual([]);
    await shares.stop(B, id(1));
    expect(await shares.open(id(1))).not.toBeNull();
    await shares.stop(A, id(1));
    expect(await shares.open(id(1))).toBeNull();
  });
  it('has another copy in it when it is changed, by its own person, until it is over', async () => {
    const other = JSON.stringify({ ...body, ct: 'bmV3' });
    const { expires_at } = (await make(A, 1)) as { expires_at: string };
    expect(await shares.change(B, id(1), other)).toBe(false);
    expect(JSON.parse((await shares.open(id(1)))!)).toEqual(body);
    expect(await shares.change(A, id(1), other)).toBe(true);
    expect(await shares.open(id(1))).toBe(other);
    expect((await shares.mine(A))[0]).toMatchObject({ expires_at });                 // not a day longer
    await db.query(`update chat_shares set expires_at = now() - interval '1 second'`);
    expect(await shares.change(A, id(1), other)).toBe(false);
  });
  it('is over when its time is, and goes', async () => {
    await make(A, 1);
    await db.query(`update chat_shares set expires_at = now() - interval '1 second'`);
    expect(await shares.open(id(1))).toBeNull();
    expect(await shares.mine(A)).toEqual([]);
    await make(A, 2);
    expect((await db.query('select count(*)::int as n from chat_shares')).rows[0].n).toBe(1);
  });
  it('goes with its chat, and only with its own', async () => {
    await make(A, 1, 'conv_1');
    await make(A, 2, 'conv_2');
    await make(B, 3, 'conv_1');
    await shares.stopOf(A, ['conv_1', 'conv_9']);
    expect([await shares.open(id(1)), !!(await shares.open(id(2))), !!(await shares.open(id(3)))]).toEqual([null, true, true]);
  });
  it('has room for a hundred each', async () => {
    for (let n = 0; n < MOST_SHARES; n++) await make(A, n);
    expect(await make(A, 500)).toBe('full');
    expect(await make(B, 501)).toMatchObject({ id: id(501) });
  });
  it('is reported, and then left or taken down', async () => {
    await make(A, 1);
    await make(A, 2);
    expect(await shares.reported()).toEqual([]);
    await shares.report(id(1), KEY);
    await shares.report(id(1), 'z'.repeat(43));
    await shares.report(id(2), KEY);
    expect((await shares.reported()).map((r) => [r.id, r.key, r.reports])).toEqual(expect.arrayContaining([[id(1), KEY, 2], [id(2), KEY, 1]]));
    await shares.leave(id(2));
    expect(await shares.takeDown(id(1))).toBe(true);
    expect([await shares.reported(), await shares.open(id(1)), !!(await shares.open(id(2)))]).toEqual([[], null, true]);
  });
});
