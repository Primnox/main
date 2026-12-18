/* Primnox beta credit: a tester's own OpenRouter key, paid from the operator's
   balance and capped per month (server: tester-keys.ts). The server hands the
   key over once; it is saved as an ordinary profile in the encrypted vault,
   which follows the tester to their other devices. */

import type { ProfileInput } from '../vault/keys';

export const TESTER_PROFILE_NAME = 'Primnox beta credit';
/** The one model every message on beta credit goes to. Until 2026-12-18 Jev, a decision model,
 *  picked one per message from a list; the owner chose a single model instead. About $0.03 in and
 *  $0.46 out per million tokens (openrouter.ai, 2026-12-18). */
export const DEFAULT_MODEL = 'deepseek/deepseek-v4.1-flash-1214';
/** Models beta profiles were saved with before: the first fixed one, OpenRouter's Auto Router, and
 *  Jev (`typesafe/jev-router` meant "Jev picks"). Saved profiles move onto DEFAULT_MODEL
 *  (engine/session.ts); a model the person chose themselves stays. */
export const EARLIER_MODELS = ['google/gemini-2.5-flash-lite', 'openrouter/auto', 'typesafe/jev-router'];

export interface TesterCreditDeps {
  base: string;
  accessToken: () => Promise<string>;
  fetchImpl?: typeof fetch;
}

export interface TesterStatus {
  eligible: boolean;
  issued: boolean;
  limitUsd: number;
}

const MESSAGES: Record<string, string> = {
  not_configured: 'Beta credit is not switched on yet. Add your own key for now.',
  not_a_tester: 'This account is not on the beta tester list.',
  already_issued: 'You already have a beta key. Look for it in your saved models, or get a new one.',
  too_many_replacements: 'You have replaced your beta key too often this month. Ask the Primnox team for help.',
  limit_reached: 'Your beta credit is paused until its limit frees up, so a new key wouldn’t help yet.',
  openrouter_failed: 'Your beta credit couldn’t be set up: OpenRouter turned down the request. The Primnox team can see why; try again later.',
};

export const testerKeyError = (code: string): string => MESSAGES[code] ?? 'Could not get a beta key. Try again later.';

export const hasTesterProfile = (profiles: Array<{ name: string; provider: string }>): boolean =>
  profiles.some((p) => p.provider === 'openrouter' && p.name === TESTER_PROFILE_NAME);

export async function fetchTesterStatus(deps: TesterCreditDeps): Promise<TesterStatus | null> {
  if (!deps.base) return null;
  const f = deps.fetchImpl ?? fetch;
  try {
    const res = await f(`${deps.base}/model-key`, {
      headers: { authorization: `Bearer ${await deps.accessToken()}` },
    });
    if (!res.ok) return null;
    const body = (await res.json()) as { eligible?: boolean; issued?: boolean; limit_usd?: number };
    return { eligible: !!body.eligible, issued: !!body.issued, limitUsd: Number(body.limit_usd ?? 0) };
  } catch {
    // Offline or no server: the beta credit simply isn't offered.
    return null;
  }
}

export async function claimTesterKey(deps: TesterCreditDeps, opts: { replace: boolean }): Promise<ProfileInput> {
  const f = deps.fetchImpl ?? fetch;
  const res = await f(`${deps.base}/model-key`, {
    method: 'POST',
    headers: { 'content-type': 'application/json', authorization: `Bearer ${await deps.accessToken()}` },
    body: JSON.stringify({ replace: opts.replace }),
  });
  const body = (await res.json().catch(() => ({}))) as { key?: string; limit_usd?: number; error?: string };
  if (!res.ok || !body.key) throw new Error(testerKeyError(body.error ?? ''));
  const limit = Number(body.limit_usd ?? 0);
  return {
    name: TESTER_PROFILE_NAME,
    provider: 'openrouter',
    model: DEFAULT_MODEL,
    apiKey: body.key,
    note: `Paid by Primnox, up to $${limit} a month.`,
  };
}

/** A tester's spend in each window (server: GET /model-key/usage). Times are ms since epoch. */
export interface TesterUsage {
  fiveHour: { usedUsd: number; limitUsd: number };
  week: { usedUsd: number; limitUsd: number };
  month: { usedUsd: number | null; limitUsd: number; resetsAt: number };
  pausedUntil: number | null;
  pausedWindow: 'five_hour' | 'week' | 'month' | null;
}

export async function fetchTesterUsage(deps: TesterCreditDeps): Promise<TesterUsage | null> {
  if (!deps.base) return null;
  const f = deps.fetchImpl ?? fetch;
  try {
    const res = await f(`${deps.base}/model-key/usage`, {
      headers: { authorization: `Bearer ${await deps.accessToken()}` },
    });
    if (!res.ok) return null;
    const b = (await res.json()) as {
      five_hour: { used_usd: number; limit_usd: number };
      week: { used_usd: number; limit_usd: number };
      month: { used_usd: number | null; limit_usd: number; resets_at: number };
      paused_until: number | null;
      paused_window: 'five_hour' | 'week' | 'month' | null;
    };
    return {
      fiveHour: { usedUsd: b.five_hour.used_usd, limitUsd: b.five_hour.limit_usd },
      week: { usedUsd: b.week.used_usd, limitUsd: b.week.limit_usd },
      month: { usedUsd: b.month.used_usd, limitUsd: b.month.limit_usd, resetsAt: b.month.resets_at },
      pausedUntil: b.paused_until,
      pausedWindow: b.paused_window,
    };
  } catch {
    // Offline or no server: no figures to show.
    return null;
  }
}

/** "$0.15", "$1". */
export const usd = (n: number): string => (Number.isInteger(n) ? `$${n}` : `$${n.toFixed(2)}`);

/** "4:20 PM" later today, "Tue 4:20 PM" within the week, else "January 1". */
export function whenFree(t: number, now: number, locale?: string): string {
  const d = new Date(t);
  const time = d.toLocaleTimeString(locale, { hour: 'numeric', minute: '2-digit' });
  if (new Date(now).toDateString() === d.toDateString()) return time;
  if (t - now < 6 * 86_400_000) return `${d.toLocaleDateString(locale, { weekday: 'short' })} ${time}`;
  return d.toLocaleDateString(locale, { month: 'long', day: 'numeric' });
}

/** Why a beta-credit reply was refused, as a sentence; null when no limit explains it. */
export function limitMessage(u: TesterUsage, now: number, locale?: string): string | null {
  if (u.pausedUntil !== null && u.pausedWindow === 'five_hour') {
    return `You’ve used this 5-hour window’s beta credit (${usd(u.fiveHour.limitUsd)}). It frees up at ${whenFree(u.pausedUntil, now, locale)}.`;
  }
  if (u.pausedUntil !== null && u.pausedWindow === 'week') {
    return `You’ve used this week’s beta credit (${usd(u.week.limitUsd)}). It frees up ${whenFree(u.pausedUntil, now, locale)}.`;
  }
  if ((u.pausedUntil !== null && u.pausedWindow === 'month') || (u.month.usedUsd !== null && u.month.usedUsd >= u.month.limitUsd - 0.001)) {
    const on = new Date(u.month.resetsAt).toLocaleDateString(locale, { month: 'long', day: 'numeric', timeZone: 'UTC' });
    return `You’ve used this month’s ${usd(u.month.limitUsd)} of beta credit. It resets on ${on}.`;
  }
  return null;
}
