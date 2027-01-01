/* Web pages that web chats look at: permission slips, never the address.
 *
 * A page is opened by a service of its own (web/pages), which holds nothing worth finding, and the person's browser asks it directly. This server signs
 * the asking for exactly the request whose fingerprint was sent, for two minutes, as it does for files (machine.ts). So it never learns which page, and the
 * service never learns who. Counted in memory: how many, for a day, and nothing of what. */

import { createHmac } from 'node:crypto';
import type { FastifyInstance, FastifyReply } from 'fastify';
import type { ControlsStore } from './controls.js';

export interface PagesConfig {
  /** Where the service is, without a slash at its end. */
  url: string;
  key: string;
}

/** Both or nothing. */
export function pagesFromEnv(env: NodeJS.ProcessEnv = process.env): PagesConfig | null {
  const url = env.PAGES_URL?.trim().replace(/\/+$/, '');
  const key = env.PAGES_KEY?.trim();
  if (!url && !key) return null;
  if (!url || !key) throw new Error(`Looking at web pages is half set up. Also set: ${url ? 'PAGES_KEY' : 'PAGES_URL'}`);
  if (key.length < 32) throw new Error('PAGES_KEY has to be 32 characters or longer.');
  if (!/^https:\/\//.test(url) && !/^http:\/\/(?:127\.0\.0\.1|localhost)(?::\d+)?$/.test(url)) throw new Error('PAGES_URL has to begin with https://');
  return { url, key };
}

export function slipFor(cfg: PagesConfig, bodySha256: string, now = Date.now()): { url: string; slip: string } {
  const until = Math.floor(now / 1000) + 120;
  return { url: `${cfg.url}/look`, slip: `${until}.${createHmac('sha256', cfg.key).update(`${until}.${bodySha256}`).digest('hex')}` };
}

const DAY = 86_400_000;

/** How many each person, and everybody, had in the last 24 hours. Begins afresh when the server does. */
export class Looks {
  private at = new Map<string, number[]>();

  constructor(
    private most: { person: number; all: number },
    private now: () => number = Date.now,
  ) {}

  private lately(): number {
    const from = this.now() - DAY;
    let all = 0;
    for (const [who, times] of this.at) {
      const left = times.filter((t) => t > from);
      if (left.length) this.at.set(who, left);
      else this.at.delete(who);
      all += left.length;
    }
    return all;
  }

  take(userId: string): boolean {
    const all = this.lately();
    const mine = this.at.get(userId) ?? [];
    if (all >= this.most.all || mine.length >= this.most.person) return false;
    this.at.set(userId, [...mine, this.now()]);
    return true;
  }
}

const refuse = (reply: FastifyReply, status: number, error: string) => reply.code(status).send({ error });

export function registerPages(r: FastifyInstance, cfg: PagesConfig | null, controls: Pick<ControlsStore, 'read'>, looks: Looks): void {
  const on = async () => !!cfg && !(await controls.read()).off.includes('pages');
  r.get('/pages', async () => ({ on: await on() }));
  r.post<{ Body: { sha256?: unknown } }>('/pages/slip', { bodyLimit: 1000 }, async (req, reply) => {
    const print = req.body?.sha256;
    if (typeof print !== 'string' || !/^[0-9a-f]{64}$/.test(print)) return refuse(reply, 400, 'That didn’t work. Try again.');
    if (!cfg || !(await on())) return refuse(reply, 503, 'Pages can’t be opened for now.');
    if (!looks.take(req.principal!.userId)) return refuse(reply, 429, 'That was the last page for today.');
    reply.header('cache-control', 'no-store');
    return slipFor(cfg, print);
  });
}
