/* The admin dashboard's server side (frontend/src/web/admin/*).
 *
 *   admin        everything: roles, credit (pause, limits, a fresh key), and
 *                reading the chats of people shown the beta condition
 *   manager      sees everything else; gives or removes beta tester only
 *   beta_tester  gets AI credits
 *
 * Roles live in `roles` (0008), keyed by lower-case email so one can wait for
 * someone who hasn't signed up; 0010 adds a pause and per-person limits there.
 * Taking someone's last role away switches their credit key off at once. An
 * admin can't take away their own admin role.
 *
 * Reading chats: a beta condition, shown to testers (beta_notice) before any
 * admin can open their chats. The server only hands the admin's browser the
 * person's sealed vault and records; the browser opens them with the built-in
 * key, which fails for anyone with their own passphrase. Every opening is in
 * admin_log, which managers can read too.
 *
 * One picture of a person, wherever they use Primnox: the web and the desktop
 * app both send how a reply on AI credits went (turn_stats) and spend from one
 * set of limits; the desktop's daily check-in (devices, account/checkin.py) says
 * which build a PC runs and when it last did. Chats in the desktop app are on
 * the person's PC only, so there are none here to open. */

import type { FastifyInstance, FastifyReply, FastifyRequest } from 'fastify';
import { pool, tx, type Client } from './db.js';
import { config } from './config.js';
import { openRouterKeys, spentBy, type Place } from './tester-keys.js';
import { usageFor } from './tester-limits-db.js';
import { parseControls, type ControlsStore } from './controls.js';
import type { Health } from './health.js';
import type { Shares } from './shares.js';
import { rangeOf, trends } from './trends.js';
import { isAdmin, isRole, isStaff, mayChange, normEmail, parseIncognito, parseLimit, parseTurnStat, type Role } from './admin-rules.js';
export { mayChange, normEmail, type Role };

/** The most of somebody's chats an admin is sent at once. */
const CHATS_BYTES = 32 * 1024 * 1024;

/** The beta condition's wording version (frontend/src/web/BetaNotice.tsx). */
export const NOTICE_VERSION = 1;

export async function roleOf(email: string | undefined, c: Pick<Client, 'query'> = pool): Promise<Role | null> {
  const e = normEmail(email);
  if (!e) return null;
  const { rows } = await c.query<{ role: string }>(`SELECT role FROM roles WHERE email = $1`, [e]);
  return isRole(rows[0]?.role) ? (rows[0]!.role as Role) : null;
}

async function userIdOf(email: string): Promise<string | null> {
  const { rows } = await pool.query<{ id: string }>(`SELECT id FROM auth.users WHERE lower(email) = $1 LIMIT 1`, [email]);
  return rows[0]?.id ?? null;
}

export async function writeLog(actor: string, action: string, target: string | null, detail: unknown = null, c: Pick<Client, 'query'> = pool): Promise<void> {
  await c.query(`INSERT INTO admin_log (actor, action, target, detail) VALUES ($1, $2, $3, $4)`, [
    actor,
    action,
    target,
    detail === null ? null : JSON.stringify(detail),
  ]);
}

const iso = (d: Date | null | undefined) => (d ? d.toISOString() : null);
const num = (x: string | number | null | undefined) => (x === null || x === undefined ? null : Number(x));

export interface Person {
  email: string;
  role: Role | null;
  /** null: given a role but hasn't signed up yet */
  joined_at: string | null;
  confirmed: boolean;
  last_sign_in_at: string | null;
  paused: boolean;
  limits: { five_hour_usd: number | null; week_usd: number | null; month_usd: number | null };
  turns_7d: number;
  last_turn_at: string | null;
  notice_seen: boolean;
  /** Where they have a key for their AI credits: the web, their PC, or both. */
  places: Place[];
  /** Last use on the web, from their browsers' sign-ins. */
  web_seen_at: string | null;
  /** Last use on a PC, and what it runs, from the beta check-in: null also when they switched that off. */
  pc_seen_at: string | null;
  pc: string | null;
  credit: null | { month_usd: number | null; limit_usd: number; paused_until: string | null; paused_window: string | null };
}

/** A sign-in from a browser. The desktop's name themselves, and before that sent httpx's own name (devices.ts describe). */
const FROM_A_BROWSER = `(user_agent NOT LIKE 'Primnox desktop%' AND user_agent NOT LIKE 'python-httpx/%')`;
const SESSION_USED = `greatest(refreshed_at AT TIME ZONE 'UTC', updated_at, created_at)`;

async function people(onlyEmail?: string): Promise<Person[]> {
  const { rows } = await pool.query(
    `WITH u AS (
       SELECT id, lower(email) AS email, created_at, email_confirmed_at, last_sign_in_at
         FROM auth.users WHERE email IS NOT NULL
     )
     SELECT coalesce(u.email, r.email) AS email, r.role, coalesce(r.paused, false) AS paused,
            r.five_hour_usd, r.week_usd, r.month_usd AS role_month_usd,
            u.created_at AS joined_at, (u.email_confirmed_at IS NOT NULL) AS confirmed, u.last_sign_in_at,
            (k.id IS NOT NULL) AS has_key, k.month_usd, k.limit_usd, k.paused_until, k.paused_window,
            (SELECT count(*) FROM turn_stats t WHERE t.user_id = u.id AND t.at > now() - interval '7 days') AS turns_7d,
            (SELECT max(at) FROM turn_stats t WHERE t.user_id = u.id) AS last_turn_at,
            (n.user_id IS NOT NULL) AS notice_seen,
            coalesce(k.places, '{}') AS places, w.at AS web_seen_at, d.last_seen_at AS pc_seen_at, d.label AS pc
       FROM u FULL OUTER JOIN roles r ON r.email = u.email
       -- One line a person, though they may have a key on the web and one on their PC.
       LEFT JOIN LATERAL (
         SELECT (array_agg(id))[1] AS id, sum(month_usd) AS month_usd, max(limit_usd) AS limit_usd, max(paused_until) AS paused_until,
                (array_agg(paused_window) FILTER (WHERE paused_window IS NOT NULL))[1] AS paused_window,
                array_agg(DISTINCT place) AS places
           FROM tester_model_keys WHERE user_id = u.id AND disabled_at IS NULL HAVING count(*) > 0
       ) k ON true
       LEFT JOIN beta_notice n ON n.user_id = u.id
       -- When they last signed in said little: both the web and the desktop stay signed in for months.
       LEFT JOIN LATERAL (SELECT max(${SESSION_USED}) AS at FROM auth.sessions WHERE user_id = u.id AND ${FROM_A_BROWSER}) w ON true
       LEFT JOIN LATERAL (
         SELECT label, last_seen_at FROM devices WHERE user_id = u.id AND revoked_at IS NULL AND last_seen_at IS NOT NULL
          ORDER BY last_seen_at DESC LIMIT 1
       ) d ON true
      WHERE ($1::text IS NULL OR coalesce(u.email, r.email) = $1)
      ORDER BY (r.role IS NULL), coalesce(u.created_at, r.updated_at) DESC
      LIMIT 2000`,
    [onlyEmail ?? null],
  );
  return rows.map((r) => ({
    email: r.email,
    role: isRole(r.role) ? r.role : null,
    joined_at: iso(r.joined_at),
    confirmed: !!r.confirmed,
    last_sign_in_at: iso(r.last_sign_in_at),
    paused: !!r.paused,
    limits: { five_hour_usd: num(r.five_hour_usd), week_usd: num(r.week_usd), month_usd: num(r.role_month_usd) },
    turns_7d: Number(r.turns_7d ?? 0),
    last_turn_at: iso(r.last_turn_at),
    notice_seen: !!r.notice_seen,
    places: r.places ?? [],
    web_seen_at: iso(r.web_seen_at),
    pc_seen_at: iso(r.pc_seen_at),
    pc: r.pc ?? null,
    credit: r.has_key
      ? { month_usd: num(r.month_usd), limit_usd: Number(r.limit_usd ?? 0), paused_until: iso(r.paused_until), paused_window: r.paused_window }
      : null,
  }));
}

/** Spend across everyone since `since`, from the people's spend samples. */
async function spentSince(since: Date): Promise<number> {
  const { rows } = await pool.query<{ s: string | null }>(
    `WITH latest AS (SELECT DISTINCT ON (user_id) user_id, usage_usd FROM tester_usage_samples ORDER BY user_id, at DESC),
          base AS (SELECT DISTINCT ON (user_id) user_id, usage_usd FROM tester_usage_samples WHERE at <= $1 ORDER BY user_id, at DESC),
          first AS (SELECT DISTINCT ON (user_id) user_id, usage_usd FROM tester_usage_samples ORDER BY user_id, at ASC)
     SELECT sum(l.usage_usd - coalesce(b.usage_usd, f.usage_usd)) AS s
       FROM latest l LEFT JOIN base b USING (user_id) LEFT JOIN first f USING (user_id)`,
    [since],
  );
  return Math.max(0, Number(rows[0]?.s ?? 0));
}

async function overview() {
  const now = new Date();
  const today = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate()));
  const month = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), 1));
  const week = new Date(now.getTime() - 7 * 86_400_000);
  const [counts, spendToday, spendWeek, spendMonth, replies, byModel, daily, unseen, builds] = await Promise.all([
    pool.query(
      `WITH seen AS (
         SELECT user_id, 'pc' AS place FROM devices WHERE last_seen_at > now() - interval '7 days'
          UNION
         SELECT user_id, 'web' FROM auth.sessions WHERE ${FROM_A_BROWSER} AND ${SESSION_USED} > now() - interval '7 days')
       SELECT (SELECT count(*) FROM auth.users) AS accounts,
              (SELECT count(DISTINCT user_id) FROM seen) AS used_7d,
              (SELECT count(*) FROM seen WHERE place = 'web') AS web_7d,
              (SELECT count(*) FROM seen WHERE place = 'pc') AS pc_7d,
              (SELECT count(*) FROM auth.users WHERE email_confirmed_at IS NOT NULL) AS confirmed,
              (SELECT count(*) FROM auth.users WHERE last_sign_in_at > now() - interval '7 days') AS signed_in_7d,
              (SELECT count(DISTINCT user_id) FROM turn_stats WHERE at > now() - interval '7 days') AS chatting_7d,
              (SELECT count(*) FROM roles WHERE role = 'admin') AS admins,
              (SELECT count(*) FROM roles WHERE role = 'manager') AS managers,
              (SELECT count(*) FROM roles WHERE role = 'beta_tester') AS testers,
              (SELECT count(*) FROM roles r WHERE NOT EXISTS (SELECT 1 FROM auth.users u WHERE lower(u.email) = r.email)) AS waiting,
              (SELECT count(DISTINCT user_id) FROM tester_model_keys WHERE disabled_at IS NULL AND paused_until > now()) AS paused_now`,
    ),
    spentSince(today),
    spentSince(week),
    spentSince(month),
    pool.query(
      `SELECT count(*) AS turns, count(*) FILTER (WHERE status = 'failed') AS failed,
              avg(first_token_ms) AS first_token_ms, avg(total_ms) AS total_ms,
              sum(input_tokens) AS input_tokens, sum(output_tokens) AS output_tokens
         FROM turn_stats WHERE at > now() - interval '7 days'`,
    ),
    pool.query(
      `SELECT model, count(*) AS turns, count(*) FILTER (WHERE status = 'failed') AS failed,
              avg(first_token_ms) AS first_token_ms, sum(output_tokens) AS output_tokens
         FROM turn_stats WHERE at > now() - interval '7 days'
        GROUP BY model ORDER BY count(*) DESC LIMIT 12`,
    ),
    pool.query(
      `SELECT to_char(date_trunc('day', at), 'YYYY-MM-DD') AS day, count(*) AS turns,
              count(*) FILTER (WHERE status = 'failed') AS failed
         FROM turn_stats WHERE at > now() - interval '14 days'
        GROUP BY 1 ORDER BY 1`,
    ),
    pool
      .query(
        `SELECT model, sum(chats) AS chats, sum(replies) AS replies, coalesce(sum(replies) FILTER (WHERE status = 'failed'), 0) AS failed,
                sum(first_ms) AS first_ms, sum(first_n) AS first_n, sum(total_ms) AS total_ms
           FROM incognito_days WHERE day > current_date - 7
          GROUP BY model ORDER BY sum(replies) DESC LIMIT 12`,
      )
      .catch(noTableYet),
    pool.query(
      `SELECT label, count(*) AS pcs FROM devices
        WHERE label IS NOT NULL AND revoked_at IS NULL AND last_seen_at > now() - interval '30 days'
        GROUP BY label ORDER BY count(*) DESC, label DESC LIMIT 12`,
    ),
  ]);
  const c = counts.rows[0] ?? {};
  const rp = replies.rows[0] ?? {};
  const n = (x: unknown) => Number(x ?? 0);
  return {
    people: {
      accounts: n(c.accounts),
      confirmed: n(c.confirmed),
      signed_in_7d: n(c.signed_in_7d),
      used_7d: n(c.used_7d),
      web_7d: n(c.web_7d),
      pc_7d: n(c.pc_7d),
      chatting_7d: n(c.chatting_7d),
      admins: n(c.admins),
      managers: n(c.managers),
      testers: n(c.testers),
      waiting: n(c.waiting),
      paused_now: n(c.paused_now),
    },
    spend: { today_usd: spendToday, week_usd: spendWeek, month_usd: spendMonth },
    replies_7d: {
      turns: n(rp.turns),
      failed: n(rp.failed),
      first_token_ms: rp.first_token_ms === null ? null : Math.round(Number(rp.first_token_ms)),
      total_ms: rp.total_ms === null ? null : Math.round(Number(rp.total_ms)),
      input_tokens: n(rp.input_tokens),
      output_tokens: n(rp.output_tokens),
    },
    models: byModel.rows.map((m) => ({
      model: m.model,
      turns: n(m.turns),
      failed: n(m.failed),
      first_token_ms: m.first_token_ms === null ? null : Math.round(Number(m.first_token_ms)),
      output_tokens: n(m.output_tokens),
    })),
    daily: daily.rows.map((d) => ({ day: d.day, turns: n(d.turns), failed: n(d.failed) })),
    // Totals of everybody's incognito replies. There is no more to it than this: whose they were isn't kept.
    incognito_7d: (unseen.rows as Record<string, unknown>[]).map((m) => ({
      model: String(m.model),
      chats: n(m.chats),
      replies: n(m.replies),
      failed: n(m.failed),
      first_token_ms: n(m.first_n) ? Math.round(n(m.first_ms) / n(m.first_n)) : null,
      total_ms: n(m.replies) ? Math.round(n(m.total_ms) / n(m.replies)) : null,
    })),
    builds: builds.rows.map((b) => ({ label: b.label, pcs: n(b.pcs) })),
  };
}

/** No role left, an admin asked for a fresh one, or the account goes (erase.ts): this person's keys stop spending now. How many are off, and how many
 *  OpenRouter didn't switch off: one of two can go while the other doesn't. */
export async function retireKey(email: string): Promise<{ off: number; left: number }> {
  const { rows } = await pool.query<{ id: string; key_hash: string }>(
    `SELECT k.id, k.key_hash FROM tester_model_keys k JOIN auth.users u ON u.id = k.user_id
      WHERE lower(u.email) = $1 AND k.disabled_at IS NULL`,
    [email],
  );
  // The web's and the PC's together: one after the other, an admin waited for OpenRouter twice.
  const openrouter = config.openrouterManagementKey ? openRouterKeys(config.openrouterManagementKey) : null;
  const done = await Promise.allSettled(
    rows.map(async (k) => {
      await openrouter?.disable(k.key_hash);
      const usd = openrouter ? await spentBy(openrouter, k.key_hash) : null;
      await pool.query(`UPDATE tester_model_keys SET disabled_at = now(), usage_usd = greatest(usage_usd, $2::numeric) WHERE id = $1`, [k.id, usd]);
    }),
  );
  const left = done.filter((r) => r.status === 'rejected').length;
  return { off: rows.length - left, left };
}

/** OpenRouter's own monthly cap on every key of this person's. A backstop: a key it can't be set on goes on with its old one. */
export async function capKeys(userId: string, usd: number): Promise<void> {
  const { rows } = await pool.query<{ key_hash: string }>(`SELECT key_hash FROM tester_model_keys WHERE user_id = $1 AND disabled_at IS NULL`, [userId]);
  await Promise.all(rows.map((k) => openRouterKeys(config.openrouterManagementKey).setLimit(k.key_hash, usd).catch(() => undefined)));
}

/** Whatever gives, changes or takes a role runs in here, one at a time, and reads the roles it goes by in here too. */
export const changingRoles = <T>(change: (c: Client) => Promise<T>): Promise<T> =>
  tx(async (c) => {
    await c.query(`SELECT pg_advisory_xact_lock(hashtext('primnox.roles'))`);
    return change(c);
  });

/** Gives, changes or takes a role, if `actor` may. One at a time: reading both roles, deciding and writing were three
    steps, so a manager's click could undo an admin's promotion, and two admins removing each other left none. */
async function setRole(actor: string, email: string, next: Role | null, action: (was: Role | null) => string) {
  return changingRoles(async (c) => {
    const current = await roleOf(email, c);
    const ok = mayChange({ email: actor, role: await roleOf(actor, c) }, { email, current }, next);
    const said = action(current);
    if (!ok.ok || (current === next && said !== 'invited')) return { ok, current };
    if (next === null) await c.query(`DELETE FROM roles WHERE email = $1`, [email]);
    else
      await c.query(
        `INSERT INTO roles (email, role, added_by) VALUES ($1, $2, $3)
         ON CONFLICT (email) DO UPDATE SET role = EXCLUDED.role, added_by = EXCLUDED.added_by, updated_at = now()`,
        [email, next, actor],
      );
    await writeLog(actor, said, email, said === 'invited' ? { role: next } : next === null ? { from: current } : { from: current, to: next }, c);
    return { ok, current };
  });
}

type Who = { email: string; role: Role | null };
async function who(req: FastifyRequest): Promise<Who> {
  const email = normEmail(req.principal?.email) ?? '';
  return { email, role: await roleOf(email) };
}
const refuse = (reply: FastifyReply, code: number, error: string) => reply.code(code).send({ error });

const STATS_A_DAY = 5000;
/** Names of models an incognito count can add in a day; the rest are "other". */
const MODELS_A_DAY = 200;
/** Deployed before its migration was run (0018_incognito_counts.sql): nothing is counted yet, and Admin opens all the same. */
const noTableYet = (e: { code?: string }): { rows: Record<string, unknown>[] } => {
  if (e.code === '42P01') return { rows: [] };
  throw e;
};

/** Inside the authenticated scope (routes.ts). */
export function registerAdmin(r: FastifyInstance): void {
  r.get('/admin/me', async (req) => ({ role: (await who(req)).role }));

  r.get('/admin/overview', async (req, reply) => {
    if (!isStaff((await who(req)).role)) return refuse(reply, 403, 'Only admins and managers can see this.');
    reply.header('cache-control', 'no-store');
    return overview();
  });

  r.get<{ Querystring: { days?: string } }>('/admin/trends', async (req, reply) => {
    if (!isStaff((await who(req)).role)) return refuse(reply, 403, 'Only admins and managers can see this.');
    reply.header('cache-control', 'no-store');
    return trends((sql, args) => pool.query(sql, args), rangeOf(req.query.days));
  });

  r.get('/admin/people', async (req, reply) => {
    const me = await who(req);
    if (!isStaff(me.role)) return refuse(reply, 403, 'Only admins and managers can see this.');
    reply.header('cache-control', 'no-store');
    return { role: me.role, people: await people() };
  });

  r.get<{ Params: { email: string } }>('/admin/people/:email', async (req, reply) => {
    const me = await who(req);
    if (!isStaff(me.role)) return refuse(reply, 403, 'Only admins and managers can see this.');
    const email = normEmail(req.params.email);
    if (!email) return refuse(reply, 400, 'That doesn’t look like an email address.');
    const [person] = await people(email);
    if (!person) return refuse(reply, 404, 'There’s no one with that email.');
    const uid = await userIdOf(email);
    const [usage, turns, history, pcs] = await Promise.all([
      uid ? usageFor(uid, 60_000).catch(() => null) : null,
      uid
        ? pool.query(
            `SELECT at, model, input_tokens, output_tokens, first_token_ms, total_ms, status, error_code, tier, rerouted, served_model, reason
               FROM turn_stats WHERE user_id = $1 ORDER BY at DESC LIMIT 50`,
            [uid],
          )
        : null,
      pool.query(`SELECT id, at, actor, action, target, detail FROM admin_log WHERE target = $1 ORDER BY at DESC LIMIT 30`, [email]),
      uid
        ? pool.query(
            `SELECT label, last_seen_at FROM devices WHERE user_id = $1 AND revoked_at IS NULL AND last_seen_at IS NOT NULL
              ORDER BY last_seen_at DESC LIMIT 10`,
            [uid],
          )
        : null,
    ]);
    reply.header('cache-control', 'no-store');
    return {
      person,
      usage,
      turns: (turns?.rows ?? []).map((t) => ({ ...t, at: iso(t.at) })),
      log: history.rows.map((l) => ({ ...l, at: iso(l.at) })),
      pcs: (pcs?.rows ?? []).map((d) => ({ label: d.label, last_seen_at: iso(d.last_seen_at) })),
      can_read_chats: isAdmin(me.role) && !!uid && person.notice_seen,
    };
  });

  r.put<{ Params: { email: string }; Body: { role?: unknown } }>('/admin/people/:email', async (req, reply) => {
    const me = await who(req);
    const email = normEmail(req.params.email);
    if (!email) return refuse(reply, 400, 'That doesn’t look like an email address.');
    const raw = req.body?.role;
    if (raw !== null && !isRole(raw)) return refuse(reply, 400, 'Choose admin, manager, beta tester or no role.');
    const next: Role | null = raw;
    const { ok, current } = await setRole(me.email, email, next, (was) => (next === null ? 'role.removed' : was ? 'role.changed' : 'role.given'));
    if (!ok.ok) return refuse(reply, 403, ok.reason);
    // Removing a role that is already gone still sees to the key: that is what "try again" below
    // comes back as, and stopping here told the admin it had worked while the key went on spending.
    if (current === next && next !== null) return { email, role: next };
    if (next === null && (await retireKey(email)).left) {
      req.log.warn('role removed but the credit key could not be switched off');
      return refuse(reply, 502, 'The role was removed, but their AI credits couldn’t be switched off. Try again in a minute.');
    }
    return { email, role: next };
  });

  // Credit: pause or resume, and this person's own limits. Admins only.
  r.put<{ Params: { email: string }; Body: { paused?: unknown; limits?: Record<string, unknown> } }>(
    '/admin/people/:email/credit',
    async (req, reply) => {
      const me = await who(req);
      if (!isAdmin(me.role)) return refuse(reply, 403, 'Only admins can change someone’s AI credits.');
      const email = normEmail(req.params.email);
      if (!email) return refuse(reply, 400, 'That doesn’t look like an email address.');
      const b = req.body ?? {};
      let five: number | null | undefined, week: number | null | undefined, month: number | null | undefined;
      try {
        five = parseLimit(b.limits?.five_hour_usd);
        week = parseLimit(b.limits?.week_usd);
        month = parseLimit(b.limits?.month_usd);
      } catch (e) {
        return refuse(reply, 400, (e as Error).message);
      }
      const paused = typeof b.paused === 'boolean' ? b.paused : undefined;
      // With the roles held, and the record beside the change: an admin who had just been removed could still raise
      // somebody's limits, and somebody whose role had just gone was told "saved" with nothing to save it on.
      const no = await changingRoles(async (c) => {
        if (!isAdmin(await roleOf(me.email, c))) return { code: 403, why: 'Only admins can change someone’s AI credits.' };
        const kept = await c.query(
          `UPDATE roles SET
             paused = coalesce($2, paused),
             five_hour_usd = CASE WHEN $3 THEN $4 ELSE five_hour_usd END,
             week_usd = CASE WHEN $5 THEN $6 ELSE week_usd END,
             month_usd = CASE WHEN $7 THEN $8 ELSE month_usd END,
             updated_at = now()
           WHERE email = $1`,
          [email, paused ?? null, five !== undefined, five ?? null, week !== undefined, week ?? null, month !== undefined, month ?? null],
        );
        if (!kept.rowCount) return { code: 400, why: 'Give them a role first: AI credits come with a role.' };
        await writeLog(me.email, 'credit.changed', email, { paused, five_hour_usd: five, week_usd: week, month_usd: month }, c);
        return null;
      });
      if (no) return refuse(reply, no.code, no.why);
      const uid = await userIdOf(email);
      // OpenRouter's own cap on the key mustn't be below a raised month.
      if (uid && month !== undefined && config.openrouterManagementKey) {
        await capKeys(uid, Math.max(config.testerMonthlyLimitUsd, month ?? 0));
      }
      // Take effect now, not at the next sweep.
      const usage = uid ? await usageFor(uid, 0).catch(() => null) : null;
      return { ok: true, usage };
    },
  );

  // A fresh credit key: the current one is switched off. Their browser gets a new one on its next visit, the desktop
  // app with its next message (backend/primnox2/account/admin_proxy.py key_after_refusal).
  r.post<{ Params: { email: string } }>('/admin/people/:email/fresh-key', async (req, reply) => {
    const me = await who(req);
    if (!isAdmin(me.role)) return refuse(reply, 403, 'Only admins can give someone a fresh key.');
    const email = normEmail(req.params.email);
    if (!email) return refuse(reply, 400, 'That doesn’t look like an email address.');
    if (!(await roleOf(email))) return refuse(reply, 400, 'Give them a role first: AI credits come with a role.');
    const { off, left } = await retireKey(email);
    // One that did go off is written down, also when the other didn't: that person has already lost a working key.
    if (off || !left) await writeLog(me.email, 'credit.fresh_key', email, { retired: off });
    if (left)
      return refuse(reply, 502, off
        ? `${off} of their ${off + left} keys ${off === 1 ? 'is' : 'are'} off, and OpenRouter didn’t switch off the rest. Try again in a minute.`
        : 'OpenRouter didn’t switch the old key off. Try again in a minute.');
    return { ok: true, retired: off };
  });

  // An invitation: the role, recorded. The email itself is sent by the admin's browser (Supabase sign-in link).
  r.post<{ Body: { email?: unknown; role?: unknown } }>('/admin/invite', async (req, reply) => {
    const me = await who(req);
    const email = normEmail(req.body?.email);
    if (!email) return refuse(reply, 400, 'That doesn’t look like an email address.');
    const role = req.body?.role;
    if (!isRole(role)) return refuse(reply, 400, 'Choose a role to invite them with.');
    const { ok } = await setRole(me.email, email, role, () => 'invited');
    if (!ok.ok) return refuse(reply, 403, ok.reason);
    return { email, role };
  });

  r.get<{ Querystring: { before?: string } }>('/admin/log', async (req, reply) => {
    if (!isStaff((await who(req)).role)) return refuse(reply, 403, 'Only admins and managers can see this.');
    const before = Number(req.query.before ?? 0);
    const { rows } = await pool.query(
      `SELECT id, at, actor, action, target, detail FROM admin_log
        WHERE ($1::bigint = 0 OR id < $1) ORDER BY id DESC LIMIT 100`,
      [Number.isSafeInteger(before) && before > 0 ? before : 0],
    );
    reply.header('cache-control', 'no-store');
    return { log: rows.map((l) => ({ ...l, id: Number(l.id), at: iso(l.at) })) };
  });

  // Someone's sealed chats, for the admin's browser to open. Only after they were shown the beta condition.
  r.get<{ Params: { email: string } }>('/admin/people/:email/chats', async (req, reply) => {
    const me = await who(req);
    if (!isAdmin(me.role)) return refuse(reply, 403, 'Only admins can open someone’s chats.');
    const email = normEmail(req.params.email);
    if (!email) return refuse(reply, 400, 'That doesn’t look like an email address.');
    const uid = await userIdOf(email);
    if (!uid) return refuse(reply, 404, 'They haven’t signed up yet, so there are no chats.');
    const { rows: seen } = await pool.query(`SELECT 1 FROM beta_notice WHERE user_id = $1`, [uid]);
    if (!seen.length)
      return refuse(reply, 403, 'They haven’t been shown the beta condition yet, so their chats stay closed. It appears the next time they open Primnox on the web.');
    const [vault, records] = await Promise.all([
      pool.query(
        `SELECT kdf, wrapped_dek, wrapped_dek_recovery, recovery_salt_b64, keys_ct, key_version FROM vault WHERE user_id = $1`,
        [uid],
      ),
      pool.query(
        // By size too, the newest first: 1000 chats that pack to 6 MB were 486 MB here, and ended the server
        // when an admin opened them.
        `WITH sized AS (
           SELECT id, sum(coalesce(octet_length(body), 0)) OVER (ORDER BY seq DESC) AS run
             FROM (SELECT id, seq, body FROM records
                    WHERE user_id = $1 AND NOT deleted AND kind IN ('conv', 'turn') ORDER BY seq DESC LIMIT 5000) p)
         SELECT id, kind, conversation_id, seq, ts, deleted, body FROM records
          WHERE user_id = $1 AND id IN (SELECT id FROM sized WHERE run <= $2) ORDER BY seq`,
        [uid, CHATS_BYTES],
      ),
    ]);
    await writeLog(me.email, 'chats.opened', email, { records: records.rows.length });
    reply.header('cache-control', 'no-store');
    return {
      vault: vault.rows[0] ?? null,
      records: records.rows.map((x) => ({ ...x, seq: Number(x.seq), ts: Number(x.ts) })),
    };
  });

  // The beta condition was shown to this person (frontend BetaNotice).
  r.post<{ Body: { version?: unknown } }>('/beta/notice', async (req) => {
    const v = Number(req.body?.version);
    await pool.query(
      `INSERT INTO beta_notice (user_id, version) VALUES ($1, $2)
       ON CONFLICT (user_id) DO UPDATE SET version = greatest(beta_notice.version, EXCLUDED.version), seen_at = now()`,
      [req.principal!.userId, Number.isSafeInteger(v) && v > 0 ? v : NOTICE_VERSION],
    );
    return { ok: true };
  });
  r.get('/beta/notice', async (req) => {
    const { rows } = await pool.query<{ version: number }>(`SELECT version FROM beta_notice WHERE user_id = $1`, [req.principal!.userId]);
    return { version: rows[0]?.version ?? 0, current: NOTICE_VERSION };
  });

  // How a reply on AI credits went, on the web or on a PC (account/reply_stats.py): no text. Kept only for people with a role.
  // A row a reply, and nobody gets this many in a day. They aren't in the account's 50 MB (room.ts), so without an end
  // one tester's page could add hundreds of MB a day.
  r.post<{ Body: unknown }>('/telemetry/turn', async (req, reply) => {
    const stat = parseTurnStat(req.body);
    if (!stat) return refuse(reply, 400, 'That isn’t a reply summary.');
    if (!(await roleOf(req.principal?.email))) return reply.code(204).send();
    await pool.query(
      `INSERT INTO turn_stats (user_id, model, input_tokens, output_tokens, first_token_ms, total_ms, status, error_code, tier, rerouted, served_model, reason)
       SELECT $1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12
        WHERE (SELECT count(*) FROM turn_stats WHERE user_id = $1 AND at > now() - interval '1 day') < ${STATS_A_DAY}`,
      [
        req.principal!.userId,
        stat.model,
        stat.input_tokens,
        stat.output_tokens,
        stat.first_token_ms,
        stat.total_ms,
        stat.status,
        stat.error_code,
        stat.tier,
        stat.rerouted,
        stat.served_model,
        stat.reason,
      ],
    );
    return reply.code(204).send();
  });

  // An incognito reply, added to the day's totals. Signed in, so that not just anybody can add to them; who it was isn't written anywhere.
  // Not in the log either: a line there has the address it came from.
  r.post<{ Body: unknown }>('/telemetry/incognito', { logLevel: 'silent' }, async (req, reply) => {
    const c = parseIncognito(req.body);
    if (!c) return refuse(reply, 400, 'That isn’t a count.');
    // At most so many names a day: a page that makes them up can't fill the table.
    await pool
      .query(
        `INSERT INTO incognito_days AS d (place, model, status, chats, replies, first_ms, first_n, total_ms)
         SELECT $1::text, CASE WHEN (SELECT count(DISTINCT model) FROM incognito_days WHERE day = current_date AND model <> $2::text) < ${MODELS_A_DAY} THEN $2::text ELSE 'other' END,
                $3::text, $4::bigint, 1, $5::bigint, $6::bigint, $7::bigint
             ON CONFLICT (day, place, model, status) DO UPDATE
                SET chats = d.chats + EXCLUDED.chats, replies = d.replies + 1, first_ms = d.first_ms + EXCLUDED.first_ms,
                    first_n = d.first_n + EXCLUDED.first_n, total_ms = d.total_ms + EXCLUDED.total_ms`,
        [c.place, c.model, c.status, c.first_reply ? 1 : 0, c.first_token_ms ?? 0, c.first_token_ms === null ? 0 : 1, c.total_ms],
      )
      .catch(noTableYet);
    return reply.code(204).send();
  });
}

/** Admin › Server: how the server is, and what every copy of Primnox is told. */
/** `files`: what was made on AWS Lambda in the last day, and the most there may be (machine.ts). */
export type FilesToday = () => Promise<{ on: boolean; today: number; most: number } | null>;
export function registerOperations(r: FastifyInstance, controls: ControlsStore, health?: Health, shares?: Shares, files?: FilesToday): void {
  r.get('/admin/server', async (req, reply) => {
    if (!isStaff((await who(req)).role)) return refuse(reply, 403, 'Only admins and managers can see this.');
    reply.header('cache-control', 'no-store');
    const reported = await shares?.reported().catch((e: { code?: string }) => {
      if (e.code !== '42P01') throw e;
      return [];
    });
    return { health: health ? await health.view() : null, controls: await controls.read(), reported: reported ?? [], files: (await files?.().catch(() => null)) ?? null };
  });

  // Shared chats that somebody who has the link reported, and what became of each: taken down, or left.
  r.put<{ Params: { id: string }; Body: { down?: unknown } }>('/admin/shares/:id', async (req, reply) => {
    const me = await who(req);
    if (!isStaff(me.role)) return refuse(reply, 403, 'Only admins and managers can do this.');
    if (!shares || typeof req.body?.down !== 'boolean') return refuse(reply, 400, 'Say whether it is taken down or left.');
    if (req.body.down) await shares.takeDown(req.params.id);
    else await shares.leave(req.params.id);
    await writeLog(me.email, req.body.down ? 'share.taken_down' : 'share.left', req.params.id);
    return { ok: true };
  });

  r.put<{ Body: unknown }>('/admin/controls', async (req, reply) => {
    const me = await who(req);
    if (!isAdmin(me.role)) return refuse(reply, 403, 'Only admins can change this for everybody.');
    const next = parseControls(req.body);
    if (typeof next === 'string') return refuse(reply, 400, next);
    try {
      await controls.write(next, me.email);
    } catch (e) {
      if ((e as { code?: string }).code !== '42P01') throw e;
      return refuse(reply, 503, 'The database doesn’t have the table for this yet. Run migration 0019 in Supabase first.');
    }
    await writeLog(me.email, 'controls.changed', 'everybody', { off: next.off, notice: next.notice?.text ?? null });
    return next;
  });
}
