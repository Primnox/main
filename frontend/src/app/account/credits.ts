/* AI credits from Primnox, wherever they are asked for or shown: Settings › Account and › Models
 * (web/BetaCreditSection.tsx), the model under your message (ModelPicker.tsx) and the first screen (ChooseModel.tsx). The web's engine answers these itself; on a PC the backend asks Primnox's server
 * (account/admin_proxy.py). No amounts anywhere: nobody is shown what they have used or what is left. */
import { useCallback, useEffect, useRef, useState } from 'react';
import { API, errorText, json } from '../../lib/crs';
import { IS_REMOTE, IS_WEB } from '../../lib/platform';

/** What the PC saves them as (CREDIT_PROFILE in backend/primnox2/account/admin_proxy.py). */
export const CREDIT_NAME = 'Primnox AI credits';
/** Said to the window when this app starts to use them, for what has to be told first (web/BetaNotice.tsx). */
export const CREDITS_USED = 'primnox:credits-used';
/** Whether they are set up from here. The web has them already, and from a browser using a PC that is the PC's to do
 *  (remote/policy.py). */
export const SETS_UP_CREDITS = !IS_WEB && !IS_REMOTE;

export type AiCredits = {
  has: boolean;
  paused_until: number | null;
  request: { state: 'pending' | 'approved' | 'declined'; at: string; answered_at: string | null } | null;
  can_ask: boolean;
  /** Replies here are on them. Always so on the web. */
  in_use: boolean;
};

const post = (path: string, body: unknown = {}): Promise<AiCredits> =>
  fetch(`${API}/web/beta-credit/${path}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }).then(json);

/** `everyMs` null: asked once, and again when `look` is called. */
export function useAiCredits(everyMs: number | null = 60_000, on = true) {
  const [credits, setCredits] = useState<AiCredits | null>(null);
  const [busy, setBusy] = useState<'ask' | 'use' | null>(null);
  const [error, setError] = useState<string | null>(null);

  const live = useRef(true);
  const look = useCallback(() => {
    if (!on) return;
    void fetch(`${API}/web/beta-credit`)
      .then((r) => (r.ok ? (r.json() as Promise<AiCredits>) : null))
      .then((v) => live.current && setCredits(v), () => undefined);
  }, [on]);
  useEffect(() => {
    live.current = true;
    look();
    // A break ends, and an answer comes, on their own.
    const t = everyMs === null ? undefined : setInterval(look, everyMs);
    return () => {
      live.current = false;
      clearInterval(t);
    };
  }, [everyMs, look]);

  const act = useCallback(async (what: 'ask' | 'use', run: () => Promise<AiCredits>): Promise<boolean> => {
    setBusy(what);
    setError(null);
    try {
      setCredits(await run());
      return true;
    } catch (e) {
      setError(errorText(e, 'That didn’t go through. Try again.'));
      return false;
    } finally {
      setBusy(null);
    }
  }, []);

  return {
    credits,
    busy,
    error,
    look,
    forgetError: useCallback(() => setError(null), []),
    ask: (note: string) => act('ask', () => post('request', { note })),
    /** `instead`: as many PCs as may have them do; the first of them stops, and this one goes on. */
    use: (instead = false) =>
      act('use', () => post('use', { replace: instead })).then((ok) => {
        if (ok) window.dispatchEvent(new Event(CREDITS_USED));
        return ok;
      }),
  };
}

/** What one PC too many is told (backend account/admin_proxy.py): said there, and asked about here. */
export const onAnotherPc = (error: string | null) => !!error && /another PC|use them here instead/i.test(error);
