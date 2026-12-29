/* What a request leaves in the server's log. */

import type { FastifyRequest } from 'fastify';

/** The address asked for, without whose it was. Admin's addresses carry a person's email, and every look at somebody
 *  wrote theirs into Render's log (2026-12-29). `t` is the docs' one-use ticket (docs.ts). */
export const loggedUrl = (url: string): string =>
  url
    .replace(/(\/admin\/people\/)[^/?#]+/g, '$1…')
    .replace(/[^/?#&=]+(?:@|%40)[^/?#&]+/gi, '…')
    .replace(/([?&]t=)[^&#]+/g, '$1…');

/** Fastify's own, but for the address. */
export const requestLogged = (req: FastifyRequest) => ({
  method: req.method,
  url: loggedUrl(req.url),
  host: req.host,
  remoteAddress: req.ip,
  remotePort: req.socket?.remotePort,
});
