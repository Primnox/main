/* Route handlers — the coordination plane's surface (CRS/1.0-W §3.2).

   Phase 1: enforce auth, derive identity from the token, drive the event log.
   Every id comes from the client (CRS §1.1) so AAD binding is exact; the server
   validates the shape and relies on primary-key uniqueness. No handler ever
   inspects a payload — the client sends ciphertext, this process stores it.
   State change + its event share one transaction (CRS §4.2). */

import type { FastifyInstance } from 'fastify';
import { requireAuth } from './auth.js';
import { RateLimiter, rateLimitHook } from './rate-limit.js';
import { appendEvent, replayAfter, type EventPayload } from './events.js';
import { pool, tx } from './db.js';
import { BadBatch, putRecords, Saves, syncAfter, validateBatch } from './records.js';
import { costOf, inFlightHook, limits } from './inflight.js';
import type { SyncQueue } from './sync.js';
import { bootstrapUserRepo } from './github-connection.js';
import { config } from './config.js';
import { issueTesterKey, openRouterKeys, testerKeyStatus, type TesterKeyDeps, placeOf } from './tester-keys.js';
import { creditIsOff, nudge, usageFor, usageWithoutKey } from './tester-limits-db.js';
import { registerAdmin, roleOf } from './admin.js';
import { registerCredits } from './credits.js';
import { DocsGate, registerDocsSite, registerDocsTicket } from './docs.js';
import { pgDevicesDb, registerDevices, watchSessions } from './devices.js';
import { emptyR2Folder, measureR2, r2FromEnv, registerFileLinks } from './r2.js';
import { Room, measureIn, roomHook } from './room.js';
import { emptyBody } from './errors.js';

export interface RouteDeps {
  sync: SyncQueue;
}

// Ids have a longest length because room.ts counts what is in a row, not what it is called. With none, 2,600 letters of
// anybody's text went into an event's conversation_id: 1.6 MB kept, 0.15 counted, so 50 MB of room held about 540 (2026-12-28).
const ID = /^[a-z]{2,5}_[0-9a-f-]{8,64}$/i;
const badId = (s: unknown): boolean => typeof s !== 'string' || !ID.test(s);
const badChatId = (s: unknown): boolean => typeof s !== 'string' || !/^[\w-]{1,100}$/.test(s);

interface StartTurnBody {
  turn_id: string;
  user_message_id: string;
  user_message: EventPayload;
  turn_created_event_id: string;
  turn_created: EventPayload;
  asset_ids?: string[];
  origin_device_id?: string | null;
}

interface PostEventBody {
  event_id: string;
  kind: string;
  turn_id: string;
  conversation_id: string;
  payload: EventPayload;
}

interface CompleteBody {
  conversation_id: string;
  assistant_message_id: string;
  assistant_message: EventPayload;
  completion_event_id: string;
  completion: EventPayload;
}

const ALLOWED_EVENT_KINDS = new Set([
  'token',
  'tool.call',
  'tool.result',
  'permission.request',
  'permission.resolved',
  'turn.failed',
  'turn.cancelled',
  'model.egress',
  'memory.written',
  'workspace.created',
  'workspace.updated',
  'asset.ready',
  // A chat's title, pin, archive or delete, sealed by the client (CRS/1.0-W):
  // the server stores it like any other event and can't read it.
  'conversation.meta',
]);

const TESTER_KEY_STATUS: Record<string, number> = {
  not_configured: 503,
  not_a_tester: 403,
  already_issued: 409,
  too_many_replacements: 429,
  limit_reached: 429,
  openrouter_failed: 502,
};

function testerKeyDeps(): TesterKeyDeps {
  return {
    managementKey: config.openrouterManagementKey,
    monthlyLimitUsd: config.testerMonthlyLimitUsd,
    reissuesPer30d: config.testerKeyReissuesPer30d,
    now: () => new Date(),
    isTester: async (email) => {
      // Any role gets beta credit (migration 0008; admin.ts).
      const { rowCount } = await pool.query(`SELECT 1 FROM roles WHERE email = $1`, [email]);
      return (rowCount ?? 0) > 0;
    },
    activeKey: async (userId, place) => {
      const { rows } = await pool.query<{ id: string; key_hash: string; limit_usd: string; created_at: Date }>(
        `SELECT id, key_hash, limit_usd, created_at FROM tester_model_keys
          WHERE user_id = $1 AND place = $2 AND disabled_at IS NULL`,
        [userId, place],
      );
      const r = rows[0];
      return r
        ? { id: r.id, userId, keyHash: r.key_hash, limitUsd: Number(r.limit_usd), createdAt: r.created_at, disabledAt: null }
        : null;
    },
    issuedSince: async (userId, since, place) => {
      const { rows } = await pool.query<{ n: string }>(
        `SELECT count(*) AS n FROM tester_model_keys WHERE user_id = $1 AND created_at >= $2 AND place = $3`,
        [userId, since, place],
      );
      return Number(rows[0]?.n ?? 0);
    },
    saveKey: async (row) => {
      // With where the counting starts. Spend is the difference between two readings, so what went before a key's first
      // one, up to two minutes after it was made, was never counted.
      await pool.query(
        `WITH made AS (INSERT INTO tester_model_keys (user_id, key_hash, limit_usd, place) VALUES ($1, $2, $3, $4))
         INSERT INTO tester_usage_samples (user_id, at, usage_usd)
         SELECT $1, now(), coalesce(sum(usage_usd), 0) FROM tester_model_keys WHERE user_id = $1
         ON CONFLICT DO NOTHING`,
        [row.userId, row.keyHash, row.limitUsd, row.place],
      );
    },
    markDisabled: async (id, usd) => {
      await pool.query(`UPDATE tester_model_keys SET disabled_at = now(), usage_usd = greatest(usage_usd, $2::numeric) WHERE id = $1`, [id, usd]);
    },
    creditIsOff,
    monthLimitFor: async (userId) => {
      const { rows } = await pool.query<{ m: string | null }>(
        `SELECT r.month_usd AS m FROM roles r JOIN auth.users u ON lower(u.email) = r.email WHERE u.id = $1`,
        [userId],
      );
      return Number(rows[0]?.m ?? 0);
    },
    openrouter: openRouterKeys(config.openrouterManagementKey),
  };
}

export function registerRoutes(app: FastifyInstance, deps: RouteDeps): void {
  app.get('/health', async () => ({ ok: true, ts: Date.now() }));

  const limiter = new RateLimiter(config.rateLimitPerMin);
  const saves = new Saves();
  // The docs: pages checked by cookie, out here; the ticket that sets it, inside (docs.ts).
  const docs = new DocsGate({ secret: config.docsSecret || undefined, roleOf, webUrl: config.webUrl });
  registerDocsSite(app, docs, { webUrl: config.webUrl });
  const room = new Room(config.accountRoomMb * 1024 * 1024, measureIn(pool));
  // Attachments on Cloudflare R2 (r2.ts): off, and Supabase Storage used, until its four settings are there.
  const r2 = r2FromEnv();
  const devices = pgDevicesDb(pool);
  watchSessions((id) => devices.exists(id));
  app.register(async (r) => {
    // Before the body is read, not after: a stranger's 16 MB isn't worth reading (inflight.ts).
    r.addHook('onRequest', requireAuth);
    r.addHook('onRequest', rateLimitHook(limiter, costOf));
    r.addHook('onRequest', inFlightHook(limits()));
    r.addHook('preHandler', roomHook(room));
    r.addHook('preHandler', emptyBody);
    registerAdmin(r);
    registerCredits(r);
    registerDevices(r, devices);
    registerDocsTicket(r, docs);
    registerFileLinks(r, r2, r2 ? new Room(config.accountFilesMb * 1024 * 1024, measureR2(r2)) : undefined);

    // CRS/1.0-W §4.3 — open a new turn; return before any model work.
    r.post<{ Params: { id: string }; Body: StartTurnBody }>(
      '/conversations/:id/turns',
      async (req, reply) => {
        const userId = req.principal!.userId;
        const conversationId = req.params.id;
        const b = req.body;
        if (badChatId(conversationId) || badId(b.turn_id) || badId(b.user_message_id) || badId(b.turn_created_event_id)) {
          return reply.code(400).send({ error: 'malformed id' });
        }

        const appended = await tx(async (c) => {
          await c.query(
            `INSERT INTO turns (id, conversation_id, user_id, seq_in_conversation, status, origin_device_id)
             VALUES ($1, $2, $3,
               (SELECT COALESCE(MAX(seq_in_conversation), 0) + 1 FROM turns WHERE conversation_id = $2),
               'queued', $4)`,
            [b.turn_id, conversationId, userId, b.origin_device_id ?? null],
          );
          await c.query(
            `INSERT INTO messages (id, turn_id, user_id, role, body_ct)
             VALUES ($1, $2, $3, 'user', $4)`,
            [b.user_message_id, b.turn_id, userId, JSON.stringify(b.user_message)],
          );
          return appendEvent(
            userId,
            {
              eventId: b.turn_created_event_id,
              scope: 'conversation',
              conversationId,
              turnId: b.turn_id,
              kind: 'turn.created',
              payload: b.turn_created,
            },
            c,
          );
        });

        // TODO(§4.4): arm the origin-disconnect watchdog for this turn.
        return reply.code(202).send({ turn_id: b.turn_id, sequence: appended.sequence });
      },
    );

    // CRS/1.0-W §4.3 — the origin client streams events back to the log.
    r.post<{ Params: { id: string }; Body: PostEventBody }>(
      '/turns/:id/events',
      async (req, reply) => {
        const userId = req.principal!.userId;
        const b = req.body;
        if (badChatId(b.conversation_id) || badId(b.event_id) || badId(b.turn_id)) {
          return reply.code(400).send({ error: 'malformed id' });
        }
        if (!ALLOWED_EVENT_KINDS.has(b.kind)) {
          return reply.code(400).send({ error: `event kind not accepted here: ${b.kind}` });
        }
        const appended = await appendEvent(userId, {
          eventId: b.event_id,
          scope: 'conversation',
          conversationId: b.conversation_id,
          turnId: b.turn_id,
          kind: b.kind,
          payload: b.payload,
        });
        return reply.send({ sequence: appended.sequence });
      },
    );

    // CRS/1.0-W §4.3 — finalize.
    r.post<{ Params: { id: string }; Body: CompleteBody }>(
      '/turns/:id/complete',
      async (req, reply) => {
        const userId = req.principal!.userId;
        const turnId = req.params.id;
        const b = req.body;
        if (badChatId(b.conversation_id) || badId(turnId) || badId(b.assistant_message_id) || badId(b.completion_event_id)) {
          return reply.code(400).send({ error: 'malformed id' });
        }

        const appended = await tx(async (c) => {
          await c.query(
            `UPDATE turns SET status = 'completed', completed_at = now()
             WHERE id = $1 AND user_id = $2`,
            [turnId, userId],
          );
          await c.query(
            `INSERT INTO messages (id, turn_id, user_id, role, body_ct)
             VALUES ($1, $2, $3, 'assistant', $4)`,
            [b.assistant_message_id, turnId, userId, JSON.stringify(b.assistant_message)],
          );
          return appendEvent(
            userId,
            {
              eventId: b.completion_event_id,
              scope: 'conversation',
              conversationId: b.conversation_id,
              turnId,
              kind: 'turn.completed',
              payload: b.completion,
            },
            c,
          );
        });

        deps.sync.schedule(userId); // §W2 — debounced encrypted mirror to the user's repo
        return reply.send({ sequence: appended.sequence });
      },
    );

    // CRS §9 — cancellation (idempotent, §9.1.2).
    r.delete<{ Params: { id: string } }>('/turns/:id', async (req, reply) => {
      const userId = req.principal!.userId;
      const turnId = req.params.id;
      await tx(async (c) => {
        await c.query(
          `UPDATE turns SET status = 'cancelled'
           WHERE id = $1 AND user_id = $2 AND status NOT IN ('completed','failed','cancelled')`,
          [turnId, userId],
        );
        await c.query(
          `UPDATE jobs SET cancel_requested = true
           WHERE turn_id = $1 AND user_id = $2 AND status IN ('queued','running')`,
          [turnId, userId],
        );
      });
      return reply.send({ ok: true });
    });

    // CRS §8.1 — reconnect replay. `after` is last_event_seen.
    r.get<{ Querystring: { after?: string } }>('/replay', async (req, reply) => {
      const userId = req.principal!.userId;
      const after = Number(req.query.after ?? 0);
      // As /sync does: 1.5 or 1e300 went to the database as they were, and came back as a server error.
      if (!Number.isSafeInteger(after) || after < 0) return reply.code(400).send({ error: 'after must be a whole number.' });
      const events = await replayAfter(userId, after);
      const head = events.length ? Number(events[events.length - 1]!.sequence) : after;
      return reply.send({ events, sync: { head } });
    });

    // CRS/1.0-W §5, §W1 — the sealed vault blob. All fields are ciphertext or
    // non-secret metadata; the server cannot derive a key from any of it.
    r.get('/vault', async (req, reply) => {
      const userId = req.principal!.userId;
      const { rows } = await pool.query(
        `SELECT kdf, wrapped_dek, wrapped_dek_recovery, recovery_salt_b64, keys_ct, key_version
           FROM vault WHERE user_id = $1`,
        [userId],
      );
      return reply.send(rows[0] ?? null);
    });

    r.post<{
      Body: {
        kdf: unknown;
        wrapped_dek: unknown;
        wrapped_dek_recovery?: unknown;
        recovery_salt_b64?: string | null;
        keys_ct?: unknown;
        key_version: number;
      };
    }>('/vault', async (req, reply) => {
      const userId = req.principal!.userId;
      const b = req.body;
      if (!b.kdf || !b.wrapped_dek || !Number.isSafeInteger(b.key_version)) {
        return reply.code(400).send({ error: 'incomplete vault blob' });
      }
      await pool.query(
        `INSERT INTO vault (user_id, kdf, wrapped_dek, wrapped_dek_recovery, recovery_salt_b64, keys_ct, key_version, updated_at)
         VALUES ($1, $2, $3, $4, $5, $6, $7, now())
         ON CONFLICT (user_id) DO UPDATE
           SET kdf = EXCLUDED.kdf,
               wrapped_dek = EXCLUDED.wrapped_dek,
               wrapped_dek_recovery = EXCLUDED.wrapped_dek_recovery,
               recovery_salt_b64 = EXCLUDED.recovery_salt_b64,
               keys_ct = COALESCE(EXCLUDED.keys_ct, vault.keys_ct),
               key_version = EXCLUDED.key_version,
               updated_at = now()`,
        [
          userId,
          JSON.stringify(b.kdf),
          JSON.stringify(b.wrapped_dek),
          b.wrapped_dek_recovery ? JSON.stringify(b.wrapped_dek_recovery) : null,
          b.recovery_salt_b64 ?? null,
          b.keys_ct ? JSON.stringify(b.keys_ct) : null,
          b.key_version,
        ],
      );
      deps.sync.schedule(userId); // mirror the vault tree to the repo if connected (§9.2)
      return reply.send({ ok: true });
    });

    // Engine v2 (records.ts): write a batch of sealed rows; read what changed.
    r.put('/records', { bodyLimit: 16 * 1024 * 1024 }, async (req, reply) => {
      let batch;
      try {
        batch = validateBatch(req.body);
      } catch (e) {
        if (e instanceof BadBatch) return reply.code(400).send({ error: e.message });
        throw e;
      }
      const userId = req.principal!.userId;
      const saved = saves.run(userId, () => tx((c) => putRecords(c, userId, batch)));
      if (!saved) return reply.code(409).send({ error: 'Your data is being deleted, so nothing is saved right now. Try again in a minute.' });
      const { head } = await saved;
      // A turn just ended, so a tester's spend just moved: check their windows soon.
      nudge(userId);
      return reply.send({ head });
    });
    r.get<{ Querystring: { after?: string } }>('/sync', async (req, reply) => {
      const after = Number(req.query.after ?? 0);
      if (!Number.isSafeInteger(after) || after < 0) return reply.code(400).send({ error: 'after must be a whole number.' });
      return reply.send(await syncAfter(pool, req.principal!.userId, after));
    });

    // Start over — a lost passphrase with no recovery phrase. Drops the vault
    // row and this user's runtime content so first-run can build a new one.
    // The GitHub connection is intentionally left alone (the repo stays; a new
    // vault re-syncs into it). Each table by itself, no transaction: one that fails
    // must not bring the others back. But it is said: this answered "ok" whatever
    // happened, and a person who asked for everything to be deleted was told it was.
    // The vault goes last and only after the rest, so "start over" can be asked again.
    r.delete('/vault', async (req, reply) => {
      const userId = req.principal!.userId;
      // A save already on its way was kept after everything had been deleted, and "ok" was said over it.
      await saves.stop(userId);
      reply.raw.once('close', () => saves.startSoon(userId));
      const tables = [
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
        'sync_state',
        'records',
        'record_heads',
        // The passphrase itself, where a beta server kept it (POST /beta/escrow): it opens nothing any more, and may be used elsewhere.
        'beta_passphrase_escrow',
        'vault',
      ];
      const left: string[] = [];
      // The attachments first: sealed, and no use to anybody without the vault, but asked to be deleted like the rest.
      if (r2) {
        await emptyR2Folder(r2, userId).catch((e: unknown) => {
          left.push('files');
          req.log.error({ err: e }, 'start over: could not delete the files');
        });
      }
      // What they wrote when they asked for AI credits. That they asked, and the answer, stay: a no holds for a week.
      await pool.query(`UPDATE credit_requests SET note = NULL WHERE user_id = $1`, [userId]).catch((e: { code?: string }) => {
        if (e?.code === '42P01') return;
        left.push('credit_requests');
        req.log.error({ err: e, table: 'credit_requests' }, 'start over: could not delete');
      });
      for (const t of tables) {
        if (t === 'vault' && left.length) break;
        await pool.query(`DELETE FROM ${t} WHERE user_id = $1`, [userId]).catch((e: { code?: string }) => {
          // No such table or column: a database with fewer migrations, and nothing of theirs there.
          if (e?.code === '42P01' || e?.code === '42703') return;
          left.push(t);
          req.log.error({ err: e, table: t }, 'start over: could not delete');
        });
      }
      if (left.length) {
        return reply.code(500).send({ error: 'Some of your data couldn’t be deleted, so your vault is still here. Try again in a minute.' });
      }
      return reply.send({ ok: true });
    });

    // CRS/1.0-W §8, §W2 — record a GitHub App installation for this user.
    // `code` is GitHub's word for who this is: it lets the server ask, as them,
    // which installations are theirs, create the private primnox-data repo and
    // attach it (§3.5). An installation id alone proves nothing (anyone can type
    // a number), so without a code there is nothing to connect.
    r.post<{ Body: { installation_id?: string; code?: string } }>(
      '/github/connect',
      async (req, reply) => {
        const userId = req.principal!.userId;
        const bodyInstall = String(req.body.installation_id ?? '');
        const code = typeof req.body.code === 'string' ? req.body.code : '';
        if (!code) {
          return reply.code(400).send({ error: 'GitHub didn’t say who you are. Connect GitHub again from Settings.' });
        }

        let repoFullName: string;
        let repoId: number;
        let installationId: string;
        try {
          ({ repoFullName, repoId, installationId } = await bootstrapUserRepo(
            code,
            /^\d+$/.test(bodyInstall) ? bodyInstall : undefined,
          ));
        } catch (e) {
          return reply.code(400).send({ error: (e as Error).message });
        }

        await pool.query(
          `INSERT INTO github_connection (user_id, installation_id, repo_id, repo_full_name, status)
           VALUES ($1, $2, $3, $4, 'connected')
           ON CONFLICT (user_id) DO UPDATE
             SET installation_id = EXCLUDED.installation_id,
                 repo_id = EXCLUDED.repo_id,
                 repo_full_name = EXCLUDED.repo_full_name,
                 status = 'connected',
                 connected_at = now()`,
          [userId, installationId, String(repoId), repoFullName],
        );
        void deps.sync.flush(userId); // populate the repo now, not just after the next turn
        return reply.send({ connected: true, repo_full_name: repoFullName });
      },
    );

    // Beta testers' model keys: whether this person may get one, and has one.
    r.get<{ Querystring: { place?: string } }>('/model-key', async (req) => {
      const st = await testerKeyStatus(testerKeyDeps(), req.principal!, placeOf(req.query.place));
      return { eligible: st.eligible, issued: st.issued, limit_usd: st.limitUsd };
    });

    // What a tester has spent in each window, and whether their key is paused.
    r.get('/model-key/usage', async (req, reply) => {
      const me = req.principal!.userId;
      const u = (await usageFor(me, 30_000)) ?? (await usageWithoutKey(me));
      if (!u) return reply.code(404).send({ error: 'no_key' });
      reply.header('cache-control', 'no-store');
      return {
        five_hour: { used_usd: u.fiveHour.usedUsd, limit_usd: u.fiveHour.limitUsd },
        week: { used_usd: u.week.usedUsd, limit_usd: u.week.limitUsd },
        month: { used_usd: u.month.usedUsd, limit_usd: u.month.limitUsd, resets_at: u.month.resetsAt },
        paused_until: u.pausedUntil,
        paused_window: u.pausedWindow,
      };
    });

    // Give a listed tester their own capped OpenRouter key, returned once.
    r.post<{ Body: { replace?: boolean; place?: string } }>('/model-key', async (req, reply) => {
      const out = await issueTesterKey(testerKeyDeps(), req.principal!, { replace: req.body?.replace === true, place: placeOf(req.body?.place) });
      if (!out.ok) {
        req.log.warn({ code: out.code, detail: out.detail }, 'tester model key not issued');
        return reply.code(TESTER_KEY_STATUS[out.code] ?? 400).send({ error: out.code });
      }
      // The key is shown once; keep it out of any cache between here and the browser.
      reply.header('cache-control', 'no-store');
      return reply.send({ key: out.key, limit_usd: out.limitUsd });
    });

    // BETA ONLY (config.betaEscrow) — store the plaintext passphrase so the
    // operator can recover a locked-out tester. 404 when the flag is off so the
    // surface doesn't exist in normal builds. Remove at GA (migration 0002).
    r.post<{ Body: { passphrase?: string } }>('/beta/escrow', async (req, reply) => {
      if (!config.betaEscrow) return reply.code(404).send({ error: 'not found' });
      const userId = req.principal!.userId;
      const passphrase = typeof req.body.passphrase === 'string' ? req.body.passphrase : '';
      if (passphrase.length < 1) return reply.code(400).send({ error: 'passphrase required' });
      await pool.query(
        `INSERT INTO beta_passphrase_escrow (user_id, passphrase)
         VALUES ($1, $2)
         ON CONFLICT (user_id) DO UPDATE SET passphrase = EXCLUDED.passphrase, updated_at = now()`,
        [userId, passphrase],
      );
      return reply.send({ stored: true });
    });

    r.post('/github/disconnect', async (req, reply) => {
      const userId = req.principal!.userId;
      await pool.query(`DELETE FROM github_connection WHERE user_id = $1`, [userId]);
      return reply.send({ connected: false });
    });

    r.get('/github/status', async (req, reply) => {
      const userId = req.principal!.userId;
      const { rows } = await pool.query<{ repo_full_name: string | null; status: string }>(
        `SELECT repo_full_name, status FROM github_connection WHERE user_id = $1`,
        [userId],
      );
      return reply.send(rows[0] ?? { status: 'disconnected', repo_full_name: null });
    });
  });
}
