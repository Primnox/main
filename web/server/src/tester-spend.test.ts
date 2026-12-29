import pg from 'pg';
import { randomUUID } from 'node:crypto';
import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

/* What a person has spent, across the keys they had, asked of a real Postgres. Runs with PRIMNOX_TEST_PG=postgres://… and
   is skipped without. Its tables are in a schema of its own, taken away again; auth.users is stood in for there too. */

const url = process.env.PRIMNOX_TEST_PG;
const schema = `spend_${process.pid}`;
const db = new pg.Client({ connectionString: url });
const own = (q: string) => q.replaceAll('auth.users', 'users');
vi.mock('./db.js', () => ({ tx: vi.fn(), pool: { query: (q: string, p: unknown[]) => db.query(own(q), p) } }));
vi.mock('./config.js', () => ({ config: { openrouterManagementKey: 'test', testerFiveHourLimitUsd: 0.15, testerWeekLimitUsd: 0.4, testerMonthlyLimitUsd: 1 } }));

const keys = new Map<string, { usd: number; off: boolean }>();
let down = false;
vi.mock('./tester-keys.js', () => ({
  openRouterKeys: () => ({
    usage: async (h: string) => {
      if (down) throw new Error('no answer');
      return { usd: keys.get(h)!.usd, monthUsd: null };
    },
    setDisabled: async (h: string, off: boolean) => void (keys.get(h)!.off = off),
  }),
}));
const { creditIsOff, usageWithoutKey } = await import('./tester-limits-db.js');

describe.skipIf(!url)('whether a person may have another key', () => {
  let me = '';
  const key = async (hash: string, place: string, ago = 0) => {
    keys.set(hash, { usd: 0, off: false });
    await db.query(`INSERT INTO tester_model_keys (user_id, key_hash, place) VALUES ($1, $2, $3)`, [me, hash, place]);
    await db.query(`INSERT INTO tester_usage_samples VALUES ($1, now() - make_interval(secs => $2), 0) ON CONFLICT DO NOTHING`, [me, ago]);
  };
  beforeAll(async () => {
    await db.connect();
    await db.query(`
      create schema ${schema}; set search_path to ${schema};
      create table users (id uuid primary key, email text);
      create table roles (email text primary key, paused boolean not null default false, five_hour_usd numeric, week_usd numeric, month_usd numeric);
      create table tester_model_keys (id uuid primary key default gen_random_uuid(), user_id uuid, key_hash text, place text, limit_usd numeric default 1,
        usage_usd numeric not null default 0, month_usd numeric, checked_at timestamptz, paused_until timestamptz, paused_window text, disabled_at timestamptz);
      create table tester_usage_samples (user_id uuid, at timestamptz, usage_usd numeric, primary key (user_id, at));`);
  });
  afterAll(async () => {
    await db.query(`drop schema if exists ${schema} cascade`);
    await db.end();
  });
  beforeEach(async () => {
    me = randomUUID();
    down = false;
    await db.query(`INSERT INTO users VALUES ($1, $2)`, [me, `${me}@example.com`]);
    await db.query(`INSERT INTO roles (email) VALUES ($1)`, [`${me}@example.com`]);
  });

  it('asks what was spent now, not at the last sweep, and adds up both places', async () => {
    await key(`w${me}`, 'web', 60);
    await key(`d${me}`, 'desktop', 60);
    expect(await creditIsOff(me)).toBe(false);
    keys.get(`w${me}`)!.usd = 0.1;
    expect(await creditIsOff(me)).toBe(false);
    keys.get(`d${me}`)!.usd = 0.1;
    expect(await creditIsOff(me)).toBe(true);
  });

  it('is off for somebody an admin paused, who has no key at all', async () => {
    expect(await creditIsOff(me)).toBe(false);
    await db.query(`UPDATE roles SET paused = true WHERE email = $1`, [`${me}@example.com`]);
    expect(await creditIsOff(me)).toBe(true);
  });

  it('goes by the limits an admin gave this person', async () => {
    await key(`o${me}`, 'web', 60);
    keys.get(`o${me}`)!.usd = 0.3;
    await db.query(`UPDATE roles SET five_hour_usd = 0.5, week_usd = 1 WHERE email = $1`, [`${me}@example.com`]);
    expect(await creditIsOff(me)).toBe(false);
  });

  it('throws when OpenRouter doesn’t answer: nobody is given a key on a guess', async () => {
    await key(`x${me}`, 'web');
    down = true;
    await expect(creditIsOff(me)).rejects.toThrow('no answer');
  });

  /* What GET /model-key/usage says to an app whose key an admin has just taken back. */
  it('an admin took the last key back: there are credits and no break, so the app offers to fetch the new key', async () => {
    expect(await usageWithoutKey(me)).toBeNull(); // never had one
    await key(`r${me}`, 'desktop', 60);
    await db.query(`UPDATE tester_model_keys SET disabled_at = now() WHERE user_id = $1`, [me]);
    await db.query(`INSERT INTO tester_usage_samples VALUES ($1, now(), 0.1)`, [me]);
    const u = await usageWithoutKey(me);
    expect(u).toMatchObject({ pausedUntil: null, pausedWindow: null });
    expect(u!.fiveHour.usedUsd).toBeCloseTo(0.1);
    // Out of credits, or paused, it is a break, with its end; and with no role any more there is nothing.
    await db.query(`UPDATE roles SET five_hour_usd = 0.05 WHERE email = $1`, [`${me}@example.com`]);
    const over = await usageWithoutKey(me);
    expect(over!.pausedWindow).toBe('five_hour');
    expect(over!.pausedUntil).toBeGreaterThan(Date.now());
    await db.query(`UPDATE roles SET paused = true WHERE email = $1`, [`${me}@example.com`]);
    expect(await usageWithoutKey(me)).toMatchObject({ pausedUntil: Date.UTC(3000, 0, 1), pausedWindow: 'manual' });
    await db.query(`DELETE FROM roles WHERE email = $1`, [`${me}@example.com`]);
    expect(await usageWithoutKey(me)).toBeNull();
  });
});
