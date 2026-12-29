import pg from 'pg';
import { config } from './config.js';

/* Service-role pool. RLS is bypassed here by design: this process assigns the
   one global sequence and appends events (CRS §3.1, §4.2). It reads no payload
   plaintext — payloads are opaque ciphertext. */

/** How to reach the database at `url`: encrypted, unless it is on this machine, and with `ca` (DATABASE_CA) checked as well.

    Supabase (and every managed Postgres) requires TLS; node-postgres opts out by default. The pooler presents a chain
    Node doesn't bundle, so without the certificate that signed it there is nothing to check it against: what passes is
    encrypted, but whoever sits in between could be the one it is encrypted for. */
export function connectionFor(url: string, ca = ''): Pick<pg.PoolConfig, 'connectionString' | 'ssl'> {
  if (ca) {
    // node-postgres lets an sslmode in the address overrule what stands beside it, the certificate included.
    const at = url.lastIndexOf('?');
    const query = at < 0 ? [] : url.slice(at + 1).split('&').filter((p) => p && !/^(ssl\w*|uselibpqcompat)=/i.test(p));
    return { connectionString: (at < 0 ? url : url.slice(0, at)) + (query.length ? `?${query.join('&')}` : ''), ssl: { ca, rejectUnauthorized: true } };
  }
  const hosted = /sslmode=require/.test(url) || !/@(localhost|127\.0\.0\.1|\[::1\])[:/]/.test(url);
  return { connectionString: url, ssl: hosted ? { rejectUnauthorized: false } : undefined };
}

export const pool = new pg.Pool({
  ...connectionFor(config.databaseUrl, config.databaseCa),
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
