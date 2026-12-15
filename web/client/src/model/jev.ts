/* How Primnox's beta credit picks where each message goes.
 *
 * Free first. An easy message goes to OpenRouter's free router (openrouter/free,
 * $0). Hard work (code, maths, a long or detailed question, an attached
 * picture or PDF, a long chat) goes to Jev, TypeSafe's Jev Router on
 * OpenRouter (typesafe/jev-router), which picks the model and reasoning effort
 * itself, but only while the person's budget allows. Jev is priced as
 * whatever model it picks, and it is always asked for low reasoning effort:
 * the owner found Jev on low as good as it needs to be ("jev low is goated",
 * 2026-12-15), and it is faster and makes each tester's $1 last longer.
 *
 *   budget used (the most-used of 5 hours, week, month)
 *     under 80%   hard → Jev, low reasoning effort ("low")
 *     80% or more everything → free
 *
 * "medium" (Jev's own choice of effort) is still a tier the stats and old
 * reply labels know, but nothing picks it now.
 *
 * Jev reads the conversation, not just the last line: a short follow-up in a
 * chat that was about code ("now make it faster", "why?") is still hard, and a
 * chat that was answered on a paid tier keeps it for its follow-ups.
 *
 * When the free router can't serve a message (busy, no free model reads that
 * file, the chat is too long for free models), one retry goes to the cheap
 * paid tier, while under 80% and only if nothing has been shown yet.
 * Docs: openrouter.ai/docs/features/model-routing and
 * .../guides/routing/model-variants/free (December 2026). */

/** The beta credit profile's model: Jev, with free models first. Any other model the person picks is left alone. */
export const JEV_MODEL = 'typesafe/jev-router';
/** Beta profiles saved before Jev was TypeSafe's router; they move onto it (session.ts). */
export const EARLIER_JEV_MODELS = ['openrouter/auto', 'google/gemini-2.5-flash-lite'];
export const FREE_ROUTER = 'openrouter/free';

export type Tier = 'free' | 'low' | 'medium';

export interface JevRoute {
  tier: Tier;
  /** The model id to send. */
  model: string;
  /** Extra request fields (the Auto Router's cost tier). */
  extraBody?: Record<string, unknown>;
  /** Shown with the reply and kept in the reply stats: "Jev · free", "Jev · low". */
  label: string;
  /** Why, in a few words (reply stats, the admin dashboard, tests). */
  reason: string;
}

export interface Budget {
  fiveHour: { usedUsd: number; limitUsd: number };
  week: { usedUsd: number; limitUsd: number };
  month: { usedUsd: number | null; limitUsd: number };
}

/** What Jev looks at: the new message and the chat so far (oldest first). */
export interface Situation {
  text: string;
  /** Pictures and PDFs on the new message. */
  attachments: number;
  history: { role: 'user' | 'assistant'; content: string }[];
  /** The tier the previous reply in this chat was given ("Jev · low" → 'low'), if any. */
  lastTier?: Tier | null;
  budget: Budget | null;
  /** Free requests used on the whole OpenRouter account (every tester shares
   *  them): OpenRouter allows 20 a minute and 50 a day, or 1000 a day once $10
   *  of credit has ever been bought. From Primnox's server (/jev/status). */
  free?: FreeQuota | null;
}

export interface FreeQuota {
  today: number;
  dayLimit: number;
  lastMinute: number;
  minuteLimit: number;
}

/** Whether the free router can still take a request without being turned away. */
export function freeLeft(q: FreeQuota | null | undefined): 'ok' | 'minute' | 'day' {
  if (!q) return 'ok';
  if (q.today >= q.dayLimit - 1) return 'day';
  if (q.lastMinute >= q.minuteLimit - 1) return 'minute';
  return 'ok';
}

/** The most-used window, 0 to 1. No figures (the server didn't answer): assume half,
 *  so hard work stays on the cheap tier. A limit of $0 means none of that window. */
export function pressure(b: Budget | null): number {
  if (!b) return 0.5;
  const share = (used: number | null, limit: number) => {
    if (!(limit > 0)) return 1;
    if (used === null || !Number.isFinite(used) || used < 0) return 0;
    return used / limit;
  };
  return Math.max(share(b.fiveHour.usedUsd, b.fiveHour.limitUsd), share(b.week.usedUsd, b.week.limitUsd), share(b.month.usedUsd, b.month.limitUsd));
}

const HARD_WORDS =
  /\b(prove|proof|derive|derivation|theorem|lemma|integral|derivative|equation|calculate|algorithm|complexity|debug|refactor|optimi[sz]e|implement|architecture|step[- ]by[- ]step|analy[sz]e|analysis|compare|trade-?offs?|why does|why is|explain how|regex|sql|typescript|python|javascript|rust|kotlin|golang|stack ?trace|traceback|exception|segfault|compile|deploy|kubernetes|docker)\b/i;
/** Code or maths, whatever the language around it. */
const CODE_SHAPE = /```|`[^`\n]{3,}`|[{};]\s*\n|=>|\bfunction\b|\bdef \w+\(|\bclass \w+|#include|<\/?[a-z]+[^>]*>/;
const MATH_SHAPE = /[∫∑∏√∂∞≤≥≠±]|\\(frac|int|sum|sqrt)\b|\b\d+\s*[\^*/]\s*\d+|\b[a-z]\s*\^\s*\d/i;
/** "go on", "why?", "fix it": too short to judge alone. */
const FOLLOW_UP = /^(\s*(and|but|so|ok(ay)?|yes|no|why|how|what about|now|then|continue|go on|more|again|fix|try|make it|do it|same)\b|.{0,40}\?\s*$)/i;

function looksHard(t: string): boolean {
  return t.length > 1500 || CODE_SHAPE.test(t) || MATH_SHAPE.test(t) || HARD_WORDS.test(t);
}

/** Whether this message needs more than a free model, given the chat it's in. */
export function isHard(s: Pick<Situation, 'text' | 'attachments' | 'history' | 'lastTier'>): boolean {
  const text = s.text.trim();
  if (s.attachments > 0 || looksHard(text)) return true;
  const chars = s.history.reduce((n, m) => n + m.content.length, 0) + text.length;
  // Long chats overflow free models' smaller windows.
  if (chars > 12_000) return true;
  // A short follow-up takes its difficulty from where the chat is.
  if (text.length < 240 && (FOLLOW_UP.test(text) || text.split(/\s+/).length <= 6)) {
    if (s.lastTier === 'low' || s.lastTier === 'medium') return true;
    const recent = s.history.slice(-4);
    if (recent.some((m) => looksHard(m.content))) return true;
  }
  return false;
}

const auto = (tier: 'low' | 'medium', reason: string): JevRoute => ({
  tier,
  model: JEV_MODEL,
  // "medium" leaves the effort to Jev; "low" asks it to keep reasoning (and spend) down.
  extraBody: tier === 'low' ? { reasoning: { effort: 'low' } } : undefined,
  label: `Jev · ${tier}`,
  reason,
});
const free = (reason: string): JevRoute => ({ tier: 'free', model: FREE_ROUTER, label: 'Jev · free', reason });

export function route(s: Situation): JevRoute {
  const p = pressure(s.budget);
  const left = freeLeft(s.free);
  // Free requests are spent for now (shared by everyone): a cheap paid model, if the budget allows.
  if (left !== 'ok' && p < 0.8) return auto('low', left === 'day' ? 'free requests used up today' : 'free requests used up this minute');
  if (p >= 0.8) return free('budget nearly spent');
  if (!isHard(s)) return free('easy message');
  return auto('low', 'hard message');
}

/** Errors the free router gives when it can't serve this message: busy, no free
 *  model reads this file, or the chat is too long. Worth one paid try. */
const FREE_CANT = new Set(['provider_rate_limited', 'model_unavailable', 'context_overflow', 'internal']);

/** After the free router failed before showing anything: one cheap paid try, while the budget allows. */
export function retryAfterFree(code: string, shownAnything: boolean, budget: Budget | null): JevRoute | null {
  if (shownAnything || !FREE_CANT.has(code)) return null;
  return pressure(budget) < 0.8 ? auto('low', code === 'provider_rate_limited' ? 'free models busy' : 'free models couldn’t take it') : null;
}

/** The tier a saved reply was given, from its label. */
export function tierOf(label: string | null | undefined): Tier | null {
  const m = /^Jev · (free|low|medium)$/.exec(label ?? '');
  return m ? (m[1] as Tier) : null;
}

/** When the free router failed and the budget doesn't allow a paid try. */
export const FREE_BUSY_NO_BUDGET =
  'The free models are busy right now, and your beta credit is nearly used up, so Jev can’t switch to a paid one. Try again in a minute.';
