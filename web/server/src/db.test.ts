import { X509Certificate } from 'node:crypto';
import net from 'node:net';
import type pg from 'pg';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

/* What happens when the database goes away, and how the server knows that it is the database. The pool had nobody
   listening for a lost connection, and Node ends a process over that: a restart of the database took the server
   with it (2026-12-26). The database here is a stand-in that speaks just enough of Postgres. */

vi.mock('./config.js', () => ({ config: { databaseUrl: 'postgres://u:p@localhost:1/d', databaseCaCert: '' } }));
const { openPool, poolOptions, tx } = await import('./db.js');
const { SUPABASE_ROOT_CA } = await import('./supabase-ca.js');

const said = (type: string, body = Buffer.alloc(0)): Buffer => {
  const head = Buffer.alloc(5);
  head.write(type, 0);
  head.writeInt32BE(body.length + 4, 1);
  return Buffer.concat([head, body]);
};
const ready = said('Z', Buffer.from('I'));

let server: net.Server;
let lines: net.Socket[] = [];
let pool: pg.Pool;
/** Whether the stand-in answers a query with this in it. */
let answers: (query: string) => boolean;

beforeEach(async () => {
  lines = [];
  answers = () => true;
  server = net.createServer((s) => {
    let greeted = false;
    lines.push(s);
    s.on('error', () => undefined);
    s.on('data', (d) => {
      if (!greeted) {
        greeted = true;
        s.write(Buffer.concat([said('R', Buffer.from([0, 0, 0, 0])), ready]));
      } else if (answers(d.toString('latin1'))) s.write(Buffer.concat([said('C', Buffer.from('SELECT 1\0')), ready]));
    });
  });
  await new Promise<void>((r) => server.listen(0, '127.0.0.1', r));
  const at = `postgres://u:p@127.0.0.1:${(server.address() as net.AddressInfo).port}/d`;
  pool = openPool({ ...poolOptions(at), query_timeout: 150 });
  vi.spyOn(console, 'error').mockImplementation(() => undefined);
});
afterEach(async () => {
  vi.restoreAllMocks();
  lines.forEach((s) => s.destroy());
  await pool.end();
  server.close();
});

/** The database closes every connection, and this side has heard. */
async function databaseGoes(): Promise<void> {
  lines.splice(0).forEach((s) => s.destroy());
  await new Promise((r) => setTimeout(r, 50));
}

describe('when a connection is lost', () => {
  // An 'error' nobody listens to is thrown, and vitest fails the run over it as Node ends the server.
  it('one at rest is said in the log, and the next query opens another', async () => {
    await pool.query('SELECT 1');
    await databaseGoes();
    expect(console.error).toHaveBeenCalledWith(expect.stringContaining('connection was lost'), expect.any(String));
    await expect(pool.query('SELECT 1')).resolves.toBeTruthy();
    expect(lines).toHaveLength(1);
  });

  it('in the middle of a transaction, that transaction fails and the pool goes on', async () => {
    const half = tx(async (c) => {
      await c.query('SELECT 1');
      await databaseGoes();
      await c.query('SELECT 2');
    }, pool);
    await expect(half).rejects.toThrow();
    expect(pool.totalCount).toBe(0);
    await expect(tx((c) => c.query('SELECT 1'), pool)).resolves.toBeTruthy();
  });
});

describe('a query that is never answered', () => {
  it('fails in the end', async () => {
    answers = () => false;
    await expect(pool.query('SELECT 1')).rejects.toThrow(/timeout/i);
  });

  it('takes its connection with it, so the next person isn’t given one with a transaction still open', async () => {
    answers = (q) => !q.includes('slow');
    await expect(tx((c) => c.query('SELECT slow'), pool)).rejects.toThrow(/timeout/i);
    expect(pool.totalCount).toBe(0);
  });

  it('has a limit in the real settings, and so has waiting for a connection', () => {
    const o = poolOptions('postgres://u:p@localhost:5432/d');
    expect(o.query_timeout).toBeGreaterThan(0);
    expect(o.connectionTimeoutMillis).toBeGreaterThan(0);
  });
});

describe('knowing that it is the database', () => {
  const ssl = (url: string, ca?: string) => poolOptions(url, ca).ssl;

  it('Supabase’s own authority is held against a Supabase address', () => {
    for (const host of ['db.abcdef.supabase.co:5432', 'aws-0-eu-west-1.pooler.supabase.com:6543'])
      expect(ssl(`postgres://u:p@${host}/postgres`)).toEqual({ rejectUnauthorized: true, ca: SUPABASE_ROOT_CA });
  });

  it('a host that only has Supabase in its name is not one', () => {
    expect(ssl('postgres://u:p@db.supabase.co.example.com/d')).toEqual({ rejectUnauthorized: true, ca: undefined });
  });

  it('one that was set goes first, and any other host is held against the public ones', () => {
    expect(ssl('postgres://u:p@db.abcdef.supabase.co/d', 'MINE')).toEqual({ rejectUnauthorized: true, ca: 'MINE' });
    expect(ssl('postgres://u:p@db.example.com/d')).toEqual({ rejectUnauthorized: true, ca: undefined });
  });

  it('a database on this computer needs none', () => {
    expect(ssl('postgres://u:p@localhost:5432/d')).toBeUndefined();
  });

  it('the authority built in is Supabase’s, whole and in date', () => {
    const cert = new X509Certificate(SUPABASE_ROOT_CA);
    expect(cert.subject).toContain('CN=Supabase Root 2021 CA');
    expect(cert.fingerprint256).toBe(
      '80:70:25:AD:50:D4:ED:21:9D:2C:9C:7D:29:9C:00:4F:82:4E:B0:0C:F7:F6:5A:FE:F6:07:D0:7B:72:E6:CA:FA',
    );
    // Says so a year before it runs out, while there is time to put in the next one.
    expect(new Date(cert.validTo).getTime() - Date.now()).toBeGreaterThan(365 * 86_400_000);
  });
});
