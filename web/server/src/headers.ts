/* The headers every answer carries: which pages may read it, and what a browser may do with it. */

import type { FastifyReply, FastifyRequest } from 'fastify';

/** CLIENT_ORIGIN: addresses separated by commas, as a browser sends them (no path, no slash at the end). '*' is any. */
export function parseOrigins(value: string | undefined): string[] {
  const list = (value ?? '').split(',').map((s) => s.trim().replace(/\/+$/, '')).filter(Boolean);
  return !list.length || list.includes('*') ? ['*'] : list;
}

// A year. For this address alone: on onrender.com the names beside it belong to others.
const HSTS = 'max-age=31536000';

export function headersHook(origins: string[]) {
  const any = origins.includes('*');
  return async (req: FastifyRequest, reply: FastifyReply): Promise<void> => {
    // Minimal CORS for the app's pages: no credentials. A page that isn't one of them gets no header, and its browser refuses.
    const origin = req.headers.origin;
    if (any) reply.header('access-control-allow-origin', '*');
    else {
      reply.header('vary', 'origin');
      if (origin && origins.includes(origin)) reply.header('access-control-allow-origin', origin);
    }
    reply.header('access-control-allow-headers', 'authorization,content-type');
    reply.header('access-control-allow-methods', 'GET,POST,PUT,DELETE,OPTIONS');

    reply.header('strict-transport-security', HSTS);
    reply.header('x-content-type-options', 'nosniff');
    reply.header('x-frame-options', 'DENY');
    reply.header('referrer-policy', 'no-referrer');
    // An answer here is data and loads nothing. The docs are pages, with scripts and styles of their own (docs.ts).
    const docs = /^\/docs(?:[/?]|$)/.test(req.url);
    reply.header('content-security-policy', docs ? "frame-ancestors 'none'; object-src 'none'; base-uri 'none'" : "default-src 'none'; frame-ancestors 'none'");

    // A browser asks before every call whether it may, and forgets the answer after five seconds: 86 of 100 lines in the log
    // were that question (2026-12-29), and each Admin tab went to Singapore twice.
    if (req.method === 'OPTIONS') reply.header('access-control-max-age', '7200').code(204).send();
  };
}
