import { IS_WEB } from '../../lib/platform';
import { prefersReducedMotion } from '../../lib/motionPrefs';
import type { Mood } from './faceMood';
import { readFaceSound } from './facePref';

/* Runs the strip. There is one of it, on one canvas, however many places can show it: the
 * place that matters most has it, and the canvas moves there. So it is the same creature on
 * Home and beside a reply, and the page never holds more than one 3D context.
 *
 * It costs nothing unseen: no drawing while the window is hidden, the place is scrolled away
 * or nothing shows it, and the 3D code (600 KB) is fetched only when first wanted. */

/** Where the model runs: here; in the cloud with personal details masked on the way; in the cloud. */
export type Where = 'local' | 'masked' | 'cloud' | null;

type Strip = {
  resize(w: number, h: number, dpr: number, zoom?: number): void;
  colours(main: number[], light: number[], deep: number[], ink: boolean): void;
  setMood(m: Mood): void;
  settle(): void;
  frame(dt: number): void;
  look(x: number, y: number): void;
  poke(strength?: number): void;
  rate(v: number): void;
  time(d: number): void;
  marks(ds: number[]): void;
  where(w: Where): void;
  flash(): void;
  sound(on: boolean): void;
  dispose(): void;
};

export type Place = { el: HTMLElement; mood: Mood; zoom: number; rank: number };
export type FaceState = 'idle' | 'loading' | 'ready' | 'failed';

/** "#8e95e1" or "rgb(1 2 3)" as [r, g, b] from 0 to 1. */
export function rgbOf(colour: string, fallback: number[]): number[] {
  const c = colour.trim();
  const hex = /^#([0-9a-f]{6})$/i.exec(c) ?? /^#([0-9a-f]{3})$/i.exec(c);
  if (hex) {
    const h = hex[1].length === 3 ? [...hex[1]].map((x) => x + x).join('') : hex[1];
    return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) / 255);
  }
  const n = /^rgba?\(/.test(c) ? c.match(/[\d.]+/g) : null;
  return n && n.length >= 3 ? n.slice(0, 3).map((x) => Number(x) / 255) : fallback;
}

const places: Place[] = [];
const listeners = new Set<() => void>();
let state: FaceState = 'idle';
let strip: Strip | null = null;
let canvas: HTMLCanvasElement | null = null;
let at: Place | null = null;
let seen = true;
let raf = 0;
// The web version has no model of its own; the desktop says (PrivacyBadge).
let where: Where = IS_WEB ? 'cloud' : null;
let last = 0;
let resting = 0;
/* Frames that came late. A device that can't keep up draws fewer pixels, then every other
 * frame, and in the end gets the drop back rather than a slow app. */
let late = 0;
let counted = 0;
let quality = 0;
let odd = false;

export const faceState = () => state;
export const onFace = (l: () => void) => {
  listeners.add(l);
  return () => void listeners.delete(l);
};
const say = (s: FaceState) => {
  state = s;
  listeners.forEach((l) => l());
};

function paint() {
  if (!strip) return;
  const css = getComputedStyle(document.documentElement);
  const of = (name: string, fallback: number[]) => rgbOf(css.getPropertyValue(name), fallback);
  strip.colours(
    of('--pnx-main', [0.545, 0.576, 0.878]),
    of('--pnx-light', [0.753, 0.753, 0.988]),
    of('--pnx-deep', [0.36, 0.37, 0.57]),
    document.documentElement.dataset.pnxMode === 'light',
  );
  still();
}

function fit() {
  if (!strip || !at || !canvas) return;
  const w = at.el.clientWidth;
  const h = at.el.clientHeight;
  if (!w || !h) return;
  strip.resize(w, h, quality ? 1 : window.devicePixelRatio, at.zoom);
  still();
}

/** One picture instead of a film, for people who asked for less motion. */
function still() {
  if (!strip || !prefersReducedMotion()) return;
  strip.settle();
  strip.frame(0);
}

function tick(now: number) {
  raf = 0;
  if (!strip || !at) return;
  const gap = last ? now - last : 16;
  last = now;
  odd = !odd;
  try {
    if (quality < 2 || odd) strip.frame(Math.min(0.05, (quality < 2 ? gap : gap * 2) / 1000));
  } catch (e) {
    // Never a face frozen mid-movement.
    console.error('[primnox] the strip stopped drawing; using the drop', e);
    return giveUp();
  }
  if (gap < 250) {
    counted++;
    if (gap > 40) late++;
    if (counted >= 90) {
      if (late > 54) {
        quality++;
        if (quality > 2) return giveUp();
        fit();
      }
      counted = late = 0;
    }
  }
  run();
}

function run() {
  const go = !!strip && !!at && seen && !document.hidden && !prefersReducedMotion();
  if (go && !raf) raf = requestAnimationFrame(tick);
  if (!go) {
    cancelAnimationFrame(raf);
    raf = 0;
    last = 0;
  }
}

const inView =
  typeof IntersectionObserver === 'undefined'
    ? null
    : new IntersectionObserver((es) => {
        for (const e of es) if (e.target === at?.el) seen = e.isIntersecting;
        run();
      });
const sized = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(() => fit());

/** Puts the canvas where it matters most. It flies there from where it was, if that was just now. */
function settle() {
  const best = places.reduce<Place | null>((a, p) => (!a || p.rank >= a.rank ? p : a), null);
  window.clearTimeout(resting);
  if (!best) {
    if (at) {
      inView?.unobserve(at.el);
      sized?.unobserve(at.el);
    }
    at = null;
    run();
    // Nothing has shown it for a while: give the graphics memory back.
    resting = window.setTimeout(() => !places.length && drop('idle'), 60_000);
    return;
  }
  if (!strip || !canvas) return void load();
  if (best !== at) {
    const from = lastBox && performance.now() - lastBox.t < 700 ? lastBox.box : null;
    if (at) {
      inView?.unobserve(at.el);
      sized?.unobserve(at.el);
    }
    at = best;
    seen = true;
    best.el.appendChild(canvas);
    inView?.observe(best.el);
    sized?.observe(best.el);
    fit();
    strip.setMood(best.mood);
    still();
    if (from && !prefersReducedMotion()) fly(canvas, from);
  } else {
    strip.setMood(best.mood);
    still();
  }
  run();
}

/* Where it last was, kept for the moment between leaving one place and arriving at the next. */
let lastBox: { box: DOMRect; t: number } | null = null;
const remember = () => {
  const box = canvas?.isConnected ? canvas.getBoundingClientRect() : null;
  if (box?.width) lastBox = { box, t: performance.now() };
};

function fly(el: HTMLElement, from: DOMRect) {
  const to = el.getBoundingClientRect();
  if (!to.width || !el.animate) return;
  const dx = from.left + from.width / 2 - (to.left + to.width / 2);
  const dy = from.top + from.height / 2 - (to.top + to.height / 2);
  const s = from.height / to.height;
  if (Math.abs(dx) < 4 && Math.abs(dy) < 4 && Math.abs(s - 1) < 0.1) return;
  el.animate([{ transform: `translate(${dx}px, ${dy}px) scale(${s})` }, { transform: 'none' }], { duration: 620, easing: 'cubic-bezier(0.2, 0.8, 0.2, 1)' });
}

function drop(to: FaceState) {
  cancelAnimationFrame(raf);
  raf = 0;
  canvas?.remove();
  try {
    strip?.dispose();
  } catch {
    /* the context is already gone */
  }
  strip = null;
  canvas = null;
  at = null;
  say(to);
}
const giveUp = () => drop('failed');

let losses = 0;
async function load() {
  if (state !== 'idle') return;
  say('loading');
  try {
    const { makeStrip } = await import('./strip');
    const c = document.createElement('canvas');
    c.className = 'pnx-strip-canvas';
    c.setAttribute('aria-hidden', 'true');
    c.addEventListener('webglcontextlost', (e) => {
      e.preventDefault();
      // The graphics driver restarted, or too many pages wanted it. Once more, then the drop.
      drop(++losses > 2 ? 'failed' : 'idle');
      window.setTimeout(settle, 500);
    });
    strip = makeStrip(c) as Strip;
    canvas = c;
  } catch (e) {
    console.info('[primnox] the strip can’t be drawn here; using the drop', e);
    strip = null;
    say('failed');
    return;
  }
  paint();
  strip.where(where);
  strip.sound(readFaceSound());
  say('ready');
  settle();
}

if (typeof document !== 'undefined') {
  document.addEventListener('visibilitychange', run);
  // The accent, the theme and "less motion" are all written on <html>.
  new MutationObserver(() => {
    paint();
    run();
  }).observe(document.documentElement, { attributes: true, attributeFilter: ['style', 'data-pnx-mode', 'data-pnx-motion'] });
}

/** Shows the strip in `place` while nothing more important wants it. */
export function showFace(place: Place): { mood(m: Mood): void; leave(): void } {
  places.push(place);
  settle();
  return {
    mood(m) {
      if (place.mood === m) return;
      place.mood = m;
      if (at === place) {
        strip?.setMood(m);
        still();
      }
    },
    leave() {
      if (at === place) remember();
      places.splice(places.indexOf(place), 1);
      settle();
    },
  };
}

export const face = {
  look: (x: number, y: number) => strip?.look(x, y),
  poke: (strength?: number) => strip?.poke(strength),
  rate: (v: number) => strip?.rate(v),
  time: (d: number) => strip?.time(d),
  sound: (on: boolean) => strip?.sound(on),
  where(w: Where) {
    where = w;
    strip?.where(w);
    still();
  },
  marks: (ds: number[]) => strip?.marks(ds),
};
