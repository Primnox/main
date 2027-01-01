/* Project P's guesses, checked here instead of in the page.
 *
 * The page used to carry the answer (as a fast hash) and the whole scorer (WebAssembly with every word
 * list and reply). Both could be read in DevTools: a brute force over the hash found the word in about
 * fifteen seconds, and the scorer answered the right word differently from every other. Now the page
 * sends a guess and draws what comes back; nothing in it gives the word away.
 *
 * Neither the word nor a readable scorer is in this repository:
 *   P_ANSWER        the word, set on Render
 *   P_SCORER_KEY    the key that opens project-p-scorer.sealed (the compiled scorer, AES-256-GCM, committed
 *                   beside this server: without the key it is noise). Two short settings, nothing to upload.
 *   P_SCORER_PATH   or a plain compiled scorer at this path, for running it locally
 * The word is checked before the scorer runs, so the scorer's own way of answering it never shows.
 * Guesses aren't logged or kept. Thirty a minute from one address; a person types far fewer. */

import { createCipheriv, createDecipheriv, randomBytes } from 'node:crypto';
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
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
  /** From everybody together: an address can be made up (clientIp), and one with thirty words tried thirty. */
  perMinuteAll?: number;
  now?: () => number;
}

const MAX_GUESS = 200;
const MAX_WORDS = 5;

export function clientIp(req: FastifyRequest): string {
  // Cloudflare, in front of Render, writes True-Client-IP itself. X-Forwarded-For is only added to, by most
  // reports, so its first address may be whatever the visitor typed: a person is told apart by it, but it
  // stops nobody who means to get round it. perMinuteAll does.
  const real = req.headers['true-client-ip'];
  if (typeof real === 'string' && real) return real;
  const fwd = req.headers['x-forwarded-for'];
  const first = (Array.isArray(fwd) ? fwd[0] : fwd)?.split(',')[0]?.trim();
  return first || req.ip;
}

export function registerProjectP(app: FastifyInstance, opts: ProjectPOptions): void {
  const answer = norm(opts.answer);
  const limiter = new RateLimiter(opts.perMinute ?? 30, opts.now);
  const everyone = new RateLimiter(opts.perMinuteAll ?? 300, opts.now);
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
    const all = everyone.hit('all');
    if (!all.ok) {
      reply.header('retry-after', String(all.retryAfterS));
      return reply.code(429).send({ code: -2, line: `A lot of people are guessing. Try again in ${all.retryAfterS} seconds.` });
    }
    const raw = typeof req.body === 'string' ? req.body : '';
    if (raw.length > MAX_GUESS) return reply.code(400).send({ code: -2, line: 'That’s a lot of words. Try one.' });
    const g = norm(raw);
    if (g.split(/[^a-z0-9]+/).filter(Boolean).length > MAX_WORDS) return reply.code(400).send({ code: -2, line: 'That’s a lot of words. Try one.' });
    if (answer && g.split(/[^a-z0-9]+/).includes(answer)) return { code: 100, line: 'That is it.', word: answer };
    if (!opts.scorer || !answer) return reply.code(503).send({ code: -2, line: 'Guesses can’t be checked right now. Try again in a minute.' });
    const [code, line] = opts.scorer.guess(g);
    return { code, line };
  });
}

export const SEALED_SCORER = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'project-p-scorer.sealed');

/** Seals the compiled scorer: base64 of a 12-byte IV, the 16-byte tag, then the ciphertext. */
export function sealScorer(bytes: Uint8Array, key: Buffer): string {
  const iv = randomBytes(12);
  const c = createCipheriv('aes-256-gcm', key, iv);
  const ct = Buffer.concat([c.update(bytes), c.final()]);
  return Buffer.concat([iv, c.getAuthTag(), ct]).toString('base64') + '\n';
}

/** Opens it again; throws on a wrong key or a changed file. */
export function openScorer(sealed: string, key: Buffer): Buffer {
  const all = Buffer.from(sealed.trim(), 'base64');
  const d = createDecipheriv('aes-256-gcm', key, all.subarray(0, 12));
  d.setAuthTag(all.subarray(12, 28));
  return Buffer.concat([d.update(all.subarray(28)), d.final()]);
}

/** From the environment: null when Project P isn't set up on this server, so the route isn't added. */
export async function projectPFromEnv(env = process.env): Promise<ProjectPOptions | null> {
  const answer = env.P_ANSWER ?? '';
  if (!answer) return null;
  let scorer: Scorer | null = null;
  try {
    const bytes = env.P_SCORER_KEY
      ? openScorer(readFileSync(env.P_SCORER_SEALED || SEALED_SCORER, 'utf8'), Buffer.from(env.P_SCORER_KEY, 'base64'))
      : readFileSync(env.P_SCORER_PATH || '/etc/secrets/project-p.wasm');
    scorer = await loadScorer(bytes);
  } catch {
    scorer = null; // the route still answers the word, and says that the rest can’t be checked right now
  }
  const origins = (env.P_ORIGINS || 'https://guess-project-p.onrender.com').split(',').map((s) => s.trim()).filter(Boolean);
  return { answer, scorer, origins };
}
