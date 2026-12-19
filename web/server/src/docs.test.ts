import { mkdtempSync, mkdirSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import Fastify, { type FastifyInstance } from 'fastify';
import { beforeEach, describe, expect, it } from 'vitest';
import type { Role } from './admin-rules.js';
import { DocsGate, docsFile, registerDocsSite, registerDocsTicket } from './docs.js';

const ROLES: Record<string, Role> = { 'boss@example.com': 'admin', 'mgr@example.com': 'manager', 'tess@example.com': 'beta_tester' };

let dir: string;
let roles: Record<string, Role>;
let now: number;
let app: FastifyInstance;

beforeEach(async () => {
  dir = mkdtempSync(path.join(tmpdir(), 'docs-'));
  writeFileSync(path.join(dir, 'index.html'), '<h1>Docs home</h1>');
  writeFileSync(path.join(dir, 'chat.html'), '<h1>Chat</h1>');
  mkdirSync(path.join(dir, 'assets'));
  writeFileSync(path.join(dir, 'assets', 'site.css'), 'body{}');
  writeFileSync(path.join(path.dirname(dir), 'secret.txt'), 'outside');
  roles = { ...ROLES };
  now = 1_000_000;
  const gate = new DocsGate({ secret: 'test-secret', roleOf: async (e) => roles[e] ?? null, webUrl: 'https://web.example', now: () => now });
  app = Fastify();
  registerDocsSite(app, gate, { dir, webUrl: 'https://web.example' });
  app.register(async (r) => {
    // Stands in for requireAuth: the test says who is signed in.
    r.addHook('preHandler', async (req) => {
      const email = req.headers['x-test-email'];
      if (typeof email === 'string') req.principal = { userId: 'u1', email };
    });
    registerDocsTicket(r, gate);
  });
  await app.ready();
});

async function ticketFor(email: string) {
  return app.inject({ method: 'POST', url: '/docs/ticket', headers: { 'x-test-email': email } });
}

async function enterAs(email: string): Promise<string> {
  const t = await ticketFor(email);
  expect(t.statusCode).toBe(200);
  const e = await app.inject({ method: 'GET', url: t.json().path });
  expect(e.statusCode).toBe(302);
  expect(e.headers.location).toBe('/docs/');
  const cookie = String(e.headers['set-cookie']);
  expect(cookie).toMatch(/HttpOnly/);
  expect(cookie).toMatch(/Path=\/docs/);
  return cookie.split(';')[0]!;
}

describe('the docs, for admins and managers', () => {
  it('lets an admin and a manager in', async () => {
    for (const who of ['boss@example.com', 'MGR@example.com ']) {
      const cookie = await enterAs(who.trim().toLowerCase());
      const page = await app.inject({ method: 'GET', url: '/docs/', headers: { cookie } });
      expect(page.statusCode).toBe(200);
      expect(page.body).toContain('Docs home');
      expect(page.headers['content-type']).toMatch(/text\/html/);
      const css = await app.inject({ method: 'GET', url: '/docs/assets/site.css', headers: { cookie } });
      expect(css.headers['content-type']).toMatch(/text\/css/);
    }
  });

  it('gives a beta tester, or nobody signed in, no ticket', async () => {
    expect((await ticketFor('tess@example.com')).statusCode).toBe(403);
    expect((await ticketFor('stranger@example.com')).statusCode).toBe(403);
    expect((await app.inject({ method: 'POST', url: '/docs/ticket' })).statusCode).toBe(403);
  });

  it('refuses a page with no cookie, a forged one, or one of the wrong kind', async () => {
    const none = await app.inject({ method: 'GET', url: '/docs/chat.html' });
    expect(none.statusCode).toBe(403);
    expect(none.body).toContain('admins and managers');
    expect(none.body).not.toContain('<h1>Chat</h1>');
    const forged = await app.inject({ method: 'GET', url: '/docs/chat.html', headers: { cookie: 'pnx_docs=eyJrIjoicGFzcyJ9.AAAA' } });
    expect(forged.statusCode).toBe(403);
    // A ticket isn't a pass, even though both are signed with the same key.
    const t = (await ticketFor('boss@example.com')).json().path.split('t=')[1];
    const swapped = await app.inject({ method: 'GET', url: '/docs/chat.html', headers: { cookie: `pnx_docs=${decodeURIComponent(t)}` } });
    expect(swapped.statusCode).toBe(403);
  });

  it('uses a ticket once, and only within a minute', async () => {
    const path1 = (await ticketFor('boss@example.com')).json().path;
    expect((await app.inject({ method: 'GET', url: path1 })).statusCode).toBe(302);
    expect((await app.inject({ method: 'GET', url: path1 })).statusCode).toBe(403);
    const path2 = (await ticketFor('boss@example.com')).json().path;
    now += 61_000;
    const late = await app.inject({ method: 'GET', url: path2 });
    expect(late.statusCode).toBe(403);
    expect(late.body).toContain('more than a minute old');
  });

  it('shuts someone out within a minute of their role being taken away', async () => {
    const cookie = await enterAs('mgr@example.com');
    delete roles['mgr@example.com'];
    // Still cached for the minute…
    expect((await app.inject({ method: 'GET', url: '/docs/chat.html', headers: { cookie } })).statusCode).toBe(200);
    now += 61_000;
    expect((await app.inject({ method: 'GET', url: '/docs/chat.html', headers: { cookie } })).statusCode).toBe(403);
  });

  it('lets a pass run out after eight hours', async () => {
    const cookie = await enterAs('boss@example.com');
    now += 8 * 3600 * 1000 + 1;
    expect((await app.inject({ method: 'GET', url: '/docs/', headers: { cookie } })).statusCode).toBe(403);
  });

  it('never serves a file outside the docs folder', async () => {
    const cookie = await enterAs('boss@example.com');
    for (const url of ['/docs/../secret.txt', '/docs/%2e%2e/secret.txt', '/docs/assets/..%2f..%2fsecret.txt', '/docs/..%5csecret.txt']) {
      const r = await app.inject({ method: 'GET', url, headers: { cookie } });
      expect(r.body).not.toContain('outside');
    }
    expect(docsFile(dir, '../secret.txt')).toBeNull();
    expect(docsFile(dir, '%2e%2e/secret.txt')).toBeNull();
    expect(docsFile(dir, 'a%00b')).toBeNull();
    expect(docsFile(dir, 'chat.html')).toBe(path.join(dir, 'chat.html'));
    expect(docsFile(dir, '')).toBe(path.join(dir, 'index.html'));
  });

  it('sends /docs to /docs/, and answers a missing page in words', async () => {
    expect((await app.inject({ method: 'GET', url: '/docs' })).headers.location).toBe('/docs/');
    const cookie = await enterAs('boss@example.com');
    const missing = await app.inject({ method: 'GET', url: '/docs/nope.html', headers: { cookie } });
    expect(missing.statusCode).toBe(404);
    expect(missing.body).toContain('no docs page');
  });
});
