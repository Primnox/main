import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import Fastify from 'fastify';
import pg from 'pg';
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import { Slips, machineFromEnv, registerMachine, signed, slipFor, tenantOf, type MachineConfig } from './machine.js';

const cfg: MachineConfig = { accessKeyId: 'AKIDEXAMPLE', secretAccessKey: 'wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY', region: 'ap-south-2', fn: 'primnox-files' };
const PRINT = createHash('sha256').update('{}').digest('hex');
const A = '11111111-1111-4111-8111-111111111111';
const B = '22222222-2222-4222-8222-222222222222';

describe('the signature', () => {
  it('is AWS’s own for AWS’s own example (get-vanilla)', () => {
    const h = signed({ method: 'GET', host: 'example.amazonaws.com', path: '/', service: 'service', region: 'us-east-1', accessKeyId: cfg.accessKeyId, secretAccessKey: cfg.secretAccessKey, now: new Date('2015-08-30T12:36:00Z'), sha256: createHash('sha256').update('').digest('hex') });
    expect(h.authorization).toBe('AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE/20150830/us-east-1/service/aws4_request, SignedHeaders=host;x-amz-date, Signature=5fa00fa31553b73ebf1942676e86291e8372ff2a2260956d9b8aae1d763fbf31');
  });
  it('covers whose machine it is and what is run, and differs when either does', () => {
    const now = new Date('2027-01-01T08:00:00Z');
    const one = slipFor(cfg, A, 'conv_1', PRINT, now);
    expect(one.url).toBe('https://lambda.ap-south-2.amazonaws.com/2015-03-31/functions/primnox-files/invocations');
    expect(one.headers.authorization).toContain('SignedHeaders=content-type;host;x-amz-content-sha256;x-amz-date;x-amz-tenant-id');
    const of = (x: { headers: Record<string, string> }) => x.headers.authorization!.split('Signature=')[1];
    expect(new Set([of(one), of(slipFor(cfg, B, 'conv_1', PRINT, now)), of(slipFor(cfg, A, 'conv_2', PRINT, now)), of(slipFor(cfg, A, 'conv_1', 'f'.repeat(64), now))]).size).toBe(4);
  });
  it('names nobody, and gives each chat of each person a machine of its own', () => {
    const t = (user: string, chat: string) => tenantOf(cfg, user, chat);
    expect(t(A, 'conv_1')).toMatch(/^[0-9a-f]{40}$/);
    expect(t(A, 'conv_1')).toBe(t(A, 'conv_1'));
    expect(new Set([t(A, 'conv_1'), t(A, 'conv_2'), t(B, 'conv_1'), t(B, 'conv_2')]).size).toBe(4);
    expect(JSON.stringify(slipFor(cfg, A, 'conv_1', PRINT))).not.toMatch(new RegExp(`${A}|conv_1|${cfg.secretAccessKey.slice(0, 12)}`));
  });
  it('is off without settings, and half of them stops the start', () => {
    expect(machineFromEnv({})).toBeNull();
    expect(() => machineFromEnv({ FILES_FUNCTION: 'x' })).toThrow(/FILES_AWS_ACCESS_KEY_ID, FILES_AWS_SECRET_ACCESS_KEY, FILES_AWS_REGION/);
  });
});

describe('asking for one', () => {
  const server = async (o: { cfg?: MachineConfig | null; off?: string[]; left?: number } = {}) => {
    let left = o.left ?? 5;
    const app = Fastify();
    app.addHook('onRequest', async (req) => void ((req as { principal?: unknown }).principal = { userId: String(req.headers['x-who'] ?? A) }));
    registerMachine(app, o.cfg === undefined ? cfg : o.cfg, { read: async () => ({ notice: null, off: (o.off ?? []) as never }) }, { take: async () => left-- > 0 } as unknown as Slips);
    await app.ready();
    return app;
  };
  const ask = (app: Awaited<ReturnType<typeof server>>, sha256: unknown = PRINT, chat: unknown = 'conv_1') => app.inject({ method: 'POST', url: '/machine/slip', payload: { sha256, chat } });

  it('gives a slip, until there are no more today', async () => {
    const app = await server({ left: 1 });
    expect((await app.inject('/machine')).json()).toEqual({ on: true });
    const r = await ask(app);
    expect(r.statusCode).toBe(200);
    expect(r.headers['cache-control']).toBe('no-store');
    expect(r.json().headers['x-amz-content-sha256']).toBe(PRINT);
    expect((await ask(app)).statusCode).toBe(429);
  });
  it.each([null, '', 'x', 'A'.repeat(64), `${PRINT}\n`, 7])('wants a fingerprint and nothing else (%s)', async (bad) => {
    expect((await ask(await server(), bad)).statusCode).toBe(400);
  });
  it.each([null, '', 'a/b', 'x'.repeat(81), 7])('wants to know which chat, by its number (%s)', async (bad) => {
    expect((await ask(await server(), PRINT, bad)).statusCode).toBe(400);
  });
  it('is off without settings, and when an admin lets it rest', async () => {
    for (const o of [{ cfg: null }, { off: ['files'] }]) {
      const app = await server(o);
      expect((await app.inject('/machine')).json()).toEqual({ on: false });
      expect((await ask(app)).statusCode).toBe(503);
    }
  });
});

const url = process.env.PRIMNOX_TEST_PG;
describe.skipIf(!url)('the most in a day, in a real database', () => {
  const db = new pg.Client({ connectionString: url });
  beforeAll(async () => {
    const sql = readFileSync(new URL('../../supabase/migrations/0021_file_slips.sql', import.meta.url), 'utf8');
    await db.connect();
    await db.query(sql.match(/create table if not exists public\.\w+ \([\s\S]*?\n\);/)![0].replace('create table if not exists public.', 'create temp table '));
  });
  afterAll(() => db.end());

  it('is counted for a person and for everybody, and a day later they start again', async () => {
    const slips = new Slips((sql, args) => db.query(sql, args as unknown[]), { person: 2, all: 3 });
    expect([await slips.take(A), await slips.take(A), await slips.take(A)]).toEqual([true, true, false]);
    expect([await slips.take(B), await slips.take(B)]).toEqual([true, false]);
    await db.query(`UPDATE file_slips SET at = now() - interval '25 hours'`);
    expect(await slips.take(A)).toBe(true);
    await db.query(`UPDATE file_slips SET at = now() - interval '3 days'`);
    await slips.take(B);
    await new Promise((r) => setTimeout(r, 100));
    expect(Number((await db.query('SELECT count(*) AS n FROM file_slips')).rows[0].n)).toBe(1);
  });
});
