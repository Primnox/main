/* A drawing that takes the app's style: painted flat on a canvas, and in Liquid made glossy (engine.ts polish()). For
 * what isn't a tile: a wave, circles that join, a shelf. Only the picture: words, buttons and anything a person can
 * press or have read out are HTML over it.
 *
 *   <Painted paint={(pen, w, h, t) => {…}} />          drawn once, and again when it changes size or `paint` is another
 *   <Painted paint={…} live />                         drawn all the time it is on screen; `t` is in seconds
 *
 * `paint` must be kept (useCallback): another one is another drawing. Draw in CSS pixels on a clear ground, each colour
 * flat; shapes that touch become one. Nothing is drawn where the style is flat: ask useDressed() for whether it is. */
import { useEffect, useRef, type CSSProperties } from 'react';
import { useThemeMode } from '@primnox/ui';
import { prefersReducedMotion } from '../../lib/motionPrefs';
import { useAppStyle } from '../appStyle';
import { canPour, polish } from './engine';
import { useGround } from './ground';

export type Paint = (pen: CanvasRenderingContext2D, w: number, h: number, t: number) => void;

/** Whether the app is in Poured or Liquid, and this computer can draw it. Flat screens keep their own layout. */
export function useDressed(): 'poured' | 'liquid' | null {
  const style = useAppStyle();
  useGround();
  return style !== 'flat' && canPour() ? style : null;
}

const FRAME = 1000 / 40;
/** A still of something live, for whoever wants less motion: the same moment each time. */
const STILL = 2.4;

export function Painted({ paint, live = false, depth = 16, className, style }: { paint: Paint; live?: boolean; /** How far in from its edge a shape goes on rising, in pixels. */ depth?: number; className?: string; style?: CSSProperties }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const way = useDressed();
  const ground = useGround();
  const day = useThemeMode().effectiveMode === 'light';
  useEffect(() => {
    const to = ref.current;
    if (!to || !way) return undefined;
    const flat = way === 'liquid' ? document.createElement('canvas') : to;
    let [frame, last, late] = [0, 0, 0];
    let near = true;
    const draw = (t: number) => {
      const [w, h] = [to.clientWidth, to.clientHeight];
      if (!w || !h) return;
      const s = Math.min(live ? 1.5 : 2, window.devicePixelRatio || 1);
      const [pw, ph] = [Math.round(w * s), Math.round(h * s)];
      if (flat.width !== pw) flat.width = pw;
      if (flat.height !== ph) flat.height = ph;
      const pen = flat.getContext('2d');
      if (!pen) return;
      pen.setTransform(1, 0, 0, 1, 0, 0);
      pen.clearRect(0, 0, pw, ph);
      pen.setTransform(pw / w, 0, 0, ph / h, 0, 0);
      paint(pen, w, h, t);
      if (flat !== to && !polish(flat, to, w, h, depth, day)) {
        to.width = pw;
        to.height = ph;
        to.getContext('2d')?.drawImage(flat, 0, 0);
      }
    };
    const moves = live && !prefersReducedMotion();
    const tick = (now: number) => {
      frame = requestAnimationFrame(tick);
      if (now - last < FRAME - 2) return;
      last = now;
      const began = performance.now();
      draw(now / 1000);
      // A computer that can't keep up has a still one.
      late = performance.now() - began > 90 ? late + 1 : 0;
      if (late > 2) cancelAnimationFrame(frame);
    };
    const go = () => {
      cancelAnimationFrame(frame);
      if (!near) return;
      if (moves && late <= 2) frame = requestAnimationFrame(tick);
      else draw(STILL);
    };
    draw(moves ? performance.now() / 1000 : STILL);
    const sized = new ResizeObserver(go);
    sized.observe(to);
    const seen = new IntersectionObserver((told) => { near = told[told.length - 1].isIntersecting; go(); }, { rootMargin: '200px' });
    seen.observe(to);
    return () => {
      cancelAnimationFrame(frame);
      sized.disconnect();
      seen.disconnect();
    };
  }, [paint, live, depth, way, day, ground]);
  if (!way) return null;
  return <canvas ref={ref} aria-hidden="true" className={className} style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', pointerEvents: 'none', ...style }} />;
}
