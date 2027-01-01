/* Deleting what somebody asked to have deleted: their data ("start over", DELETE /vault), or the account with it
   (POST /account/delete, Settings › Account on the web).

   Each table by itself, no transaction: one that fails must not bring the others back. But it is said: "start over"
   answered "ok" whatever happened, and a person who asked for everything to be deleted was told it was. */

import type { FastifyBaseLogger, FastifyInstance } from 'fastify';
import { changingRoles, retireKey, roleOf } from './admin.js';
import { pool } from './db.js';
import { sessionGone, type DevicesDb } from './devices.js';
import { emptyR2Folder, type R2Config } from './r2.js';
import type { Saves } from './records.js';

/** What they made and what opens it. The vault goes last and only after the rest, so it can be asked for again. */
export const DATA = [
  'events',
  'messages',
  'turns',
  'jobs',
  'canvas_updates',
  'workspaces',
  'memories',
  'assets',
  'conversations',
  'folders',
  'usage',
  'sync_state', // empty, and gone with migration 0017
  'records',
  'record_heads',
  // The passphrase in plain text, for whoever let the beta team keep it (migration 0002). It outlived the vault it opened.
  'beta_passphrase_escrow',
  'vault',
];

/** What belongs to the account and not to its data. "Start over" leaves it: the person is still here.
    erase.test.ts holds both lists against the migrations, so that a new table with somebody's rows in it isn't forgotten. */
export const ACCOUNT = [
  'turn_stats',
  'tester_usage_samples',
  'tester_model_keys',
  'credit_requests',
  'chat_shares',
  'file_slips',
  'beta_notice',
  'beta_key_escrow',
  'github_connection', // the same
  'devices',
  'sessions',
  'profiles',
];

/** Runs `sql`, and says whether it is done. No such table or column is done: a database with fewer migrations, and
    nothing of theirs there. */
async function did(log: FastifyBaseLogger, what: string, sql: string, args: unknown[]): Promise<boolean> {
  try {
    await pool.query(sql, args);
    return true;
  } catch (e) {
    const code = (e as { code?: string }).code;
    if (code === '42P01' || code === '42703') return true;
    log.error({ err: e, table: what }, 'could not delete');
    return false;
  }
}

/** Everything of a person's but the account. What is left, by name: nothing, when it all went. */
export async function eraseData(userId: string, r2: R2Config | null, log: FastifyBaseLogger): Promise<string[]> {
  const left: string[] = [];
  // The attachments first: sealed, and no use to anybody without the vault, but asked to be deleted like the rest.
  // In Supabase Storage they can only be deleted by the person, so there their browser does it (frontend/src/web/files.ts).
  if (r2) {
    await emptyR2Folder(r2, userId).catch((e: unknown) => {
      left.push('files');
      log.error({ err: e }, 'could not delete the files');
    });
  }
  // What they wrote when they asked for AI credits. That they asked, and the answer, stay: a no holds for a week.
  if (!(await did(log, 'credit_requests', `UPDATE credit_requests SET note = NULL WHERE user_id = $1`, [userId]))) left.push('credit_requests');
  for (const t of DATA) {
    if (t === 'vault' && left.length) break;
    if (!(await did(log, t, `DELETE FROM ${t} WHERE user_id = $1`, [userId]))) left.push(t);
  }
  return left;
}

export interface EraseDeps {
  saves: Saves;
  r2: R2Config | null;
  devices: Pick<DevicesDb, 'list'>;
}

/** Inside the signed-in scope (routes.ts). */
export function registerAccountDeletion(r: FastifyInstance, deps: EraseDeps): void {
  /* `check` only asks whether it would be done. The browser asks that before it deletes the files, which it has to do
     first: once the account is gone, nobody may touch them. */
  r.post<{ Body: { email?: unknown; check?: unknown } }>('/account/delete', async (req, reply) => {
    const { userId } = req.principal!;
    const me = (req.principal!.email ?? '').trim().toLowerCase();
    const typed = typeof req.body.email === 'string' ? req.body.email.trim().toLowerCase() : '';
    if (!me || typed !== me) return reply.code(400).send({ error: 'That isn’t this account’s email address, so nothing was deleted. Type it as you sign in with it.' });
    // As with their role (admin-rules.ts mayChange): the last admin would leave nobody to give another one.
    const ADMIN = { error: 'You’re an admin, so your account can’t be deleted yet. Ask another admin to take that role away first.' };
    if ((await roleOf(me)) === 'admin') return reply.code(409).send(ADMIN);
    if (req.body.check === true) return { ok: true };

    // No save on its way may be kept after everything else has gone, and none comes in until the browser has read the answer.
    await deps.saves.stop(userId);
    reply.raw.once('close', () => deps.saves.startSoon(userId));

    // The role first: without one there is no new AI credits key, so those there are can be switched off for good.
    const admin = await changingRoles(async (c) => {
      if ((await roleOf(me, c)) === 'admin') return true;
      await c.query(`DELETE FROM roles WHERE email = $1`, [me]);
      return false;
    });
    if (admin) return reply.code(409).send(ADMIN);
    // Their rows are how Primnox finds the keys. Deleted while OpenRouter still takes one, it would go on spending unseen.
    const left = (await retireKey(me)).left ? ['tester_model_keys'] : [];
    left.push(...(await eraseData(userId, deps.r2, req.log)));
    if (!left.length) {
      for (const t of ACCOUNT) if (!(await did(req.log, t, `DELETE FROM ${t} WHERE user_id = $1`, [userId]))) left.push(t);
      /* Where they stand in other people's rows, and in the log of what admins did, a name that says nothing. The same one
         in each line: the log is there to show who opened whose chats, also when that person has left. */
      const nobody = `deleted account ${userId.slice(0, 8)}`;
      for (const [t, sql] of [
        ['beta_testers', `DELETE FROM beta_testers WHERE lower(email) = $1`],
        ['roles', `UPDATE roles SET added_by = $2 WHERE lower(added_by) = $1`],
        ['credit_requests', `UPDATE credit_requests SET decided_by = $2 WHERE lower(decided_by) = $1`],
        ['admin_log', `UPDATE admin_log SET actor = $2 WHERE lower(actor) = $1`],
        ['admin_log', `UPDATE admin_log SET target = $2 WHERE lower(target) = $1`],
      ] as const) {
        if (!(await did(req.log, t, sql, sql.includes('$2') ? [me, nobody] : [me]))) left.push(t);
      }
    }
    // The sign-in last, and only when the rest is gone: it is what they would need to ask again.
    const signedIn = left.length ? [] : await deps.devices.list(userId).catch(() => []);
    if (left.length || !(await did(req.log, 'auth.users', `DELETE FROM auth.users WHERE id = $1`, [userId]))) {
      return reply.code(500).send({ error: 'Some of your data couldn’t be deleted, so your account is still here. Try again in a minute.' });
    }
    // Every device's session went with it. Said at once, or this server and the relay would go on answering them for a minute.
    const mine = req.principal!.sessionId;
    for (const id of new Set([...signedIn.map((s) => s.id), ...(mine ? [mine] : [])])) sessionGone(id);
    return { ok: true };
  });
}
