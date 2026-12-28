/* How much one account may keep in the shared database.

   Anybody can sign up, and the database is one for everyone: 500 MB on the free plan, after which
   Supabase makes it read-only and nobody's chats save. The rate limit (rate-limit.ts) counts
   requests, not what is in them, and PUT /records takes 16 MB: at 600 a minute one account could
   fill the database for everybody in seconds. So each account has room of its own.

   Measuring means adding up a person's rows, too much to do for each of a streaming reply's saves.
   So it is measured once, what arrives is added to that, and it is measured again only when the
   sum says the account is full: a chat saved over itself a hundred times takes the room of one.
   In memory, for the one server instance rate-limit.ts and relay.ts assume too. */

import type { FastifyReply, FastifyRequest } from 'fastify';
import type pg from 'pg';

/** A row's own weight besides its body: ids, counters and index entries. Without it, empty rows would be free. */
const ROW = 250;
/** Deleting is how an account gets room back, so deletions may go a little past full. */
const DELETE_SLACK = 1.1;
/** Accounts whose sum is remembered. Forgetting one costs one more measurement. */
const MOST = 5000;
const FULL_MS = 3000;

export type Measure = (userId: string) => Promise<number>;

export class Room {
  private used = new Map<string, number>();
  /** Let in and not yet in the database, so a measurement misses it: many requests at once would each find the account empty. */
  private coming = new Map<string, number>();
  /** Accounts being measured. A full one that deletes is measured each time, and asking for that sixteen times at
      once made everybody's saves wait for the database. */
  private asking = new Map<string, Promise<number>>();
  /** When an account was last measured and found full. */
  private fullAt = new Map<string, number>();

  constructor(
    private limit: number,
    private measure: Measure,
    private now: () => number = Date.now,
  ) {}

  /** Whether `bytes` more fit. Counted as kept when they do. */
  async take(userId: string, bytes: number, deleting = false): Promise<boolean> {
    if (!(this.limit > 0)) return true;
    const limit = deleting ? this.limit * DELETE_SLACK : this.limit;
    let used = this.used.get(userId);
    if (used === undefined || used + bytes > limit) {
      // Found full a moment ago: somebody asking 600 times a minute isn't measured 600 times.
      if (!deleting && this.now() - (this.fullAt.get(userId) ?? -Infinity) < FULL_MS) return false;
      const stored = await this.ask(userId);
      used = stored + (this.coming.get(userId) ?? 0); // read after the wait, when the others have been counted
    }
    const fits = used + bytes <= limit;
    this.used.delete(userId); // to the end, so the first key is the one quiet longest
    this.used.set(userId, fits ? used + bytes : used);
    if (fits || deleting) this.fullAt.delete(userId);
    else this.fullAt.set(userId, this.now());
    if (this.fullAt.size > MOST) this.fullAt.delete(this.fullAt.keys().next().value!);
    if (this.used.size > MOST) this.used.delete(this.used.keys().next().value!);
    if (fits) this.coming.set(userId, (this.coming.get(userId) ?? 0) + bytes);
    return fits;
  }

  private ask(userId: string): Promise<number> {
    const running = this.asking.get(userId);
    if (running) return running;
    const p = this.measure(userId).finally(() => this.asking.delete(userId));
    this.asking.set(userId, p);
    return p;
  }

  /** A request `take` let in has ended: what it kept is in the database now. */
  done(userId: string, bytes: number): void {
    const left = (this.coming.get(userId) ?? 0) - bytes;
    if (left > 0) this.coming.set(userId, left);
    else this.coming.delete(userId);
  }
}

/** pg_column_size is a value's size as stored, read without unpacking it. */
export function measureIn(db: Pick<pg.Pool, 'query'>): Measure {
  const part = (table: string, body: string) =>
    `(SELECT count(*) * ${ROW} + coalesce(sum(pg_column_size(${body})), 0) FROM ${table} WHERE user_id = $1)`;
  const sql = `SELECT ${part('records', 'body')} + ${part('events', 'payload_ct')} + ${part('messages', 'body_ct')} + ${part('turns', 'id')} AS used`;
  return async (userId) => Number((await db.query<{ used: string }>(sql, [userId])).rows[0]?.used ?? 0);
}

const onlyDeletes = (body: unknown): boolean => {
  const list = (body as { records?: unknown } | null)?.records;
  return Array.isArray(list) && list.length > 0 && list.every((r) => (r as { deleted?: unknown } | null)?.deleted === true);
};

/** Routes that keep what they are sent. The rest write a row or two of fixed size. */
const KEEPS = /^\/(?:records|vault|conversations\/[^/]+\/turns|turns\/[^/]+\/(?:events|complete))$/;

/** A preHandler for after requireAuth. 507, not 413: to the web app 413 means "this one record is too
    big, set it aside", and here every record is fine and should go once there is room (engine.ts). */
export function roomHook(room: Room) {
  return async (req: FastifyRequest, reply: FastifyReply): Promise<void> => {
    const who = req.principal?.userId;
    if (!who || reply.sent || (req.method !== 'POST' && req.method !== 'PUT') || !KEEPS.test(req.url.split('?')[0]!)) return;
    const rows = (req.body as { records?: unknown[] } | null)?.records;
    const count = Array.isArray(rows) ? rows.length : 1;
    // What was parsed, not Content-Length, which a chunked request doesn't send.
    const bytes = Buffer.byteLength(JSON.stringify(req.body ?? '')) + count * ROW;
    if (await room.take(who, bytes, onlyDeletes(req.body))) {
      reply.raw.once('close', () => room.done(who, bytes));
      return;
    }
    await reply.code(507).send({
      error: 'account_full',
      message: 'Your account’s storage is full. Delete some chats to make room.',
    });
  };
}
