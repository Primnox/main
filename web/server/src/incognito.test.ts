import { readFileSync } from 'node:fs';
import Fastify from 'fastify';
import pg from 'pg';
import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { parseIncognito } from './admin-rules.js';

/* POST /telemetry/incognito: a reply in an incognito chat, added to a day's totals of everybody's together. What must never be in it is
   whose it was (the owner's decision of 2026-12-31). */

const real = vi.hoisted(() => ({ query: null as null | ((sql: string, args?: unknown[]) => Promise<unknown>), asked: [] as { sql: string; args: unknown[] }[] }));
vi.mock('./config.js', () => ({ config: { openrouterManagementKey: 'test', testerMonthlyLimitUsd: 5 } }));
vi.mock('./db.js', () => ({
  tx: async () => undefined,
  pool: {
    query: async (sql: string, args: unknown[] = []) => {
      real.asked.push({ sql, args });
      return real.query ? real.query(sql, args) : { rows: [], rowCount: 1 };
    },
  },
}));
const { registerAdmin } = await import('./admin.js');

const app = async () => {
  const f = Fastify();
  f.addHook('onRequest', async (req) => {
    (req as unknown as { principal: object }).principal = { userId: 'user-7', email: 'sam@example.com' };
  });
  registerAdmin(f as never);
  return f;
};
const reply = { place: 'pc', model: 'deepseek/flash', status: 'completed', first_reply: true, first_token_ms: 500, total_ms: 3000 };
beforeEach(() => {
  real.asked = [];
});

describe('what is taken', () => {
  it('is numbers and a model’s public name, whatever else comes with it', () => {
    expect(parseIncognito({ ...reply, text: 'my secret', user: 'sam', conversation_id: 'conv_1' })).toEqual(reply);
    expect(parseIncognito({ ...reply, model: 'Sam’s own, with spaces' })!.model).toBe('other');
    expect(parseIncognito({ ...reply, model: 7, first_token_ms: null, total_ms: -3 })).toMatchObject({ model: 'other', first_token_ms: null, total_ms: 0 });
    for (const bad of [null, {}, { ...reply, place: 'phone' }, { ...reply, status: 'thinking' }]) expect(parseIncognito(bad)).toBeNull();
  });

  it('is written down without the account it came from', async () => {
    const f = await app();
    expect((await f.inject({ method: 'POST', url: '/telemetry/incognito', payload: { ...reply, text: 'my secret' } })).statusCode).toBe(204);
    expect(real.asked).toHaveLength(1);
    expect(JSON.stringify(real.asked)).not.toMatch(/user-7|sam@|secret|user_id/);
    expect((await f.inject({ method: 'POST', url: '/telemetry/incognito', payload: { place: 'pc' } })).statusCode).toBe(400);
    await f.close();
  });
});

const url = process.env.PRIMNOX_TEST_PG;
describe.skipIf(!url)('the totals, in a real database', () => {
  // A temporary table made as the migration makes the real one: it stands in front of that for this connection, and goes with it.
  const db = new pg.Client({ connectionString: url });
  beforeAll(async () => {
    const made = /create table if not exists public\.incognito_days \([\s\S]*?\n\);/.exec(readFileSync(new URL('../../supabase/migrations/0018_incognito_counts.sql', import.meta.url), 'utf8'))![0];
    await db.connect();
    await db.query(made.replace('create table if not exists public.', 'create temp table '));
    real.query = (sql, args) => db.query(sql, args as unknown[]);
  });
  afterAll(async () => {
    real.query = null;
    await db.end();
  });

  it('add up, a row for each model and how it ended', async () => {
    const f = await app();
    const say = (over: object) => f.inject({ method: 'POST', url: '/telemetry/incognito', payload: { ...reply, ...over } });
    await say({});
    await say({ first_reply: false, first_token_ms: 700, total_ms: 1000 });
    await say({ first_reply: false, first_token_ms: null, status: 'failed' });
    await say({ place: 'web', model: 'local' });
    const { rows } = await db.query('select place, model, status, chats::int, replies::int, first_ms::int, first_n::int, total_ms::int from incognito_days order by place, status');
    expect(rows).toEqual([
      { place: 'pc', model: 'deepseek/flash', status: 'completed', chats: 1, replies: 2, first_ms: 1200, first_n: 2, total_ms: 4000 },
      { place: 'pc', model: 'deepseek/flash', status: 'failed', chats: 0, replies: 1, first_ms: 0, first_n: 0, total_ms: 3000 },
      { place: 'web', model: 'local', status: 'completed', chats: 1, replies: 1, first_ms: 500, first_n: 1, total_ms: 3000 },
    ]);
    // Names made up by a page end as "other".
    await db.query("insert into incognito_days (place, model, status) select 'web', 'made-up-' || g, 'completed' from generate_series(1, 200) g");
    await say({ model: 'one-more' });
    expect((await db.query("select replies::int from incognito_days where model = 'other'")).rows).toEqual([{ replies: 1 }]);
    await f.close();
  });
});
