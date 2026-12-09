/* Primnox beta credit: a tester's own OpenRouter key, paid from the operator's
   balance and capped per month (server: tester-keys.ts). The server hands the
   key over once; it is saved as an ordinary profile in the encrypted vault,
   which follows the tester to their other devices. */

import type { ProfileInput } from '../vault/keys';

export const TESTER_PROFILE_NAME = 'Primnox beta credit';
// Cheap enough that a $1 month lasts ($0.10/M in, $0.40/M out on OpenRouter,
// December 2026); the tester can pick another model.
const DEFAULT_MODEL = 'google/gemini-2.5-flash-lite';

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
  openrouter_failed: 'OpenRouter did not answer. Try again in a minute.',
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
