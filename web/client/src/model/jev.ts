/* Jev decides, Primnox routes.
 *
 * Jev (typesafe/jev-1.14, TypeSafe, through OpenRouter) is a decision model, not a
 * chat model and not a router: it is sent the message with typed questions and
 * answers with numbers (POST /decisions). Here it says how hard the message is,
 * whether it needs the web and whether an artifact should come out of it. The code
 * below turns that into a model from a fixed list. An earlier version sent the chat
 * to typesafe/jev-router, OpenRouter's own router: it could change model every
 * message, and nothing here said which.
 *
 * What keeps it steady:
 *   - Jev gets DECIDE_MS. Late, down or odd answers: the chat keeps the level it had.
 *   - A chat moves up a level on a clear "hard" and down only on a clear "simple",
 *     so follow-ups keep the same model (and its prompt cache).
 *   - Each level has backups OpenRouter moves to by itself (`models`), and after those
 *     one try on the free models.
 *   - From 80% of any budget window everything goes to the free models, unasked.
 *
 * A decision costs about 500 tokens at $0.042 a million. */

/** The beta credit profile's saved model: it means "Jev chooses". It is never sent as a
 *  model. Kept at its first value because saved profiles on every device carry it. */
export const JEV_MODEL = 'typesafe/jev-router';
/** The decision model itself, pinned: a new release can change its answers. */
export const DECIDER = 'typesafe/jev-1.14';
/** Beta profiles saved before Jev; they move onto it (session.ts). */
export const EARLIER_JEV_MODELS = ['openrouter/auto', 'google/gemini-2.5-flash-lite'];
/** Each level's model, then its backups. All read pictures and PDFs and can search the web
 *  (openrouter.ai/api/v1/models, 2026-12-16, $ per million in/out). */
export const MODELS: Record<'low' | 'medium', string[]> = {
  low: ['anthropic/claude-haiku-5.5', 'openai/gpt-6-luna'], // 0.10/0.50 both
  // The same two, thinking harder. GPT-6.1 Terra ($1/5) was first here until 2026-12-17: one reply cost 5 cents,
  // a third of a tester's five hours. The desktop asks for it only when the person turns that on.
  medium: ['anthropic/claude-haiku-5.5', 'openai/gpt-6-luna'],
};
export const FREE_ROUTER = 'openrouter/free';

export type Tier = 'free' | 'low' | 'medium';

export interface JevRoute {
  tier: Tier;
  /** The model id to send. */
  model: string;
  /** Extra request fields: the backup models and the reasoning effort. */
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
  /** What Jev said about this message; null when it wasn't asked or didn't answer in time. */
  decision?: Decision | null;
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

/** Jev's answers about one message. */
export interface Decision {
  /** 0 simple, 1 ordinary, 2 hard. */
  level: number;
  /** Chance it needs current information. */
  web: number;
  /** Chance the person wants a thing made: a page, app, document, diagram, file of code. */
  artifact: number;
}

/** How long a message waits for Jev before going without it. */
export const DECIDE_MS = 1200;
/** Jev is quick and at its best under about 32,000 bytes: the message's two ends and the last exchange are plenty. */
const MESSAGE_CHARS = 6000;
const clip = (t: string, n: number) => (t.length <= n ? t : `${t.slice(0, Math.ceil(n * 0.7))}\n[…]\n${t.slice(-Math.floor(n * 0.3))}`);

export function decisionRequest(s: Pick<Situation, 'text' | 'attachments' | 'history'>, artifactTitles: string[] = []) {
  return {
    model: DECIDER,
    state: {
      message: clip(s.text.trim(), MESSAGE_CHARS),
      earlier_in_this_chat: s.history.slice(-4).map((m) => ({ from: m.role === 'user' ? 'person' : 'assistant', text: clip(m.content, 800) })),
      attached_files: s.attachments,
      artifacts_in_this_chat: artifactTitles.slice(0, 10),
    },
    questions: {
      level: {
        type: 'score',
        instructions: 'How demanding is it to answer `message` well? Judge a short follow-up by what it asks for, given `earlier_in_this_chat`.',
        criteria: [
          'Small talk, a simple fact, a short rewrite or translation, a quick clarification',
          'An ordinary question, explanation, summary, email or small piece of code',
          'Careful multi-step reasoning, hard maths, real debugging or design, or building a complete app, page or long document',
        ],
      },
      web: {
        type: 'noul',
        instructions: 'Does answering `message` correctly need information from the web?',
        criteria: {
          true: 'It asks about recent events, prices, schedules, current versions or people in office, or it includes a link to look at.',
          false: 'General knowledge, the conversation itself or the attached files are enough.',
        },
      },
      artifact: {
        type: 'noul',
        instructions: 'Does the person want a finished thing made or changed, to keep, run or reuse?',
        criteria: {
          true: 'They ask to build, make, write, draw or change an app, page, game, tool, document, report, diagram, picture or whole code file.',
          false: 'They ask a question, want an explanation, a short answer or a few lines of code, or are chatting.',
        },
      },
    },
  };
}

const number = (x: unknown, max: number) => (typeof x === 'number' && Number.isFinite(x) && x >= 0 && x <= max ? x : null);

/** The numbers out of Jev's answer, or null if any is missing or out of range. */
export function readDecision(body: unknown): Decision | null {
  const a = (body as { answers?: Record<string, { score?: unknown; noul?: unknown } | undefined> } | null)?.answers;
  const level = number(a?.level?.score, 2);
  const web = number(a?.web?.noul, 1);
  const artifact = number(a?.artifact?.noul, 1);
  return level === null || web === null || artifact === null ? null : { level, web, artifact };
}

/** Asks Jev about a message. Never throws and never takes longer than `ms`: null means go without. */
export async function askJev(
  at: { baseUrl: string; apiKey: string; signal?: AbortSignal },
  s: Pick<Situation, 'text' | 'attachments' | 'history'>,
  artifactTitles: string[] = [],
  ms = DECIDE_MS,
): Promise<Decision | null> {
  const ac = new AbortController();
  const stop = () => ac.abort();
  const timer = setTimeout(stop, ms);
  at.signal?.addEventListener('abort', stop, { once: true });
  try {
    const r = await fetch(`${at.baseUrl.replace(/\/+$/, '')}/decisions`, {
      method: 'POST',
      headers: { authorization: `Bearer ${at.apiKey}`, 'content-type': 'application/json' },
      body: JSON.stringify(decisionRequest(s, artifactTitles)),
      signal: ac.signal,
    });
    return r.ok ? readDecision(await r.json()) : null;
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
    at.signal?.removeEventListener('abort', stop);
  }
}

/** Added to the system prompt for this one message. Small models skip the artifact
 *  tags or the search tool unless the request says it plainly. */
export function nudge(d: Decision | null | undefined, can: { artifacts: boolean; web: boolean }): string {
  if (!d) return '';
  const parts: string[] = [];
  if (can.artifacts && d.artifact >= 0.6) parts.push('The person wants something made or changed here: put it in an <artifact>, as described above, not in a code block.');
  if (can.web && d.web >= 0.7) parts.push('This needs current information: search the web before answering.');
  return parts.length ? `\n\nFor this message: ${parts.join(' ')}` : '';
}

const UP = 1.4;
const DOWN = 0.7;

const paid = (tier: 'low' | 'medium', reason: string): JevRoute => ({
  tier,
  model: MODELS[tier][0]!,
  // OpenRouter moves down `models` by itself when one is busy, down or refuses.
  extraBody: { models: MODELS[tier], ...(tier === 'low' ? { reasoning: { effort: 'low' } } : { reasoning: { effort: 'medium' } }) },
  label: `Jev · ${tier}`,
  reason,
});
const free = (reason: string): JevRoute => ({ tier: 'free', model: FREE_ROUTER, label: 'Jev · free', reason });

export function route(s: Situation): JevRoute {
  if (pressure(s.budget) >= 0.8) return free('budget nearly spent');
  const was = s.lastTier === 'medium' ? 'medium' : 'low';
  const d = s.decision;
  if (!d) return paid(was, 'Jev didn’t answer');
  if (d.level >= UP) return paid('medium', 'Jev: hard');
  if (d.level <= DOWN) return paid('low', 'Jev: simple');
  return paid(was, 'Jev: ordinary');
}

/** Errors that mean the chosen model and its backups couldn't take this message just now. */
const JEV_CANT = new Set(['provider_rate_limited', 'model_unavailable', 'provider_unreachable', 'internal']);

/** After the chosen models failed before showing anything: one try on the free router, while today's and this minute's free requests last. */
export function retryAfterJev(code: string, shownAnything: boolean, quota: FreeQuota | null | undefined): JevRoute | null {
  if (shownAnything || !JEV_CANT.has(code) || freeLeft(quota) !== 'ok') return null;
  return free(code === 'provider_rate_limited' ? 'paid models busy' : 'paid models unavailable');
}

/** Errors the free router gives when it can't serve this message: busy, no free
 *  model reads this file, or the chat is too long. Worth one paid try. */
const FREE_CANT = new Set(['provider_rate_limited', 'model_unavailable', 'context_overflow', 'internal']);

/** After the free router failed before showing anything: one cheap paid try, while the budget allows. */
export function retryAfterFree(code: string, shownAnything: boolean, budget: Budget | null): JevRoute | null {
  if (shownAnything || !FREE_CANT.has(code)) return null;
  return pressure(budget) < 0.8 ? paid('low', code === 'provider_rate_limited' ? 'free models busy' : 'free models couldn’t take it') : null;
}

/** The tier a saved reply was given, from its label. */
export function tierOf(label: string | null | undefined): Tier | null {
  const m = /^Jev · (free|low|medium)$/.exec(label ?? '');
  return m ? (m[1] as Tier) : null;
}

/** When the free router failed and the budget doesn't allow a paid try. */
export const FREE_BUSY_NO_BUDGET =
  'The free models are busy right now, and your beta credit is nearly used up, so Jev can’t switch to a paid one. Try again in a minute.';
