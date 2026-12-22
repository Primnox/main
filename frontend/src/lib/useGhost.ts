import { useEffect, useState } from 'react';
import { prefersReducedMotion } from './motionPrefs';

const LETTER_MS = 14;

/** `ghost`, written a few letters at a time, where `rest` usually stands. Gone at once when it goes:
 *  the pointer has moved on. */
export function useGhost(ghost: string | null | undefined, rest: string | undefined): string | undefined {
  const [shown, setShown] = useState<{ of: string; n: number } | null>(null);
  useEffect(() => {
    if (!ghost || prefersReducedMotion()) {
      setShown(null);
      return undefined;
    }
    const from = performance.now();
    let frame = 0;
    const write = (now: number) => {
      const n = Math.max(1, Math.min(ghost.length, Math.floor((now - from) / LETTER_MS)));
      setShown((s) => (s?.of === ghost && s.n === n ? s : { of: ghost, n }));
      if (n < ghost.length) frame = requestAnimationFrame(write);
    };
    frame = requestAnimationFrame(write);
    return () => cancelAnimationFrame(frame);
  }, [ghost]);
  if (!ghost) return rest;
  if (shown?.of === ghost) return ghost.slice(0, shown.n);
  return prefersReducedMotion() ? ghost : rest;
}
