/* Requests per minute, per signed-in person.

   RATE_LIMIT_PER_MIN sat in config.ts from the start and nothing read it: one
   account could call the API as fast as its connection allowed (attack 1 of
   the "vibe coded app" list, 2026-12-19: sign up once, then hammer). Counted
   per account, not per address, because every request here is signed in and
   a person on a shared network shouldn't share a limit with strangers.

   A fixed one-minute window, in memory: one server instance (as relay.ts
   assumes too), and a restart forgiving everyone is fine for a limit whose
   job is to stop a flood, not to bill. */

import type { FastifyReply, FastifyRequest } from 'fastify';

export class RateLimiter {
  private windows = new Map<string, { start: number; count: number }>();
  private lastSweep = 0;

  constructor(
    private perMinute: number,
    private now: () => number = Date.now,
  ) {}

  /** Whether this request may go ahead, and if not, how many seconds until it may. A big one counts for `cost`. */
  hit(key: string, cost = 1): { ok: true } | { ok: false; retryAfterS: number } {
    if (this.perMinute <= 0) return { ok: true };
    const t = this.now();
    this.sweep(t);
    const w = this.windows.get(key);
    if (!w || t - w.start >= 60_000) {
      this.windows.set(key, { start: t, count: cost });
      return { ok: true };
    }
    if (w.count >= this.perMinute) return { ok: false, retryAfterS: Math.max(1, Math.ceil((w.start + 60_000 - t) / 1000)) };
    w.count += cost;
    return { ok: true };
  }

  /* Old windows go once a minute, so the map holds only people active lately. */
  private sweep(t: number): void {
    if (t - this.lastSweep < 60_000) return;
    this.lastSweep = t;
    for (const [k, w] of this.windows) if (t - w.start >= 60_000) this.windows.delete(k);
  }

  get size(): number {
    return this.windows.size;
  }
}

/** A hook for after requireAuth: 429, with a sentence and Retry-After, past the limit. */
export function rateLimitHook(limiter: RateLimiter, cost: (req: FastifyRequest) => number = () => 1) {
  return async (req: FastifyRequest, reply: FastifyReply): Promise<void> => {
    const who = req.principal?.userId;
    if (!who || reply.sent) return;
    const r = limiter.hit(who, cost(req));
    if (r.ok) return;
    reply.header('retry-after', String(r.retryAfterS));
    await reply.code(429).send({
      error: 'rate_limited',
      message: `Too many requests from this account. Wait ${r.retryAfterS} seconds and try again.`,
    });
  };
}
