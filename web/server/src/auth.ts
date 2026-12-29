/* Supabase JWT verification (ARCH §13 equivalent).

   The user id is ALWAYS derived from the verified token's `sub`, never from a
   request body or query param — a client claiming `user_id: "someone-else"` is
   ignored. */

import { createRemoteJWKSet, errors, jwtVerify } from 'jose';
import type { FastifyReply, FastifyRequest } from 'fastify';
import { config } from './config.js';
import { sessionAlive } from './devices.js';

const jwks = createRemoteJWKSet(new URL(config.supabaseJwksUrl));

export interface Principal {
  userId: string;
  sessionId?: string;
  /** From the verified token; used only to check the beta tester list. */
  email?: string;
  /** When the token runs out, in ms. */
  expiresAt?: number;
}

declare module 'fastify' {
  interface FastifyRequest {
    principal?: Principal;
  }
}

/** A valid token whose device was signed out. */
export class SignedOut extends Error {
  /** Words the relay may show as they are. */
  readonly said = 'This device was signed out of Primnox. Sign in again to use it.';
  constructor() {
    super('This device was signed out of Primnox. Sign in again to use it.');
  }
}

/** This server couldn't get Supabase's keys to check a token with. That was a 401 "invalid token" too, so a hiccup there
 *  told everybody that they weren't signed in. */
export class CantCheck extends Error {
  readonly said = 'Primnox’s server can’t check sign-ins just now. Try again in a minute.';
}
const tokenIsBad = (e: unknown): boolean =>
  e instanceof errors.JOSEError && !(e instanceof errors.JWKSTimeout) && !(e instanceof errors.JWKSInvalid) && e.code !== 'ERR_JOSE_GENERIC';

export async function verifyBearer(token: string): Promise<Principal> {
  const { payload } = await jwtVerify(token, jwks, {
    issuer: config.supabaseJwtIss || undefined,
    // Supabase access tokens use aud "authenticated"
    audience: 'authenticated',
  }).catch((e: unknown) => {
    throw tokenIsBad(e) ? e : new CantCheck((e as Error).message);
  });
  if (!payload.sub) throw new Error('token has no sub');
  // Signed out from Settings › Account › Signed-in devices (devices.ts): refused here within a minute,
  // not when this token runs out.
  const sid = typeof payload.session_id === 'string' ? payload.session_id : undefined;
  if (!(await sessionAlive(sid))) throw new SignedOut();
  return {
    userId: payload.sub,
    sessionId: typeof payload.session_id === 'string' ? payload.session_id : undefined,
    email: typeof payload.email === 'string' ? payload.email : undefined,
    expiresAt: typeof payload.exp === 'number' ? payload.exp * 1000 : undefined,
  };
}

/** Fastify preHandler — 401 unless a valid bearer token is present. */
export async function requireAuth(req: FastifyRequest, reply: FastifyReply): Promise<void> {
  const h = req.headers.authorization;
  if (!h?.startsWith('Bearer ')) {
    await reply.code(401).send({ error: 'Sign in to Primnox first.' });
    return;
  }
  try {
    req.principal = await verifyBearer(h.slice(7));
  } catch (e) {
    req.log.warn({ err: (e as Error).message }, 'jwt verify failed');
    if (e instanceof CantCheck) {
      await reply.code(503).send({ error: e.said });
      return;
    }
    await reply.code(401).send({ error: e instanceof SignedOut ? e.message : 'Your sign-in has expired. Sign in again.' });
  }
}
