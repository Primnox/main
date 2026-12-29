/* The beta condition and reply stats, on Primnox's server (web/server/src/admin.ts).
 *
 * The condition (BetaNotice.tsx): people on beta credit are told, once and
 * plainly, that the Primnox team can read their chats during the beta. Until
 * they've been shown it, no admin can open their chats.
 *
 * Reply stats: for replies on beta credit only, how it went, never what was
 * said (model, tokens, time to first word, total time, how it ended). */
import { fetchTesterStatus } from '../../../web/client/src/model/testerCredit';
import { inTime, said } from './said';

export const NOTICE_VERSION = 1;

export function httpNotice(base: string, accessToken: () => Promise<string>) {
  const auth = async () => ({ authorization: `Bearer ${await accessToken()}` });
  return {
    async needed(): Promise<boolean> {
      // Only for people who have beta credit (any role).
      const status = await fetchTesterStatus({ base, accessToken });
      if (!status?.eligible) return false;
      const r = await fetch(`${base}/beta/notice`, { headers: await auth() });
      if (!r.ok) return false;
      const j = (await r.json()) as { version?: number; current?: number };
      return (j.version ?? 0) < (j.current ?? NOTICE_VERSION);
    },
    async seen(): Promise<void> {
      await fetch(`${base}/beta/notice`, {
        method: 'POST',
        headers: { ...(await auth()), 'content-type': 'application/json' },
        body: JSON.stringify({ version: NOTICE_VERSION }),
      });
    },
  };
}

/** Asking for AI credits, and what became of it (web/server/src/credits.ts). */
export type CreditRequest = { state: 'pending' | 'approved' | 'declined'; at: string; answered_at: string | null };
export type Credits = { has: boolean; request: CreditRequest | null; can_ask: boolean };
/** The server's own no, in its words. */
export class CreditsError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}
export interface CreditsApi {
  mine(): Promise<Credits>;
  ask(note: string): Promise<void>;
}

export function httpCredits(base: string, accessToken: () => Promise<string>): CreditsApi {
  const call = async <T,>(method: string, path: string, body?: unknown): Promise<T> => {
    const r = await fetch(`${base}${path}`, {
      method,
      signal: inTime(),
      headers: { authorization: `Bearer ${await accessToken()}`, ...(body ? { 'content-type': 'application/json' } : {}) },
      ...(body ? { body: JSON.stringify(body) } : {}),
    });
    const j = (await r.json().catch(() => ({}))) as { error?: string };
    if (!r.ok) throw new CreditsError(r.status, said(j, 'Primnox’s server didn’t take that. Try again.'));
    return j as T;
  };
  return {
    mine: () => call<Credits>('GET', '/credits'),
    ask: async (note) => void (await call('POST', '/credits/request', { note })),
  };
}

export function memoryCredits(): CreditsApi {
  let request: CreditRequest | null = null;
  return {
    mine: async () => ({ has: false, request, can_ask: request === null }),
    ask: async () => {
      request = { state: 'pending', at: new Date().toISOString(), answered_at: null };
    },
  };
}

/** The local mock: shown once per page load. */
export function memoryNotice() {
  let seen = false;
  return {
    needed: async () => !seen,
    seen: async () => {
      seen = true;
    },
  };
}

export async function sendTurnStat(base: string, accessToken: () => Promise<string>, stat: unknown): Promise<void> {
  try {
    await fetch(`${base}/telemetry/turn`, {
      method: 'POST',
      headers: { authorization: `Bearer ${await accessToken()}`, 'content-type': 'application/json' },
      body: JSON.stringify(stat),
      keepalive: true,
    });
  } catch {
    /* a stat that can't be sent changes nothing for the person */
  }
}
