import pg from 'pg';
import { randomUUID } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

/* AI credits on several PCs, in a real Postgres with the migrations themselves: PRIMNOX_TEST_PG=postgres://…, skipped
   without. OpenRouter is stood in for: each key has what it spent, and whether it is off. */

vi.hoisted(() => {
  // What config.ts can't do without. Nothing is asked of either.
  process.env.DATABASE_URL ??= 'postgres://nobody@localhost/none';
  process.env.SUPABASE_JWKS_URL ??= 'http://localhost/jwks';
});
const url = process.env.PRIMNOX_TEST_PG;
const schema = `pcs_${process.pid}`;
const db = new pg.Client({ connectionString: url });
const own = (q: string) => q.replaceAll('auth.users', 'users').replaceAll('extensions.uuid_generate_v4()', 'gen_random_uuid()').replaceAll('uuid_generate_v4()', 'gen_random_uuid()');
vi.mock('./db.js', () => ({ tx: vi.fn(), pool: { query: (q: string, p: unknown[]) => db.query(own(q), p) } }));
vi.mock('./config.js', async (real) => ({
  config: { ...(await real<typeof import('./config.js')>()).config, openrouterManagementKey: 'test', testerFiveHourLimitUsd: 0.15, testerWeekLimitUsd: 0.4, testerMonthlyLimitUsd: 1, testerMaxPcs: 3, testerKeyReissuesPer30d: 2 },
}));

const keys = new Map<string, { usd: number; off: boolean }>();
vi.mock('./tester-keys.js', async (real) => ({
  ...(await real<typeof import('./tester-keys.js')>()),
  openRouterKeys: () => ({
    create: async () => {
      const hash = randomUUID();
      keys.set(hash, { usd: 0, off: false });
      return { key: `sk-${hash}`, hash };
    },
    disable: async (h: string) => void (keys.get(h)!.off = true),
    usage: async (h: string) => ({ usd: keys.get(h)!.usd, monthUsd: null }),
    setDisabled: async (h: string, off: boolean) => void (keys.get(h)!.off = off),
    setLimit: async () => undefined,
  }),
}));
const { issueTesterKey } = await import('./tester-keys.js');
const { testerKeyDeps } = await import('./routes.js');

const migration = (f: string) => own(readFileSync(new URL(`../../supabase/migrations/${f}`, import.meta.url), 'utf8'));

describe.skipIf(!url)('AI credits on several PCs', () => {
  let me = { userId: '', email: '' };
  const ask = (pc: number, replace = false) => issueTesterKey(testerKeyDeps(), me, { replace, place: 'desktop', device: `aaaaaaaa-0000-5000-8000-00000000000${pc}` });
  const on = () => [...keys.values()].filter((k) => !k.off).length;
  const hashOf = (r: Awaited<ReturnType<typeof ask>>) => (r.ok ? r.key.slice(3) : '');

  beforeAll(async () => {
    await db.connect();
    await db.query(`CREATE SCHEMA ${schema}; SET search_path TO ${schema};
      CREATE TABLE users (id uuid primary key, email text);
      CREATE TABLE roles (email text primary key, paused boolean not null default false, five_hour_usd numeric, week_usd numeric, month_usd numeric);`);
    for (const f of ['0004_tester_model_keys.sql', '0006_tester_limits.sql', '0009_month_window.sql', '0014_credit_requests.sql']) await db.query(migration(f));
  });
  afterAll(async () => {
    await db.query(`DROP SCHEMA ${schema} CASCADE`);
    await db.end();
  });
  beforeEach(async () => {
    keys.clear();
    me = { userId: randomUUID(), email: `${randomUUID()}@rig.test` };
    await db.query(`INSERT INTO users VALUES ($1, $2)`, [me.userId, me.email]);
    await db.query(`INSERT INTO roles (email) VALUES ($1)`, [me.email]);
  });

  it('the change keeps the keys there are, may be run twice, and the server before it goes on', async () => {
    const before = `INSERT INTO tester_model_keys (user_id, key_hash, limit_usd, place) VALUES ($1, $2, 1, $3)`;
    for (const h of ['old-pc', 'old-web']) keys.set(h, { usd: 0, off: false });
    await db.query(before, [me.userId, 'old-pc', 'desktop']);
    await db.query(before, [me.userId, 'old-web', 'web']);
    await db.query(migration('0022_credits_on_each_pc.sql'));
    await db.query(migration('0022_credits_on_each_pc.sql'));
    expect((await db.query(`SELECT device FROM tester_model_keys WHERE user_id = $1`, [me.userId])).rows).toEqual([{ device: '' }, { device: '' }]);
    await expect(db.query(before, [me.userId, 'second', 'desktop'])).rejects.toThrow(/unique/);
    // The PC that had the old key goes on, and the next one gets its own.
    expect((await ask(1)).ok).toBe(true);
  });

  it('three PCs work at once, and a fourth takes the place of the first', async () => {
    const first = await ask(1);
    for (const pc of [2, 3]) expect((await ask(pc)).ok).toBe(true);
    expect(on()).toBe(3);
    expect(await ask(2)).toEqual({ ok: false, code: 'already_here' });
    expect(await ask(4)).toEqual({ ok: false, code: 'too_many_pcs' });
    expect((await ask(4, true)).ok).toBe(true);
    expect([keys.get(hashOf(first))!.off, on()]).toEqual([true, 3]);
  });

  it('what they spend together is one person’s limit: no PC more once it is reached', async () => {
    const [a, b] = [await ask(1), await ask(2)];
    keys.get(hashOf(a))!.usd = 0.08;
    keys.get(hashOf(b))!.usd = 0.08; // 0.16 of the 0.15 that five hours may cost, and neither alone
    expect(await ask(3)).toEqual({ ok: false, code: 'limit_reached' });
    // And by the next look the two that were working are paused.
    await ask(3);
    expect([keys.get(hashOf(a))!.off, keys.get(hashOf(b))!.off, keys.size]).toEqual([true, true, 2]);
  });

  it('asked for by eight at the same moment, three at most can spend', async () => {
    await Promise.all([1, 2, 3, 4, 5, 6, 7, 8].map((pc) => ask(pc)));
    expect(on()).toBeLessThanOrEqual(3);
    const { rows } = await db.query(`SELECT count(*)::int AS n FROM tester_model_keys WHERE user_id = $1 AND disabled_at IS NULL`, [me.userId]);
    expect(rows[0].n).toBe(on());
  });
});
