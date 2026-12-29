import { EventEmitter } from 'node:events';
import pg from 'pg';
import { afterAll, beforeEach, describe, expect, it, vi } from 'vitest';

/* A connection that the database closes must not take the server with it. With PRIMNOX_TEST_PG=postgres://… also against a
   real one, which closes them as Supabase does. */

const url = process.env.PRIMNOX_TEST_PG;
vi.mock('./config.js', () => ({ config: { databaseUrl: process.env.PRIMNOX_TEST_PG ?? 'postgres://nobody@127.0.0.1:1/none' } }));
const { pool, tx } = await import('./db.js');
const said = vi.spyOn(console, 'error').mockImplementation(() => undefined);
beforeEach(() => void said.mockClear());
afterAll(() => pool.end());

describe('a connection that breaks', () => {
  it('while nobody uses it is noted, not thrown', () => {
    // An 'error' that nobody listens for throws here, and ends the process there.
    expect(() => pool.emit('error', new Error('terminating connection'), {} as never)).not.toThrow();
    expect(said).toHaveBeenCalledOnce();
  });

  it('while it is in use is too', () => {
    const c = new EventEmitter();
    pool.emit('connect', c as never);
    expect(() => c.emit('error', new Error('terminating connection'))).not.toThrow();
  });
});

describe.skipIf(!url)('with a real database', () => {
  const close = async (pid: number) => {
    const other = new pg.Client({ connectionString: url });
    await other.connect();
    await other.query('SELECT pg_terminate_backend($1)', [pid]);
    await other.end();
    await new Promise((r) => setTimeout(r, 200));
  };
  const pid = async (c: { query: (q: string) => Promise<{ rows: { pid: number }[] }> }) => (await c.query('SELECT pg_backend_pid() AS pid')).rows[0]!.pid;

  it('the next question is answered on a new connection', async () => {
    await close(await pid(pool as never));
    expect((await pool.query('SELECT 1 AS ok')).rows).toEqual([{ ok: 1 }]);
  });

  it('a change cut off in the middle fails, and the next one goes through', async () => {
    const cut = tx(async (c) => {
      await close(await pid(c as never));
      await c.query('SELECT 1');
    });
    await expect(cut).rejects.toThrow();
    expect(await tx(async (c) => (await c.query('SELECT 2 AS ok')).rows)).toEqual([{ ok: 2 }]);
  });
});
