/* tester-limits.ts against Postgres (migration 0006), plus the two ways a
   check runs: a sweep every couple of minutes, and one shortly after a person
   syncs a chat (a turn just ended, so their spend just moved). */

import { pool } from './db.js';
import { config } from './config.js';
import { openRouterKeys } from './tester-keys.js';
import { checkAll, checkKey, evaluate, limitsFor, MANUAL_UNTIL, nextMonthStart, samplesSince, type LimitDeps, type LiveKey, type PauseReason, type UsageStatus } from './tester-limits.js';

const ms = (d: Date | null): number | null => (d ? d.getTime() : null);

export function limitDeps(): LimitDeps {
  return {
    limits: {
      fiveHourUsd: config.testerFiveHourLimitUsd,
      weekUsd: config.testerWeekLimitUsd,
      monthUsd: config.testerMonthlyLimitUsd,
    },
    now: () => Date.now(),
    activeKeys: async (userId) => {
      const { rows } = await pool.query<{
        id: string;
        user_id: string;
        key_hash: string;
        limit_usd: string;
        usage_usd: string;
        month_usd: string | null;
        checked_at: Date | null;
        paused_until: Date | null;
        paused_window: PauseReason | null;
        paused: boolean | null;
        five_hour_usd: string | null;
        week_usd: string | null;
        role_month_usd: string | null;
      }>(
        // The person's role row carries an admin's pause and their own limits.
        `SELECT k.id, k.user_id, k.key_hash, k.limit_usd, k.usage_usd, k.month_usd, k.checked_at, k.paused_until, k.paused_window,
                r.paused, r.five_hour_usd, r.week_usd, r.month_usd AS role_month_usd
           FROM tester_model_keys k
           LEFT JOIN auth.users u ON u.id = k.user_id
           LEFT JOIN roles r ON r.email = lower(u.email)
          WHERE k.disabled_at IS NULL AND ($1::uuid IS NULL OR k.user_id = $1)`,
        [userId ?? null],
      );
      return rows.map(
        (r): LiveKey => ({
          id: r.id,
          userId: r.user_id,
          keyHash: r.key_hash,
          monthLimitUsd: Number(r.limit_usd),
          usageUsd: Number(r.usage_usd),
          monthUsd: r.month_usd === null ? null : Number(r.month_usd),
          checkedAt: ms(r.checked_at),
          pausedUntil: ms(r.paused_until),
          pausedWindow: r.paused_window,
          manualPause: !!r.paused,
          limits: {
            ...(r.five_hour_usd !== null ? { fiveHourUsd: Number(r.five_hour_usd) } : {}),
            ...(r.week_usd !== null ? { weekUsd: Number(r.week_usd) } : {}),
            ...(r.role_month_usd !== null ? { monthUsd: Number(r.role_month_usd) } : {}),
          },
        }),
      );
    },
    othersUsd: async (userId, keyId) => {
      const { rows } = await pool.query<{ s: string | null }>(
        `SELECT sum(usage_usd) AS s FROM tester_model_keys WHERE user_id = $1 AND id <> $2`,
        [userId, keyId],
      );
      return Number(rows[0]?.s ?? 0);
    },
    samples: async (userId, since) => {
      const { rows } = await pool.query<{ at: Date; usage_usd: string }>(
        `(SELECT at, usage_usd FROM tester_usage_samples WHERE user_id = $1 AND at < $2 ORDER BY at DESC LIMIT 1)
         UNION ALL
         (SELECT at, usage_usd FROM tester_usage_samples WHERE user_id = $1 AND at >= $2)
         ORDER BY at ASC`,
        [userId, new Date(since)],
      );
      return rows.map((r) => ({ at: r.at.getTime(), usd: Number(r.usage_usd) }));
    },
    addSample: async (userId, at, usd) => {
      await pool.query(
        `INSERT INTO tester_usage_samples (user_id, at, usage_usd) VALUES ($1, $2, $3) ON CONFLICT DO NOTHING`,
        [userId, new Date(at), usd],
      );
    },
    saveKey: async (id, v) => {
      await pool.query(
        `UPDATE tester_model_keys
            SET usage_usd = $2, month_usd = $3, checked_at = $4, paused_until = $5, paused_window = $6
          WHERE id = $1`,
        [id, v.usageUsd, v.monthUsd, new Date(v.checkedAt), v.pausedUntil === null ? null : new Date(v.pausedUntil), v.pausedWindow],
      );
    },
    openrouter: openRouterKeys(config.openrouterManagementKey),
  };
}

export async function isPaused(userId: string): Promise<boolean> {
  const { rows } = await pool.query(
    `SELECT 1 FROM tester_model_keys WHERE user_id = $1 AND disabled_at IS NULL AND paused_until IS NOT NULL`,
    [userId],
  );
  return rows.length > 0;
}

/** One person's keys, read, recorded, and paused or let go. OpenRouter is the slow part, so it is asked about the web's
 *  and the PC's at once: an admin waited 9 seconds for a saved limit (2026-12-29). Throws when it doesn't answer. */
async function checkTogether(deps: LimitDeps, keys: LiveKey[]): Promise<UsageStatus | null> {
  const read = new Map(keys.map((k) => [k.keyHash, deps.openrouter.usage(k.keyHash)]));
  for (const r of read.values()) r.catch(() => undefined);
  const asked = { ...deps, openrouter: { ...deps.openrouter, usage: (hash: string) => read.get(hash) ?? deps.openrouter.usage(hash) } };
  // Then each on its own check. The last one knows what every one has spent.
  let now: UsageStatus | null = null;
  for (const k of keys) now = await checkKey(asked, k);
  return now;
}

/** What this person's own spending says, whether they have a key or not: `has` is false for somebody without credits. */
async function standing(userId: string, deps: LimitDeps) {
  const { rows } = await pool.query<{ paused: boolean; five_hour_usd: string | null; week_usd: string | null; month_usd: string | null }>(
    `SELECT r.paused, r.five_hour_usd, r.week_usd, r.month_usd FROM roles r JOIN auth.users u ON lower(u.email) = r.email WHERE u.id = $1`,
    [userId],
  );
  const r = rows[0];
  const own = (v: string | null | undefined, usual: number) => (v == null ? usual : Number(v));
  const now = deps.now();
  const spent = evaluate(await deps.samples(userId, samplesSince(now)), now, {
    fiveHourUsd: own(r?.five_hour_usd, deps.limits.fiveHourUsd),
    weekUsd: own(r?.week_usd, deps.limits.weekUsd),
    monthUsd: own(r?.month_usd, deps.limits.monthUsd),
  });
  return { has: !!r, paused: !!r?.paused, spent };
}

/** May this person spend nothing right now? Asked before a key is made, of OpenRouter and not of the last sweep, which
 *  may be two minutes old: six keys, each emptied and changed for the next, gave $6 of a $1 month (2026-12-28).
 *  Also right for somebody who has no key to pause yet. Throws when OpenRouter doesn't answer. */
export async function creditIsOff(userId: string): Promise<boolean> {
  const deps = limitDeps();
  await checkTogether(deps, await deps.activeKeys(userId));
  const { paused, spent } = await standing(userId, deps);
  return paused || !!spent.over;
}

/** The figures of somebody with credits whose last key an admin took back (admin.ts retireKey), or null for anybody else.
 *  To "no key" the desktop app up to 2.0.0-alpha.7.2 says "taking a break", with no button, for good: a PC was stuck from
 *  06:27 to 06:32 after "Give a fresh key" (2026-12-29). Told that there are credits and no break, it offers "Use them
 *  here", which fetches the new key. */
export async function usageWithoutKey(userId: string): Promise<UsageStatus | null> {
  const had = await pool.query(`SELECT 1 FROM tester_model_keys WHERE user_id = $1 LIMIT 1`, [userId]);
  if (!had.rows.length) return null;
  const deps = limitDeps();
  const { has, paused, spent } = await standing(userId, deps);
  if (!has) return null;
  return {
    fiveHour: spent.fiveHour,
    week: spent.week,
    month: { ...spent.month, resetsAt: nextMonthStart(deps.now()) },
    pausedUntil: paused ? MANUAL_UNTIL : spent.until,
    pausedWindow: paused ? 'manual' : spent.over,
  };
}

/** Older than 32 days (a month back, for the month window): gone, except each person's latest such sample (the baseline). */
async function prune(): Promise<void> {
  await pool.query(
    `DELETE FROM tester_usage_samples s
      WHERE s.at < now() - interval '32 days'
        AND s.at < (SELECT max(at) FROM tester_usage_samples x
                     WHERE x.user_id = s.user_id AND x.at < now() - interval '32 days')`,
  );
}

const lastCheck = new Map<string, number>();

/** The person's current figures. Re-reads OpenRouter if the last check is older than `freshMs`. */
export async function usageFor(userId: string, freshMs: number): Promise<UsageStatus | null> {
  const deps = limitDeps();
  const keys = await deps.activeKeys(userId);
  const key = keys[0];
  if (!key) return null;
  if (keys.some((k) => k.checkedAt === null || Date.now() - k.checkedAt > freshMs)) {
    try {
      lastCheck.set(userId, Date.now());
      const now = await checkTogether(deps, keys);
      return now;
    } catch {
      // OpenRouter didn't answer: the last figures are still worth showing.
    }
  }
  const samples = await deps.samples(userId, samplesSince(Date.now()));
  const limits = limitsFor(deps.limits, key);
  const ev = evaluate(samples, Date.now(), limits);
  return {
    fiveHour: ev.fiveHour,
    week: ev.week,
    month: { usedUsd: ev.month.usedUsd, limitUsd: limits.monthUsd, resetsAt: nextMonthStart(Date.now()) },
    pausedUntil: key.pausedUntil,
    pausedWindow: key.pausedWindow,
  };
}

/** After a chat syncs: check this person soon, at most once a minute. */
export function nudge(userId: string): void {
  if (!config.openrouterManagementKey) return;
  const last = lastCheck.get(userId) ?? 0;
  if (Date.now() - last < 60_000) return;
  lastCheck.set(userId, Date.now());
  void (async () => {
    const deps = limitDeps();
    for (const key of await deps.activeKeys(userId)) await checkKey(deps, key);
  })().catch(() => undefined);
}

export function startLimitWatcher(intervalMs: number, log: (msg: string, e?: unknown) => void): { stop(): void } {
  if (!config.openrouterManagementKey) return { stop: () => undefined };
  let running = false;
  const timer = setInterval(() => {
    if (running) return;
    running = true;
    void checkAll(limitDeps(), log)
      .then(prune)
      .catch((e) => log('usage sweep failed', e))
      .finally(() => {
        running = false;
      });
  }, intervalMs);
  if (typeof timer.unref === 'function') timer.unref();
  return { stop: () => clearInterval(timer) };
}
