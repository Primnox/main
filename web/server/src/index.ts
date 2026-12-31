/* Primnox Web — the coordination plane (CRS/1.0-W §3.2).

   Not an orchestrator. It verifies identity, assigns the one global event
   sequence, appends ciphertext to the log, keeps turn/job lifecycle rows, and
   runs the origin-disconnect watchdog. It never sees a plaintext prompt,
   memory, message, or key. */

import Fastify, { type FastifyError } from 'fastify';
import { config } from './config.js';
import { registerRoutes } from './routes.js';
import { pool } from './db.js';
import { startWatchdog } from './watchdog.js';
import { startLimitWatcher } from './tester-limits-db.js';
import { answerFor } from './errors.js';
import { headersHook } from './headers.js';
import { attachRelay } from './relay.js';
import { SignedOut, verifyBearer } from './auth.js';
import { onSessionGone, sessionAlive } from './devices.js';
import { requestLogged } from './request-log.js';
import { Health, routeOf, watch } from './health.js';
import { projectPFromEnv, registerProjectP } from './project-p.js';

const app = Fastify({
  logger: { level: process.env.LOG_LEVEL ?? 'info', serializers: { req: requestLogged } },
  bodyLimit: 2 * 1024 * 1024,
});

app.addHook('onRequest', headersHook(config.clientOrigins));

const health = new Health((sql, args) => pool.query(sql, args));
watch(app, health);
registerRoutes(app, health);

app.setErrorHandler((err: FastifyError, req, reply) => {
  req.log.error({ err }, 'request failed');
  const { status, error } = answerFor(err);
  if (status >= 500) health.wentWrong(routeOf(req), status, err);
  reply.code(status).send({ error });
});

async function main() {
  await pool.query('SELECT 1'); // fail fast if the DB is unreachable
  await health.start();
  const watchdog = startWatchdog(config.originGraceSeconds);
  const limits = startLimitWatcher(config.testerUsageCheckMs, (msg, e) => app.log.warn({ err: e }, `[limits] ${msg}`));

  // Remote control (relay.ts): the desktop app and Primnox Web meet here, on the same port.
  const relay = attachRelay(app.server, verifyBearer, {
    clientOrigins: config.clientOrigins,
    log: (msg) => app.log.info(msg),
    sessionAlive,
    onSessionGone,
    signedOutWords: new SignedOut().said,
  });

  const shutdown = async () => {
    relay.close();
    watchdog.stop();
    limits.stop();
    await health.stop();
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

  if (config.clientOrigins.includes('*')) {
    app.log.warn('CLIENT_ORIGIN isn’t set, so any website may ask this server and its relay. Set it to the app’s addresses, separated by commas.');
  }

  await app.listen({ port: config.port, host: '0.0.0.0' });
  app.log.info(`primnox-web coordination plane on :${config.port}`);
}

main().catch((e) => {
  app.log.error(e);
  process.exit(1);
});
