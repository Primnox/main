/* Project P's guesses, checked here instead of in the page.
 *
 * The page used to carry the answer (as a fast hash) and the whole scorer (WebAssembly with every word
 * list and reply). Both could be read in DevTools: a brute force over the hash found the word in about
 * fifteen seconds, and the scorer answered the right word differently from every other. Now the page
 * sends a guess and draws what comes back; nothing in it gives the word away.
 *
 * Neither the word nor the scorer is in this repository:
 *   P_ANSWER        the word, set on Render
 *   P_SCORER_PATH   the compiled scorer, uploaded to Render as a secret file
 *                   (default /etc/secrets/project-p.wasm)
 * The word is checked before the scorer runs, so the scorer's own way of answering it never shows.
 * Guesses aren't logged or kept. Thirty a minute from one address; a person types far fewer. */

import { readFileSync } from 'node:fs';
import type { FastifyInstance, FastifyReply, FastifyRequest } from 'fastify';
import { RateLimiter } from './rate-limit.js';

export interface Scorer {
  guess(text: string): [number, string];
}

/** The page's own tidying of a guess (project-p/index.html `norm`), so both agree on what a word is. */
export const norm = (t: string): string =>
  t
    .toLowerCase()
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9.\s\-\p{Extended_Pictographic}]/gu, ' ')
    .replace(/\s+/g, ' ')
    .trim();

// This server's TypeScript has no DOM library, so the little of WebAssembly used here is typed by hand.
type Exports = {
  memory: { buffer: ArrayBuffer };
  init(seed: number): void;
  input_ptr(len: number): number;
  guess(): number;
  out_ptr(): number;
  out_len(): number;
};
const wasm = (globalThis as unknown as { WebAssembly: { instantiate(b: Uint8Array, i: object): Promise<{ instance: { exports: unknown } }> } }).WebAssembly;

/** Loads the compiled scorer. It keeps nothing between guesses, so one copy serves everyone. */
export async function loadScorer(bytes: Uint8Array, seed = (Math.random() * 2147483647) >>> 0): Promise<Scorer> {
  const { instance } = await wasm.instantiate(bytes, {});
  const g = instance.exports as Exports;
  g.init(seed);
  const enc = new TextEncoder(), dec = new TextDecoder();
  return {
    guess(text) {
      const b = enc.encode(text);
      const p = g.input_ptr(b.length);
      new Uint8Array(g.memory.buffer, p, b.length).set(b);
      const code = g.guess();
      return [code, dec.decode(new Uint8Array(g.memory.buffer, g.out_ptr(), g.out_len()))];
    },
  };
}

export interface ProjectPOptions {
  answer: string;
  scorer: Scorer | null;
  origins: string[];
  perMinute?: number;
  now?: () => number;
}

const MAX_GUESS = 200;

function clientIp(req: FastifyRequest): string {
  // Render puts the visitor's address first in X-Forwarded-For.
  const fwd = req.headers['x-forwarded-for'];
  const first = (Array.isArray(fwd) ? fwd[0] : fwd)?.split(',')[0]?.trim();
  return first || req.ip;
}

export function registerProjectP(app: FastifyInstance, opts: ProjectPOptions): void {
  const answer = norm(opts.answer);
  const limiter = new RateLimiter(opts.perMinute ?? 30, opts.now);
  const allowed = new Set(opts.origins);

  const cors = (req: FastifyRequest, reply: FastifyReply) => {
    const origin = req.headers.origin;
    // The app's own origin header was set for every route; this one answers Project P's pages instead.
    reply.header('access-control-allow-origin', origin && allowed.has(origin) ? origin : [...allowed][0] ?? 'null');
    reply.header('vary', 'origin');
    reply.header('cache-control', 'no-store');
  };

  // Sent as text/plain so the browser asks no preflight: one request a guess.
  app.post('/p/guess', async (req, reply) => {
    cors(req, reply);
    const ip = clientIp(req);
    const gate = limiter.hit(ip);
    if (!gate.ok) {
      const wait = gate.retryAfterS;
      reply.header('retry-after', String(wait));
      return reply.code(429).send({ code: -2, line: `Slow down: thirty guesses a minute. Try again in ${wait} seconds.` });
    }
    const raw = typeof req.body === 'string' ? req.body : '';
    if (raw.length > MAX_GUESS) return reply.code(400).send({ code: -2, line: 'That’s a lot of words. Try one.' });
    const g = norm(raw);
    if (answer && g.split(/[^a-z0-9]+/).includes(answer)) return { code: 100, line: 'That is it.', word: answer };
    if (!opts.scorer || !answer) return reply.code(503).send({ code: -2, line: 'The meter is resting. Try again in a minute.' });
    const [code, line] = opts.scorer.guess(g);
    return { code, line };
  });
}

/** From the environment: null when Project P isn't set up on this server, so the route isn't added. */
export async function projectPFromEnv(env = process.env): Promise<ProjectPOptions | null> {
  const answer = env.P_ANSWER ?? '';
  if (!answer) return null;
  const path = env.P_SCORER_PATH || '/etc/secrets/project-p.wasm';
  let scorer: Scorer | null = null;
  try {
    scorer = await loadScorer(readFileSync(path));
  } catch {
    scorer = null; // the route still answers the word, and says the meter is resting for the rest
  }
  const origins = (env.P_ORIGINS || 'https://guess-project-p.onrender.com').split(',').map((s) => s.trim()).filter(Boolean);
  return { answer, scorer, origins };
}
