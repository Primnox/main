/* The admin dashboard's server side (frontend/src/web/admin/*).
 *
 *   admin        everything: roles, credit (pause, limits, a fresh key), and
 *                reading the chats of people shown the beta condition
 *   manager      sees everything else; gives or removes beta tester only
 *   beta_tester  gets beta credit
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
 * admin_log, which managers can read too. */

import type { FastifyInstance, FastifyReply, FastifyRequest } from 'fastify';
import { pool } from './db.js';
import { config } from './config.js';
import { openRouterKeys } from './tester-keys.js';
import { usageFor } from './tester-limits-db.js';
import { isAdmin, isRole, isStaff, mayChange, normEmail, parseLimit, parseTurnStat, type Role } from './admin-rules.js';
export { mayChange, normEmail, type Role };

/** The beta condition's wording version (frontend/src/web/BetaNotice.tsx). */
export const NOTICE_VERSION = 1;

export async function roleOf(email: string | undefined): Promise<Role | null> {
  const e = normEmail(email);
  if (!e) return null;
  const { rows } = await pool.query<{ role: string }>(`SELECT role FROM roles WHERE email = $1`, [e]);
  return isRole(rows[0]?.role) ? (rows[0]!.role as Role) : null;
}

async function userIdOf(email: string): Promise<string | null> {
  const { rows } = await pool.query<{ id: string }>(`SELECT id FROM auth.users WHERE lower(email) = $1 LIMIT 1`, [email]);
  return rows[0]?.id ?? null;
}

async function log(actor: string, action: string, target: string | null, detail: unknown = null): Promise<void> {
  await pool.query(`INSERT INTO admin_log (actor, action, target, detail) VALUES ($1, $2, $3, $4)`, [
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
  credit: null | { month_usd: number | null; limit_usd: number; paused_until: string | null; paused_window: string | null };
}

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
            (n.user_id IS NOT NULL) AS notice_seen
       FROM u FULL OUTER JOIN roles r ON r.email = u.email
       LEFT JOIN tester_model_keys k ON k.user_id = u.id AND k.disabled_at IS NULL
       LEFT JOIN beta_notice n ON n.user_id = u.id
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

/** Free requests used across everyone: a free attempt is a reply on the free
 *  tier, or one Jev switched away from it (the free try still counted). The day
 *  is UTC, as OpenRouter's. */
export async function freeQuota() {
  const { rows } = await pool.query<{ today: string; minute: string }>(
    `SELECT count(*) FILTER (WHERE at >= date_trunc('day', now() AT TIME ZONE 'utc') AT TIME ZONE 'utc') AS today,
            count(*) FILTER (WHERE at > now() - interval '1 minute') AS minute
       FROM turn_stats
      WHERE (tier = 'free' OR rerouted) AND at > now() - interval '2 days'`,
  );
  return {
    today: Number(rows[0]?.today ?? 0),
    dayLimit: config.freeDailyLimit,
    lastMinute: Number(rows[0]?.minute ?? 0),
    minuteLimit: config.freeMinuteLimit,
  };
}

async function overview() {
  const now = new Date();
  const today = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate()));
  const month = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), 1));
  const week = new Date(now.getTime() - 7 * 86_400_000);
  const [counts, spendToday, spendWeek, spendMonth, replies, byModel, daily, free, jev, jevPeople] = await Promise.all([
    pool.query(
      `SELECT (SELECT count(*) FROM auth.users) AS accounts,
              (SELECT count(*) FROM auth.users WHERE email_confirmed_at IS NOT NULL) AS confirmed,
              (SELECT count(*) FROM auth.users WHERE last_sign_in_at > now() - interval '7 days') AS signed_in_7d,
              (SELECT count(DISTINCT user_id) FROM turn_stats WHERE at > now() - interval '7 days') AS chatting_7d,
              (SELECT count(*) FROM roles WHERE role = 'admin') AS admins,
              (SELECT count(*) FROM roles WHERE role = 'manager') AS managers,
              (SELECT count(*) FROM roles WHERE role = 'beta_tester') AS testers,
              (SELECT count(*) FROM roles r WHERE NOT EXISTS (SELECT 1 FROM auth.users u WHERE lower(u.email) = r.email)) AS waiting,
              (SELECT count(*) FROM tester_model_keys WHERE disabled_at IS NULL AND paused_until > now()) AS paused_now`,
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
    freeQuota(),
    // Jev, this week: where replies went, how many it switched, and why.
    pool.query(
      `SELECT coalesce(tier, 'chosen') AS tier, count(*) AS turns, count(*) FILTER (WHERE rerouted) AS rerouted,
              count(*) FILTER (WHERE status = 'failed') AS failed, avg(first_token_ms) AS first_token_ms
         FROM turn_stats WHERE at > now() - interval '7 days' GROUP BY 1 ORDER BY 1`,
    ),
    pool.query(
      `SELECT lower(u.email) AS email,
              count(*) FILTER (WHERE t.tier = 'free') AS free,
              count(*) FILTER (WHERE t.tier = 'low') AS low,
              count(*) FILTER (WHERE t.tier = 'medium') AS medium,
              count(*) FILTER (WHERE t.rerouted) AS rerouted,
              count(*) FILTER (WHERE t.tier = 'free' OR t.rerouted) AS free_requests
         FROM turn_stats t JOIN auth.users u ON u.id = t.user_id
        WHERE t.at > now() - interval '7 days'
        GROUP BY 1 ORDER BY count(*) DESC LIMIT 50`,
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
    free,
    jev: jev.rows.map((j) => ({
      tier: j.tier,
      turns: n(j.turns),
      rerouted: n(j.rerouted),
      failed: n(j.failed),
      first_token_ms: j.first_token_ms === null ? null : Math.round(Number(j.first_token_ms)),
    })),
    jev_people: jevPeople.rows.map((p) => ({
      email: p.email,
      free: n(p.free),
      low: n(p.low),
      medium: n(p.medium),
      rerouted: n(p.rerouted),
      free_requests: n(p.free_requests),
    })),
  };
}

/** No role left, or an admin asked for a fresh one: this key stops spending now. */
async function retireKey(email: string): Promise<number> {
  const { rows } = await pool.query<{ id: string; key_hash: string }>(
    `SELECT k.id, k.key_hash FROM tester_model_keys k JOIN auth.users u ON u.id = k.user_id
      WHERE lower(u.email) = $1 AND k.disabled_at IS NULL`,
    [email],
  );
  for (const k of rows) {
    if (config.openrouterManagementKey) await openRouterKeys(config.openrouterManagementKey).disable(k.key_hash);
    await pool.query(`UPDATE tester_model_keys SET disabled_at = now() WHERE id = $1`, [k.id]);
  }
  return rows.length;
}

type Who = { email: string; role: Role | null };
async function who(req: FastifyRequest): Promise<Who> {
  const email = normEmail(req.principal?.email) ?? '';
  return { email, role: await roleOf(email) };
}
const refuse = (reply: FastifyReply, code: number, error: string) => reply.code(code).send({ error });

/** Inside the authenticated scope (routes.ts). */
export function registerAdmin(r: FastifyInstance): void {
  r.get('/admin/me', async (req) => ({ role: (await who(req)).role }));

  r.get('/admin/overview', async (req, reply) => {
    if (!isStaff((await who(req)).role)) return refuse(reply, 403, 'Only admins and managers can see this.');
    reply.header('cache-control', 'no-store');
    return overview();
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
    const email = normEmail(decodeURIComponent(req.params.email));
    if (!email) return refuse(reply, 400, 'That doesn’t look like an email address.');
    const [person] = await people(email);
    if (!person) return refuse(reply, 404, 'There’s no one with that email.');
    const uid = await userIdOf(email);
    const [usage, turns, history] = await Promise.all([
      uid ? usageFor(uid, 60_000).catch(() => null) : null,
      uid
        ? pool.query(
            `SELECT at, model, input_tokens, output_tokens, first_token_ms, total_ms, status, error_code, tier, rerouted, served_model, reason
               FROM turn_stats WHERE user_id = $1 ORDER BY at DESC LIMIT 50`,
            [uid],
          )
        : null,
      pool.query(`SELECT id, at, actor, action, target, detail FROM admin_log WHERE target = $1 ORDER BY at DESC LIMIT 30`, [email]),
    ]);
    reply.header('cache-control', 'no-store');
    return {
      person,
      usage,
      turns: (turns?.rows ?? []).map((t) => ({ ...t, at: iso(t.at) })),
      log: history.rows.map((l) => ({ ...l, at: iso(l.at) })),
      can_read_chats: isAdmin(me.role) && !!uid && person.notice_seen,
    };
  });

  r.put<{ Params: { email: string }; Body: { role?: unknown } }>('/admin/people/:email', async (req, reply) => {
    const me = await who(req);
    const email = normEmail(decodeURIComponent(req.params.email));
    if (!email) return refuse(reply, 400, 'That doesn’t look like an email address.');
    const raw = req.body?.role;
    if (raw !== null && !isRole(raw)) return refuse(reply, 400, 'Choose admin, manager, beta tester or no role.');
    const next: Role | null = raw;
    const current = await roleOf(email);
    const ok = mayChange(me, { email, current }, next);
    if (!ok.ok) return refuse(reply, 403, ok.reason);
    if (current === next) return { email, role: next };
    if (next === null) {
      await pool.query(`DELETE FROM roles WHERE email = $1`, [email]);
      await log(me.email, 'role.removed', email, { from: current });
      try {
        await retireKey(email);
      } catch {
        req.log.warn('role removed but the credit key could not be switched off');
        return refuse(reply, 502, 'The role was removed, but their beta credit key couldn’t be switched off. Try again in a minute.');
      }
    } else {
      await pool.query(
        `INSERT INTO roles (email, role, added_by) VALUES ($1, $2, $3)
         ON CONFLICT (email) DO UPDATE SET role = EXCLUDED.role, added_by = EXCLUDED.added_by, updated_at = now()`,
        [email, next, me.email],
      );
      await log(me.email, current ? 'role.changed' : 'role.given', email, { from: current, to: next });
    }
    return { email, role: next };
  });

  // Credit: pause or resume, and this person's own limits. Admins only.
  r.put<{ Params: { email: string }; Body: { paused?: unknown; limits?: Record<string, unknown> } }>(
    '/admin/people/:email/credit',
    async (req, reply) => {
      const me = await who(req);
      if (!isAdmin(me.role)) return refuse(reply, 403, 'Only admins can change someone’s credit.');
      const email = normEmail(decodeURIComponent(req.params.email));
      if (!email) return refuse(reply, 400, 'That doesn’t look like an email address.');
      if (!(await roleOf(email))) return refuse(reply, 400, 'Give them a role first: credit comes with a role.');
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
      await pool.query(
        `UPDATE roles SET
           paused = coalesce($2, paused),
           five_hour_usd = CASE WHEN $3 THEN $4 ELSE five_hour_usd END,
           week_usd = CASE WHEN $5 THEN $6 ELSE week_usd END,
           month_usd = CASE WHEN $7 THEN $8 ELSE month_usd END,
           updated_at = now()
         WHERE email = $1`,
        [email, paused ?? null, five !== undefined, five ?? null, week !== undefined, week ?? null, month !== undefined, month ?? null],
      );
      await log(me.email, 'credit.changed', email, { paused, five_hour_usd: five, week_usd: week, month_usd: month });
      const uid = await userIdOf(email);
      // OpenRouter's own cap on the key mustn't be below a raised month.
      if (uid && month !== undefined && config.openrouterManagementKey) {
        const { rows } = await pool.query<{ key_hash: string }>(
          `SELECT key_hash FROM tester_model_keys WHERE user_id = $1 AND disabled_at IS NULL`,
          [uid],
        );
        const cap = Math.max(config.testerMonthlyLimitUsd, month ?? 0);
        for (const k of rows) await openRouterKeys(config.openrouterManagementKey).setLimit(k.key_hash, cap).catch(() => undefined);
      }
      // Take effect now, not at the next sweep.
      const usage = uid ? await usageFor(uid, 0).catch(() => null) : null;
      return { ok: true, usage };
    },
  );

  // A fresh credit key: the current one is switched off; their browser gets a new one on its next visit.
  r.post<{ Params: { email: string } }>('/admin/people/:email/fresh-key', async (req, reply) => {
    const me = await who(req);
    if (!isAdmin(me.role)) return refuse(reply, 403, 'Only admins can give someone a fresh key.');
    const email = normEmail(decodeURIComponent(req.params.email));
    if (!email) return refuse(reply, 400, 'That doesn’t look like an email address.');
    if (!(await roleOf(email))) return refuse(reply, 400, 'Give them a role first: credit comes with a role.');
    try {
      const n = await retireKey(email);
      await log(me.email, 'credit.fresh_key', email, { retired: n });
      return { ok: true, retired: n };
    } catch {
      return refuse(reply, 502, 'OpenRouter didn’t switch the old key off. Try again in a minute.');
    }
  });

  // An invitation: the role, recorded. The email itself is sent by the admin's browser (Supabase sign-in link).
  r.post<{ Body: { email?: unknown; role?: unknown } }>('/admin/invite', async (req, reply) => {
    const me = await who(req);
    const email = normEmail(req.body?.email);
    if (!email) return refuse(reply, 400, 'That doesn’t look like an email address.');
    const role = req.body?.role;
    if (!isRole(role)) return refuse(reply, 400, 'Choose a role to invite them with.');
    const current = await roleOf(email);
    const ok = mayChange(me, { email, current }, role);
    if (!ok.ok) return refuse(reply, 403, ok.reason);
    await pool.query(
      `INSERT INTO roles (email, role, added_by) VALUES ($1, $2, $3)
       ON CONFLICT (email) DO UPDATE SET role = EXCLUDED.role, added_by = EXCLUDED.added_by, updated_at = now()`,
      [email, role, me.email],
    );
    await log(me.email, 'invited', email, { role });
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
    const email = normEmail(decodeURIComponent(req.params.email));
    if (!email) return refuse(reply, 400, 'That doesn’t look like an email address.');
    const uid = await userIdOf(email);
    if (!uid) return refuse(reply, 404, 'They haven’t signed up yet, so there are no chats.');
    const { rows: seen } = await pool.query(`SELECT 1 FROM beta_notice WHERE user_id = $1`, [uid]);
    if (!seen.length)
      return refuse(reply, 403, 'They haven’t been shown the beta condition yet, so their chats stay closed. It appears the next time they open Primnox.');
    const [vault, records] = await Promise.all([
      pool.query(
        `SELECT kdf, wrapped_dek, wrapped_dek_recovery, recovery_salt_b64, keys_ct, key_version FROM vault WHERE user_id = $1`,
        [uid],
      ),
      pool.query(
        `SELECT id, kind, conversation_id, seq, ts, deleted, body FROM records
          WHERE user_id = $1 AND NOT deleted AND kind IN ('conv', 'turn') ORDER BY seq LIMIT 5000`,
        [uid],
      ),
    ]);
    await log(me.email, 'chats.opened', email, { records: records.rows.length });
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

  // Jev's view of the free requests everyone shares (web/client/src/model/jev.ts).
  r.get('/jev/status', async (req, reply) => {
    if (!(await roleOf(req.principal?.email))) return reply.code(204).send();
    reply.header('cache-control', 'no-store');
    return freeQuota();
  });

  // How a reply on beta credit went: no text. Kept only for people with a role.
  r.post<{ Body: unknown }>('/telemetry/turn', async (req, reply) => {
    const stat = parseTurnStat(req.body);
    if (!stat) return refuse(reply, 400, 'That isn’t a reply summary.');
    if (!(await roleOf(req.principal?.email))) return reply.code(204).send();
    await pool.query(
      `INSERT INTO turn_stats (user_id, model, input_tokens, output_tokens, first_token_ms, total_ms, status, error_code, tier, rerouted, served_model, reason)
       VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)`,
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
}
