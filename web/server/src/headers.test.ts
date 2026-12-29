import Fastify, { type FastifyInstance } from 'fastify';
import { afterEach, describe, expect, it } from 'vitest';
import { headersHook, parseOrigins } from './headers.js';

let app: FastifyInstance;
afterEach(() => app?.close());
const at = (origins: string | undefined) => {
  app = Fastify();
  app.addHook('onRequest', headersHook(parseOrigins(origins)));
  app.get('/health', async () => ({ ok: true }));
  app.get('/docs/*', async (_req, reply) => reply.header('content-type', 'text/html').send('<p>docs</p>'));
  return (origin?: string, url = '/health', method: 'GET' | 'OPTIONS' = 'GET') =>
    app.inject({ method, url, headers: origin ? { origin } : {} }).then((r) => ({ status: r.statusCode, h: r.headers }));
};

describe('CLIENT_ORIGIN', () => {
  it('is a list, forgiving a space or a slash at the end; nothing, or a * in it, is any page', () => {
    expect(parseOrigins('https://a.test, https://b.test/ ,')).toEqual(['https://a.test', 'https://b.test']);
    for (const any of [undefined, '', ' ', '*', 'https://a.test,*']) expect(parseOrigins(any)).toEqual(['*']);
  });

  it('lets each named page read the answer, and no other', async () => {
    const ask = at('https://a.test,https://b.test');
    for (const method of ['GET', 'OPTIONS'] as const) {
      for (const o of ['https://a.test', 'https://b.test']) expect((await ask(o, '/health', method)).h['access-control-allow-origin']).toBe(o);
      for (const o of ['https://evil.test', 'https://a.test.evil.test', 'http://a.test', 'null', undefined]) {
        const r = await ask(o, '/health', method);
        expect(r.h['access-control-allow-origin']).toBeUndefined();
        expect(r.h.vary).toBe('origin'); // or a cache hands one page the answer meant for another
      }
    }
  });

  it('left out, answers as before', async () => {
    const r = await at(undefined)('https://any.test', '/health', 'OPTIONS');
    expect([r.status, r.h['access-control-allow-origin'], r.h['access-control-max-age']]).toEqual([204, '*', '7200']);
  });
});

describe('what a browser may do with an answer', () => {
  it('is said on every one', async () => {
    const { h } = await at(undefined)();
    expect(h).toMatchObject({
      'strict-transport-security': 'max-age=31536000',
      'x-content-type-options': 'nosniff',
      'x-frame-options': 'DENY',
      'referrer-policy': 'no-referrer',
      'content-security-policy': "default-src 'none'; frame-ancestors 'none'",
    });
  });

  it('leaves the docs their styles and scripts', async () => {
    const { h } = await at(undefined)(undefined, '/docs/index.html');
    expect(h['content-security-policy']).toBe("frame-ancestors 'none'; object-src 'none'; base-uri 'none'");
  });
});
