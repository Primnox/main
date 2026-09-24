import { useEffect, useLayoutEffect, useState, type RefObject } from 'react';

/* How wide an element actually is, kept current as it resizes.
 *
 * A media query answers how wide the WINDOW is, which is the wrong question
 * for anything beside the 296px rail or a 300px context panel: at a 1190px
 * window the home screen had 894px, and decoration sized for 1180px ran into
 * the greeting. Starts at Infinity so the first paint is the full layout, and
 * an environment that measures 0 (jsdom) never shrinks it. */
export function useElementWidth(ref: RefObject<HTMLElement>): number {
  const [width, setWidth] = useState(Number.POSITIVE_INFINITY);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const measure = () => {
      const w = el.getBoundingClientRect().width;
      if (w > 0) setWidth(w);
    };
    measure();
    if (typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, [ref]);
  return width;
}

export function useWindowWidth(): number {
  const [width, setWidth] = useState(() => (typeof window === 'undefined' ? 1440 : window.innerWidth));
  useEffect(() => {
    const onResize = () => setWidth(window.innerWidth);
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  }, []);
  return width;
}
