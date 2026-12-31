/* Sharing a chat by a link: anybody who has it can read a copy, without an account, until it is stopped or its time is over.

   The app seals the copy with a key made for it alone, and the key is only in the link, after the "#": a browser never sends that part.
   So this keeps something it can't read (docs/ARCHITECTURE_WEB.md D2), and whoever gets at the database can't either. The one way a key
   comes here is that somebody who has the link reports it, and is told that this lets Primnox's team read it.

   What is kept has to look sealed, or this would be a place to put any page at all. It is never answered with but as data to the app's
   own pages, which draw it as a reply is drawn. */

import type { FastifyInstance, FastifyReply } from 'fastify';
import { clientIp } from './project-p.js';
import { RateLimiter } from './rate-limit.js';

export const MOST_BYTES = 3_000_000;
export const MOST_SHARES = 100;
const DAYS = [1, 7, 30, 90];
const ID = /^[A-Za-z0-9_-]{22}$/;
const KEY = /^[A-Za-z0-9_-]{43}$/;
const CHAT = /^[\w-]{1,80}$/;
const B64 = /^[A-Za-z0-9+/]+={0,2}$/;

type Q = { query: (sql: string, args?: unknown[]) => Promise<{ rows: Record<string, unknown>[]; rowCount?: number | null }> };
export type NewShare = { id: string; conversation_id: string; body: string; days: number | null };

const NOT_SEALED = 'That can’t be shared. Update Primnox and try again.';
const TOO_LONG = 'This chat is too long to share. Share only the last answer, or export it instead.';

/** A copy as the app seals it, and nothing beside it. Null for anything else. */
export function sealedBody(raw: unknown): string | null {
  const s = raw as Record<string, unknown> | null;
  const sealed = !!s && typeof s === 'object' && s.v === 1 && s.alg === 'A256GCM' && typeof s.iv === 'string' && s.iv.length === 16 && B64.test(s.iv)
    && typeof s.ct === 'string' && B64.test(s.ct) && Object.keys(s).length === 4;
  return sealed ? JSON.stringify({ v: 1, alg: 'A256GCM', iv: s.iv, ct: s.ct }) : null;
}

/** What the app sent, or why not. */
export function parseShare(raw: unknown): NewShare | string {
  const b = (raw ?? {}) as Record<string, unknown>;
  if (typeof b.id !== 'string' || !ID.test(b.id) || typeof b.conversation_id !== 'string' || !CHAT.test(b.conversation_id)) return NOT_SEALED;
  if (b.days !== null && !DAYS.includes(b.days as number)) return 'Choose how long the link should work.';
  const body = sealedBody(b.body);
  if (body === null) return NOT_SEALED;
  if (body.length > MOST_BYTES) return TOO_LONG;
  return { id: b.id, conversation_id: b.conversation_id, body, days: b.days as number | null };
}

const noTable = (e: unknown) => (e as { code?: string }).code === '42P01';
const iso = (d: unknown) => (d === null || d === undefined ? null : new Date(d as string).toISOString());
const refuse = (reply: FastifyReply, code: number, error: string) => reply.code(code).send({ error });

export class Shares {
  constructor(private db: Q) {}

  /** Made, or why not. */
  async make(userId: string, s: NewShare): Promise<{ id: string; expires_at: string | null } | 'full' | 'taken'> {
    // What is over goes as new ones come. Nobody can open it any more in any case.
    await this.db.query(`DELETE FROM chat_shares WHERE expires_at < now()`);
    const { rows } = await this.db.query(
      `INSERT INTO chat_shares (id, user_id, conversation_id, body, expires_at)
       SELECT $1, $2::uuid, $3, $4, now() + make_interval(days => $5::int)
        WHERE (SELECT count(*) FROM chat_shares WHERE user_id = $2::uuid) < $6
       ON CONFLICT (id) DO NOTHING RETURNING id, expires_at`,
      [s.id, userId, s.conversation_id, s.body, s.days, MOST_SHARES],
    );
    if (rows[0]) return { id: s.id, expires_at: iso(rows[0].expires_at) };
    return (await this.db.query(`SELECT 1 FROM chat_shares WHERE id = $1`, [s.id])).rows.length ? 'taken' : 'full';
  }

  async open(id: string): Promise<string | null> {
    const { rows } = await this.db.query(`SELECT body FROM chat_shares WHERE id = $1 AND (expires_at IS NULL OR expires_at > now())`, [id]);
    return (rows[0]?.body as string | undefined) ?? null;
  }

  async mine(userId: string) {
    const { rows } = await this.db.query(
      `SELECT id, conversation_id, created_at, updated_at, expires_at FROM chat_shares WHERE user_id = $1 AND (expires_at IS NULL OR expires_at > now()) ORDER BY created_at DESC`, [userId]);
    return rows.map((r) => ({ id: String(r.id), conversation_id: String(r.conversation_id), created_at: iso(r.created_at), updated_at: iso(r.updated_at), expires_at: iso(r.expires_at) }));
  }

  /** The same link with another copy in it. False when it isn't theirs, was stopped or is over. */
  async change(userId: string, id: string, body: string): Promise<boolean> {
    const { rowCount } = await this.db.query(
      `UPDATE chat_shares SET body = $3, updated_at = now() WHERE user_id = $1 AND id = $2 AND (expires_at IS NULL OR expires_at > now())`, [userId, id, body]);
    return (rowCount ?? 0) > 0;
  }

  async stop(userId: string, id: string): Promise<void> {
    await this.db.query(`DELETE FROM chat_shares WHERE user_id = $1 AND id = $2`, [userId, id]);
  }

  /** A chat that is deleted takes its links with it. */
  async stopOf(userId: string, chats: string[]): Promise<void> {
    if (chats.length) await this.db.query(`DELETE FROM chat_shares WHERE user_id = $1 AND conversation_id = ANY($2::text[])`, [userId, chats]).catch((e: unknown) => {
      if (!noTable(e)) throw e;
    });
  }

  async report(id: string, key: string): Promise<void> {
    await this.db.query(`UPDATE chat_shares SET reports = reports + 1, reported_at = now(), report_key = coalesce(report_key, $2) WHERE id = $1`, [id, key]);
  }

  async reported() {
    const { rows } = await this.db.query(`SELECT id, report_key, reports, reported_at FROM chat_shares WHERE reports > 0 ORDER BY reported_at DESC LIMIT 50`);
    return rows.map((r) => ({ id: String(r.id), key: (r.report_key as string | null) ?? null, reports: Number(r.reports), reported_at: iso(r.reported_at) }));
  }

  async takeDown(id: string): Promise<boolean> {
    return ((await this.db.query(`DELETE FROM chat_shares WHERE id = $1`, [id])).rowCount ?? 0) > 0;
  }

  async leave(id: string): Promise<void> {
    await this.db.query(`UPDATE chat_shares SET reports = 0, reported_at = NULL, report_key = NULL WHERE id = $1`, [id]);
  }
}

const GONE = 'This link doesn’t work any more. Whoever shared the chat has stopped it, or its time is over.';
const NOT_YET = 'Sharing isn’t switched on yet. Try again later.';

/** For whoever has a link, signed in or not. */
export function registerOpenShares(app: FastifyInstance, shares: Shares, perMinute = 60, now?: () => number): void {
  const looks = new RateLimiter(perMinute, now);
  const reports = new RateLimiter(5, now);
  app.get<{ Params: { id: string } }>('/shares/:id', async (req, reply) => {
    // Never kept on the way: stopped is stopped.
    reply.header('cache-control', 'no-store').header('x-robots-tag', 'noindex');
    if (!looks.hit(clientIp(req)).ok) return refuse(reply, 429, 'That was a lot of links in a minute. Wait a little and try again.');
    if (!ID.test(req.params.id)) return refuse(reply, 404, GONE);
    try {
      const body = await shares.open(req.params.id);
      return body === null ? refuse(reply, 404, GONE) : reply.type('application/json').send(`{"body":${body}}`);
    } catch (e) {
      if (noTable(e)) return refuse(reply, 404, GONE);
      throw e;
    }
  });
  app.post<{ Params: { id: string }; Body: { key?: unknown } }>('/shares/:id/report', { bodyLimit: 1024 }, async (req, reply) => {
    if (!reports.hit(clientIp(req)).ok) return refuse(reply, 429, 'That was a lot of reports in a minute. Wait a little and try again.');
    const key = req.body?.key;
    if (!ID.test(req.params.id) || typeof key !== 'string' || !KEY.test(key)) return refuse(reply, 400, 'That link isn’t whole, so it can’t be reported.');
    await shares.report(req.params.id, key);
    return { ok: true };
  });
}

/** Inside the signed-in scope. */
export function registerShares(r: FastifyInstance, shares: Shares): void {
  r.get('/shares', async (req) => {
    try {
      return { shares: await shares.mine(req.principal!.userId) };
    } catch (e) {
      if (noTable(e)) return { shares: [] };
      throw e;
    }
  });
  r.post('/shares', { bodyLimit: MOST_BYTES + 10_000 }, async (req, reply) => {
    const s = parseShare(req.body);
    if (typeof s === 'string') return refuse(reply, 400, s);
    try {
      const made = await shares.make(req.principal!.userId, s);
      if (made === 'full') return refuse(reply, 409, `You have ${MOST_SHARES} shared chats. Stop one in Settings › Privacy & Security first.`);
      return made === 'taken' ? refuse(reply, 409, 'That didn’t work. Try again.') : made;
    } catch (e) {
      if (noTable(e)) return refuse(reply, 503, NOT_YET);
      throw e;
    }
  });
  r.put<{ Params: { id: string }; Body: { body?: unknown } }>('/shares/:id', { bodyLimit: MOST_BYTES + 10_000 }, async (req, reply) => {
    const body = sealedBody(req.body?.body);
    if (body === null || body.length > MOST_BYTES) return refuse(reply, 400, body === null ? NOT_SEALED : TOO_LONG);
    return (await shares.change(req.principal!.userId, req.params.id, body)) ? { ok: true } : refuse(reply, 404, 'That link doesn’t work any more, so it can’t be updated. Make a new one.');
  });
  r.delete<{ Params: { id: string } }>('/shares/:id', async (req) => {
    await shares.stop(req.principal!.userId, req.params.id);
    return { ok: true };
  });
  r.delete<{ Params: { chat: string } }>('/shares/of/:chat', async (req) => {
    await shares.stopOf(req.principal!.userId, [req.params.chat]);
    return { ok: true };
  });
}
