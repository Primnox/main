import pg from 'pg';
import { config } from './config.js';

/* Service-role pool. RLS is bypassed here by design: this process assigns the
   one global sequence and appends events (CRS §3.1, §4.2). It reads no payload
   plaintext — payloads are opaque ciphertext. */

// Supabase (and every managed Postgres) requires TLS; node-postgres opts out by
// default. Enable it for a hosted DATABASE_URL, skipping the CA check because
// the pooler presents a chain Node doesn't bundle. A bare localhost URL for
// dev stays plaintext.
const hostedDb =
  /sslmode=require/.test(config.databaseUrl) ||
  !/@(localhost|127\.0\.0\.1|\[::1\])[:/]/.test(config.databaseUrl);

export const pool = new pg.Pool({
  connectionString: config.databaseUrl,
  ssl: hostedDb ? { rejectUnauthorized: false } : undefined,
  max: 10,
  idleTimeoutMillis: 30_000,
  // Without it a request waits for a connection for as long as the database is away, and says nothing.
  connectionTimeoutMillis: 15_000,
});

/* The database hangs up on a connection now and then: a restart, an update, its pooler making room. Node ends the
   process on an 'error' nobody listens for, so one of those took the whole server down, with everybody's remote control
   (tried on 2026-12-29 with pg_terminate_backend). The pool throws the connection away itself and opens another. */
pool.on('error', (e) => console.error('[db] a resting connection was closed:', e.message));
// The pool's own listener is off while a connection is in use: tx() below, between two queries.
pool.on('connect', (c) => {
  c.on('error', (e) => console.error('[db] a connection was closed:', e.message));
});

export type Client = pg.PoolClient;

/** Run `fn` inside a single transaction, rolling back on any throw. */
export async function tx<T>(fn: (c: Client) => Promise<T>): Promise<T> {
  const c = await pool.connect();
  try {
    await c.query('BEGIN');
    const out = await fn(c);
    await c.query('COMMIT');
    return out;
  } catch (e) {
    try {
      await c.query('ROLLBACK');
    } catch {
      /* connection already broken */
    }
    throw e;
  } finally {
    c.release();
  }
}
