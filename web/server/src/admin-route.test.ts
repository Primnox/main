import Fastify, { type FastifyInstance } from 'fastify';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

/* Taking somebody's role away also switches off the credit key it paid for. The real route, with
   OpenRouter and the database stood in for. */

vi.mock('./config.js', () => ({ config: { openrouterManagementKey: 'test', testerMonthlyLimitUsd: 5 } }));

const PC = 'Primnox desktop 2.0.0-alpha.7 · Windows 11';
/** Somebody who has both, as Postgres gives them. */
const row = {
  email: 'sam+beta@example.com', role: 'beta_tester', joined_at: new Date('2026-09-01T10:00:00Z'), confirmed: true, last_sign_in_at: new Date('2026-09-01T10:00:00Z'),
  has_key: true, month_usd: '0.40', limit_usd: '1', turns_7d: '12', last_turn_at: new Date('2026-12-28T09:00:00Z'), notice_seen: true,
  places: ['desktop', 'web'], web_seen_at: new Date('2026-12-20T09:00:00Z'), pc_seen_at: new Date('2026-12-28T09:00:00Z'), pc: PC,
};
let roles: Record<string, string> = {};
let keys: { id: string; key_hash: string; disabled: boolean }[] = [];
let logged: string[] = [];
let changed: unknown[][] = [];
let openRouterUp = true;
/** Keys that OpenRouter doesn't switch off, though it answers for the others. */
let stuck: string[] = [];
let underWay = 0;
let atOnce = 0;

let asked: { sql: string; args: unknown[] }[] = [];
let queue: Promise<unknown> = Promise.resolve();
vi.mock('./db.js', () => {
  const pool = {
    query: async (sql: string, args: string[] = []) => {
      asked.push({ sql, args });
      await new Promise((r) => setTimeout(r, 1)); // so that requests sent together do overlap
      if (/FULL OUTER JOIN roles/.test(sql)) return { rows: [row] };
      if (/AS accounts/.test(sql)) return { rows: [{ accounts: '4', used_7d: '3', web_7d: '2', pc_7d: '2' }] };
      if (/incognito_days/.test(sql)) throw Object.assign(new Error('no such table'), { code: '42P01' });   // deployed before its migration
      if (/AS pcs FROM devices/.test(sql)) return { rows: [{ label: PC, pcs: '2' }] };
      if (/SELECT label, last_seen_at FROM devices/.test(sql)) return { rows: [{ label: PC, last_seen_at: new Date('2026-12-28T09:00:00Z') }] };
      if (/^DELETE FROM roles/.test(sql)) delete roles[args[0]!];
      if (/INSERT INTO admin_log/.test(sql)) logged.push(args[1]!);
      if (/UPDATE tester_model_keys SET disabled_at/.test(sql)) keys.find((k) => k.id === args[0])!.disabled = true;
      if (/FROM tester_model_keys k JOIN/.test(sql)) return { rows: keys.filter((k) => !k.disabled) };
      if (/^UPDATE roles SET/.test(sql)) {
        if (roles[args[0]!]) changed.push(args);
        return { rows: [], rowCount: roles[args[0]!] ? 1 : 0 };
      }
      if (/FROM roles/.test(sql)) return { rows: roles[args[0]!] ? [{ role: roles[args[0]!] }] : [] };
      if (/^INSERT INTO roles/.test(sql)) roles[args[0]!] = args[1]!;
      if (/FROM auth\.users WHERE lower/.test(sql) || /FROM beta_notice/.test(sql)) return { rows: [{ id: 'u9' }] };
      return { rows: [], rowCount: 0 };
    },
  };
  // One transaction at a time, once it asks for the lock: what pg_advisory_xact_lock does.
  const tx = async (f: (c: unknown) => Promise<unknown>) => {
    let free = () => undefined as void;
    const c = {
      query: async (sql: string, args?: string[]) => {
        if (!/pg_advisory_xact_lock/.test(sql)) return pool.query(sql, args);
        const before = queue;
        queue = new Promise<void>((r) => (free = r));
        await before;
        return { rows: [] };
      },
    };
    try {
      return await f(c);
    } finally {
      free();
    }
  };
  return { pool, tx };
});
vi.mock('./tester-limits-db.js', () => ({ usageFor: async () => null }));
vi.mock('./tester-keys.js', () => ({
  openRouterKeys: () => ({
    disable: async (hash: string) => {
      atOnce = Math.max(atOnce, ++underWay);
      await new Promise((r) => setTimeout(r, 5));
      underWay--;
      if (!openRouterUp || stuck.includes(hash)) throw new Error('OpenRouter is down');
    },
  }),
  spentBy: async () => 0,
}));

const { registerAdmin } = await import('./admin.js');
let app: FastifyInstance;

beforeEach(() => {
  roles = { 'boss@example.com': 'admin', 'sam+beta@example.com': 'beta_tester' };
  keys = [{ id: 'k1', key_hash: 'h1', disabled: false }];
  logged = [];
  changed = [];
  stuck = [];
  asked = [];
  openRouterUp = true;
  atOnce = 0;
  app = Fastify();
  app.addHook('preHandler', async (req) => {
    req.principal = { userId: 'u1', email: req.headers['x-as'] ?? 'boss@example.com' } as never;
  });
  registerAdmin(app);
});
afterEach(() => app.close());

const removeRole = (email: string) =>
  app.inject({ method: 'PUT', url: `/admin/people/${encodeURIComponent(email)}`, payload: { role: null } });

describe('taking a role away', () => {
  it('tries the key again when OpenRouter was down the first time', async () => {
    openRouterUp = false;
    const first = await removeRole('sam+beta@example.com');
    expect(first.statusCode).toBe(502);
    expect(first.json().error).toMatch(/Try again in a minute/);
    expect(keys[0]!.disabled).toBe(false);

    expect((await removeRole('sam+beta@example.com')).statusCode).toBe(502); // still down: still said
    openRouterUp = true;
    expect((await removeRole('sam+beta@example.com')).statusCode).toBe(200);
    expect(keys[0]!.disabled).toBe(true);
    expect(logged).toEqual(['role.removed']); // once, however many tries
  });

  it('an address with a stray percent sign is a wrong address, not a server error', async () => {
    const r = await app.inject({ method: 'GET', url: '/admin/people/50%25off' });
    expect(r.statusCode).toBe(400);
    expect(r.json().error).toMatch(/doesn’t look like an email/);
  });
});

describe('a fresh key', () => {
  const fresh = () => app.inject({ method: 'POST', url: '/admin/people/sam%2Bbeta@example.com/fresh-key', payload: {} });

  it('says when only one of two went off, and writes that down: that person has lost a working key', async () => {
    keys.push({ id: 'k2', key_hash: 'h2', disabled: false });
    stuck = ['h2'];
    const half = await fresh();
    expect([half.statusCode, half.json().error]).toEqual([502, expect.stringMatching(/^One of their two keys is off.*Try again in a minute\.$/)]);
    expect([keys.map((k) => k.disabled), logged]).toEqual([[true, false], ['credit.fresh_key']]);

    stuck = [];
    expect((await fresh()).json()).toEqual({ ok: true, retired: 1 });
    expect([keys.every((k) => k.disabled), logged.length]).toEqual([true, 2]);
  });

  it('that switched nothing off leaves no line saying that it was given', async () => {
    openRouterUp = false;
    const r = await fresh();
    expect([r.statusCode, r.json().error, logged]).toEqual([502, 'OpenRouter didn’t switch the old key off. Try again in a minute.', []]);
  });
});

describe('changing somebody’s AI credits', () => {
  const credit = (as: string, payload: object, email = 'sam+beta@example.com') =>
    app.inject({ method: 'PUT', url: `/admin/people/${encodeURIComponent(email)}/credit`, headers: { 'x-as': as }, payload });

  it('keeps the change and the line about it', async () => {
    expect((await credit('boss@example.com', { paused: true })).statusCode).toBe(200);
    expect([changed.length, changed[0]![1], logged]).toEqual([1, true, ['credit.changed']]);
  });

  it('is not for an admin whose role is being taken away at that moment', async () => {
    for (let i = 0; i < 10; i++) {
      roles['ann@example.com'] = 'admin';
      changed = [];
      const [gone, change] = await Promise.all([
        app.inject({ method: 'PUT', url: '/admin/people/ann@example.com', payload: { role: null } }),
        credit('ann@example.com', { limits: { month_usd: 100 } }),
      ]);
      // Whoever was first: a change that came after the role went is refused, and leaves nothing.
      expect([gone.statusCode, changed.length]).toEqual([200, change.statusCode === 200 ? 1 : 0]);
      const at = (sql: RegExp) => asked.map((a) => sql.test(a.sql)).lastIndexOf(true);
      if (changed.length) expect(at(/^UPDATE roles SET/)).toBeLessThan(at(/^DELETE FROM roles/));
      asked = [];
    }
  });

  it('doesn’t say "saved" for somebody who has no role to save it on', async () => {
    delete roles['sam+beta@example.com'];
    const r = await credit('boss@example.com', { paused: true });
    expect([r.statusCode, r.json().error, logged]).toEqual([400, 'Give them a role first: AI credits come with a role.', []]);
  });
});

describe('two people changing roles at the same moment', () => {
  const give = (as: string, email: string, role: string | null) =>
    app.inject({ method: 'PUT', url: `/admin/people/${encodeURIComponent(email)}`, headers: { 'x-as': as }, payload: { role } });

  it('a manager can’t undo an admin’s promotion by clicking along with it', async () => {
    roles['mia@example.com'] = 'manager';
    for (let i = 0; i < 10; i++) {
      const e = `new${i}@example.com`;
      const [admin] = await Promise.all([give('boss@example.com', e, 'admin'), give('mia@example.com', e, 'beta_tester')]);
      expect([admin.statusCode, roles[e]]).toEqual([200, 'admin']);
    }
  });

  it('two admins removing each other leave one', async () => {
    roles['ann@example.com'] = 'admin';
    const both = await Promise.all([give('boss@example.com', 'ann@example.com', null), give('ann@example.com', 'boss@example.com', null)]);
    expect(both.map((r) => r.statusCode).sort()).toEqual([200, 403]);
    expect(Object.values(roles).filter((r) => r === 'admin')).toHaveLength(1);
  });

  it('an invitation goes by the same rules', async () => {
    roles['mia@example.com'] = 'manager';
    const invite = (as: string, role: string) => app.inject({ method: 'POST', url: '/admin/invite', headers: { 'x-as': as }, payload: { email: 'boss@example.com', role } });
    expect((await invite('mia@example.com', 'beta_tester')).statusCode).toBe(403);
    expect((await app.inject({ method: 'POST', url: '/admin/invite', payload: { email: 'Neu@example.com', role: 'beta_tester' } })).json()).toEqual({ email: 'neu@example.com', role: 'beta_tester' });
    expect([roles['boss@example.com'], roles['neu@example.com'], logged]).toEqual(['admin', 'beta_tester', ['invited']]);
  });
});

it('somebody’s chats are read up to a size: 6 MB of them, as stored, were 486 when an admin opened them', async () => {
  const r = await app.inject({ url: '/admin/people/sam%2Bbeta@example.com/chats' });
  expect(r.statusCode).toBe(200);
  const q = asked.find((a) => /FROM records/.test(a.sql))!;
  expect(q.sql).toMatch(/octet_length\(body\)[\s\S]*run <= \$2/);
  expect(q.args[1]).toBe(32 * 1024 * 1024);
});

describe('one picture of a person, wherever they use Primnox', () => {
  it('says which places they have AI credits in, when each was last used, and what their PC runs', async () => {
    const { people } = (await app.inject({ url: '/admin/people' })).json();
    expect(people[0]).toMatchObject({ places: ['desktop', 'web'], web_seen_at: '2026-12-20T09:00:00.000Z', pc_seen_at: '2026-12-28T09:00:00.000Z', pc: PC, turns_7d: 12 });
    const one = (await app.inject({ url: '/admin/people/sam%2Bbeta@example.com' })).json();
    expect(one.pcs).toEqual([{ label: PC, last_seen_at: '2026-12-28T09:00:00.000Z' }]);
  });

  it('counts somebody who uses both once, and says which builds run', async () => {
    const o = (await app.inject({ url: '/admin/overview' })).json();
    expect(o.people).toMatchObject({ accounts: 4, used_7d: 3, web_7d: 2, pc_7d: 2 });
    expect(o.builds).toEqual([{ label: PC, pcs: 2 }]);
  });

  it('a fresh key switches the web’s and the PC’s off together, not one after the other', async () => {
    keys.push({ id: 'k2', key_hash: 'h2', disabled: false });
    const r = await app.inject({ method: 'POST', url: '/admin/people/sam%2Bbeta@example.com/fresh-key', payload: {} });
    expect(r.json()).toEqual({ ok: true, retired: 2 });
    expect([keys.every((k) => k.disabled), atOnce]).toEqual([true, 2]);
  });
});
