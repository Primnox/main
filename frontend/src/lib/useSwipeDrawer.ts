import { useEffect, type RefObject } from 'react';
import { prefersReducedMotion } from './motionPrefs';

/* The sidebar on a phone, by thumb: a swipe to the right opens it, and it follows the
 * thumb back out. Never from something that itself scrolls sideways (a wide table, the
 * tabs), nor from the screen's own edge, where a swipe belongs to the phone ("back"). */
const EDGE = 24;
const OPEN_AT = 64;

/** Whether a sideways drag that began on `el` belongs to something scrolling under it. */
export function scrollsSideways(el: Element | null, stop: Element | null): boolean {
  for (let n: Element | null = el; n && n !== stop; n = n.parentElement) {
    if (n.matches('input, textarea, [contenteditable="true"], [role="slider"], iframe, canvas')) return true;
    if (n.scrollWidth > n.clientWidth + 1 && /auto|scroll/.test(getComputedStyle(n).overflowX)) return true;
  }
  return false;
}

export function useSwipeDrawer({ enabled, open, drawer, setOpen }: {
  enabled: boolean; open: boolean; drawer: RefObject<HTMLElement>; setOpen: (open: boolean) => void;
}) {
  useEffect(() => {
    if (!enabled) return undefined;
    let from: { x: number; y: number; at: number; way: 'x' | null } | null = null;
    const start = (e: TouchEvent) => {
      from = null;
      if (e.touches.length !== 1) return;
      const t = e.touches[0];
      const target = e.target as Element;
      if (t.clientX < EDGE || t.clientX > window.innerWidth - EDGE) return;
      // A dialog, menu or the artifact on top keeps its own touches.
      if (!open && document.querySelector('[role="dialog"][aria-modal="true"], [role="alertdialog"], .fui-MenuPopover')) return;
      // So does a panel lying over the chat (an artifact, a file, the context panel).
      if (target.closest('[data-no-swipe]')) return;
      if (scrollsSideways(target, null) || window.getSelection()?.toString()) return;
      from = { x: t.clientX, y: t.clientY, at: Date.now(), way: null };
    };
    const move = (e: TouchEvent) => {
      if (!from) return;
      const dx = e.touches[0].clientX - from.x;
      const dy = e.touches[0].clientY - from.y;
      if (!from.way) {
        if (Math.abs(dx) < 10 && Math.abs(dy) < 10) return;
        if (Math.abs(dy) > Math.abs(dx) * 0.8 || dx > 0 === open) {
          from = null; // scrolling the page, or the way that does nothing
          return;
        }
        from.way = 'x';
      }
      if (open && drawer.current) drawer.current.style.translate = `${Math.min(0, dx)}px 0`;
    };
    const end = (e: TouchEvent) => {
      const was = from;
      from = null;
      if (!was?.way) return;
      const dx = e.changedTouches[0].clientX - was.x;
      if (!open) {
        if (dx > OPEN_AT) setOpen(true);
        return;
      }
      const el = drawer.current;
      if (!el) return;
      const flicked = dx < -30 && Date.now() - was.at < 250;
      const away = flicked || dx < -el.offsetWidth * 0.35;
      const at = `${Math.min(0, dx)}px 0`;
      el.style.removeProperty('translate');
      if (prefersReducedMotion() || !el.animate) {
        if (away) setOpen(false);
        return;
      }
      const run = el.animate([{ translate: at }, { translate: away ? '-110% 0' : '0 0' }], { duration: 200, easing: 'cubic-bezier(0.23, 1, 0.32, 1)', fill: away ? 'forwards' : 'none' });
      if (away) run.finished.then(() => setOpen(false), () => setOpen(false));
    };
    const cancel = () => {
      from = null;
      drawer.current?.style.removeProperty('translate');
    };
    document.addEventListener('touchstart', start, { passive: true });
    document.addEventListener('touchmove', move, { passive: true });
    document.addEventListener('touchend', end);
    document.addEventListener('touchcancel', cancel);
    return () => {
      document.removeEventListener('touchstart', start);
      document.removeEventListener('touchmove', move);
      document.removeEventListener('touchend', end);
      document.removeEventListener('touchcancel', cancel);
    };
  }, [enabled, open, drawer, setOpen]);
}
