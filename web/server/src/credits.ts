/* AI credits, asked for from inside Primnox and answered in Admin.
 *
 *   GET  /credits               do I have them, and what became of my last request
 *   POST /credits/request       ask (one open request a person; a week after a no)
 *   GET  /admin/requests        who is waiting, for admins and managers
 *   POST /admin/requests/:id    yes or no
 *
 * A first yes gives the beta tester role, which is what credits come with (migration 0008). A yes to "more" doubles that
 * person's three limits: it is the operator's money, so admins alone may say it, and managers may not. Nobody is told
 * amounts, here or in the app. */
import type { FastifyInstance, FastifyReply } from 'fastify';
import { isAdmin, isStaff, normEmail } from './admin-rules.js';
import { roleOf, writeLog } from './admin.js';
import { config } from './config.js';
import { pool } from './db.js';
import { openRouterKeys } from './tester-keys.js';
import { isPaused, usageFor } from './tester-limits-db.js';

const ASK_AGAIN_MS = 7 * 86_400_000;
const NOTE_MAX = 500;
/** As much as an admin may set by hand (admin-rules.ts parseLimit). */
const MOST_USD = 100;

export type Asked = { state: 'pending' | 'approved' | 'declined'; at: string; answered_at: string | null };

/** Whether this person may ask now, and why not. Pure, so its cases can be tried without a database. */
export function mayAsk(now: number, has: boolean, paused: boolean, last: Asked | null): { ok: true; kind: 'first' | 'more' } | { ok: false; why: string } {
  if (last?.state === 'pending') return { ok: false, why: 'You’ve asked already. The answer shows up here.' };
  if (has && !paused) return { ok: false, why: 'You have AI credits, and they’re working.' };
  if (last?.state === 'declined' && last.answered_at && now - Date.parse(last.answered_at) < ASK_AGAIN_MS)
    return { ok: false, why: 'The last answer was no. You can ask again a week after it.' };
  return { ok: true, kind: has ? 'more' : 'first' };
}

/** A person's three limits, doubled, from what holds for them now. */
export const doubled = (own: (string | number | null)[], defaults: number[]): number[] =>
  own.map((v, i) => Math.min(MOST_USD, Math.round((v === null ? defaults[i]! : Number(v)) * 200) / 100));

async function lastAsked(userId: string): Promise<Asked | null> {
  const { rows } = await pool.query<{ state: Asked['state']; created_at: Date; decided_at: Date | null }>(
    `SELECT state, created_at, decided_at FROM credit_requests WHERE user_id = $1 ORDER BY created_at DESC LIMIT 1`,
    [userId],
  );
  const r = rows[0];
  return r ? { state: r.state, at: r.created_at.toISOString(), answered_at: r.decided_at?.toISOString() ?? null } : null;
}

const refuse = (reply: FastifyReply, code: number, error: string) => reply.code(code).send({ error });

async function more(userId: string, email: string): Promise<void> {
  const { rows } = await pool.query<{ five_hour_usd: string | null; week_usd: string | null; month_usd: string | null }>(
    `SELECT five_hour_usd, week_usd, month_usd FROM roles WHERE email = $1`,
    [email],
  );
  const r = rows[0] ?? { five_hour_usd: null, week_usd: null, month_usd: null };
  const [five, week, month] = doubled(
    [r.five_hour_usd, r.week_usd, r.month_usd],
    [config.testerFiveHourLimitUsd, config.testerWeekLimitUsd, config.testerMonthlyLimitUsd],
  );
  await pool.query(`UPDATE roles SET five_hour_usd = $2, week_usd = $3, month_usd = $4, paused = false, updated_at = now() WHERE email = $1`, [
    email,
    five,
    week,
    month,
  ]);
  // OpenRouter's own cap on a key mustn't be below the new month.
  if (config.openrouterManagementKey) {
    const keys = await pool.query<{ key_hash: string }>(`SELECT key_hash FROM tester_model_keys WHERE user_id = $1 AND disabled_at IS NULL`, [userId]);
    for (const k of keys.rows) await openRouterKeys(config.openrouterManagementKey).setLimit(k.key_hash, month!).catch(() => undefined);
  }
  await usageFor(userId, 0).catch(() => null); // on again now, not at the next sweep
}

/** Inside the authenticated scope (routes.ts). */
export function registerCredits(r: FastifyInstance): void {
  r.get('/credits', async (req, reply) => {
    const me = req.principal!;
    const has = !!(await roleOf(me.email));
    const [paused, last] = await Promise.all([has ? isPaused(me.userId) : false, lastAsked(me.userId)]);
    reply.header('cache-control', 'no-store');
    return { has, request: last, can_ask: mayAsk(Date.now(), has, paused, last).ok };
  });

  r.post<{ Body: { note?: unknown } }>('/credits/request', async (req, reply) => {
    const me = req.principal!;
    if (!normEmail(me.email)) return refuse(reply, 400, 'Your account has no email address to answer to.');
    const has = !!(await roleOf(me.email));
    const may = mayAsk(Date.now(), has, has && (await isPaused(me.userId)), await lastAsked(me.userId));
    if (!may.ok) return refuse(reply, 409, may.why);
    const note = typeof req.body?.note === 'string' ? req.body.note.trim().slice(0, NOTE_MAX) : '';
    // Pressed twice at once: the index holds it to one, and both are told the same.
    await pool.query(`INSERT INTO credit_requests (user_id, kind, note) VALUES ($1, $2, $3) ON CONFLICT DO NOTHING`, [me.userId, may.kind, note || null]);
    return { request: await lastAsked(me.userId), can_ask: false };
  });

  r.get('/admin/requests', async (req, reply) => {
    if (!isStaff(await roleOf(req.principal?.email))) return refuse(reply, 403, 'Only admins and managers can see this.');
    const { rows } = await pool.query(
      `SELECT q.id, q.kind, q.note, q.state, q.created_at, q.decided_at, q.decided_by, lower(u.email) AS email, u.created_at AS joined_at
         FROM credit_requests q JOIN auth.users u ON u.id = q.user_id
        WHERE q.state = 'pending' OR q.decided_at > now() - interval '30 days'
        ORDER BY (q.state <> 'pending'), CASE WHEN q.state = 'pending' THEN q.created_at END ASC, q.decided_at DESC
        LIMIT 200`,
    );
    reply.header('cache-control', 'no-store');
    return {
      requests: rows.map((q) => ({
        id: q.id,
        email: q.email,
        kind: q.kind,
        note: q.note,
        state: q.state,
        at: q.created_at.toISOString(),
        joined_at: q.joined_at?.toISOString() ?? null,
        answered_at: q.decided_at?.toISOString() ?? null,
        answered_by: q.decided_by,
      })),
    };
  });

  r.post<{ Params: { id: string }; Body: { approve?: unknown } }>('/admin/requests/:id', async (req, reply) => {
    const by = normEmail(req.principal?.email) ?? '';
    const role = await roleOf(by);
    if (!isStaff(role)) return refuse(reply, 403, 'Only admins and managers can answer this.');
    if (!/^[0-9a-f-]{36}$/i.test(req.params.id)) return refuse(reply, 404, 'That request isn’t there any more.');
    if (typeof req.body?.approve !== 'boolean') return refuse(reply, 400, 'Say yes or no to the request.');
    const approve = req.body.approve;
    const { rows } = await pool.query<{ user_id: string; kind: 'first' | 'more'; state: string; email: string | null }>(
      `SELECT q.user_id, q.kind, q.state, lower(u.email) AS email FROM credit_requests q JOIN auth.users u ON u.id = q.user_id WHERE q.id = $1`,
      [req.params.id],
    );
    const q = rows[0];
    const email = normEmail(q?.email);
    if (!q || !email) return refuse(reply, 404, 'That request isn’t there any more.');
    if (approve && q.kind === 'more' && !isAdmin(role)) return refuse(reply, 403, 'Only admins can give somebody more. Ask one of them to answer this.');
    // Taken first, so that two people answering at once can't both give.
    const taken = await pool.query(`UPDATE credit_requests SET state = $2, decided_at = now(), decided_by = $3 WHERE id = $1 AND state = 'pending'`, [
      req.params.id,
      approve ? 'approved' : 'declined',
      by,
    ]);
    if (!taken.rowCount) return refuse(reply, 409, 'Somebody has answered this one already.');
    if (approve) {
      try {
        // A role they have by now is kept: it may be more than a tester's.
        await pool.query(`INSERT INTO roles (email, role, added_by) VALUES ($1, 'beta_tester', $2) ON CONFLICT (email) DO NOTHING`, [email, by]);
        if (q.kind === 'more') await more(q.user_id, email);
      } catch (e) {
        await pool.query(`UPDATE credit_requests SET state = 'pending', decided_at = NULL, decided_by = NULL WHERE id = $1`, [req.params.id]);
        req.log.error({ err: e }, 'credits approved but not given');
        return refuse(reply, 502, 'They couldn’t be given just now, so the request is still open. Try again in a minute.');
      }
    }
    await writeLog(by, approve ? 'credit.approved' : 'credit.declined', email, { kind: q.kind });
    return { ok: true };
  });
}
