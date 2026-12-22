import { generateKeyPairSync } from 'node:crypto';
import Fastify, { type FastifyInstance } from 'fastify';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

/* Whose repository the sync writes to. Installation ids are small sequential numbers and this
   server holds the App key, so an id taken as given let anybody signed in name somebody else's:
   the reply told them its repository and the next sync wrote into it. The real routes, with only
   GitHub, the database and the sign-in check stood in for. */

vi.mock('./config.js', () => ({
  config: {
    githubAppId: '1', githubAppClientId: 'cid', githubAppClientSecret: 'cs', clientOrigin: '*', webUrl: '', docsSecret: '',
    githubAppPrivateKey: generateKeyPairSync('rsa', {
      modulusLength: 2048,
      privateKeyEncoding: { type: 'pkcs1', format: 'pem' },
      publicKeyEncoding: { type: 'spki', format: 'pem' },
    }).privateKey,
    rateLimitPerMin: 0,
  },
}));
const rows: unknown[][] = [];
let stored: unknown[] = [];
vi.mock('./db.js', () => ({
  pool: { query: async (sql: string, args: unknown[]) => {
    if (/INSERT INTO github_connection/.test(sql)) rows.push(args);
    return { rows: /FROM github_connection/.test(sql) ? stored : [], rowCount: 0 };
  } },
  tx: async () => undefined,
}));
vi.mock('./auth.js', () => ({
  requireAuth: async (req: { principal?: unknown }) => {
    req.principal = { userId: 'attacker' };
  },
}));

const { registerRoutes } = await import('./routes.js');
const { githubClientFor, pickInstallation } = await import('./github-connection.js');

const MINE = 1001;
const VICTIMS = 424242;
let calls: { path: string; body: unknown }[] = [];
let app: FastifyInstance;

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), { status, headers: { 'content-type': 'application/json' } });

beforeEach(() => {
  calls = [];
  rows.length = 0;
  stored = [];
  vi.stubGlobal('fetch', async (url: string | URL | Request, init?: RequestInit) => {
    const u = new URL(typeof url === 'string' ? url : url instanceof URL ? url.href : url.url);
    calls.push({ path: u.pathname, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    if (u.pathname === '/login/oauth/access_token') return json({ access_token: 'ghu_attacker' });
    if (u.pathname === '/user') return json({ login: 'attacker' });
    if (u.pathname === '/user/installations') return json({ total_count: 1, installations: [{ id: MINE, app_id: 1 }] });
    if (u.pathname === '/repos/attacker/primnox-data') return json({ id: 7, full_name: 'attacker/primnox-data' });
    if (/\/access_tokens$/.test(u.pathname)) {
      return json({ token: 'ghs_x', expires_at: new Date(Date.now() + 3.6e6).toISOString(), permissions: {} }, 201);
    }
    if (u.pathname === '/installation/repositories') {
      return json({ total_count: 2, repositories: [{ id: 3, full_name: 'attacker/other' }, { id: 7, full_name: 'attacker/primnox-data' }] });
    }
    return json({});
  });
  app = Fastify();
  registerRoutes(app, { sync: { flush: async () => undefined } } as never);
});
afterEach(async () => {
  vi.unstubAllGlobals();
  await app.close();
});

const connect = (payload: object) => app.inject({ method: 'POST', url: '/github/connect', payload });

describe('connecting GitHub', () => {
  it('refuses an installation id with nothing to say whose it is, and asks GitHub for no token', async () => {
    const r = await connect({ installation_id: String(VICTIMS) });
    expect(r.statusCode).toBe(400);
    expect(calls).toEqual([]);
    expect(rows).toEqual([]);
  });

  it('refuses somebody else’s installation sent with the person’s own code', async () => {
    const r = await connect({ code: 'mine', installation_id: String(VICTIMS) });
    expect(r.statusCode).toBe(400);
    expect(r.json().error).toMatch(/isn’t one your GitHub account can use/);
    expect(rows).toEqual([]);
    expect(calls.some((c) => c.path.includes(String(VICTIMS)))).toBe(false);
  });

  it('connects the person’s own, named or not', async () => {
    for (const payload of [{ code: 'mine', installation_id: String(MINE) }, { code: 'mine' }]) {
      const r = await connect(payload);
      expect(r.json()).toEqual({ connected: true, repo_full_name: 'attacker/primnox-data' });
    }
    expect(rows).toEqual([
      ['attacker', String(MINE), '7', 'attacker/primnox-data'],
      ['attacker', String(MINE), '7', 'attacker/primnox-data'],
    ]);
  });

  it('only counts installations of this app', () => {
    const theirs = [{ id: 5, app_id: 99 }, { id: MINE, app_id: 1 }];
    expect(pickInstallation(theirs, '1', undefined)).toBe(String(MINE));
    expect(() => pickInstallation(theirs, '1', '5')).toThrow(/isn’t one/);
  });

  it('syncs with a token for the connected repository alone, whatever else the installation covers', async () => {
    stored = [{ installation_id: String(MINE), repo_id: '7', repo_full_name: 'attacker/primnox-data', status: 'connected' }];
    const c = (await githubClientFor('attacker')) as unknown as { owner?: string; repo?: string; opts?: { repo: string } };
    expect(calls[0]!.body).toMatchObject({ repository_ids: [7] });
    expect(JSON.stringify(c)).toContain('primnox-data');
    expect(JSON.stringify(c)).not.toContain('"other"');
  });
});
