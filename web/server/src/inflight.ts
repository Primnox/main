/* How much may be on its way through this server at once.

   It has 512 MB. Fastify reads and parses a body between onRequest and preHandler, so with sign-in checked in
   preHandler, 30 requests of 15 MB from nobody at all ended it (2026-12-28). Sign-in is an onRequest hook now
   (routes.ts), and what signed-in accounts may have on its way is limited here: each account's, and everybody's
   together. The rate limit counts requests in a minute, not how many are here at the same time.

   Three limits, not one, so that a few big uploads can't keep everybody's ordinary saves out. And a limit is
   itself something to fill, so a full one makes room (InFlight). */

import type { FastifyReply, FastifyRequest } from 'fastify';
import { SYNC_BYTES } from './records.js';

const MB = 1024 * 1024;
/** Up to this a body counts as an ordinary save: a reply being written is a few KB. */
const SMALL = 256 * 1024;
/** A request still here after this is ended, so nobody holds a place by sending or reading a byte at a time.
    Five minutes: the largest save, 16 MB, gets through on 0.5 Mbit/s. */
const HOLD_MS = 300_000;

interface Held {
  who: string;
  bytes: number;
  since: number;
  end: () => void;
  /** Hardly anything has come or gone since it began. */
  stalled: () => boolean;
}

/** How long a request may stand still while others are waiting for its place, and what counts as moving: 32 KB a second. */
const STALL_MS = 2000;
const STALL_BYTES_PER_MS = 32;

/** Room for requests. With none left, the one that has been here longest gives way, once it has had `patience` ms, or
    two seconds if nothing of it is moving.
    Refusing the newcomer alone let six accounts lock everybody out: 96 saves announced and never sent held every
    place, and nobody else's save got in. An honest request is short, so what is old here is stuck or stalling. */
export class InFlight {
  private each = new Map<string, number>();
  private held = new Set<Held>(); // oldest first
  private all = 0;

  constructor(
    private perAccount: number,
    private total: number,
    private patience: number,
    private now: () => number = Date.now,
  ) {}

  /** What gives the room back, or null when there is none. `end` closes the request, should it have to give way. */
  take(who: string, bytes: number, end: () => void = () => undefined, stalled: () => boolean = () => false): (() => void) | null {
    if (bytes > this.perAccount || bytes > this.total) return null;
    // An account's own requests make room for it first, then anybody's.
    while ((this.each.get(who) ?? 0) + bytes > this.perAccount) if (!this.yieldOne(who)) return null;
    while (this.all + bytes > this.total) if (!this.yieldOne()) return null;
    const h: Held = { who, bytes, since: this.now(), end, stalled };
    this.held.add(h);
    this.each.set(who, (this.each.get(who) ?? 0) + bytes);
    this.all += bytes;
    return () => this.drop(h);
  }

  get size(): number {
    return this.all;
  }

  private yieldOne(who?: string): boolean {
    for (const h of this.held) {
      const age = this.now() - h.since;
      if (age < Math.min(this.patience, STALL_MS)) return false; // the rest came later still
      if ((who !== undefined && h.who !== who) || (age < this.patience && !h.stalled())) continue;
      this.drop(h);
      h.end();
      return true;
    }
    return false;
  }

  private drop(h: Held): void {
    if (!this.held.delete(h)) return;
    const left = (this.each.get(h.who) ?? 0) - h.bytes;
    if (left > 0) this.each.set(h.who, left);
    else this.each.delete(h.who);
    this.all -= h.bytes;
  }
}

/** Added to what the relay may hold (relay.ts), these leave room for the rest in 512 MB. Raise one, lower another. */
export const limits = () => ({
  big: new InFlight(20 * MB, 32 * MB, 15_000),
  small: new InFlight(4 * MB, 24 * MB, 1_000),
  /** Answers of /sync and /replay: a page is read from the database, then written out as JSON. Four tabs' worth. */
  pages: new InFlight(8 * SYNC_BYTES, 12 * SYNC_BYTES, 5_000),
});

/** What a request counts for against the account's requests a minute (rate-limit.ts): one, and one more for each
    256 KB. Reading 15 MB of JSON takes this server's one thread 0.2 s, so 600 of those a minute were never on offer. */
export const costOf = (req: FastifyRequest): number => 1 + Math.floor(announced(req) / SMALL);

const isPage = (req: FastifyRequest) => /^\/(?:sync|replay)(?:\?|$)/.test(req.url);

const announced = (req: FastifyRequest): number => {
  const said = Number(req.headers['content-length'] ?? 0);
  // A chunked body doesn't say its size: counted as the most this route takes.
  return req.headers['transfer-encoding'] || !Number.isFinite(said) ? (req.routeOptions.bodyLimit ?? 2 * MB) : said;
};

/** Three quarters of the server's memory in use (MEMORY_MB, as the plan at Render says). What is garbage and not yet
    collected counts too, and no limit above sees that: all attacks at once came to 487 of 512 MB. */
const tightNow = (): boolean => process.memoryUsage.rss() > (Number(process.env.MEMORY_MB) || 512) * MB * 0.75;

/** For after requireAuth, and still in onRequest: before any of the body is read. */
export function inFlightHook(l: ReturnType<typeof limits>, holdMs = HOLD_MS, tight = tightNow) {
  return async (req: FastifyRequest, reply: FastifyReply): Promise<void> => {
    const who = req.principal?.userId;
    if (!who || reply.sent) return;
    const page = isPage(req);
    const bytes = page ? 2 * SYNC_BYTES : announced(req);
    if (!bytes) return;
    const limit = page ? l.pages : bytes > SMALL ? l.big : l.small;
    const end = () => req.raw.destroy();
    const socket = req.raw.socket;
    const [began, before] = [Date.now(), socket.bytesRead + socket.bytesWritten];
    const stalled = () => socket.bytesRead + socket.bytesWritten - before < (Date.now() - began) * STALL_BYTES_PER_MS;
    // Then one large thing at a time, and never none: memory that isn't given back mustn't shut everybody out.
    const wait = limit !== l.small && l.big.size + l.pages.size > 0 && tight();
    const giveBack = wait ? null : limit.take(who, bytes, end, stalled);
    if (giveBack) {
      const late = setTimeout(end, holdMs);
      late.unref();
      reply.raw.once('close', () => {
        clearTimeout(late);
        giveBack();
      });
      return;
    }
    reply.header('retry-after', '2');
    await reply.code(429).send({ error: 'rate_limited', message: 'Primnox is busy with other requests. Wait a few seconds and try again.' });
  };
}
