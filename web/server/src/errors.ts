/* What a request gets back when something goes wrong in answering it. */

import type { FastifyReply, FastifyRequest } from 'fastify';

/** The status and words for an error nobody caught. Its own message is kept for the log unless it is the
 *  framework saying what was wrong with the request. */
export function answerFor(err: { statusCode?: number; code?: string; message: string }): { status: number; error: string } {
  if (err.statusCode && err.statusCode !== 500) return { status: err.statusCode, error: err.message };
  // Postgres class 22: a value it can't read, such as a NUL in an id or a fraction for a whole number.
  // That is the request's doing, and "internal" sent people looking for a fault here.
  if (/^22[0-9A-Z]{3}$/.test(err.code ?? '')) return { status: 400, error: 'That request has something in it this server can’t read.' };
  return { status: 500, error: 'internal' };
}

/** A request that should have carried JSON and didn't reads as an empty one, so each route says what is missing. */
export async function emptyBody(req: FastifyRequest, _reply: FastifyReply): Promise<void> {
  if (req.method !== 'GET' && (req.body === undefined || req.body === null)) req.body = {};
}
