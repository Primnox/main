import pg from 'pg';
import { config } from './config.js';
import { SUPABASE_ROOT_CA } from './supabase-ca.js';

/* Service-role pool. RLS is bypassed here by design: this process assigns the
   one global sequence and appends events (CRS §3.1, §4.2). It reads no payload
   plaintext — payloads are opaque ciphertext. */

/** How long to wait for a connection, a free one of ours included. Without it: for ever. */
const CONNECT_MS = 10_000;
/** How long one query may take: a person is waiting for it. Counted on this side, because a pooler may refuse
    `statement_timeout`, which Postgres would count itself. */
const QUERY_MS = 30_000;

/** How to reach the database at `url`, and how to know that it is the one.

    Supabase (and every managed Postgres) requires TLS; node-postgres opts out by default. This used to turn TLS
    on and the check of the certificate off, because Node doesn't know Supabase's own authority: anybody on the way
    could have answered as the database and been given the service password. Now Supabase's root is held against it,
    or `ca` where one is set, or the public authorities for any other host. A bare localhost URL for dev stays
    plaintext. An `sslmode=` in the URL goes before all of this (node-postgres reads it last). */
export function poolOptions(url: string, ca = ''): pg.PoolConfig {
  const hosted = /sslmode=require/.test(url) || !/@(localhost|127\.0\.0\.1|\[::1\])[:/]/.test(url);
  const known = ca || (/\.supabase\.(co|com)[:/]/.test(url) ? SUPABASE_ROOT_CA : undefined);
  return {
    connectionString: url,
    ssl: hosted ? { rejectUnauthorized: true, ca: known } : undefined,
    max: 10,
    idleTimeoutMillis: 30_000,
    connectionTimeoutMillis: CONNECT_MS,
    query_timeout: QUERY_MS,
  };
}

/** A pool that outlives its connections. One that drops (the database restarts, the pooler lets it go) says so as an
    'error' event, and Node ends a process that has one nobody listens to: the whole server went, and every remote
    control session with it. The pool speaks for a connection at rest; one in the middle of a `tx` speaks for itself.
    Nothing is lost by listening: the query under way still fails to whoever asked, and the next opens another. */
export function openPool(options: pg.PoolConfig): pg.Pool {
  const opened = new pg.Pool(options);
  opened.on('error', (e) => console.error('[db] an idle connection was lost:', e.message));
  opened.on('connect', (c) => c.on('error', () => undefined));
  return opened;
}

export const pool = openPool(poolOptions(config.databaseUrl, config.databaseCaCert));

export type Client = pg.PoolClient;

/** Run `fn` inside a single transaction, rolling back on any throw. */
export async function tx<T>(fn: (c: Client) => Promise<T>, from: pg.Pool = pool): Promise<T> {
  const c = await from.connect();
  let broken = false;
  try {
    await c.query('BEGIN');
    const out = await fn(c);
    await c.query('COMMIT');
    return out;
  } catch (e) {
    try {
      await c.query('ROLLBACK');
    } catch {
      // Gone, or still busy with a query that ran out of time. Closed, not handed to the next one who
      // asks: the transaction would still be open on it.
      broken = true;
    }
    throw e;
  } finally {
    c.release(broken);
  }
}
