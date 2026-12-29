import { createServer, type Server } from 'node:http';
import type { AddressInfo } from 'node:net';
import Fastify from 'fastify';
import { exportJWK, generateKeyPair, SignJWT } from 'jose';
import { afterAll, beforeAll, expect, it, vi } from 'vitest';

/* The check of a sign-in, against a stand-in for Supabase's keys that can be away. */
let keys: Server;
let up = true;
let sign: (sub: string, exp: string) => Promise<string>;
let ask: (token?: string) => Promise<{ status: number; error?: string }>;

beforeAll(async () => {
  const pair = await generateKeyPair('ES256');
  const jwk = { ...(await exportJWK(pair.publicKey)), kid: 'k', alg: 'ES256' };
  keys = createServer((_q, r) => (up ? r.end(JSON.stringify({ keys: [jwk] })) : r.writeHead(503).end('away'))).listen(0);
  const url = `http://127.0.0.1:${(keys.address() as AddressInfo).port}/jwks`;
  sign = (sub, exp) => new SignJWT({ email: 'sam@example.com' }).setProtectedHeader({ alg: 'ES256', kid: 'k' }).setSubject(sub).setAudience('authenticated').setIssuedAt().setExpirationTime(exp).sign(pair.privateKey);
  ask = async (token) => {
    vi.resetModules(); // the keys are kept once they were read: each question here starts without them
    vi.doMock('./config.js', () => ({ config: { supabaseJwksUrl: url, supabaseJwtIss: '' } }));
    const { requireAuth } = await import('./auth.js');
    const app = Fastify();
    app.addHook('preHandler', requireAuth);
    app.get('/x', async (req) => ({ me: req.principal!.userId }));
    const r = await app.inject({ method: 'GET', url: '/x', headers: token ? { authorization: `Bearer ${token}` } : {} });
    return { status: r.statusCode, error: r.json().error };
  };
});
afterAll(() => void keys.close());

it('lets a good token in, and says in a sentence what is wrong with another', async () => {
  expect((await ask(await sign('u1', '1h'))).status).toBe(200);
  const expired = { status: 401, error: 'Your sign-in has expired. Sign in again.' };
  expect(await ask(await sign('u1', '-1h'))).toEqual(expired);
  expect(await ask('not.a.token')).toEqual(expired);
  expect(await ask()).toEqual({ status: 401, error: 'Sign in to Primnox first.' });
});

it('doesn’t tell anybody that they are signed out when it is Supabase that is away', async () => {
  up = false;
  try {
    expect(await ask(await sign('u1', '1h'))).toEqual({ status: 503, error: 'Primnox’s server can’t check sign-ins just now. Try again in a minute.' });
  } finally {
    up = true;
  }
});
