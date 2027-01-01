import { createHash } from 'node:crypto';
import Fastify from 'fastify';
import { describe, expect, it } from 'vitest';
// @ts-expect-error - the service that reads the slips is plain JavaScript (web/pages)
import { allowed } from '../../pages/server.mjs';
import { Looks, pagesFromEnv, registerPages, slipFor, type PagesConfig } from './pages.js';

const cfg: PagesConfig = { url: 'https://pages.example', key: 'k'.repeat(40) };
const BODY = '{"url":"https://a.example/","part":1}';
const PRINT = createHash('sha256').update(BODY).digest('hex');
const A = '11111111-1111-4111-8111-111111111111';
const B = '22222222-2222-4222-8222-222222222222';

describe('a slip to look at a page', () => {
  it('is one the page service takes, for that request and for two minutes', () => {
    const now = Date.now();
    const s = slipFor(cfg, PRINT, now);
    expect(s.url).toBe('https://pages.example/look');
    expect(allowed(cfg.key, s.slip, BODY, now)).toBe(true);
    expect(allowed(cfg.key, s.slip, BODY.replace('a.example', 'b.example'), now)).toBe(false);
    expect(allowed(cfg.key, s.slip, BODY, now + 121_000)).toBe(false);
  });
  it('is off without settings, and half of them, a short key or a plain address stop the start', () => {
    expect(pagesFromEnv({})).toBeNull();
    expect(pagesFromEnv({ PAGES_URL: 'https://p.example/', PAGES_KEY: cfg.key })).toEqual({ url: 'https://p.example', key: cfg.key });
    expect(() => pagesFromEnv({ PAGES_URL: 'https://p.example' })).toThrow(/PAGES_KEY/);
    expect(() => pagesFromEnv({ PAGES_KEY: cfg.key })).toThrow(/PAGES_URL/);
    expect(() => pagesFromEnv({ PAGES_URL: 'https://p.example', PAGES_KEY: 'short' })).toThrow(/32/);
    expect(() => pagesFromEnv({ PAGES_URL: 'http://p.example', PAGES_KEY: cfg.key })).toThrow(/https/);
  });
  it('comes so many times a day for a person, and for everybody', () => {
    let now = 1_800_000_000_000;
    const l = new Looks({ person: 2, all: 3 }, () => now);
    expect([l.take(A), l.take(A), l.take(A), l.take(B), l.take(B)]).toEqual([true, true, false, true, false]);
    now += 86_400_001;
    expect(l.take(A)).toBe(true);
  });
});

describe('asking for one', () => {
  const server = async (o: { cfg?: PagesConfig | null; off?: string[] } = {}) => {
    const app = Fastify();
    app.addHook('onRequest', async (req) => void ((req as { principal?: unknown }).principal = { userId: A }));
    registerPages(app, o.cfg === undefined ? cfg : o.cfg, { read: async () => ({ notice: null, off: (o.off ?? []) as never }) }, new Looks({ person: 1, all: 9 }));
    await app.ready();
    return app;
  };
  const ask = (app: Awaited<ReturnType<typeof server>>, sha256: unknown = PRINT) => app.inject({ method: 'POST', url: '/pages/slip', payload: { sha256 } });
  it('gives a slip and isn’t told the page, until there are no more today', async () => {
    const app = await server();
    expect((await app.inject('/pages')).json()).toEqual({ on: true });
    const r = await ask(app);
    expect(r.headers['cache-control']).toBe('no-store');
    expect(allowed(cfg.key, r.json().slip, BODY)).toBe(true);
    expect((await ask(app)).statusCode).toBe(429);
  });
  it.each([null, '', 'x', 'https://a.example', 7])('wants a fingerprint and nothing else (%s)', async (bad) => {
    expect((await ask(await server(), bad)).statusCode).toBe(400);
  });
  it('is off without settings, and when an admin lets it rest', async () => {
    for (const o of [{ cfg: null }, { off: ['pages'] }]) {
      const app = await server(o);
      expect((await app.inject('/pages')).json()).toEqual({ on: false });
      expect((await ask(app)).statusCode).toBe(503);
    }
  });
});
