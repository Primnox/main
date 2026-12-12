const QUERY = '(prefers-reduced-motion: reduce)';

/* The system setting, or the one in Settings > Appearance (app/displayPrefs.ts). */
export const prefersReducedMotion = (): boolean =>
  typeof window !== 'undefined' &&
  (!!window.matchMedia?.(QUERY).matches || document.documentElement.dataset.pnxMotion === 'reduced');

/** For scrolling from script: CSS cannot turn off a `behavior: 'smooth'` passed in JavaScript. */
export const scrollBehavior = (): ScrollBehavior => (prefersReducedMotion() ? 'auto' : 'smooth');
