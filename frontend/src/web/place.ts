/* Where you are in Primnox Web, kept in the page's address (#/chat/…, #/library,
 * #/settings/Models).
 *
 * The app is one page and never told the browser when the screen changed, so
 * Back (the swipe on a phone) left Primnox altogether, a chat had no link of
 * its own, and a reload forgot which screen was open. A # address needs nothing
 * from the server, and what's in it is never sent to one.
 *
 * A blank chat is "#/": it has nothing to go back to. An incognito chat is too:
 * its address would be a record that it existed. */
import { useEffect, useRef } from 'react';

export type Place = { view: string; chat: string | null; settings: string | null; /** A pinned artifact, open on its own. */ artifact?: string | null };

/** The screens the web has (App.tsx LIBRARY_TABS). */
const VIEWS = new Set(['library', 'memory', 'admin']);

export function placeToHash(p: Place): string {
  if (p.settings) return `#/settings/${encodeURIComponent(p.settings)}`;
  if (p.artifact) return `#/artifact/${encodeURIComponent(p.artifact)}`;
  if (p.view !== 'chats') return `#/${p.view}`;
  return p.chat ? `#/chat/${encodeURIComponent(p.chat)}` : '#/';
}

/** Null for anything that isn't an address of ours (a sign-in link's tokens, say). */
export function hashToPlace(hash: string): Place | null {
  if (hash === '' || hash === '#' || hash === '#/') return { view: 'chats', chat: null, settings: null };
  const m = /^#\/([a-z]+)(?:\/([^/]+))?$/.exec(hash);
  if (!m) return null;
  let rest: string | null = null;
  try {
    rest = m[2] ? decodeURIComponent(m[2]) : null;
  } catch {
    return null;
  }
  if (m[1] === 'chat' && rest && /^conv_[\w-]+$/.test(rest)) return { view: 'chats', chat: rest, settings: null };
  if (m[1] === 'artifact' && rest && /^art_[\w-]+$/.test(rest)) return { view: 'chats', chat: null, settings: null, artifact: rest };
  if (m[1] === 'settings') return { view: 'chats', chat: null, settings: rest ?? 'Account' };
  if (VIEWS.has(m[1]!) && !rest) return { view: m[1]!, chat: null, settings: null };
  return null;
}

/** The address the page was opened at, read once before anything changes it. */
export const openedAt: Place | null = typeof window === 'undefined' ? null : hashToPlace(window.location.hash);

/** Screens change in steps (the list, then the chat); one address per move. */
const SETTLE_MS = 120;

/** Keep the address and the screen in step, both ways. `apply` shows a place. */
export function usePlace(on: boolean, ready: boolean, place: Place, apply: (p: Place) => void): void {
  const hash = placeToHash(place);
  const show = useRef(apply);
  show.current = apply;
  /** Going where Back pointed: don't record the steps there as new moves. */
  const going = useRef<string | null>(null);
  const first = useRef(true);

  useEffect(() => {
    if (!on || !ready) return;
    const t = setTimeout(() => {
      if (going.current) {
        if (going.current === hash) going.current = null;
        return;
      }
      if (window.location.hash === hash) return;
      // The first one names the page that's already open; it isn't a move.
      if (first.current) window.history.replaceState(null, '', hash);
      else window.history.pushState(null, '', hash);
      first.current = false;
    }, SETTLE_MS);
    return () => clearTimeout(t);
  }, [on, ready, hash]);

  useEffect(() => {
    if (!on) return;
    let giveUp: ReturnType<typeof setTimeout> | undefined;
    const back = () => {
      const p = hashToPlace(window.location.hash);
      if (!p) return;
      first.current = false;
      going.current = placeToHash(p);
      clearTimeout(giveUp);
      giveUp = setTimeout(() => (going.current = null), 2500); // a chat that's gone never arrives
      show.current(p);
    };
    window.addEventListener('popstate', back);
    return () => {
      clearTimeout(giveUp);
      window.removeEventListener('popstate', back);
    };
  }, [on]);
}
