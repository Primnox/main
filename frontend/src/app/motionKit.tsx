import type { ReactNode } from 'react';
import { MotionConfig, type Transition } from 'motion/react';

/* Layout and presence motion, on motion/react (Framer Motion). motion.css
 * covers what CSS can: hover, press, arrivals. This covers what it cannot:
 * an item leaving (it fades while its neighbours glide into the gap), a list
 * reordering, a card moving between columns, a panel closing.
 *
 * One spring for anything that moves position, one ease for fades, so the
 * whole app moves alike. Critically damped, quick: settles in about 250 ms
 * with no bounce, which in a work tool reads as smooth rather than playful. */
export const GLIDE: Transition = { type: 'spring', stiffness: 520, damping: 46, mass: 0.7 };
export const FADE: Transition = { duration: 0.18, ease: [0, 0, 0, 1] };

/* A row in a list: arrives, leaves, and moves with its neighbours.
 * layout="position" moves it without stretching its text. */
export const listItem = {
  layout: 'position' as const,
  initial: { opacity: 0, y: 6 },
  animate: { opacity: 1, y: 0 },
  exit: { opacity: 0, scale: 0.98, transition: { duration: 0.14 } },
  transition: GLIDE,
};

/* Content that replaces other content in place (a tab's page). */
export const swap = {
  initial: { opacity: 0, y: 4 },
  animate: { opacity: 1, y: 0 },
  transition: FADE,
};

/* reducedMotion="user": Windows' "show animations" off means none of this
 * moves; things simply appear where they end up. */
export function MotionRoot({ children }: { children: ReactNode }) {
  return (
    <MotionConfig reducedMotion="user" transition={GLIDE}>
      {children}
    </MotionConfig>
  );
}

/* Follow the end of a scroller smoothly: each frame closes part of the gap to
 * the current end, so text streaming in is followed in one glide rather than
 * a jump per word. `stop()` cancels; `running()` says whether it is moving. */
export function createFollower(el: HTMLElement, shouldFollow: () => boolean) {
  let frame: number | null = null;
  const reduce = typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
  const step = () => {
    const end = el.scrollHeight - el.clientHeight;
    const gap = end - el.scrollTop;
    if (!shouldFollow() || gap <= 1) {
      frame = null;
      if (shouldFollow() && gap > 0) el.scrollTop = end;
      return;
    }
    el.scrollTop += Math.max(1, gap * 0.24);
    frame = requestAnimationFrame(step);
  };
  return {
    follow() {
      if (reduce || typeof requestAnimationFrame === 'undefined') {
        el.scrollTop = el.scrollHeight;
        return;
      }
      if (frame === null) frame = requestAnimationFrame(step);
    },
    jump() {
      this.stop();
      el.scrollTop = el.scrollHeight;
    },
    stop() {
      if (frame !== null) cancelAnimationFrame(frame);
      frame = null;
    },
    running: () => frame !== null,
  };
}
