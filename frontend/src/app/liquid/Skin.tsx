/* What a card or a tile is made of when it isn't flat: poured out by the drop, or a slab of liquid. A picture behind
 * the words, which are the same words. */
import { useLayoutEffect, useRef, type CSSProperties } from 'react';
import { getPalette, usePalette, useThemeMode } from '@primnox/ui';
import { prefersReducedMotion } from '../../lib/motionPrefs';
import { useAppStyle } from '../appStyle';
import type { Palette } from '../cardColours';
import { lightness } from '../cardColours';
import { above, canPour, liquid, POUR, SIDE, type Skin } from './engine';
import { useGround } from './ground';

type Made = {
  way: 'poured' | 'liquid';
  colour: string;
  /** What its rim catches; white unless it is given. */
  light?: string;
  side: number; top: number; drop: number; wobble: number;
  seed: number;
  pour?: boolean;
  /** A tile is pressed to go somewhere: it stirs when it is pointed at. */
  stirs?: boolean;
  style: CSSProperties;
};

function Slab({ way, colour, light = '#FFFFFF', side, top, drop, wobble, seed, pour = false, stirs = false, style }: Made) {
  const ref = useRef<HTMLCanvasElement>(null);
  const day = useThemeMode().effectiveMode === 'light';
  const { palette } = usePalette();
  const brand = getPalette(palette).main;
  const ground = useGround();
  // When it began, and not whether it has: set up twice at the start (React does, to check), or given another colour
  // half way, it carries on. As a yes or no, no card was ever poured in development.
  const born = useRef<number | null>(null);
  useLayoutEffect(() => {
    const to = ref.current;
    const card = to?.parentElement;
    if (!to || !card) return undefined;
    if (!canPour()) {
      // It had a picture, if the driver went while it was there: nothing of it is left behind the flat one.
      to.width = 0;
      card.dataset.plain = 'true';
      return () => { delete card.dataset.plain; };
    }
    card.dataset.way = way;
    // Inside a tile, all round one that stands clear.
    const inset = drop ? 0 : side * 2;
    const size = () => ({ w: Math.round(card.offsetWidth - inset), h: Math.round(card.offsetHeight - inset) });
    const skin = (): Skin => ({ ...size(), side, top, drop, wobble, card: colour, light, brand, lit: way === 'liquid', day });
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
    // The last one: out of sight and back within a frame or two is told as two at once, and going by the first left the
    // tile blank.
    const seen = new IntersectionObserver((told) => {
      const here = told[told.length - 1].isIntersecting;
      if (here === near) return;
      near = here;
      if (near) it.resize(skin());
      else { it.rest(); settled(); }
    }, { rootMargin: '900px' });
    seen.observe(card);
    const touched = (e: PointerEvent) => {
      if (way !== 'liquid' || prefersReducedMotion() || (e.type === 'pointerenter' && e.pointerType !== 'mouse')) return;
      // A button on a card is what is pressed, and not the card. A tile is a button itself.
      const button = (e.target as Element).closest('button');
      if (button && button !== card) return;
      const box = card.getBoundingClientRect();
      it.touch(e.clientX - box.left - inset / 2, e.clientY - box.top - inset / 2);
    };
    const on = stirs ? 'pointerenter' : 'pointerdown';
    card.addEventListener(on, touched);
    return () => {
      it.stop();
      sized.disconnect();
      seen.disconnect();
      card.removeEventListener(on, touched);
      settled();
      delete card.dataset.way;
    };
  }, [way, colour, light, day, brand, drop, side, top, wobble, seed, stirs, ground]); // eslint-disable-line react-hooks/exhaustive-deps -- `pour` is only asked once
  return <canvas ref={ref} className="pnx-card-skin" aria-hidden="true" style={style} />;
}

/** A card in a reply: the slab is the card, and the drop that pours it stands over it. */
export function LiquidSkin({ way, colours, small, seed, pour }: { way: 'poured' | 'liquid'; colours: Palette; small: boolean; seed: number; pour: boolean }) {
  const drop = small ? 20 : 34;
  return (
    <Slab
      way={way}
      colour={colours.card}
      // On a deep colour its own accent, where white looked like fog.
      light={lightness(colours.card) < 0.12 && colours.accent !== colours.ink ? colours.accent : undefined}
      side={SIDE}
      top={above(drop)}
      drop={drop}
      wobble={1.7}
      seed={seed}
      pour={pour}
      style={{ left: -SIDE, top: -above(drop), width: `calc(100% + ${SIDE * 2}px)`, height: `calc(100% + ${above(drop) + SIDE}px)` }}
    />
  );
}

/* A tile keeps its place, so its uneven edge is inside it. */
const EDGE = 4;
/** The same for a tile, a heading or a question, as the first thing in it: whatever is one colour in the app. Nothing at
 *  all when things are flat, or in a computer that can't draw it. Its parent says `data-way` while it is there. */
export function TileSkin({ colour, seed = 1, stirs = false }: { colour: string; seed?: number; stirs?: boolean }) {
  const way = useAppStyle();
  if (way === 'flat') return null;
  return <Slab way={way} colour={colour} side={EDGE} top={EDGE} drop={0} wobble={way === 'poured' ? 3.2 : 1.8} seed={seed} stirs={stirs} style={{ inset: 0, width: '100%', height: '100%' }} />;
}
/** So that two tiles side by side aren't uneven in the same way. */
export const seedOf = (words: string) => 1 + ([...words].reduce((n, c) => (n * 31 + c.charCodeAt(0)) % 997, 7) % 41) / 3;
