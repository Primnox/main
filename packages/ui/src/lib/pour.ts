import { flushSync } from 'react-dom';

/** Where on the window a change was asked for. */
export type At = { x: number; y: number };

/** Where a press was: the pointer, or the middle of the button for one made from the keyboard. */
export function pressedAt(e: { clientX: number; clientY: number; detail: number; currentTarget: Element }): At {
  if (e.detail > 0) return { x: e.clientX, y: e.clientY };
  const r = e.currentTarget.getBoundingClientRect();
  return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
}

type VT = { ready: Promise<void>; finished: Promise<void> };
const POUR_MS = 700;
const calledOff = () => undefined;

/* A change of the whole app's colours spreads from where it was asked for, like a drop let into
 * water. Without a place it cross-fades. Where the webview can't, or for less motion (the system's
 * setting, or Primnox's own: frontend/src/app/displayPrefs.ts), it is simply made. */
export function pour(update: () => void, at?: At): void {
  const doc = typeof document === 'undefined' ? null : (document as Document & { startViewTransition?: (update: () => void) => VT });
  const root = doc?.documentElement;
  if (!doc?.startViewTransition || !root || root.dataset.pnxMotion === 'reduced' || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
    update();
    return;
  }
  if (at) root.dataset.pnxPour = '';
  const end = () => {
    delete root.dataset.pnxPour;
  };
  // flushSync: the picture of the new page is taken when the callback returns.
  const t = doc.startViewTransition(() => flushSync(update));
  t?.ready
    ?.then(() => {
      if (!at || typeof root.animate !== 'function') return;
      const far = Math.hypot(Math.max(at.x, window.innerWidth - at.x), Math.max(at.y, window.innerHeight - at.y));
      root.animate(
        { clipPath: [`circle(0px at ${at.x}px ${at.y}px)`, `circle(${Math.ceil(far)}px at ${at.x}px ${at.y}px)`] },
        { duration: POUR_MS, easing: 'cubic-bezier(0.77, 0, 0.175, 1)' /* --pnx-ease-inout */, pseudoElement: '::view-transition-new(root)' },
      );
    })
    .catch(calledOff);
  // Called off by a resize, the change is still made: nothing to report.
  if (t?.finished) t.finished.then(end, end);
  else end();
}
