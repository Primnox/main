import Fastify, { type FastifyInstance } from 'fastify';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

/* Taking somebody's role away also switches off the credit key it paid for. The real route, with
   OpenRouter and the database stood in for. */

vi.mock('./config.js', () => ({ config: { openrouterManagementKey: 'test', testerMonthlyLimitUsd: 5 } }));

let roles: Record<string, string> = {};
let keys: { id: string; key_hash: string; disabled: boolean }[] = [];
let logged: string[] = [];
let openRouterUp = true;

let asked: { sql: string; args: unknown[] }[] = [];
let queue: Promise<unknown> = Promise.resolve();
vi.mock('./db.js', () => {
  const pool = {
    query: async (sql: string, args: string[] = []) => {
      asked.push({ sql, args });
      await new Promise((r) => setTimeout(r, 1)); // so that requests sent together do overlap
      if (/^DELETE FROM roles/.test(sql)) delete roles[args[0]!];
      if (/INSERT INTO admin_log/.test(sql)) logged.push(args[1]!);
      if (/UPDATE tester_model_keys SET disabled_at/.test(sql)) keys.find((k) => k.id === args[0])!.disabled = true;
      if (/FROM tester_model_keys k JOIN/.test(sql)) return { rows: keys.filter((k) => !k.disabled) };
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
    disable: async () => {
      if (!openRouterUp) throw new Error('OpenRouter is down');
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
  asked = [];
  openRouterUp = true;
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
