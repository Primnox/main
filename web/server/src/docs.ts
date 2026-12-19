/* The Primnox docs, for admins and managers only.
 *
 * They used to be public at primnox.tech/docs/. Now this server keeps the built
 * site (`docs-site/`, copied in by `node documentation/build.mjs`) and serves it
 * at /docs/ to a browser that proves, each time, that its person is staff.
 *
 * A page view can't carry the bearer token the API uses (a link click sends no
 * header), so it goes in two steps:
 *   1. POST /docs/ticket, with the token: staff get a ticket good for one use
 *      within a minute.
 *   2. GET /docs/enter?t=…, opened in a new tab: the ticket becomes an HttpOnly
 *      cookie for /docs on this server's own address, and the tab goes to /docs/.
 * Every page then checks the cookie and asks the roles table again (cached for a
 * minute), so taking someone's role away shuts them out within the minute. */

import { createHmac, randomBytes, timingSafeEqual } from 'node:crypto';
import { existsSync, readFileSync, statSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import type { FastifyInstance, FastifyReply, FastifyRequest } from 'fastify';
import type { Role } from './admin-rules.js';

const TICKET_MS = 60_000;
const COOKIE_S = 8 * 3600;
const ROLE_CACHE_MS = 60_000;
const COOKIE = 'pnx_docs';

export const DOCS_DIR = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'docs-site');

const TYPES: Record<string, string> = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.webp': 'image/webp',
  '.gif': 'image/gif',
  '.ico': 'image/x-icon',
  '.woff2': 'font/woff2',
  '.woff': 'font/woff',
  '.txt': 'text/plain; charset=utf-8',
  '.mp4': 'video/mp4',
  '.webm': 'video/webm',
};

type Claim = { k: 'ticket' | 'pass'; email: string; exp: number; n: string };

export interface DocsOptions {
  /** Signs tickets and cookies. Unset: a fresh one each start, which signs everyone out of the docs on a restart. */
  secret?: string;
  dir?: string;
  roleOf: (email: string) => Promise<Role | null>;
  /** Where "open them from Primnox Web" points. */
  webUrl: string;
  now?: () => number;
}

const b64 = (b: Buffer | string) => Buffer.from(b).toString('base64url');

export class DocsGate {
  private readonly key: Buffer;
  private readonly used = new Map<string, number>();
  private readonly roles = new Map<string, { role: Role | null; at: number }>();
  readonly now: () => number;

  constructor(private readonly opts: DocsOptions) {
    this.key = opts.secret ? Buffer.from(opts.secret) : randomBytes(32);
    this.now = opts.now ?? Date.now;
  }

  sign(c: Claim): string {
    const body = b64(JSON.stringify(c));
    return `${body}.${b64(createHmac('sha256', this.key).update(body).digest())}`;
  }

  read(token: string | undefined, kind: Claim['k']): Claim | null {
    if (!token) return null;
    const [body, mac] = token.split('.');
    if (!body || !mac) return null;
    const want = createHmac('sha256', this.key).update(body).digest();
    const got = Buffer.from(mac, 'base64url');
    if (got.length !== want.length || !timingSafeEqual(got, want)) return null;
    try {
      const c = JSON.parse(Buffer.from(body, 'base64url').toString('utf8')) as Claim;
      if (c.k !== kind || typeof c.email !== 'string' || !(c.exp > this.now())) return null;
      return c;
    } catch {
      return null;
    }
  }

  ticket(email: string): string {
    return this.sign({ k: 'ticket', email, exp: this.now() + TICKET_MS, n: b64(randomBytes(12)) });
  }

  /** A ticket's claim, once: the second use of the same ticket is refused. */
  redeem(token: string | undefined): Claim | null {
    const c = this.read(token, 'ticket');
    if (!c) return null;
    const t = this.now();
    for (const [n, exp] of this.used) if (exp <= t) this.used.delete(n);
    if (this.used.has(c.n)) return null;
    this.used.set(c.n, c.exp);
    return c;
  }

  pass(email: string): string {
    return this.sign({ k: 'pass', email, exp: this.now() + COOKIE_S * 1000, n: b64(randomBytes(6)) });
  }

  async isStaff(email: string): Promise<boolean> {
    const t = this.now();
    const hit = this.roles.get(email);
    let role = hit && t - hit.at < ROLE_CACHE_MS ? hit.role : undefined;
    if (role === undefined) {
      role = await this.opts.roleOf(email).catch(() => null);
      this.roles.set(email, { role, at: t });
    }
    return role === 'admin' || role === 'manager';
  }
}

function cookieOf(req: FastifyRequest, name: string): string | undefined {
  for (const part of (req.headers.cookie ?? '').split(';')) {
    const i = part.indexOf('=');
    if (i > 0 && part.slice(0, i).trim() === name) return part.slice(i + 1).trim();
  }
  return undefined;
}

const esc = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');

function refusal(reply: FastifyReply, status: number, said: string, webUrl: string) {
  return reply
    .code(status)
    .header('content-type', 'text/html; charset=utf-8')
    .header('cache-control', 'no-store')
    .send(
      `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">` +
        `<title>Primnox docs</title><style>body{font:16px/1.5 system-ui,sans-serif;background:#141416;color:#e8e8ee;` +
        `display:grid;place-items:center;min-height:100vh;margin:0}main{max-width:30rem;padding:2rem}a{color:#8e95e1}</style></head>` +
        `<body><main><h1>Primnox docs</h1><p>${esc(said)}</p><p><a href="${esc(webUrl)}">Open Primnox Web</a></p></main></body></html>`,
    );
}

/** The file a docs path names, or null for one outside the folder or not there. */
export function docsFile(dir: string, rel: string): string | null {
  let p: string;
  try {
    p = decodeURIComponent(rel);
  } catch {
    return null;
  }
  if (p.includes('\0') || p.includes('\\') || p.split('/').some((s) => s === '..')) return null;
  const root = path.resolve(dir);
  let full = path.resolve(root, '.' + path.posix.normalize('/' + p));
  if (full !== root && !full.startsWith(root + path.sep)) return null;
  try {
    if (statSync(full).isDirectory()) full = path.join(full, 'index.html');
    return statSync(full).isFile() ? full : null;
  } catch {
    return null;
  }
}

/** POST /docs/ticket: inside the signed-in scope (requireAuth has run). */
export function registerDocsTicket(r: FastifyInstance, gate: DocsGate): void {
  r.post('/docs/ticket', async (req, reply) => {
    const email = (req.principal?.email ?? '').trim().toLowerCase();
    if (!email || !(await gate.isStaff(email)))
      return reply.code(403).send({ error: 'The docs are for Primnox’s admins and managers.' });
    reply.header('cache-control', 'no-store');
    return { path: `/docs/enter?t=${encodeURIComponent(gate.ticket(email))}` };
  });
}

/** /docs/enter and the pages themselves: outside the bearer scope, checked by cookie. */
export function registerDocsSite(app: FastifyInstance, gate: DocsGate, opts: Pick<DocsOptions, 'dir' | 'webUrl'>): void {
  const dir = opts.dir ?? DOCS_DIR;
  const away = 'These docs are for Primnox’s admins and managers. Open them from Primnox Web, under Admin › Docs.';

  app.get('/docs/enter', async (req, reply) => {
    const c = gate.redeem((req.query as { t?: string }).t);
    if (!c) return refusal(reply, 403, 'That docs link has been used or is more than a minute old. Open the docs again from Primnox Web, under Admin › Docs.', opts.webUrl);
    if (!(await gate.isStaff(c.email))) return refusal(reply, 403, away, opts.webUrl);
    const secure = (req.headers['x-forwarded-proto'] ?? req.protocol) === 'https' ? '; Secure' : '';
    return reply
      .header('set-cookie', `${COOKIE}=${gate.pass(c.email)}; Path=/docs; HttpOnly; SameSite=Lax; Max-Age=${COOKIE_S}${secure}`)
      .header('cache-control', 'no-store')
      .header('referrer-policy', 'no-referrer')
      .redirect('/docs/', 302);
  });

  app.get('/docs', async (_req, reply) => reply.redirect('/docs/', 301));

  app.get('/docs/*', async (req, reply) => {
    const c = gate.read(cookieOf(req, COOKIE), 'pass');
    if (!c || !(await gate.isStaff(c.email))) return refusal(reply, 403, away, opts.webUrl);
    if (!existsSync(dir)) return refusal(reply, 503, 'The docs aren’t on this server yet. Build them with node documentation/build.mjs and deploy again.', opts.webUrl);
    const file = docsFile(dir, (req.params as { '*': string })['*'] ?? '');
    if (!file) return refusal(reply, 404, 'There’s no docs page at this address. Start again from the docs’ first page.', opts.webUrl);
    return reply
      .header('content-type', TYPES[path.extname(file).toLowerCase()] ?? 'application/octet-stream')
      .header('cache-control', 'private, max-age=300')
      .header('x-content-type-options', 'nosniff')
      .header('x-frame-options', 'DENY')
      .header('referrer-policy', 'no-referrer')
      .send(readFileSync(file));
  });
}
