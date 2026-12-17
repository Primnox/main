/* What the person's own key cost today, and the most it may: the desktop's daily limit
   (backend/primnox2/models/spend.py), kept with the account's settings. Beta credit has its own
   windows on the server, and a model on this computer is free, so neither is counted here. */
import type { Spend } from '../lib/crs';
import { TESTER_PROFILE_NAME } from '../../../web/client/src/model/testerCredit';
import type { ProfileRow } from './store';

const DEFAULT_LIMIT = 0.25;
const MAX_LIMIT = 10_000;
type Settings = Record<string, unknown>;
interface Today {
  day: string;
  usd: number;
  requests: number;
  unpriced: number;
  extra: number;
}

// The person's own day, as 2026-12-17.
const day = () => new Date().toLocaleDateString('en-CA');
const amount = (x: unknown): number | null => (typeof x === 'number' && Number.isFinite(x) && x >= 0 ? x : null);

function today(s: Settings): Today {
  const t = s['spend.today'] as Today | undefined;
  return t && t.day === day() ? { ...t } : { day: day(), usd: 0, requests: 0, unpriced: 0, extra: 0 };
}

function limitOf(s: Settings): number {
  const l = amount(s['spend.limit']);
  return l !== null && l <= MAX_LIMIT ? l : DEFAULT_LIMIT;
}

/** Whether this model's requests cost the person money. */
export function counts(p: Pick<ProfileRow, 'name' | 'base_url' | 'model'>): boolean {
  const model = p.model.trim().toLowerCase();
  if (p.name === TESTER_PROFILE_NAME || model.endsWith(':free') || model === 'openrouter/free') return false;
  try {
    const host = new URL(p.base_url).hostname;
    return !(host === 'localhost' || host === '[::1]' || host.startsWith('127.'));
  } catch {
    return true;
  }
}

export function summary(s: Settings): Spend {
  const t = today(s);
  const limit = limitOf(s);
  const allowed = limit ? limit + t.extra : 0;
  return { limit, strong: false, spent: t.usd, requests: t.requests, unpriced: t.unpriced, allowed, reached: limit > 0 && t.usd >= allowed };
}

/** Why nothing may be sent, or null. */
export function refusal(s: Settings): string | null {
  const now = summary(s);
  if (!now.reached) return null;
  return `Today’s limit of $${now.allowed.toFixed(2)} for paid models is used up, so nothing was sent. Allow more for today, or change the limit in Settings › Models.`;
}

export function record(s: Settings, cost: number | null | undefined): void {
  const t = today(s);
  const usd = amount(cost);
  s['spend.today'] = { ...t, requests: t.requests + 1, usd: t.usd + (usd ?? 0), unpriced: t.unpriced + (usd === null ? 1 : 0) };
}

/** As much again, for today only: from what is spent, which may be past the limit already. */
export function allowMore(s: Settings): void {
  const t = today(s);
  const limit = limitOf(s);
  s['spend.today'] = { ...t, extra: Math.max(0, t.usd - limit) + limit };
}

/** 0 means no limit. Returns what is wrong with it, or null. */
export function setLimit(s: Settings, limit: unknown): string | null {
  const l = amount(limit);
  if (l === null || l > MAX_LIMIT) return 'Give the limit as dollars a day, from 0 (no limit) to 10,000.';
  s['spend.limit'] = l;
  return null;
}
