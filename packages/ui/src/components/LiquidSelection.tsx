import { useLayoutEffect, useRef } from 'react';

type Box = { top: number; left: number; width: number; height: number };
/** Where the ones with a name were, for the next one of that name: Library's bar of tabs is made anew with
 *  each tab, and its bead started again every time instead of coming across. */
const kept = new Map<string, Box>();
const same = (a: Box | null, b: Box) => !!a && (['top', 'left', 'width', 'height'] as const).every((k) => Math.abs(a[k] - b[k]) < 0.5);

/* N1, the liquid selection: one blob under the selected item that, when the
 * selection moves, first stretches over both the old and the new item and
 * then settles on the new one with a spring — a drop pulled across.
 *
 * It measures the element matching `selector` inside its own parent, so it
 * works for any list without the list knowing about it, down a list or along
 * a row. Styles live in the app's fluid-surfaces.css (.pnx-liquid). `watch` is
 * whatever changes when the selection does; a resize re-measures without
 * animating. */
export function LiquidSelection({ selector, watch, keep }: { selector: string; watch: unknown; keep?: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const last = useRef<Box | null>((keep && kept.get(keep)) || null);

  useLayoutEffect(() => {
    const blob = ref.current;
    const host = blob?.parentElement;
    if (!blob || !host) return;

    const chosen = host.querySelector<HTMLElement>(selector);
    const measure = (): Box | null => {
      const el = host.querySelector<HTMLElement>(selector);
      if (!el) return null;
      const h = host.getBoundingClientRect();
      const r = el.getBoundingClientRect();
      return { top: r.top - h.top + host.scrollTop, left: r.left - h.left + host.scrollLeft, width: r.width, height: r.height };
    };
    const place = (m: Box) => {
      blob.style.top = `${m.top}px`;
      blob.style.left = `${m.left}px`;
      blob.style.width = `${m.width}px`;
      blob.style.height = `${m.height}px`;
    };
    const rests = (m: Box) => {
      last.current = m;
      if (keep) kept.set(keep, m);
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
      if (!blob.style.width) {
        // Made anew: it is where the last one was before it moves.
        blob.style.transition = 'none';
        place(from);
        blob.dataset.on = 'true';
        void blob.offsetWidth;
        blob.style.transition = '';
      }
      const top = Math.min(from.top, to.top);
      const left = Math.min(from.left, to.left);
      blob.dataset.phase = 'stretch';
      blob.dataset.on = 'true';
      place({ top, left, width: Math.max(from.left + from.width, to.left + to.width) - left, height: Math.max(from.top + from.height, to.top + to.height) - top });
      timer = window.setTimeout(() => {
        blob.dataset.phase = '';
        place(to);
      }, 170);
    }
    rests(to);

    const onResize = () => {
      const m = measure();
      if (m && !same(last.current, m)) {
        window.clearTimeout(timer);
        blob.dataset.phase = 'stretch';
        place(m);
        rests(m);
      }
    };
    window.addEventListener('resize', onResize);
    // Its words can change size without the window doing so: the app's own letters arrive a moment after the first.
    const sized = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(onResize);
    if (chosen) sized?.observe(chosen);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener('resize', onResize);
      sized?.disconnect();
    };
  }, [selector, watch, keep]);

  return <span ref={ref} className="pnx-liquid" aria-hidden="true" data-on="false" />;
}
