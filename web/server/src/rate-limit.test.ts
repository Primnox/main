import Fastify from 'fastify';
import { describe, expect, it } from 'vitest';
import { RateLimiter, rateLimitHook } from './rate-limit.js';

describe('RateLimiter', () => {
  it('lets a minute’s worth through, then says how long to wait', () => {
    let t = 1_000_000;
    const lim = new RateLimiter(3, () => t);
    expect([lim.hit('a'), lim.hit('a'), lim.hit('a')].every((r) => r.ok)).toBe(true);
    t += 15_000;
    expect(lim.hit('a')).toEqual({ ok: false, retryAfterS: 45 });
    // Another account has a limit of its own.
    expect(lim.hit('b').ok).toBe(true);
    t += 45_000;
    expect(lim.hit('a').ok).toBe(true);
  });

  it('a request can count for more than one', () => {
    const lim = new RateLimiter(10, () => 0);
    expect([lim.hit('a', 6).ok, lim.hit('a', 6).ok, lim.hit('a').ok]).toEqual([true, true, false]);
  });

  it('forgets quiet accounts, and 0 means no limit', () => {
    let t = 0;
    const lim = new RateLimiter(5, () => t);
    lim.hit('a');
    lim.hit('b');
    t += 120_000;
    lim.hit('c');
    expect(lim.size).toBe(1);
    const off = new RateLimiter(0);
    for (let i = 0; i < 50; i++) expect(off.hit('a').ok).toBe(true);
  });
});

describe('rateLimitHook', () => {
  it('answers 429 with a sentence and Retry-After, per signed-in account', async () => {
    const app = Fastify();
    app.addHook('preHandler', async (req) => {
      req.principal = { userId: String(req.headers['x-user']) };
    });
    app.addHook('preHandler', rateLimitHook(new RateLimiter(2)));
    app.get('/x', async () => ({ ok: true }));
    const as = (u: string) => app.inject({ method: 'GET', url: '/x', headers: { 'x-user': u } });
    expect((await as('a')).statusCode).toBe(200);
    expect((await as('a')).statusCode).toBe(200);
    const third = await as('a');
    expect(third.statusCode).toBe(429);
    expect(Number(third.headers['retry-after'])).toBeGreaterThan(0);
    expect(third.json().message).toMatch(/^Too many requests from this account\. Wait \d+ seconds and try again\.$/);
    expect((await as('b')).statusCode).toBe(200);
    await app.close();
  });
});
