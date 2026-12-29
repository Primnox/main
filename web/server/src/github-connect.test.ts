import { generateKeyPairSync } from 'node:crypto';
import Fastify, { type FastifyInstance } from 'fastify';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

/* Whose repository the sync writes to. Installation ids are small sequential numbers and this
   server holds the App key, so an id taken as given let anybody signed in name somebody else's:
   the reply told them its repository and the next sync wrote into it. The real routes, with only
   GitHub, the database and the sign-in check stood in for. */

vi.mock('./config.js', () => ({
  config: {
    githubAppId: '1', githubAppClientId: 'cid', githubAppClientSecret: 'cs', clientOrigins: ['*'], webUrl: '', docsSecret: '',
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
let isPrivate: boolean | undefined;
let codeAnswer: { status: number; body: unknown };
let app: FastifyInstance;

const json = (b: unknown, status = 200) =>
  new Response(JSON.stringify(b), { status, headers: { 'content-type': 'application/json' } });

beforeEach(() => {
  calls = [];
  isPrivate = true;
  codeAnswer = { status: 200, body: { access_token: 'ghu_attacker' } };
  rows.length = 0;
  stored = [];
  vi.stubGlobal('fetch', async (url: string | URL | Request, init?: RequestInit) => {
    const u = new URL(typeof url === 'string' ? url : url instanceof URL ? url.href : url.url);
    calls.push({ path: u.pathname, body: init?.body ? JSON.parse(String(init.body)) : undefined });
    if (u.pathname === '/login/oauth/access_token') return json(codeAnswer.body, codeAnswer.status);
    if (u.pathname === '/user') return json({ login: 'attacker' });
    if (u.pathname === '/user/installations') return json({ total_count: 1, installations: [{ id: MINE, app_id: 1 }] });
    if (u.pathname === '/repos/attacker/primnox-data') return json({ id: 7, full_name: 'attacker/primnox-data', private: isPrivate });
    if (/\/access_tokens$/.test(u.pathname)) {
      return json({ token: 'ghs_x', expires_at: new Date(Date.now() + 3.6e6).toISOString(), permissions: {} }, 201);
    }
    if (u.pathname === '/installation/repositories') {
      return json({ total_count: 2, repositories: [{ id: 3, full_name: 'attacker/other' }, { id: 7, full_name: 'attacker/primnox-data', private: isPrivate }] });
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

  /* The web took any repository called primnox-data. In a public one anybody could fetch the vault, and one without a
     passphrase of its own opens with the app's built-in one. The desktop app refused it from the start. */
  it.each([false, undefined])('refuses a repository that is public or doesn’t say (private: %s), and stores nothing', async (said) => {
    isPrivate = said;
    const r = await connect({ code: 'mine' });
    expect(r.statusCode).toBe(400);
    expect(r.json().error).toBe('attacker/primnox-data is public. Primnox only backs up to a private repository: make it private on GitHub, then connect again.');
    expect(rows).toEqual([]);
  });

  it('writes nothing into one that was made public since, and goes on once it is private', async () => {
    stored = [{ installation_id: String(MINE), repo_id: '7', repo_full_name: 'attacker/primnox-data', status: 'connected' }];
    isPrivate = false;
    await expect(githubClientFor('attacker')).rejects.toThrow(/is public\. Primnox only backs up to a private repository/);
    isPrivate = true;
    expect(await githubClientFor('attacker')).not.toBeNull();
  });

  it('keeps GitHub’s and the server’s own errors in the log', async () => {
    codeAnswer = { status: 500, body: { error: 'server_error', error_description: 'secret-ish detail at 10.0.0.3' } };
    const r = await connect({ code: 'mine' });
    expect([r.statusCode, r.json().error]).toEqual([502, 'Primnox couldn’t connect to GitHub just now. Try again in a minute.']);
    codeAnswer = { status: 200, body: { error: 'bad_verification_code', error_description: 'The code passed is incorrect or expired.' } };
    const late = await connect({ code: 'old' });
    expect([late.statusCode, late.json().error]).toEqual([400, 'GitHub’s sign-in took too long or was already used. Connect GitHub again from Settings.']);
  });
});
