import { useLayoutEffect, useRef } from 'react';

/* N1, the liquid selection: one blob under the selected item that, when the
 * selection moves, first stretches over both the old and the new item and
 * then settles on the new one with a spring — a drop pulled across.
 *
 * It measures the element matching `selector` inside its own parent, so it
 * works for any list without the list knowing about it. Styles live in the
 * app's fluid-surfaces.css (.pnx-liquid). `watch` is whatever changes when the
 * selection does; a resize re-measures without animating. */
export function LiquidSelection({ selector, watch }: { selector: string; watch: unknown }) {
  const ref = useRef<HTMLSpanElement>(null);
  const last = useRef<{ top: number; height: number } | null>(null);

  useLayoutEffect(() => {
    const blob = ref.current;
    const host = blob?.parentElement;
    if (!blob || !host) return;

    const measure = () => {
      const el = host.querySelector<HTMLElement>(selector);
      if (!el) return null;
      const h = host.getBoundingClientRect();
      const r = el.getBoundingClientRect();
      return { top: r.top - h.top + host.scrollTop, left: r.left - h.left, width: r.width, height: r.height };
    };
    const place = (m: { top: number; left: number; width: number; height: number }) => {
      blob.style.top = `${m.top}px`;
      blob.style.left = `${m.left}px`;
      blob.style.width = `${m.width}px`;
      blob.style.height = `${m.height}px`;
    };

    const to = measure();
    if (!to) {
      blob.dataset.on = 'false';
      last.current = null;
      return;
    }
    const from = last.current;
    const still = !from || window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let timer: number | undefined;
    if (still || !from) {
      blob.dataset.phase = 'stretch';
      place(to);
      blob.dataset.on = 'true';
      // Next frame: back to the spring for later moves.
      timer = window.setTimeout(() => (blob.dataset.phase = ''), 30);
    } else {
      const top = Math.min(from.top, to.top);
      const bottom = Math.max(from.top + from.height, to.top + to.height);
      blob.dataset.phase = 'stretch';
      place({ ...to, top, height: bottom - top });
      timer = window.setTimeout(() => {
        blob.dataset.phase = '';
        place(to);
      }, 170);
    }
    last.current = { top: to.top, height: to.height };

    const onResize = () => {
      const m = measure();
      if (m) {
        blob.dataset.phase = 'stretch';
        place(m);
        last.current = { top: m.top, height: m.height };
      }
    };
    window.addEventListener('resize', onResize);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener('resize', onResize);
    };
  }, [selector, watch]);

  return <span ref={ref} className="pnx-liquid" aria-hidden="true" data-on="false" />;
}
