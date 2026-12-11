import { useEffect, useState } from 'react';

const QUERY = '(prefers-reduced-motion: reduce)';

/* The system setting, or the one in Settings > Appearance (app/displayPrefs.ts). */
export const prefersReducedMotion = (): boolean =>
  typeof window !== 'undefined' &&
  (!!window.matchMedia?.(QUERY).matches || document.documentElement.dataset.pnxMotion === 'reduced');

/** For scrolling from script: CSS cannot turn off a `behavior: 'smooth'` passed in JavaScript. */
export const scrollBehavior = (): ScrollBehavior => (prefersReducedMotion() ? 'auto' : 'smooth');

export function useReducedMotion(): boolean {
  const [reduced, setReduced] = useState(prefersReducedMotion);
  useEffect(() => {
    const media = window.matchMedia?.(QUERY);
    if (!media) return;
    const sync = () => setReduced(media.matches);
    sync();
    media.addEventListener?.('change', sync);
    return () => media.removeEventListener?.('change', sync);
  }, []);
  return reduced;
}
