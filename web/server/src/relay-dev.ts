/* The relay alone, for trying remote control on one machine: `npm run dev:relay`.

   The full server needs its Postgres to start; the relay needs nothing, so
   this runs just it, on :8788. With SUPABASE_JWKS_URL set it checks tokens
   exactly as production does. With RELAY_DEV_ANY_TOKEN=1 (or --any-token)
   instead it takes any token as one made-up account, so the mock web build
   (whose sign-in is fake) can reach a real desktop app. That switch exists only in this file,
   which index.ts never imports. */

import { createServer } from 'node:http';
import { attachRelay, type Verify } from './relay.js';

const port = Number(process.env.RELAY_PORT ?? 8788);

async function verifier(): Promise<Verify> {
  if (process.env.RELAY_DEV_ANY_TOKEN === '1' || process.argv.includes('--any-token')) {
    console.warn('[relay-dev] any-token mode: every token is the same account. Never run this way in production.');
    return async () => ({ userId: 'dev-user' });
  }
  // Not auth.ts: its config wants the database address too, which this doesn't use.
  const jwksUrl = process.env.SUPABASE_JWKS_URL;
  if (!jwksUrl) throw new Error('Set SUPABASE_JWKS_URL, or RELAY_DEV_ANY_TOKEN=1 for the mock web build.');
  const { createRemoteJWKSet, jwtVerify } = await import('jose');
  const jwks = createRemoteJWKSet(new URL(jwksUrl));
  return async (token) => {
    const { payload } = await jwtVerify(token, jwks, { audience: 'authenticated' });
    if (!payload.sub) throw new Error('token has no sub');
    return { userId: payload.sub };
  };
}

const server = createServer((req, res) => {
  res.writeHead(req.url === '/health' ? 200 : 404, { 'content-type': 'application/json' });
  res.end(JSON.stringify(req.url === '/health' ? { ok: true, relay: true } : { error: 'not found' }));
});
const relay = attachRelay(server, await verifier(), { log: (m) => console.log(m) });
server.listen(port, '127.0.0.1', () => console.log(`[relay-dev] listening on ws://127.0.0.1:${port}/relay`));
const stop = () => {
  relay.close();
  server.close(() => process.exit(0));
};
process.on('SIGINT', stop);
process.on('SIGTERM', stop);
