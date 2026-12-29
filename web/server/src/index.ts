/* Primnox Web — the coordination plane (CRS/1.0-W §3.2).

   Not an orchestrator. It verifies identity, assigns the one global event
   sequence, appends ciphertext to the log, keeps turn/job lifecycle rows, holds
   the GitHub App key for the encrypted sync job, and runs the origin-disconnect
   watchdog. It never sees a plaintext prompt, memory, message, or key. */

import Fastify, { type FastifyError } from 'fastify';
import { config } from './config.js';
import { registerRoutes } from './routes.js';
import { pool } from './db.js';
import { startWatchdog } from './watchdog.js';
import { startLimitWatcher } from './tester-limits-db.js';
import { SyncQueue, type PendingRow, type VaultRow } from './sync.js';
import { githubClientFor } from './github-connection.js';
import { answerFor } from './errors.js';
import { replayAfter } from './events.js';
import { attachRelay } from './relay.js';
import { SignedOut, verifyBearer } from './auth.js';
import { onSessionGone, sessionAlive } from './devices.js';
import { requestLogged } from './request-log.js';
import { projectPFromEnv, registerProjectP } from './project-p.js';

const app = Fastify({
  logger: { level: process.env.LOG_LEVEL ?? 'info', serializers: { req: requestLogged } },
  bodyLimit: 2 * 1024 * 1024,
});

// minimal CORS for the SPA origin — no credentials, JSON only
app.addHook('onRequest', async (req, reply) => {
  reply.header('access-control-allow-origin', config.clientOrigin);
  reply.header('access-control-allow-headers', 'authorization,content-type');
  reply.header('access-control-allow-methods', 'GET,POST,PUT,DELETE,OPTIONS');
  // A browser asks before every call whether it may, and forgets the answer after five seconds: 86 of 100 lines in the log
  // were that question (2026-12-29), and each Admin tab went to Singapore twice.
  if (req.method === 'OPTIONS') reply.header('access-control-max-age', '7200').code(204).send();
});

const sync = new SyncQueue({
  debounceMs: config.syncDebounceMs,
  githubFor: (userId) => githubClientFor(userId).catch(() => null),
  readLastSynced: async (userId) => {
    const { rows } = await pool.query<{ last_synced_seq: string }>(
      `SELECT last_synced_seq FROM sync_state WHERE user_id = $1`,
      [userId],
    );
    return rows[0] ? Number(rows[0].last_synced_seq) : 0;
  },
  loadPending: async (userId, afterSeq) => {
    // As /replay does, up to a size: 5000 events of 2 MB would be more than this server has.
    const rows: PendingRow[] = await replayAfter(userId, afterSeq, 5000);
    const head = rows.length ? Number(rows[rows.length - 1]!.sequence) : afterSeq;
    return { rows, head };
  },
  loadVault: async (userId) => {
    const { rows } = await pool.query<VaultRow>(
      `SELECT kdf, wrapped_dek, wrapped_dek_recovery, recovery_salt_b64, keys_ct, key_version
         FROM vault WHERE user_id = $1`,
      [userId],
    );
    return rows[0] ?? null;
  },
  writeState: async (userId, head, repoHead) => {
    await pool.query(
      `INSERT INTO sync_state (user_id, repo_head, last_synced_seq, updated_at)
       VALUES ($1, $2, $3, now())
       ON CONFLICT (user_id) DO UPDATE
         SET repo_head = EXCLUDED.repo_head,
             last_synced_seq = EXCLUDED.last_synced_seq,
             updated_at = now()`,
      [userId, repoHead, head],
    );
  },
  log: (msg, extra) => app.log.info({ extra }, `[sync] ${msg}`),
});

registerRoutes(app, { sync });

app.setErrorHandler((err: FastifyError, req, reply) => {
  req.log.error({ err }, 'request failed');
  const { status, error } = answerFor(err);
  reply.code(status).send({ error });
});

async function main() {
  await pool.query('SELECT 1'); // fail fast if the DB is unreachable
  const watchdog = startWatchdog(config.originGraceSeconds);
  const limits = startLimitWatcher(config.testerUsageCheckMs, (msg, e) => app.log.warn({ err: e }, `[limits] ${msg}`));

  // Remote control (relay.ts): the desktop app and Primnox Web meet here, on the same port.
  const relay = attachRelay(app.server, verifyBearer, {
    clientOrigin: config.clientOrigin,
    log: (msg) => app.log.info(msg),
    sessionAlive,
    onSessionGone,
    signedOutWords: new SignedOut().said,
  });

  const shutdown = async () => {
    relay.close();
    watchdog.stop();
    limits.stop();
    await app.close();
    await pool.end();
    process.exit(0);
  };
  process.on('SIGTERM', shutdown);
  process.on('SIGINT', shutdown);

  // Project P's guesses (project-p.ts): only when P_ANSWER is set, so a server without it has no such route.
  const projectP = await projectPFromEnv();
  if (projectP) {
    registerProjectP(app, projectP);
    app.log.info(`[project-p] guesses on; scorer ${projectP.scorer ? 'loaded' : 'missing, so the meter rests'}`);
  }

  await app.listen({ port: config.port, host: '0.0.0.0' });
  app.log.info(`primnox-web coordination plane on :${config.port}`);
}

main().catch((e) => {
  app.log.error(e);
  process.exit(1);
});
