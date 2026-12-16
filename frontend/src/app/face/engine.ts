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
  grown(v: number): void;
  flash(): void;
  sound(on: boolean): void;
  bySoftware(): boolean;
  plain(): void;
  dispose(): void;
};

/** `dark`: this place is dark whatever the theme is (the sign-in film). */
export type Place = { el: HTMLElement; mood: Mood; zoom: number; rank: number; dark?: boolean };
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
let grown = 0.2;
// The web version has no model of its own; the desktop says (PrivacyBadge).
let where: Where = IS_WEB ? 'cloud' : null;
let last = 0;
let resting = 0;
/* Frames that came late. A device that can't keep up draws fewer pixels, then fewer frames,
 * then a still picture for a while: a busy minute is not a reason to lose the face for good,
 * and the face is never a reason for a slow app. */
let late = 0;
let counted = 0;
let quality = 0;
let floor = 0;
let nap = 0;
const NAP_MS = 20_000;
let drawn = 0;
/** Milliseconds between drawings. Standing by beside a reply is slow enough to need half. */
const every = () => [at?.mood === 'idle' || at?.mood === 'night' ? 33 : 0, 0, 33][quality] + (quality && at?.mood === 'idle' ? 40 : 0);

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
    document.documentElement.dataset.pnxMode === 'light' && !at?.dark,
  );
  still();
}

let size = '';
function fit() {
  if (!strip || !at || !canvas) return;
  const w = at.el.clientWidth;
  const h = at.el.clientHeight;
  if (!w || !h) return;
  const dpr = quality ? 1 : Math.max(1.5, window.devicePixelRatio);
  // Making its pictures again costs more than drawing in them: only for a new size.
  const want = `${w} ${h} ${dpr} ${at.zoom}`;
  if (want === size) return;
  size = want;
  strip.resize(w, h, dpr, at.zoom);
  still();
}

/** One picture instead of a film: for people who asked for less motion, or while it rests. */
function still() {
  if (!strip || !at || !(prefersReducedMotion() || quality > 2)) return;
  try {
    strip.settle();
    strip.frame(0);
  } catch (e) {
    broke(e);
  }
}

function broke(e: unknown) {
  // Never a face frozen mid-movement.
  console.error('[primnox] the strip stopped drawing; using the drop', e);
  drop('failed');
}

function slower() {
  quality++;
  fit();
  if (quality <= 2) return;
  still();
  nap = window.setTimeout(() => {
    quality = Math.max(1, floor);
    fit();
    run();
  }, NAP_MS);
}

function tick(now: number) {
  raf = 0;
  if (!strip || !at) return;
  const gap = last ? now - last : 16;
  last = now;
  // A hair early counts, or a 60 Hz screen would miss every other turn.
  if (now - drawn >= every() - 4) {
    const dt = Math.min(0.1, drawn ? (now - drawn) / 1000 : 0.016);
    drawn = now;
    try {
      strip.frame(dt);
    } catch (e) {
      return broke(e);
    }
  }
  if (gap < 250) {
    counted++;
    if (gap > 40) late++;
    if (counted >= 90) {
      if (late > 45) slower();
      counted = late = 0;
    }
  }
  run();
}

function run() {
  const go = !!strip && !!at && seen && quality < 3 && !document.hidden && !prefersReducedMotion();
  if (go && !raf) raf = requestAnimationFrame(tick);
  if (!go) {
    cancelAnimationFrame(raf);
    raf = 0;
    last = 0;
    drawn = 0;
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
    paint();
    strip.setMood(moment ?? best.mood);
    still();
    if (from && !prefersReducedMotion()) fly(canvas, from);
  } else {
    strip.setMood(moment ?? best.mood);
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
  window.clearTimeout(nap);
  const old = strip;
  canvas?.remove();
  strip = null;
  canvas = null;
  at = null;
  size = '';
  try {
    old?.dispose();
  } catch {
    /* the context is already gone */
  }
  say(to);
}

let losses = 0;
async function load() {
  if (state !== 'idle') return;
  say('loading');
  try {
    const { makeStrip } = await import('./strip');
    // Its first drawing holds the page up (200 ms without a graphics card), so it waits
    // for the app to have finished opening.
    await new Promise<void>((go) => (window.requestIdleCallback ? window.requestIdleCallback(() => go(), { timeout: 1500 }) : window.setTimeout(go, 300)));
    const c = document.createElement('canvas');
    c.className = 'pnx-strip-canvas';
    c.setAttribute('aria-hidden', 'true');
    c.addEventListener('webglcontextlost', (e) => {
      e.preventDefault();
      if (canvas !== c) return; // let go of on purpose
      // The graphics driver restarted, or too many pages wanted it. Once more, then the drop.
      drop(++losses > 2 ? 'failed' : 'idle');
      window.setTimeout(settle, 500);
    });
    strip = makeStrip(c) as Strip;
    canvas = c;
    quality = floor = strip.bySoftware() ? 2 : 0;
    if (floor) strip.plain();
  } catch (e) {
    console.info('[primnox] the strip can’t be drawn here; using the drop', e);
    strip = null;
    say('failed');
    return;
  }
  paint();
  strip.where(where);
  strip.grown(grown);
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
      if (at === place && !moment) {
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

/* Something that happened, shown over whatever it was doing, and then it goes on. */
let moment: Mood | null = null;
let passing = 0;
export function happened(m: Mood, ms = 2600) {
  window.clearTimeout(passing);
  moment = m;
  strip?.setMood(m);
  still();
  passing = window.setTimeout(() => {
    moment = null;
    if (strip && at) strip.setMood(at.mood);
    still();
  }, ms);
}

/** How much the two of you have behind you, as strands: one on the first day, all of them
 *  after about a hundred chats. */
export const strandsFor = (chats: number) => Math.min(1, 0.2 + 0.8 * (Math.log10(1 + Math.max(0, chats)) / 2));

export const face = {
  grown(chats: number) {
    grown = strandsFor(chats);
    strip?.grown(grown);
    still();
  },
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
