import Fastify, { type FastifyInstance } from 'fastify';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

/* Taking somebody's role away also switches off the credit key it paid for. The real route, with
   OpenRouter and the database stood in for. */

vi.mock('./config.js', () => ({ config: { openrouterManagementKey: 'test', testerMonthlyLimitUsd: 5 } }));

let roles: Record<string, string> = {};
let keys: { id: string; key_hash: string; disabled: boolean }[] = [];
let logged: string[] = [];
let openRouterUp = true;

vi.mock('./db.js', () => ({
  pool: {
    query: async (sql: string, args: string[] = []) => {
      if (/^DELETE FROM roles/.test(sql)) delete roles[args[0]!];
      if (/INSERT INTO admin_log/.test(sql)) logged.push(args[1]!);
      if (/UPDATE tester_model_keys SET disabled_at/.test(sql)) keys.find((k) => k.id === args[0])!.disabled = true;
      if (/FROM tester_model_keys k JOIN/.test(sql)) return { rows: keys.filter((k) => !k.disabled) };
      if (/percentile_cont\(0\.95\).*AS total_p95_ms/.test(sql))
        return { rows: [{ turns: '10', failed: '1', first_token_ms: '910.4', first_token_p95_ms: 4200.6, total_ms: null, total_p95_ms: null }] };
      if (/percentile_cont/.test(sql)) return { rows: [{ model: 'm', turns: '10', failed: '1', first_token_ms: '910.4', first_token_p95_ms: 4200.6 }] };
      if (/FROM roles/.test(sql)) return { rows: roles[args[0]!] ? [{ role: roles[args[0]!] }] : [] };
      return { rows: [], rowCount: 0 };
    },
  },
}));
vi.mock('./tester-limits-db.js', () => ({ usageFor: async () => null }));
vi.mock('./tester-keys.js', () => ({
  openRouterKeys: () => ({
    disable: async () => {
      if (!openRouterUp) throw new Error('OpenRouter is down');
    },
  }),
}));

const { registerAdmin } = await import('./admin.js');
let app: FastifyInstance;

beforeEach(() => {
  roles = { 'boss@example.com': 'admin', 'sam+beta@example.com': 'beta_tester' };
  keys = [{ id: 'k1', key_hash: 'h1', disabled: false }];
  logged = [];
  openRouterUp = true;
  app = Fastify();
  app.addHook('preHandler', async (req) => {
    req.principal = { userId: 'u1', email: 'boss@example.com' } as never;
  });
  registerAdmin(app);
});
afterEach(() => app.close());

describe('how long replies take', () => {
  it('says what 95 in 100 stayed within, beside the average', async () => {
    const o = (await app.inject({ method: 'GET', url: '/admin/overview' })).json();
    expect(o.replies_7d).toMatchObject({ first_token_ms: 910, first_token_p95_ms: 4201, total_ms: null, total_p95_ms: null });
    expect(o.models[0]).toMatchObject({ model: 'm', first_token_p95_ms: 4201 });
  });
});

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
