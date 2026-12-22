/* Picking a tile up and putting it on another's place. With the mouse or a pen: on a touch screen the
 * same movement scrolls the desk, so there it is done from the tile's menu.
 *
 * Its own, not the browser's drag and drop: that one shows a faded picture of the tile and can't lean
 * it into the way it is going. Moved by `translate` straight on the element, so nothing is drawn
 * again by React while it moves. */
import { useEffect, useRef, type PointerEvent as ReactPointerEvent, type RefObject } from 'react';
import { prefersReducedMotion } from '../../lib/motionPrefs';

/** Less than this is a press with an unsteady hand. */
const LIFT_PX = 7;
const LEAN_MOST = 4;

/** Letting go of a tile isn't pressing it: the click that comes with it goes nowhere. */
function swallowClick() {
  const swallow = (c: Event) => {
    c.preventDefault();
    c.stopPropagation();
  };
  window.addEventListener('click', swallow, { capture: true, once: true });
  window.setTimeout(() => window.removeEventListener('click', swallow, true), 0);
}

export function useTileDrag(board: RefObject<HTMLElement>, onDrop: (from: number, to: number, letGo: () => void) => void) {
  const drop = useRef(onDrop);
  drop.current = onDrop;
  const cancel = useRef<(() => void) | null>(null);
  useEffect(() => () => cancel.current?.(), []);

  return (e: ReactPointerEvent) => {
    const slot = (e.target as Element).closest<HTMLElement>('.pnx-slot');
    if (e.button !== 0 || e.pointerType === 'touch' || !slot || !board.current || (e.target as Element).closest('.pnx-tile-pin')) return;
    cancel.current?.();
    const slots = [...board.current.querySelectorAll<HTMLElement>('.pnx-slot')];
    const from = slots.indexOf(slot);
    const root = document.documentElement;
    const start = { x: e.clientX, y: e.clientY };
    let lifted = false;
    let over = -1;
    let last = e.clientX;
    let lean = 0;
    let rest = 0;

    const aim = (to: number) => {
      if (to === over) return;
      if (over >= 0) delete slots[over].dataset.aimed;
      over = to;
      if (over >= 0) slots[over].dataset.aimed = '';
    };
    const letGo = () => {
      delete slot.dataset.lifted;
      slot.style.translate = '';
      slot.style.rotate = '';
      aim(-1);
    };
    const move = (m: PointerEvent) => {
      const x = m.clientX - start.x;
      const y = m.clientY - start.y;
      if (!lifted) {
        if (Math.hypot(x, y) < LIFT_PX) return;
        lifted = true;
        slot.dataset.lifted = '';
        root.dataset.pnxCarrying = '';
      }
      slot.style.translate = `${x}px ${y}px`;
      if (!prefersReducedMotion()) {
        // It leans the way it is going, and hangs straight again when it stops.
        lean = lean * 0.75 + (m.clientX - last) * 0.25;
        slot.style.rotate = `${Math.max(-LEAN_MOST, Math.min(LEAN_MOST, lean * 0.7)).toFixed(2)}deg`;
        window.clearTimeout(rest);
        rest = window.setTimeout(() => {
          lean = 0;
          slot.style.rotate = '0deg';
        }, 90);
      }
      last = m.clientX;
      aim(slots.findIndex((s, i) => {
        if (i === from) return false;
        const r = s.getBoundingClientRect();
        return m.clientX >= r.left && m.clientX <= r.right && m.clientY >= r.top && m.clientY <= r.bottom;
      }));
    };
    const end = () => {
      window.clearTimeout(rest);
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
      window.removeEventListener('pointercancel', stop);
      window.removeEventListener('keydown', key, true);
      delete root.dataset.pnxCarrying;
      cancel.current = null;
    };
    const stop = () => {
      end();
      letGo();
    };
    const up = () => {
      const to = over;
      end();
      if (!lifted) return;
      swallowClick();
      // Dropped on another, both stay as they are until they trade: the trade starts from there.
      if (to < 0) letGo();
      else drop.current(from, to, letGo);
    };
    const key = (k: KeyboardEvent) => {
      if (k.key !== 'Escape' || !lifted) return;
      k.preventDefault();
      k.stopPropagation();
      stop();
      // The button is still down, and will be let go over some tile.
      window.addEventListener('pointerup', swallowClick, { once: true });
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
    window.addEventListener('pointercancel', stop);
    window.addEventListener('keydown', key, true);
    cancel.current = stop;
  };
}
