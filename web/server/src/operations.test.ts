import { readFileSync } from 'node:fs';
import Fastify from 'fastify';
import pg from 'pg';
import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { ControlsStore, NOTHING, parseControls } from './controls.js';
import { Health, plain, routeOf, watch } from './health.js';

/* Admin › Server: how the server is, and what every copy of Primnox is told (2026-12-31). */

const db0 = vi.hoisted(() => ({ role: 'admin' as string | null, log: [] as unknown[][], fail: null as null | string }));
vi.mock('./config.js', () => ({ config: { openrouterManagementKey: 'test', testerMonthlyLimitUsd: 5 } }));
vi.mock('./db.js', () => ({
  tx: async () => undefined,
  pool: {
    query: async (sql: string, args: unknown[] = []) => {
      if (/FROM roles/.test(sql)) return { rows: db0.role ? [{ role: db0.role }] : [] };
      if (/INSERT INTO admin_log/.test(sql)) db0.log.push(args);
      return { rows: [] };
    },
  },
}));
const { registerOperations } = await import('./admin.js');

describe('what is kept of an error', () => {
  it('has nobody’s words, address or id in it', () => {
    expect(plain({ code: '22P02', message: 'invalid input syntax for type uuid: "sam-secret"' })).toBe('22P02: invalid input syntax for type uuid: …');
    expect(plain(new Error('duplicate key (email)=(sam@example.com) for sam@example.com'))).toBe('Error: duplicate key …=… for …');
    expect(plain('conv_01a2caa4837a7000942784360ebd737f is gone')).toBe('… is gone');
    expect(plain('x '.repeat(500))).toHaveLength(200);
  });

  it('names the route as it is written, not what was asked for', async () => {
    const f = Fastify();
    const health = new Health(async () => ({ rows: [] }));
    watch(f, health);
    f.setErrorHandler((err, req, reply) => {
      health.wentWrong(routeOf(req), 500, err as Error);
      reply.code(500).send({});
    });
    f.get('/admin/people/:email', async () => {
      throw new Error('boom');
    });
    f.get('/health', async () => ({}));
    await f.inject('/admin/people/sam@example.com');
    await f.inject('/health');
    const v = (await health.view()) as any;
    expect(v.errors).toMatchObject([{ route: 'GET /admin/people/:email', status: 500, what: 'Error: boom' }]);
    expect(v.last_minutes).toMatchObject({ requests: 1, failed: 1 });
    expect(JSON.stringify(v)).not.toContain('sam@');
    await f.close();
  });
});

describe('the server’s own numbers', () => {
  it('are of the last ten minutes, and hold when the database is away', async () => {
    let now = 1_000_000_000_000;
    const health = new Health(async () => Promise.reject(new Error('away')), () => now, () => 100 * 1048576);
    await health.start();
    health.answered(200, 10);
    now += 9 * 60_000;
    health.answered(503, 4000);
    expect(await health.view()).toMatchObject({ memory_mb: 100, peak_mb: 100, database_ms: null, last_minutes: { requests: 2, failed: 1, slow: 1 }, runs: [] });
    now += 5 * 60_000;
    expect(await health.view()).toMatchObject({ up_s: 840, last_minutes: { requests: 1, failed: 1, slow: 1 } });
    await health.stop();
  });
});

describe('what an admin may tell everybody', () => {
  it('is words, a while, and parts it knows', () => {
    const now = Date.parse('2026-12-31T10:00:00Z');
    expect(parseControls({ notice: { text: '  We’re fixing\n it. ', kind: 'warning', hours: 6 }, off: ['credits', 'sync'], run: 'rm -rf' }, now)).toEqual({
      notice: { id: expect.any(String), text: 'We’re fixing it.', kind: 'warning', until: '2026-12-31T16:00:00.000Z' }, off: ['sync', 'credits'],
    });
    expect(parseControls({ notice: null, off: [] })).toEqual(NOTHING);
    expect((parseControls({ notice: { text: 'x', hours: 9999 }, off: [] }, now) as any).notice.until).toBe('2027-01-07T10:00:00.000Z');
  });

  it.each([
    [{ notice: null }, /Choose/], [{ notice: null, off: ['everything'] }, /Choose/], [{ notice: { text: '  ' }, off: [] }, /Write the message/], [{ notice: { text: 'a'.repeat(301) }, off: [] }, /under 300/],
    [{ notice: { text: 'Go to https://evil.example/login' }, off: [] }, /address/], [{ notice: { text: 'Sign in again at primnox-login.com' }, off: [] }, /address/], [{ notice: { text: 'see www.evil' }, off: [] }, /address/],
  ])('and nothing else: %j', (body, why) => expect(parseControls(body)).toMatch(why));

  it('is an admin’s to change and written down; a manager sees it, others don’t', async () => {
    const f = Fastify();
    f.addHook('onRequest', async (req) => void ((req as any).principal = { userId: 'u1', email: 'boss@example.com' }));
    const controls = new ControlsStore(async () => ({ rows: [] }));
    registerOperations(f as never, controls, new Health(async () => ({ rows: [] })));
    const put = () => f.inject({ method: 'PUT', url: '/admin/controls', payload: { notice: { text: 'Back soon.' }, off: ['sync'] } });
    db0.role = 'manager';
    expect((await put()).statusCode).toBe(403);
    expect((await f.inject('/admin/server')).statusCode).toBe(200);
    db0.role = null;
    expect((await f.inject('/admin/server')).statusCode).toBe(403);
    expect(await controls.read()).toEqual(NOTHING);
    db0.role = 'admin';
    expect((await put()).statusCode).toBe(200);
    expect(await controls.read()).toMatchObject({ notice: { text: 'Back soon.', kind: 'info' }, off: ['sync'] });
    expect(db0.log).toEqual([['boss@example.com', 'controls.changed', 'everybody', JSON.stringify({ off: ['sync'], notice: 'Back soon.' })]]);
    await f.close();
  });
});

describe('what everybody reads', () => {
  it('is asked of the database once in a while, holds while that is away, and ends by itself', async () => {
    let now = Date.parse('2026-12-31T10:00:00Z');
    let away = false;
    const query = vi.fn(async () => {
      if (away) throw new Error('away');
      return { rows: [{ notice: { id: '1', text: 'Hi', kind: 'info', until: '2026-12-31T11:00:00Z' }, off: ['credits', 'unknown'] }] };
    });
    const c = new ControlsStore(query, () => now);
    for (let i = 0; i < 50; i++) await c.read();
    expect(query).toHaveBeenCalledTimes(1);
    away = true;
    now += 60_000;
    expect(await c.read()).toMatchObject({ notice: { text: 'Hi' }, off: ['credits'] });
    now += 3_600_000;
    expect((await c.read()).notice).toBeNull();
  });
});

// As paging.test.ts: temporary tables, which stand in front of the real ones for this connection and go with it.
const url = process.env.PRIMNOX_TEST_PG;
describe.skipIf(!url)('in a real database', () => {
  const db = new pg.Client({ connectionString: url });
  const query = (sql: string, args?: unknown[]) => db.query(sql, args as unknown[]);
  beforeAll(async () => {
    const sql = readFileSync(new URL('../../supabase/migrations/0019_health_and_controls.sql', import.meta.url), 'utf8');
    await db.connect();
    for (const made of sql.match(/create table if not exists public\.\w+ \([\s\S]*?\n\);/g)!) await db.query(made.replace('create table if not exists public.', 'create temp table '));
  });
  afterAll(() => db.end());
  beforeEach(() => db.query('truncate server_runs; truncate app_controls'));

  it('tells a start that broke off from one that was stopped', async () => {
    const first = new Health(query);
    await first.start('aaaa1111');
    first.answered(500, 5);
    await first.beat(); // and then it is gone, without stop()
    const second = new Health(query);
    await second.start('bbbb2222');
    await second.stop();
    const third = new Health(query);
    await third.start(null);
    const { runs, database_ms } = (await third.view()) as any;
    expect(runs.map((r: any) => [r.how, r.version, r.failed])).toEqual([['running', null, 0], ['stopped', 'bbbb2222', 0], ['broke_off', 'aaaa1111', 1]]);
    expect(database_ms).toBeGreaterThanOrEqual(0);
    await third.stop();
  });

  it('keeps one set of controls, and gives back what was put in', async () => {
    const c = new ControlsStore(query);
    await c.write(parseControls({ notice: { text: 'One “quoted” 🚆' }, off: ['sync'] }) as never, 'boss@example.com');
    await c.write(parseControls({ notice: { text: 'Two' }, off: [] }) as never, 'boss@example.com');
    expect(await new ControlsStore(query).read()).toMatchObject({ notice: { text: 'Two', kind: 'info' }, off: [] });
    await c.write(NOTHING, 'boss@example.com');
    expect(await new ControlsStore(query).read()).toEqual(NOTHING);
    expect((await db.query('select count(*)::int as n from app_controls')).rows[0].n).toBe(1);
  });
});
