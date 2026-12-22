/* Supabase JWT verification (ARCH §13 equivalent).

   The user id is ALWAYS derived from the verified token's `sub`, never from a
   request body or query param — a client claiming `user_id: "someone-else"` is
   ignored. */

import { createRemoteJWKSet, jwtVerify } from 'jose';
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

export async function verifyBearer(token: string): Promise<Principal> {
  const { payload } = await jwtVerify(token, jwks, {
    issuer: config.supabaseJwtIss || undefined,
    // Supabase access tokens use aud "authenticated"
    audience: 'authenticated',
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
    await reply.code(401).send({ error: 'missing bearer token' });
    return;
  }
  try {
    req.principal = await verifyBearer(h.slice(7));
  } catch (e) {
    req.log.warn({ err: (e as Error).message }, 'jwt verify failed');
    await reply.code(401).send({ error: e instanceof SignedOut ? e.message : 'invalid token' });
  }
}
