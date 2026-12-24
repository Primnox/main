/* The thread down the side of a list (thread.ts), as the first thing in whatever holds the list. It finds its beads in
 * the page: anything in there that says `data-bead` and a number has one drawn where it is, as large as it is. So the
 * stylesheet says where beads are and how big, on a phone and with larger words too, and nothing is worked out twice.
 *
 * Only the part that is on the screen is drawn, and a little more: two hundred things are one canvas as tall as the
 * window, moved along as the list is scrolled. It is drawn again only when something changes, or while a drop runs. */
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { useThemeMode } from '@primnox/ui';
import { prefersReducedMotion } from '../../lib/motionPrefs';
import { Painted, useDressed, type Paint } from '../liquid/Painted';
import { drawThread, liquidOf, type Bead, type Hung, type Run } from './thread';

const MORE = 320;
const scrollerOf = (of: Element): Element | null => {
  for (let e = of.parentElement; e; e = e.parentElement) if (/auto|scroll/.test(getComputedStyle(e).overflowY)) return e;
  return null;
};

export function Rail({ beads, runs, moving, poolTop }: {
  beads: readonly Bead[];
  runs: { current: readonly Run[] };
  moving: boolean;
  /** Where the pool's surface is in the window, where there is one: the thread goes on into it. */
  poolTop?: () => number | null;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const way = useDressed();
  const day = useThemeMode().effectiveMode === 'light';
  const hung = useRef<Hung[]>([]);
  const ends = useRef(0);
  const [drawn, setDrawn] = useState(0);
  const [part, setPart] = useState({ top: 0, h: 0 });
  const latest = useRef({ beads, moving, poolTop });
  latest.current = { beads, moving, poolTop };

  const measure = useCallback(() => {
    const box = ref.current?.parentElement;
    if (!box) return;
    const at = box.getBoundingClientRect();
    const states = new Map(latest.current.beads.map((b) => [b.id, b.state]));
    hung.current = [...box.querySelectorAll<HTMLElement>('[data-bead]')].map((e) => {
      const r = e.getBoundingClientRect();
      const id = Number(e.dataset.bead);
      return { id, state: states.get(id) ?? 'open', y: r.top - at.top + r.height / 2, r: r.width / 2 };
    });
    ends.current = latest.current.poolTop ? at.height - 30 : hung.current[hung.current.length - 1]?.y ?? 0;
  }, []);

  useLayoutEffect(() => {
    measure();
    setDrawn((n) => n + 1);
  }, [beads, measure]);

  useEffect(() => {
    const box = ref.current?.parentElement;
    if (!box) return undefined;
    const scroller = scrollerOf(box);
    const slide = () => {
      const at = box.getBoundingClientRect();
      const seen = scroller?.getBoundingClientRect() ?? { top: 0, bottom: window.innerHeight };
      const [from, to] = [Math.max(0, seen.top - at.top), Math.min(at.height, seen.bottom - at.top)];
      setPart((was) => {
        const has = was.h > 0 && was.top <= from && was.top + was.h >= to && was.top + was.h <= at.height + 1;
        if (has || to <= from) return was;
        const top = Math.max(0, Math.floor(from - MORE));
        const h = Math.ceil(Math.min(at.height, to + MORE)) - top;
        return was.top === top && was.h === h ? was : { top, h };
      });
    };
    const sized = new ResizeObserver(() => {
      measure();
      slide();
      // While a drop runs every picture is a new one anyway.
      if (!latest.current.moving) setDrawn((n) => n + 1);
    });
    sized.observe(box);
    slide();
    const on = scroller ?? window;
    on.addEventListener('scroll', slide, { passive: true });
    return () => {
      sized.disconnect();
      on.removeEventListener('scroll', slide);
    };
  }, [measure]);

  const paint = useCallback<Paint>((pen, w, h) => {
    const box = ref.current?.parentElement;
    if (!box) return;
    const surface = latest.current.poolTop?.() ?? null;
    if (latest.current.moving) measure();
    drawThread(pen, {
      x: w / 2, top: part.top, h, hung: hung.current, end: ends.current, runs: runs.current, now: performance.now(), still: prefersReducedMotion(),
      pool: surface === null ? null : surface - box.getBoundingClientRect().top,
    }, { colour: liquidOf(day), shade: way === 'poured' });
  }, [drawn, part, day, way, measure, runs]); // eslint-disable-line react-hooks/exhaustive-deps -- `drawn` asks for another picture

  return (
    <div ref={ref} className="pnx-hang-rail" aria-hidden="true" style={{ top: part.top, height: part.h }}>
      <Painted paint={paint} live={moving} depth={7} />
    </div>
  );
}
