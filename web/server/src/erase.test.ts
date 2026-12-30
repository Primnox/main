import { readFileSync, readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import Fastify, { type FastifyInstance } from 'fastify';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

/* POST /account/delete: the account and everything of its owner's. The real route; the database, OpenRouter and the sign-in
   check are stood in for. */

const ME = '11111111-2222-4333-8444-555555555555';
const EMAIL = 'sam@example.com';
let ran: { sql: string; args: unknown[] }[] = [];
let role: string | null = null;
let failing: RegExp | null = null;
let openRouterUp = true;
let files: 'none' | 'gone' | 'stay' = 'none';
let gone: string[] = [];

vi.mock('./config.js', () => ({ config: { rateLimitPerMin: 0, accountRoomMb: 0, accountFilesMb: 0, webUrl: 'https://web.test', openrouterManagementKey: 'm' } }));
vi.mock('./db.js', () => {
  const pool = {
    query: async (sql: string, args: unknown[] = []) => {
      if (failing?.test(sql)) throw Object.assign(new Error('no'), { code: '57014' });
      if (/^(DELETE|UPDATE)/.test(sql)) ran.push({ sql, args });
      if (/^DELETE FROM roles/.test(sql)) role = null;
      if (/SELECT role FROM roles/.test(sql)) return { rows: role ? [{ role }] : [] };
      if (/FROM tester_model_keys k JOIN/.test(sql)) return { rows: [{ id: 'k1', key_hash: 'h1' }] };
      if (/FROM auth\.sessions WHERE user_id/.test(sql)) return { rows: [{ id: 'phone', created_at: new Date(), last_used: null, user_agent: null }, { id: 'this', created_at: new Date(), last_used: null, user_agent: null }] };
      return { rows: [], rowCount: 0 };
    },
  };
  return { pool, tx: async (f: (c: unknown) => unknown) => f(pool) };
});
vi.mock('./auth.js', () => ({
  requireAuth: async (req: { principal?: unknown }) => {
    req.principal = { userId: ME, email: EMAIL, sessionId: 'this' };
  },
}));
vi.mock('./r2.js', async (real) => ({
  ...(await real<typeof import('./r2.js')>()),
  r2FromEnv: () => (files === 'none' ? null : { accountId: 'a', accessKeyId: 'k', secretAccessKey: 's', bucket: 'b' }),
  emptyR2Folder: async () => {
    if (files === 'stay') throw new Error('R2 kept 1 of 1');
  },
}));

const { registerRoutes } = await import('./routes.js');
const { ACCOUNT, DATA } = await import('./erase.js');
const { onSessionGone } = await import('./devices.js');
onSessionGone((id) => gone.push(id));

let app: FastifyInstance;
const start = () => {
  app = Fastify();
  registerRoutes(app, { sync: { schedule: () => undefined, flush: async () => undefined } } as never);
};
beforeEach(() => {
  ran = [];
  gone = [];
  role = null;
  failing = null;
  openRouterUp = true;
  files = 'none';
  vi.stubGlobal('fetch', async () => (openRouterUp ? Response.json({ data: { usage: 0.1 } }) : new Response('down', { status: 503 })));
  start();
});
afterEach(async () => {
  vi.unstubAllGlobals();
  await app.close();
});

const ask = (payload: object) => app.inject({ method: 'POST', url: '/account/delete', payload });
const cleared = () => ran.map((r) => /^DELETE FROM ([\w.]+) WHERE/.exec(r.sql)?.[1]).filter((t): t is string => !!t);

describe('the two lists', () => {
  it('have every table the migrations give a person’s rows', () => {
    const dir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../supabase/migrations');
    const sql = readdirSync(dir).filter((f) => f.endsWith('.sql')).sort().map((f) => readFileSync(path.join(dir, f), 'utf8').replace(/--.*$/gm, '')).join('\n');
    const theirs = [...sql.matchAll(/create table (?:if not exists )?(\w+) \(([\s\S]*?)\n\);/gi)].filter((m) => /^\s*user_id\s/m.test(m[2]!)).map((m) => m[1]!);
    expect(theirs.length).toBeGreaterThan(20);
    expect([...DATA, ...ACCOUNT].sort()).toEqual([...new Set(theirs)].sort());
  });
});

describe('deleting an account', () => {
  it('takes everything, the sign-in last, and closes every device at once', async () => {
    role = 'beta_tester';
    const r = await ask({ email: ' Sam@Example.com ' });
    expect([r.statusCode, r.json()]).toEqual([200, { ok: true }]);
    expect(cleared()).toEqual(['roles', ...DATA, ...ACCOUNT, 'beta_testers', 'auth.users']);
    for (const { sql, args } of ran) if (/user_id = \$1/.test(sql)) expect(args[0]).toBe(ME);
    expect(gone.sort()).toEqual(['phone', 'this']);
  });

  it('switches their AI credits key off before it forgets it', async () => {
    await ask({ email: EMAIL });
    const at = (re: RegExp) => ran.findIndex((r) => re.test(r.sql));
    expect(at(/^UPDATE tester_model_keys SET disabled_at/)).toBeGreaterThan(-1);
    expect(at(/^UPDATE tester_model_keys SET disabled_at/)).toBeLessThan(at(/^DELETE FROM tester_model_keys/));
  });

  it('leaves no address in other people’s rows or in the log', async () => {
    await ask({ email: EMAIL });
    const renamed = ran.filter((r) => /^UPDATE/.test(r.sql) && r.args[0] === EMAIL);
    expect(renamed.map((r) => r.sql.split(' ').slice(1, 4).join(' '))).toEqual(['roles SET added_by', 'credit_requests SET decided_by', 'admin_log SET actor', 'admin_log SET target']);
    for (const r of renamed) expect(r.args[1]).toBe('deleted account 11111111');
  });

  it.each([{}, { email: '' }, { email: 'somebody@else.com' }, { email: 7 }])('does nothing without the address typed right (%j)', async (body) => {
    const r = await ask(body);
    expect(r.statusCode).toBe(400);
    expect(r.json().error).toMatch(/nothing was deleted/);
    expect(ran).toEqual([]);
  });

  it('asked first whether it would, says so and touches nothing', async () => {
    expect((await ask({ email: EMAIL, check: true })).statusCode).toBe(200);
    role = 'admin';
    for (const body of [{ email: EMAIL, check: true }, { email: EMAIL }]) {
      const r = await ask(body);
      expect(r.statusCode).toBe(409);
      expect(r.json().error).toMatch(/You’re an admin/);
    }
    expect(ran).toEqual([]);
    expect(gone).toEqual([]);
  });

  /* The account has to outlive whatever is left, or nobody could ask again. */
  it.each([
    ['a table', () => (failing = /^DELETE FROM records /)],
    ['a table of the account’s', () => (failing = /^DELETE FROM devices /)],
    ['the log', () => (failing = /^UPDATE admin_log SET actor/)],
    ['a key that OpenRouter still takes', () => (openRouterUp = false)],
    ['the sign-in', () => (failing = /^DELETE FROM auth\.users/)],
  ])('with %s left, says so, keeps the account, and does the rest when asked again', async (_, breaks) => {
    breaks();
    const r = await ask({ email: EMAIL });
    expect(r.statusCode).toBe(500);
    expect(r.json().error).toMatch(/your account is still here. Try again/);
    expect(cleared()).not.toContain('auth.users');
    expect(gone).toEqual([]);
    failing = null;
    openRouterUp = true;
    expect((await ask({ email: EMAIL })).statusCode).toBe(200);
    expect(cleared().at(-1)).toBe('auth.users');
  });

  it('with a key still on, keeps the row that names it', async () => {
    openRouterUp = false;
    await ask({ email: EMAIL });
    expect(cleared()).not.toContain('tester_model_keys');
  });

  it('with a file left in R2 too', async () => {
    await app.close();
    files = 'stay';
    start();
    expect((await ask({ email: EMAIL })).statusCode).toBe(500);
    expect(cleared()).not.toContain('auth.users');
  });
});
