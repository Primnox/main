import { useEffect, type RefObject } from 'react';
import { prefersReducedMotion } from '../lib/motionPrefs';

/* The drop on Home notices you: it leans a little towards the pointer, dips as you type,
 * and gives when pressed. Small, eased, never past where it is going (DESIGN.md: nothing
 * overshoots). Only transforms, on the wrapper, so its own breathing carries on inside. */
const LEAN = 9;

/** How far the drop leans for a pointer this far away. */
export function leanFor(dx: number, dy: number): { x: number; y: number } {
  const far = Math.hypot(dx, dy);
  if (!far) return { x: 0, y: 0 };
  const pull = LEAN * (1 - Math.exp(-far / 260));
  return { x: (dx / far) * pull, y: (dy / far) * pull };
}

export function useLivelyDrop(root: RefObject<HTMLElement>, drop: RefObject<HTMLElement>, on: boolean) {
  useEffect(() => {
    const area = root.current;
    const el = drop.current;
    if (!on || !area || !el || prefersReducedMotion()) return undefined;
    let frame = 0;
    let at = { x: 0, y: 0 };
    const lean = (x: number, y: number) => {
      at = { x, y };
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        el.style.translate = `${at.x.toFixed(1)}px ${at.y.toFixed(1)}px`;
      });
    };
    const move = (e: PointerEvent) => {
      if (e.pointerType === 'touch') return;
      const r = area.getBoundingClientRect();
      // From where it rests, not where it has leaned to, or it would chase itself.
      const l = leanFor(e.clientX - (r.left + r.width / 2), e.clientY - (r.top + el.offsetTop + el.offsetHeight / 2));
      lean(l.x, l.y);
    };
    const rest = () => lean(0, 0);
    const dip = (depth: number, ms: number) =>
      el.animate?.([{ scale: '1 1' }, { scale: `${1 + depth} ${1 - depth}`, offset: 0.35 }, { scale: '1 1' }], { duration: ms, easing: 'ease-in-out' });
    let typed = 0;
    const type = () => {
      const now = performance.now();
      if (now - typed < 160) return;
      typed = now;
      dip(0.035, 260);
    };
    const press = () => dip(0.16, 520);
    area.addEventListener('pointermove', move, { passive: true });
    area.addEventListener('pointerleave', rest);
    area.addEventListener('input', type);
    el.addEventListener('pointerdown', press);
    return () => {
      cancelAnimationFrame(frame);
      area.removeEventListener('pointermove', move);
      area.removeEventListener('pointerleave', rest);
      area.removeEventListener('input', type);
      el.removeEventListener('pointerdown', press);
    };
  }, [root, drop, on]);
}
