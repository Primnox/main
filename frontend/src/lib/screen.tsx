import { lazy, useState, type ComponentProps, type ComponentType } from 'react';

/* A screen whose code arrives on its own, after the first paint, but is usually
 * there before it is opened.
 *
 * React.lazy alone is not enough: it shows the fallback on first use even when the
 * code has already arrived, and React then holds that fallback for 500 ms. Opening
 * Library or Settings for the first time was half a second of black (measured
 * 2026-12-16). Once `preload` has finished, the screen is drawn straight away. */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export function screen<T extends ComponentType<any>>(load: () => Promise<T>) {
  type P = ComponentProps<T>;
  let ready: T | null = null;
  let asked: Promise<T> | null = null;
  const preload = () =>
    (asked ??= load().then(
      (c) => (ready = c),
      (e) => {
        // Offline for a moment: the next ask tries again.
        asked = null;
        throw e;
      },
    ));
  const Waiting = lazy(() => preload().then((c) => ({ default: c })));
  function Screen(props: P) {
    // Chosen once: swapping one for the other later would throw the screen's state away.
    const [C] = useState<ComponentType<P>>(() => (ready ?? Waiting) as ComponentType<P>);
    return <C {...props} />;
  }
  return Object.assign(Screen, { preload });
}

/** Fetch these while nothing else is going on, one after another. */
export function preloadWhenIdle(screens: { preload: () => Promise<unknown> }[]): () => void {
  let stopped = false;
  const idle = (run: () => void) => (window.requestIdleCallback ? window.requestIdleCallback(run, { timeout: 3000 }) : window.setTimeout(run, 400));
  const next = (i: number) => {
    if (stopped || i >= screens.length) return;
    idle(() => {
      if (!stopped) void screens[i].preload().catch(() => undefined).then(() => next(i + 1));
    });
  };
  next(0);
  return () => {
    stopped = true;
  };
}
