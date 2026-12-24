/* What a card is made of when it isn't a flat tile: poured out by the drop, or a slab of liquid. A picture behind the
 * words, which are the same words. */
import { useEffect, useRef } from 'react';
import { getPalette, usePalette, useThemeMode } from '@primnox/ui';
import { prefersReducedMotion } from '../../lib/motionPrefs';
import type { Palette } from '../cardColours';
import { lightness } from '../cardColours';
import { above, canPour, liquid, POUR, SIDE, type Skin } from './engine';

export function LiquidSkin({ way, colours, small, seed, pour }: { way: 'poured' | 'liquid'; colours: Palette; small: boolean; seed: number; pour: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const day = useThemeMode().effectiveMode === 'light';
  const { palette } = usePalette();
  const brand = getPalette(palette).main;
  // When it began, and not whether it has: set up twice at the start (React does, to check), or given another colour
  // half way, it carries on. As a yes or no, no card was ever poured in development.
  const born = useRef<number | null>(null);
  const drop = small ? 20 : 34;
  useEffect(() => {
    const to = ref.current;
    const card = to?.parentElement;
    if (!to || !card) return undefined;
    if (!canPour()) {
      card.dataset.plain = 'true';
      return undefined;
    }
    const size = () => ({ w: Math.round(card.offsetWidth), h: Math.round(card.offsetHeight) });
    // What its rim catches: white on a light colour, its own accent on a deep one, where white looked like fog.
    const skin = (): Skin => ({ ...size(), drop, card: colours.card, light: lightness(colours.card) < 0.12 && colours.accent !== colours.ink ? colours.accent : '#FFFFFF', brand, lit: way === 'liquid', day });
    if (pour) born.current ??= performance.now();
    const arrives = born.current !== null && performance.now() - born.current < POUR && !prefersReducedMotion();
    const settled = () => { delete card.dataset.pouring; card.style.removeProperty('--pour'); };
    if (arrives) card.dataset.pouring = 'true';
    const it = liquid(to, skin(), seed, arrives ? born.current : null, (poured) => {
      if (poured === null) settled();
      else card.style.setProperty('--pour', poured.toFixed(3));
    });
    let was = size();
    const sized = new ResizeObserver(() => {
      const now = size();
      if (now.w === was.w && now.h === was.h) return;
      was = now;
      if (to.width) it.resize(skin());
    });
    sized.observe(card);
    let near = true;
    const seen = new IntersectionObserver(([e]) => {
      if (e.isIntersecting === near) return;
      near = e.isIntersecting;
      if (near) it.resize(skin());
      else { it.rest(); settled(); }
    }, { rootMargin: '900px' });
    seen.observe(card);
    const touched = (e: PointerEvent) => {
      if (prefersReducedMotion() || (e.target as Element).closest('button')) return;
      const box = card.getBoundingClientRect();
      it.touch(e.clientX - box.left, e.clientY - box.top);
    };
    card.addEventListener('pointerdown', touched);
    return () => { it.stop(); sized.disconnect(); seen.disconnect(); card.removeEventListener('pointerdown', touched); settled(); };
  }, [way, colours.card, colours.accent, colours.ink, day, brand, drop, seed]); // eslint-disable-line react-hooks/exhaustive-deps -- `pour` is only asked once
  return <canvas ref={ref} className="pnx-card-skin" aria-hidden="true" style={{ left: -SIDE, top: -above(drop), width: `calc(100% + ${SIDE * 2}px)`, height: `calc(100% + ${above(drop) + SIDE}px)` }} />;
}
