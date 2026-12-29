import Fastify, { type FastifyInstance } from 'fastify';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

/* Asking for AI credits and answering, with the real routes. OpenRouter and the database are stood in for. */

vi.mock('./config.js', () => ({ config: { openrouterManagementKey: 'test', testerFiveHourLimitUsd: 0.15, testerWeekLimitUsd: 0.4, testerMonthlyLimitUsd: 1 } }));

type Row = { id: string; user_id: string; kind: string; note: string | null; state: string; created_at: Date; decided_at: Date | null; decided_by: string | null };
const ID = (n: number) => `00000000-0000-0000-0000-00000000000${n}`;
const EMAILS: Record<string, string> = { sam: 'sam@example.com', boss: 'boss@example.com', mgr: 'mgr@example.com' };
let roles: Record<string, { role: string; five_hour_usd: number | null; week_usd: number | null; month_usd: number | null }> = {};
let asked: Row[] = [];
let logged: string[] = [];
let caps: number[] = [];
let paused = false;
let rolesDown = false;
let meanwhile = () => {}; // what somebody else did just before a change began

vi.mock('./db.js', () => {
  const pool = {
    query: async (sql: string, a: any[] = []) => {
      if (/^SELECT role FROM roles/.test(sql)) return { rows: roles[a[0]] ? [{ role: roles[a[0]]!.role }] : [] };
      if (/^SELECT five_hour_usd/.test(sql)) return { rows: roles[a[0]] ? [roles[a[0]]] : [] };
      if (/^INSERT INTO roles/.test(sql)) {
        if (rolesDown) throw new Error('down');
        roles[a[0]] ??= { role: 'beta_tester', five_hour_usd: null, week_usd: null, month_usd: null };
      }
      if (/^UPDATE roles SET five_hour_usd/.test(sql)) Object.assign(roles[a[0]]!, { five_hour_usd: a[1], week_usd: a[2], month_usd: a[3] });
      if (/^SELECT state, created_at/.test(sql)) return { rows: asked.filter((q) => q.user_id === a[0]).sort((x, y) => +y.created_at - +x.created_at) };
      if (/^INSERT INTO credit_requests/.test(sql) && !asked.some((q) => q.user_id === a[0] && q.state === 'pending'))
        asked.push({ id: ID(asked.length + 1), user_id: a[0], kind: a[1], note: a[2], state: 'pending', created_at: new Date(), decided_at: null, decided_by: null });
      if (/^SELECT q\./.test(sql)) return { rows: asked.filter((q) => a.length === 0 || q.id === a[0]).map((q) => ({ ...q, email: EMAILS[q.user_id], joined_at: new Date() })) };
      if (/^UPDATE credit_requests SET state = \$2/.test(sql)) {
        const q = asked.find((x) => x.id === a[0] && x.state === 'pending');
        if (q) Object.assign(q, { state: a[1], decided_at: new Date(), decided_by: a[2] });
        return { rows: [], rowCount: q ? 1 : 0 };
      }
      if (/^SELECT key_hash/.test(sql)) return { rows: [{ key_hash: 'h1' }] };
      if (/INSERT INTO admin_log/.test(sql)) logged.push(`${a[1]} ${a[2]}`);
      return { rows: [], rowCount: 0 };
    },
  };
  // All or nothing, as the real one.
  const tx = async (f: (c: typeof pool) => Promise<unknown>) => {
    meanwhile();
    const before = { asked: structuredClone(asked), roles: structuredClone(roles), logged: [...logged] };
    try {
      return await f(pool);
    } catch (e) {
      ({ asked, roles, logged } = before);
      throw e;
    }
  };
  return { pool, tx };
});
vi.mock('./tester-limits-db.js', () => ({ usageFor: async () => null, isPaused: async () => paused }));
vi.mock('./tester-keys.js', () => ({ openRouterKeys: () => ({ setLimit: async (_h: string, usd: number) => void caps.push(usd), disable: async () => undefined }) }));

const { doubled, mayAsk, registerCredits } = await import('./credits.js');
let app: FastifyInstance;
let me = 'sam';

beforeEach(() => {
  const plain = { five_hour_usd: null, week_usd: null, month_usd: null };
  roles = { 'boss@example.com': { role: 'admin', ...plain }, 'mgr@example.com': { role: 'manager', ...plain } };
  asked = [];
  logged = [];
  caps = [];
  paused = rolesDown = false;
  meanwhile = () => {};
  me = 'sam';
  app = Fastify();
  app.addHook('preHandler', async (req) => {
    req.principal = { userId: me, email: EMAILS[me] } as never;
  });
  registerCredits(app);
});
afterEach(() => app.close());

const ask = (note = 'For my thesis') => app.inject({ method: 'POST', url: '/credits/request', payload: { note } });
const answer = (id: string, approve: unknown) => app.inject({ method: 'POST', url: `/admin/requests/${id}`, payload: { approve } });
const mine = async () => (await app.inject({ method: 'GET', url: '/credits' })).json();

describe('asking for AI credits', () => {
  it('goes to the people who can answer, and a yes gives them', async () => {
    expect(await mine()).toEqual({ has: false, request: null, can_ask: true });
    expect((await ask()).json()).toMatchObject({ request: { state: 'pending' }, can_ask: false });
    expect((await ask()).statusCode).toBe(409); // once is enough
    me = 'mgr';
    const { requests } = (await app.inject({ method: 'GET', url: '/admin/requests' })).json();
    expect(requests).toMatchObject([{ email: 'sam@example.com', kind: 'first', note: 'For my thesis', state: 'pending' }]);
    expect((await answer(requests[0].id, true)).statusCode).toBe(200);
    expect((await answer(requests[0].id, false)).json().error).toMatch(/answered this one already/);
    me = 'sam';
    expect(await mine()).toMatchObject({ has: true, request: { state: 'approved' }, can_ask: false });
    expect(roles['sam@example.com']!.role).toBe('beta_tester');
    expect(logged).toEqual(['credit.approved sam@example.com']);
  });

  it('somebody with no role can neither see the list nor answer, not even their own', async () => {
    await ask();
    expect((await app.inject({ method: 'GET', url: '/admin/requests' })).statusCode).toBe(403);
    expect((await answer(asked[0]!.id, true)).statusCode).toBe(403);
    expect(roles['sam@example.com']).toBeUndefined();
  });

  it('a no holds for a week', async () => {
    await ask();
    me = 'boss';
    await answer(asked[0]!.id, false);
    me = 'sam';
    expect(await mine()).toMatchObject({ has: false, request: { state: 'declined' }, can_ask: false });
    expect((await ask()).json().error).toMatch(/a week/);
    asked[0]!.decided_at = new Date(Date.now() - 8 * 86_400_000);
    expect((await mine()).can_ask).toBe(true);
  });

  it('more can be asked for while they are used up, and only an admin gives it', async () => {
    roles['sam@example.com'] = { role: 'beta_tester', five_hour_usd: null, week_usd: 1, month_usd: null };
    expect((await ask()).json().error).toMatch(/they’re working/);
    paused = true;
    expect((await ask()).statusCode).toBe(200);
    me = 'mgr';
    expect((await answer(asked[0]!.id, true)).statusCode).toBe(403);
    expect(asked[0]!.state).toBe('pending');
    me = 'boss';
    expect((await answer(asked[0]!.id, true)).statusCode).toBe(200);
    expect(roles['sam@example.com']).toEqual({ role: 'beta_tester', five_hour_usd: 0.3, week_usd: 2, month_usd: 2 });
    expect(caps).toEqual([2]);
  });

  it('a yes that could not be given leaves the request open, and says so', async () => {
    await ask();
    me = 'boss';
    rolesDown = true;
    const r = await answer(asked[0]!.id, true);
    expect(r.statusCode).toBe(502);
    expect(r.json().error).toMatch(/still open/);
    expect(asked[0]!.state).toBe('pending');
    rolesDown = false;
    expect((await answer(asked[0]!.id, true)).statusCode).toBe(200);
  });

  it('a manager removed while their yes was on its way gives nothing', async () => {
    await ask();
    me = 'mgr';
    meanwhile = () => delete roles['mgr@example.com'];
    expect((await answer(asked[0]!.id, true)).statusCode).toBe(403);
    expect(roles['sam@example.com']).toBeUndefined();
    expect([asked[0]!.state, logged]).toEqual(['pending', []]);
  });

  it('refuses what is not an answer or not a request', async () => {
    await ask();
    me = 'boss';
    expect((await answer(asked[0]!.id, 'yes')).statusCode).toBe(400);
    expect((await answer('1; drop table roles', true)).statusCode).toBe(404);
  });
});

describe('the rules on their own', () => {
  it('nobody is given more than an admin may set by hand', () => {
    expect(doubled([null, '3', 80], [0.15, 0.4, 1])).toEqual([0.3, 6, 100]);
  });
  it('a person given credits and then left without may ask afresh', () => {
    expect(mayAsk(Date.now(), false, false, { state: 'approved', at: '2026-12-01T00:00:00Z', answered_at: '2026-12-01T00:00:00Z' })).toEqual({ ok: true, kind: 'first' });
  });
});
