/* What a request gets back when something goes wrong in answering it. */

import type { FastifyReply, FastifyRequest } from 'fastify';

/** The database is away, full or starting again: Postgres classes 08, 53 and 57P, a refused or broken connection, and
 *  node-postgres's own words, which come without a code. */
const DB_AWAY = /^(08[0-9A-Z]{3}|53[0-9A-Z]{3}|57P0[1-5]|ECONNREFUSED|ECONNRESET|ETIMEDOUT|EPIPE|ENOTFOUND|EAI_AGAIN)$/;
const DB_AWAY_SAID = /^(timeout exceeded when trying to connect|Connection terminated\b.*|Client has encountered a connection error.*)$/;

/** The status and words for an error nobody caught. Its own message is kept for the log unless it is the
 *  framework saying what was wrong with the request. */
export function answerFor(err: { statusCode?: number; code?: string; message: string }): { status: number; error: string } {
  if (err.statusCode && err.statusCode !== 500) return { status: err.statusCode, error: err.message };
  // Postgres class 22: a value it can't read, such as a NUL in an id or a fraction for a whole number.
  // That is the request's doing, and "internal" sent people looking for a fault here.
  if (/^22[0-9A-Z]{3}$/.test(err.code ?? '')) return { status: 400, error: 'That request has something in it this server can’t read.' };
  if (DB_AWAY.test(err.code ?? '') || DB_AWAY_SAID.test(err.message)) return { status: 503, error: 'Primnox’s server can’t reach its database just now. Try again in a minute.' };
  return { status: 500, error: 'internal' };
}

/** A request that should have carried JSON and didn't reads as an empty one, so each route says what is missing. */
export async function emptyBody(req: FastifyRequest, _reply: FastifyReply): Promise<void> {
  if (req.method !== 'GET' && (req.body === undefined || req.body === null)) req.body = {};
}
