/* A stamp comes down when something has really left Primnox: a file exported, a commit made, a branch
 * pushed, a pull request opened. After it has succeeded, never on the press: the button's own busy
 * look says it is trying, and a failure says so in words.
 *
 * stamp() is called from anywhere; StampLayer, mounted once in App, brings it down where you last
 * pressed. A picture only: `say` is what a screen reader hears, for places with no words of their own. */
import { useEffect, useRef, useState } from 'react';
import { useAnnounce } from '@fluentui/react-components';

type Stamp = { word: string; say?: string; n: number };
const EVENT = 'primnox:stamp';
export const STAMP_MS = 1900;
let count = 0;

export function stamp(word: string, say?: string) {
  window.dispatchEvent(new CustomEvent<Stamp>(EVENT, { detail: { word, say, n: ++count } }));
}

/** Room kept from the window's edges, so all of it is seen. */
const EDGE_X = 96;
const EDGE_Y = 48;

export function StampLayer() {
  const { announce } = useAnnounce();
  const [now, setNow] = useState<(Stamp & { x: number; y: number }) | null>(null);
  const pressed = useRef<{ x: number; y: number } | null>(null);
  useEffect(() => {
    const press = (e: PointerEvent) => {
      pressed.current = { x: e.clientX, y: e.clientY };
    };
    // Asked for with the keys: where the focus is.
    const key = () => {
      pressed.current = null;
    };
    const down = (e: Event) => {
      const s = (e as CustomEvent<Stamp>).detail;
      const r = document.activeElement?.getBoundingClientRect();
      // A page's own button (an artifact): the press was inside its frame, which says nothing of where.
      const inFrame = document.activeElement?.tagName === 'IFRAME';
      const at = (!inFrame && pressed.current) || (r && r.width ? { x: r.left + r.width / 2, y: r.top + r.height / 2 } : { x: window.innerWidth / 2, y: window.innerHeight / 2 });
      const keep = (v: number, edge: number, size: number) => Math.max(edge, Math.min(size - edge, v));
      setNow({ ...s, x: keep(at.x, EDGE_X, window.innerWidth), y: keep(at.y, EDGE_Y, window.innerHeight) });
      if (s.say) announce(s.say);
    };
    window.addEventListener('pointerdown', press, true);
    window.addEventListener('keydown', key, true);
    window.addEventListener(EVENT, down);
    return () => {
      window.removeEventListener('pointerdown', press, true);
      window.removeEventListener('keydown', key, true);
      window.removeEventListener(EVENT, down);
    };
  }, [announce]);
  useEffect(() => {
    if (!now) return undefined;
    const t = window.setTimeout(() => setNow(null), STAMP_MS);
    return () => window.clearTimeout(t);
  }, [now]);
  return now && <span key={now.n} className="pnx-stamp" aria-hidden="true" style={{ left: now.x, top: now.y }}>{now.word}</span>;
}
