import { flushSync } from 'react-dom';

/* One thing turning into another: a card in the transcript grows into the
 * panel it opens (styles/motion.css, "Morph"). The browser's View
 * Transitions draw it: `from` is named before the change, the element
 * matching `to` after it, and the browser animates one into the other.
 *
 * Where the browser has no View Transitions, or the person asked for less
 * motion, the change just happens. */
const NAME = 'pnx-morph';

type VT = { finished: Promise<void> };
type Doc = Document & { startViewTransition?: (update: () => void) => VT };

export function morph(from: HTMLElement | null, to: string, update: () => void): void {
  const doc = document as Doc;
  if (!doc.startViewTransition || !from || matchMedia('(prefers-reduced-motion: reduce)').matches) {
    update();
    return;
  }
  from.style.setProperty('view-transition-name', NAME);
  const target = () => document.querySelector<HTMLElement>(to);
  try {
    const t = doc.startViewTransition(() => {
      // Two elements may not share the name at once: the card gives it up
      // as the panel takes it.
      from.style.removeProperty('view-transition-name');
      flushSync(update);
      target()?.style.setProperty('view-transition-name', NAME);
    });
    t.finished.finally(() => target()?.style.removeProperty('view-transition-name'));
  } catch {
    from.style.removeProperty('view-transition-name');
    update();
  }
}
