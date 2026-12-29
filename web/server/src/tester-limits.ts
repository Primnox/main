/* Beta testers' spending windows: 5 hours and 7 days (rolling), on top of the
   monthly cap OpenRouter itself enforces on each key (tester-keys.ts).

   A tester's browser calls OpenRouter directly, so their messages never pass
   through this server and it cannot count them as they go. Instead it reads
   each key's running total from OpenRouter (a number, no content) every couple
   of minutes, and after each chat sync, keeps those totals as samples, and
   switches a key off while a window is spent, back on once enough of the
   spend has aged out. Enforcement lags by up to one check, so someone can go a
   few cents over; relaying every message would be exact but would break the
   promise that Primnox doesn't see them.

   Windows are per person, not per key: a replacement key starts a fresh
   OpenRouter total, and the desktop app has a key beside the web's, so the
   person's figure is their other keys' last totals plus this one's now. */

export const FIVE_HOURS_MS = 5 * 60 * 60 * 1000;
export const WEEK_MS = 7 * 24 * 60 * 60 * 1000;

/** A person's lifetime spend in USD at a moment; samples are ascending by time. */
export interface Sample {
  at: number;
  usd: number;
}

export interface Limits {
  fiveHourUsd: number;
  weekUsd: number;
  /** Per person and calendar month (UTC). OpenRouter's cap on each key is a
   *  backstop only: a fresh key starts its own month at $0, so a person given
   *  a new key (or removed and re-added) would otherwise get a fresh month. */
  monthUsd: number;
}

export type WindowName = 'five_hour' | 'week' | 'month';
/** Why a key is off: a spent window, or an admin paused the person. */
export type PauseReason = WindowName | 'manual';
/** "Until an admin turns it back on", as a time the database can hold. */
export const MANUAL_UNTIL = Date.UTC(3000, 0, 1);

/** The start of this calendar month, UTC. */
export function monthStart(now: number): number {
  const d = new Date(now);
  return Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), 1);
}

/** How far back samples are needed: the week, or the month if it began earlier. */
export const samplesSince = (now: number) => Math.min(now - WEEK_MS, monthStart(now));

const SPANS: Record<'five_hour' | 'week', number> = { five_hour: FIVE_HOURS_MS, week: WEEK_MS };

/** Spend at time `t`: the last sample at or before it (or the earliest known). */
export function usageAt(samples: Sample[], t: number): number {
  let v = samples[0]?.usd ?? 0;
  for (const s of samples) {
    if (s.at > t) break;
    v = s.usd;
  }
  return v;
}

/** Spent in the `span` up to `now`. */
export function spentWithin(samples: Sample[], now: number, span: number): number {
  if (!samples.length) return 0;
  const cur = samples[samples.length - 1]!.usd;
  return Math.max(0, cur - usageAt(samples, now - span));
}

/** When the window's spend drops under `limit` if nothing more is spent: the
 *  moment the first sample above `cur - limit` is `span` old. */
export function freesAt(samples: Sample[], span: number, limit: number): number | null {
  if (!samples.length) return null;
  const cur = samples[samples.length - 1]!.usd;
  const s = samples.find((x) => x.usd > cur - limit);
  return s ? s.at + span : null;
}

export interface Evaluation {
  fiveHour: { usedUsd: number; limitUsd: number };
  week: { usedUsd: number; limitUsd: number };
  month: { usedUsd: number; limitUsd: number };
  /** The window that keeps the key off longest, if any is spent. */
  over: WindowName | null;
  until: number | null;
}

export function evaluate(samples: Sample[], now: number, limits: Limits): Evaluation {
  const used = {
    five_hour: spentWithin(samples, now, FIVE_HOURS_MS),
    week: spentWithin(samples, now, WEEK_MS),
    month: spentWithin(samples, now, now - monthStart(now)),
  };
  const limit = { five_hour: limits.fiveHourUsd, week: limits.weekUsd, month: limits.monthUsd };
  let over: WindowName | null = null;
  let until: number | null = null;
  for (const w of ['five_hour', 'week', 'month'] as WindowName[]) {
    if (limit[w] <= 0 || used[w] < limit[w]) continue;
    // The month doesn't roll: it frees up when the next one starts.
    const t = w === 'month' ? nextMonthStart(now) : (freesAt(samples, SPANS[w], limit[w]) ?? now + SPANS[w]);
    if (until === null || t > until) {
      until = t;
      over = w;
    }
  }
  return {
    fiveHour: { usedUsd: used.five_hour, limitUsd: limits.fiveHourUsd },
    week: { usedUsd: used.week, limitUsd: limits.weekUsd },
    month: { usedUsd: used.month, limitUsd: limits.monthUsd },
    over,
    until,
  };
}

/** OpenRouter's monthly limits reset at the start of each calendar month, UTC. */
export function nextMonthStart(now: number): number {
  const d = new Date(now);
  return Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 1);
}

// ── checking keys ───────────────────────────────────────────────────────────

export interface LiveKey {
  id: string;
  userId: string;
  keyHash: string;
  pausedUntil: number | null;
  pausedWindow: PauseReason | null;
  usageUsd: number;
  monthUsd: number | null;
  monthLimitUsd: number;
  checkedAt: number | null;
  /** This person's own limits, where an admin set them (roles.*_usd). */
  limits?: Partial<Limits>;
  /** An admin paused this person's credit (roles.paused). */
  manualPause?: boolean;
}

/** The defaults, with this person's overrides on top. */
export const limitsFor = (defaults: Limits, key: Pick<LiveKey, 'limits'>): Limits => ({
  fiveHourUsd: key.limits?.fiveHourUsd ?? defaults.fiveHourUsd,
  weekUsd: key.limits?.weekUsd ?? defaults.weekUsd,
  monthUsd: key.limits?.monthUsd ?? defaults.monthUsd,
});

export interface KeyUsage {
  /** The key's lifetime spend. */
  usd: number;
  /** Spent against its monthly limit, when OpenRouter says. */
  monthUsd: number | null;
  /** That limit, OpenRouter's own on this key. */
  capUsd?: number | null;
}

export interface LimitDeps {
  limits: Limits;
  now(): number;
  activeKeys(userId?: string): Promise<LiveKey[]>;
  /** The last totals of the person's retired keys, summed. */
  /** What every key of this person's but `keyId` had spent when last read. */
  othersUsd(userId: string, keyId: string): Promise<number>;
  /** Samples from `since` on, plus the last one before it. Ascending. */
  samples(userId: string, since: number): Promise<Sample[]>;
  addSample(userId: string, at: number, usd: number): Promise<void>;
  saveKey(
    id: string,
    v: { usageUsd: number; monthUsd: number | null; checkedAt: number; pausedUntil: number | null; pausedWindow: PauseReason | null },
  ): Promise<void>;
  openrouter: {
    usage(hash: string): Promise<KeyUsage>;
    setDisabled(hash: string, disabled: boolean): Promise<void>;
    setLimit?(hash: string, limitUsd: number): Promise<void>;
  };
}

export interface UsageStatus {
  fiveHour: { usedUsd: number; limitUsd: number };
  week: { usedUsd: number; limitUsd: number };
  month: { usedUsd: number | null; limitUsd: number; resetsAt: number };
  pausedUntil: number | null;
  pausedWindow: PauseReason | null;
}

/** Read one key's total, record it, and pause or resume it. */
export async function checkKey(deps: LimitDeps, key: LiveKey): Promise<UsageStatus> {
  const now = deps.now();
  const u = await deps.openrouter.usage(key.keyHash);
  const total = (await deps.othersUsd(key.userId, key.id)) + u.usd;

  let samples = await deps.samples(key.userId, samplesSince(now));
  const last = samples[samples.length - 1];
  // Totals only grow; a step is enough to know the spend at any moment.
  if (!last || total > last.usd + 1e-9) {
    await deps.addSample(key.userId, now, total);
    samples = [...samples, { at: now, usd: total }];
  }

  const limits = limitsFor(deps.limits, key);
  // A raised month that never reached OpenRouter (it was down when the admin saved): the page said $5, and the key still
  // stopped at $1. Put right here, at the next look.
  if (u.capUsd != null && u.capUsd + 1e-9 < limits.monthUsd) await deps.openrouter.setLimit?.(key.keyHash, limits.monthUsd).catch(() => undefined);
  const ev = evaluate(samples, now, limits);
  let pausedUntil = key.pausedUntil;
  let pausedWindow = key.pausedWindow;
  if (key.manualPause) {
    // An admin's pause outranks the windows, and lasts until they lift it.
    if (pausedUntil === null) await deps.openrouter.setDisabled(key.keyHash, true);
    pausedUntil = MANUAL_UNTIL;
    pausedWindow = 'manual';
  } else if (ev.over) {
    if (pausedUntil === null) await deps.openrouter.setDisabled(key.keyHash, true);
    pausedUntil = ev.until;
    pausedWindow = ev.over;
  } else if (pausedUntil !== null) {
    await deps.openrouter.setDisabled(key.keyHash, false);
    pausedUntil = null;
    pausedWindow = null;
  }
  await deps.saveKey(key.id, { usageUsd: u.usd, monthUsd: u.monthUsd, checkedAt: now, pausedUntil, pausedWindow });
  return {
    fiveHour: ev.fiveHour,
    week: ev.week,
    // The person's month, across every key they've had.
    month: { usedUsd: ev.month.usedUsd, limitUsd: limits.monthUsd, resetsAt: nextMonthStart(now) },
    pausedUntil,
    pausedWindow,
  };
}

/** Every active key, one at a time (a handful of testers; OpenRouter is the slow part). */
export async function checkAll(deps: LimitDeps, log: (msg: string, e?: unknown) => void): Promise<void> {
  for (const key of await deps.activeKeys()) {
    try {
      await checkKey(deps, key);
    } catch (e) {
      log(`usage check failed for key ${key.id}`, e);
    }
  }
}
