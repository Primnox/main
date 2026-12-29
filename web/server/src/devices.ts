/* Settings › Account › Signed-in devices: every place this account is signed in, and signing one out.
 *
 * The desktop and Primnox Web share one account base (2026-12-19), so every sign-in anywhere is one
 * row in Supabase's auth.sessions: when it began, when it was last used, and the app or browser it
 * came from. This server connects as the database's owner, so it reads and deletes those rows itself.
 * Deleting a session deletes its refresh tokens with it (the foreign key cascades), so that device
 * can't renew its sign-in; and requireAuth asks whether a token's session still exists (sessionAlive,
 * cached for a minute), so this server and the relay stop answering it within a minute, instead of
 * when its last access token runs out up to an hour later. */

import type { FastifyInstance, FastifyReply } from 'fastify';

export interface SessionRow {
  id: string;
  created_at: Date | string;
  last_used: Date | string | null;
  user_agent: string | null;
}

export interface DevicesDb {
  list(userId: string): Promise<SessionRow[]>;
  /** How many rows went: 0 when the session isn't this person's, or is gone already. */
  remove(userId: string, sessionId: string): Promise<number>;
  removeOthers(userId: string, keep: string): Promise<number>;
  exists(sessionId: string): Promise<boolean>;
}

export interface Device {
  id: string;
  kind: 'desktop' | 'browser' | 'other';
  name: string;
  signed_in_at: string;
  last_used_at: string | null;
  this_device: boolean;
}

const iso = (d: Date | string | null) => (d === null ? null : new Date(d).toISOString());

/** Words for where a sign-in came from, out of its user agent. */
export function describe(ua: string | null): { kind: Device['kind']; name: string } {
  const a = ua ?? '';
  // The desktop names itself (account/supabase.py): "Primnox desktop (Windows; Cyanexani)".
  const desk = /^Primnox desktop \(([^;)]*)(?:;\s*([^)]*))?\)/.exec(a);
  if (desk) return { kind: 'desktop', name: desk[2] ? `Primnox on ${desk[2]}` : `Primnox on ${desk[1]}` };
  // Builds before that sent httpx's own name.
  if (/^python-httpx\//.test(a)) return { kind: 'desktop', name: 'Primnox desktop app' };
  const browser = /Edg\//.test(a) ? 'Edge' : /OPR\//.test(a) ? 'Opera' : /Firefox\//.test(a) ? 'Firefox'
    : /Chrome\//.test(a) ? 'Chrome' : /Safari\//.test(a) ? 'Safari' : null;
  const os = /Android/.test(a) ? 'Android' : /iPhone|iPad|iPod/.test(a) ? 'iPhone or iPad' : /Windows/.test(a) ? 'Windows'
    : /Mac OS X|Macintosh/.test(a) ? 'Mac' : /Linux|CrOS/.test(a) ? 'Linux' : null;
  if (browser) return { kind: 'browser', name: os ? `${browser} on ${os}` : browser };
  return { kind: 'other', name: a ? 'Another app' : 'Unknown device' };
}

export function toDevices(rows: SessionRow[], current: string | undefined): Device[] {
  return rows
    .map((r) => ({
      id: r.id,
      ...describe(r.user_agent),
      signed_in_at: iso(r.created_at)!,
      last_used_at: iso(r.last_used),
      this_device: r.id === current,
    }))
    .sort((a, b) => Number(b.this_device) - Number(a.this_device) || (b.last_used_at ?? b.signed_in_at).localeCompare(a.last_used_at ?? a.signed_in_at));
}

const ID = /^[0-9a-f-]{36}$/i;
const refuse = (reply: FastifyReply, code: number, error: string) => reply.code(code).send({ error });

/** Inside the signed-in scope (routes.ts). */
export function registerDevices(r: FastifyInstance, db: DevicesDb): void {
  r.get('/account/devices', async (req, reply) => {
    reply.header('cache-control', 'no-store');
    return { devices: toDevices(await db.list(req.principal!.userId), req.principal!.sessionId) };
  });

  r.delete<{ Params: { id: string } }>('/account/devices/:id', async (req, reply) => {
    const id = req.params.id;
    if (!ID.test(id)) return refuse(reply, 400, 'That isn’t a device of this account.');
    if (id === req.principal!.sessionId) return refuse(reply, 409, 'That’s the device you’re using. Use Sign out to sign it out.');
    const n = await db.remove(req.principal!.userId, id);
    if (!n) return refuse(reply, 404, 'That device is already signed out.');
    sessionGone(id);
    return { ok: true };
  });

  r.post('/account/devices/sign-out-others', async (req, reply) => {
    const keep = req.principal!.sessionId;
    if (!keep) return refuse(reply, 400, 'This sign-in doesn’t say which device it is, so nothing was signed out. Sign in again, then try.');
    const rows = await db.list(req.principal!.userId);
    const n = await db.removeOthers(req.principal!.userId, keep);
    for (const s of rows) if (s.id !== keep) sessionGone(s.id);
    return { signed_out: n };
  });
}

/* ── Whether a token's session still exists, for requireAuth and the relay ── */
const SEEN_MS = 60_000;
const seen = new Map<string, { alive: boolean; at: number }>();
let lookup: ((id: string) => Promise<boolean>) | null = null;
let now = Date.now;

export function watchSessions(exists: (id: string) => Promise<boolean>, clock: () => number = Date.now): void {
  lookup = exists;
  now = clock;
  seen.clear();
}

/* Who else wants to know at once: the relay, whose sockets are checked when they open and then
 * stay open for days. */
const onGone = new Set<(id: string) => void>();
export function onSessionGone(tell: (id: string) => void): () => void {
  onGone.add(tell);
  return () => onGone.delete(tell);
}

/** Signed out, or deleted with its account (erase.ts). */
export function sessionGone(id: string): void {
  seen.set(id, { alive: false, at: now() });
  for (const tell of onGone) tell(id);
}

/** True unless the session is known to be signed out. A failed lookup lets the token through: the
 * signature was already checked, and a database hiccup shouldn't sign everyone out. */
export async function sessionAlive(id: string | undefined): Promise<boolean> {
  if (!id || !lookup) return true;
  const hit = seen.get(id);
  if (hit && now() - hit.at < SEEN_MS) return hit.alive;
  let alive = true;
  try {
    alive = await lookup(id);
  } catch {
    alive = true;
  }
  // Signed out while the database was being asked: what it saw is older than that, and writing it
  // down let the device in for another minute.
  const since = seen.get(id);
  if (since && since !== hit && !since.alive) return false;
  if (seen.size > 20_000) seen.clear();
  seen.set(id, { alive, at: now() });
  return alive;
}

/** The real queries, against Supabase's own tables. */
export function pgDevicesDb(pool: { query: (sql: string, args: unknown[]) => Promise<{ rows: any[]; rowCount: number | null }> }): DevicesDb {
  return {
    async list(userId) {
      const { rows } = await pool.query(
        `SELECT id, created_at, greatest(refreshed_at AT TIME ZONE 'UTC', updated_at) AS last_used, user_agent
           FROM auth.sessions WHERE user_id = $1 AND (not_after IS NULL OR not_after > now())`,
        [userId],
      );
      return rows as SessionRow[];
    },
    async remove(userId, sessionId) {
      return (await pool.query(`DELETE FROM auth.sessions WHERE id = $1 AND user_id = $2`, [sessionId, userId])).rowCount ?? 0;
    },
    async removeOthers(userId, keep) {
      return (await pool.query(`DELETE FROM auth.sessions WHERE user_id = $1 AND id <> $2`, [userId, keep])).rowCount ?? 0;
    },
    async exists(sessionId) {
      return (await pool.query(`SELECT 1 FROM auth.sessions WHERE id = $1`, [sessionId])).rows.length > 0;
    },
  };
}
