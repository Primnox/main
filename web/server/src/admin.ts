/* The admin dashboard's server side: who has which role, and who may change it.
 *
 *   admin        sees everyone; gives or removes any role
 *   manager      sees everyone; gives or removes beta_tester only
 *   beta_tester  nothing extra
 *
 * Roles live in `roles` (migration 0008), keyed by lower-case email so one can
 * be given before the person signs up. Every role gets beta credit. Taking
 * someone's last role away switches their credit key off at OpenRouter at once.
 * An admin can't take away their own admin role, so the dashboard can't be
 * left with no one able to run it. */

import type { FastifyInstance } from 'fastify';
import { pool } from './db.js';
import { config } from './config.js';
import { openRouterKeys } from './tester-keys.js';

import { isRole, mayChange, normEmail, type Role } from './admin-rules.js';
export { mayChange, normEmail, type Role };

export async function roleOf(email: string | undefined): Promise<Role | null> {
  const e = normEmail(email);
  if (!e) return null;
  const { rows } = await pool.query<{ role: string }>(`SELECT role FROM roles WHERE email = $1`, [e]);
  return isRole(rows[0]?.role) ? rows[0]!.role as Role : null;
}

export interface Person {
  email: string;
  role: Role | null;
  /** null: given a role but hasn't signed up yet */
  joined_at: string | null;
  confirmed: boolean;
  last_sign_in_at: string | null;
  credit: null | { month_usd: number | null; limit_usd: number; paused_until: string | null; paused_window: string | null };
}

async function people(): Promise<Person[]> {
  const { rows } = await pool.query<{
    email: string;
    role: string | null;
    joined_at: Date | null;
    confirmed: boolean | null;
    last_sign_in_at: Date | null;
    has_key: boolean;
    month_usd: string | null;
    limit_usd: string | null;
    paused_until: Date | null;
    paused_window: string | null;
  }>(
    `WITH u AS (
       SELECT id, lower(email) AS email, created_at, email_confirmed_at, last_sign_in_at
         FROM auth.users WHERE email IS NOT NULL
     )
     SELECT coalesce(u.email, r.email) AS email, r.role,
            u.created_at AS joined_at, (u.email_confirmed_at IS NOT NULL) AS confirmed, u.last_sign_in_at,
            (k.id IS NOT NULL) AS has_key, k.month_usd, k.limit_usd, k.paused_until, k.paused_window
       FROM u FULL OUTER JOIN roles r ON r.email = u.email
       LEFT JOIN tester_model_keys k ON k.user_id = u.id AND k.disabled_at IS NULL
      ORDER BY (r.role IS NULL), coalesce(u.created_at, r.updated_at) DESC
      LIMIT 2000`,
  );
  return rows.map((r) => ({
    email: r.email,
    role: isRole(r.role) ? r.role : null,
    joined_at: r.joined_at ? r.joined_at.toISOString() : null,
    confirmed: !!r.confirmed,
    last_sign_in_at: r.last_sign_in_at ? r.last_sign_in_at.toISOString() : null,
    credit: r.has_key
      ? {
          month_usd: r.month_usd === null ? null : Number(r.month_usd),
          limit_usd: Number(r.limit_usd ?? 0),
          paused_until: r.paused_until ? r.paused_until.toISOString() : null,
          paused_window: r.paused_window,
        }
      : null,
  }));
}

/** No role left: their credit key stops spending now. */
async function retireKey(email: string): Promise<void> {
  const { rows } = await pool.query<{ id: string; key_hash: string }>(
    `SELECT k.id, k.key_hash FROM tester_model_keys k JOIN auth.users u ON u.id = k.user_id
      WHERE lower(u.email) = $1 AND k.disabled_at IS NULL`,
    [email],
  );
  for (const k of rows) {
    if (config.openrouterManagementKey) await openRouterKeys(config.openrouterManagementKey).disable(k.key_hash);
    await pool.query(`UPDATE tester_model_keys SET disabled_at = now() WHERE id = $1`, [k.id]);
  }
}

/** Inside the authenticated scope (routes.ts). */
export function registerAdmin(r: FastifyInstance): void {
  r.get('/admin/me', async (req) => ({ role: await roleOf(req.principal?.email) }));

  r.get('/admin/people', async (req, reply) => {
    const role = await roleOf(req.principal?.email);
    if (role !== 'admin' && role !== 'manager') return reply.code(403).send({ error: 'Only admins and managers can see this.' });
    reply.header('cache-control', 'no-store');
    return { role, people: await people() };
  });

  r.put<{ Params: { email: string }; Body: { role?: unknown } }>('/admin/people/:email', async (req, reply) => {
    const actorEmail = normEmail(req.principal?.email);
    const actorRole = await roleOf(actorEmail ?? undefined);
    const email = normEmail(decodeURIComponent(req.params.email));
    if (!email) return reply.code(400).send({ error: 'That doesn’t look like an email address.' });
    const raw = req.body?.role;
    if (raw !== null && !isRole(raw)) return reply.code(400).send({ error: 'Choose admin, manager, beta tester or no role.' });
    const next: Role | null = raw;
    const current = await roleOf(email);
    const ok = mayChange({ email: actorEmail ?? '', role: actorRole }, { email, current }, next);
    if (!ok.ok) return reply.code(403).send({ error: ok.reason });
    if (next === null) {
      await pool.query(`DELETE FROM roles WHERE email = $1`, [email]);
      try {
        await retireKey(email);
      } catch {
        req.log.warn('role removed but the credit key could not be switched off');
        return reply.code(502).send({
          error: 'The role was removed, but their beta credit key couldn’t be switched off. Try again in a minute.',
        });
      }
    } else {
      await pool.query(
        `INSERT INTO roles (email, role, added_by) VALUES ($1, $2, $3)
         ON CONFLICT (email) DO UPDATE SET role = EXCLUDED.role, added_by = EXCLUDED.added_by, updated_at = now()`,
        [email, next, actorEmail],
      );
    }
    return { email, role: next };
  });
}
