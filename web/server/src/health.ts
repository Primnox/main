/* How the server is, for Admin: what it had to do in the last minutes, what went wrong, and each time it started. On 2026-12-31 Primnox
   Web stopped answering and was back by itself, and only Render's log could have said why.

   Nothing of anybody is in it. An error is kept with its route as it is written in the code ("/admin/people/:email"), never the address
   that was asked for, and with everything taken out of its words that could be somebody's. */

import { monitorEventLoopDelay } from 'node:perf_hooks';
import type { FastifyInstance, FastifyRequest } from 'fastify';

const MINUTES = 10;
const ERRORS = 50;
const SLOW_MS = 3000;
const BEAT_MS = 60_000;
const RUNS_KEPT = 200;
const mb = (bytes: number) => Math.round(bytes / 1048576);

type Query = (sql: string, args?: unknown[]) => Promise<{ rows: Record<string, unknown>[] }>;
export interface Failure {
  at: string;
  route: string;
  status: number;
  what: string;
}
type Minute = { at: number; requests: number; failed: number; slow: number };

/** An error's words without what may be somebody's: anything in quotes or brackets, an address, a long id. */
export function plain(err: { code?: string; name?: string; message?: string } | string): string {
  const said = typeof err === 'string' ? err : [err.code ?? err.name, err.message].filter(Boolean).join(': ');
  return said
    .replace(/"[^"]*"|'[^']*'|“[^”]*”|\([^)]*\)/g, '…')
    .replace(/\S+@\S+/g, '…')
    .replace(/\b[\w-]{20,}\b/g, '…')
    .replace(/\s+/g, ' ')
    .slice(0, 200);
}

export class Health {
  readonly startedAt: number;
  private minutes: Minute[] = [];
  private errors: Failure[] = [];
  private requests = 0;
  private failed = 0;
  private peak = 0;
  private run: number | null = null;
  private timer: ReturnType<typeof setInterval> | null = null;
  private lag = monitorEventLoopDelay({ resolution: 20 });

  constructor(
    private query: Query,
    private now: () => number = Date.now,
    private rss: () => number = () => process.memoryUsage().rss,
  ) {
    this.startedAt = now();
  }

  private minute(): Minute {
    const at = Math.floor(this.now() / 60_000);
    let m = this.minutes[this.minutes.length - 1];
    if (!m || m.at !== at) this.minutes.push((m = { at, requests: 0, failed: 0, slow: 0 }));
    this.minutes = this.minutes.filter((x) => x.at > at - MINUTES);
    return m;
  }

  /** A request was answered. */
  answered(status: number, ms: number): void {
    const m = this.minute();
    m.requests++;
    this.requests++;
    if (status >= 500) {
      m.failed++;
      this.failed++;
    }
    if (ms >= SLOW_MS) m.slow++;
    this.peak = Math.max(this.peak, mb(this.rss()));
  }

  wentWrong(route: string, status: number, err: Parameters<typeof plain>[0]): void {
    this.errors.unshift({ at: new Date(this.now()).toISOString(), route, status, what: plain(err) });
    this.errors.length = Math.min(this.errors.length, ERRORS);
  }

  /** From now on this start is on record. What can't be written down holds nothing up: the table may not be there yet. */
  async start(version = (process.env.RENDER_GIT_COMMIT ?? '').slice(0, 8) || null): Promise<void> {
    this.lag.enable();
    this.peak = mb(this.rss());
    try {
      const { rows } = await this.query(`INSERT INTO server_runs (version, peak_mb) VALUES ($1, $2) RETURNING id`, [version, this.peak]);
      this.run = Number(rows[0]?.id);
      await this.query(`DELETE FROM server_runs WHERE id <= $1`, [this.run - RUNS_KEPT]);
    } catch (e) {
      console.warn('[health] this start isn’t on record:', plain(e as Error));
    }
    this.timer = setInterval(() => void this.beat(), BEAT_MS);
    this.timer.unref?.();
  }

  async beat(ended: 'stopped' | null = null): Promise<void> {
    this.peak = Math.max(this.peak, mb(this.rss()));
    if (this.run === null) return;
    await this.query(`UPDATE server_runs SET last_seen_at = now(), peak_mb = $2, requests = $3, failed = $4, ended = coalesce($5, ended) WHERE id = $1`, [
      this.run, this.peak, this.requests, this.failed, ended,
    ]).catch(() => undefined);
  }

  /** Stopped for a deploy, or by hand: said, so that the next one doesn't look like the end of a crash. */
  async stop(): Promise<void> {
    if (this.timer) clearInterval(this.timer);
    this.lag.disable();
    await this.beat('stopped');
  }

  async view(): Promise<Record<string, unknown>> {
    this.minute();
    const sum = (k: 'requests' | 'failed' | 'slow') => this.minutes.reduce((n, m) => n + m[k], 0);
    const asked = this.now();
    let database: number | null = null;
    let runs: Record<string, unknown>[] = [];
    try {
      await this.query('SELECT 1');
      database = this.now() - asked;
      runs = (await this.query(`SELECT id, started_at, last_seen_at, ended, version, peak_mb, requests, failed FROM server_runs ORDER BY id DESC LIMIT 20`)).rows;
    } catch {
      /* away, or its migration hasn't been run: the rest is still worth seeing */
    }
    const iso = (d: unknown) => (d instanceof Date ? d.toISOString() : String(d));
    return {
      up_s: Math.round((this.now() - this.startedAt) / 1000),
      memory_mb: mb(this.rss()),
      peak_mb: this.peak,
      database_ms: database,
      // How long something had to wait for its turn, at worst since the last look.
      waits_ms: this.waits(),
      last_minutes: { minutes: MINUTES, requests: sum('requests'), failed: sum('failed'), slow: sum('slow') },
      errors: this.errors,
      runs: runs.map((r) => ({
        started_at: iso(r.started_at),
        last_seen_at: iso(r.last_seen_at),
        // Still there, stopped on purpose, or gone without a word.
        how: Number(r.id) === this.run ? 'running' : r.ended === 'stopped' ? 'stopped' : 'broke_off',
        version: r.version ?? null,
        peak_mb: Number(r.peak_mb),
        requests: Number(r.requests),
        failed: Number(r.failed),
      })),
    };
  }

  private waits(): number {
    const worst = Math.round(this.lag.max / 1e6);
    this.lag.reset();
    return Number.isFinite(worst) && worst < 1e9 ? worst : 0;
  }
}

/** The route as it is written in the code: "/admin/people/:email", not whose. */
export const routeOf = (req: FastifyRequest): string => `${req.method} ${req.routeOptions?.url ?? '(no such address)'}`;

export function watch(app: FastifyInstance, health: Health): void {
  app.addHook('onResponse', async (req, reply) => {
    if (req.routeOptions?.url !== '/health') health.answered(reply.statusCode, reply.elapsedTime);
  });
}
