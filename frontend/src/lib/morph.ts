import { useRef } from 'react';
import { flushSync } from 'react-dom';
import { byShortcut } from './inputKind';
import { prefersReducedMotion } from './motionPrefs';

/* One thing turning into another: a card in the transcript grows into the
 * panel it opens (styles/motion.css, "Morph"). The browser's View
 * Transitions draw it: `from` is named before the change, the element
 * matching `to` after it, and the browser animates one into the other.
 *
 * Where the browser has no View Transitions, or the person asked for less
 * motion, the change just happens. */
const NAME = 'pnx-morph';

type VT = { ready: Promise<void>; finished: Promise<void> };

/* A phone's keyboard or a turn of the screen calls the animation off, and the browser says
 * so as a failure nobody caught. The change itself is made either way. */
const calledOff = () => undefined;
type Doc = Document & { startViewTransition?: (update: () => void) => VT };

/* Safari's engine crashes, and takes the whole page with it, when a diagram is drawn into a panel
 * while a card is growing into it (WebKit, Playwright 1.66, every time; 2026-12-17). There the
 * panel slides in by itself (.pnx-panel-in). Every browser on an iPhone is Safari underneath. */
const isSafari = () => /AppleWebKit/.test(navigator.userAgent) && !/Chrome|Chromium|Edg\/|Android/.test(navigator.userAgent);

export function morph(from: HTMLElement | null, to: string, update: () => void): void {
  const doc = document as Doc;
  if (!doc.startViewTransition || !from || prefersReducedMotion() || isSafari()) {
    update();
    return;
  }
  from.style.setProperty('view-transition-name', NAME);
  const target = () => document.querySelector<HTMLElement>(to);
  try {
    const t = doc.startViewTransition(() => {
      // Two elements may not share the name at once: the card gives it up
      // as the panel takes it.
      from.style.removeProperty('view-transition-name');
      flushSync(update);
      target()?.style.setProperty('view-transition-name', NAME);
    });
    t.ready.catch(calledOff);
    t.finished.catch(calledOff).then(() => target()?.style.removeProperty('view-transition-name'));
  } catch {
    from.style.removeProperty('view-transition-name');
    update();
  }
}

/** Things trading places: each goes from where it is to where it will be, and grows or shrinks to
 *  fit on the way. The first is the one in hand, and passes over the others. */
export function tradePlaces(els: (HTMLElement | null | undefined)[], update: () => void): void {
  const doc = document as Doc;
  const moving = els.filter((el): el is HTMLElement => !!el);
  if (!doc.startViewTransition || !moving.length || prefersReducedMotion() || isSafari()) {
    update();
    return;
  }
  const root = document.documentElement;
  const name = (on: boolean) => moving.forEach((el, i) => (on ? el.style.setProperty('view-transition-name', `pnx-trade-${i}`) : el.style.removeProperty('view-transition-name')));
  name(true);
  root.dataset.pnxTrade = '';
  const end = () => {
    name(false);
    delete root.dataset.pnxTrade;
  };
  try {
    const t = doc.startViewTransition(() => flushSync(update));
    t.ready.catch(calledOff);
    t.finished.then(end, end);
  } catch {
    end();
    update();
  }
}

let gliding = 0;

/** The screen's own way in (.pnx-page), or nothing while the window glides: the glide
 *  brings the new screen in itself, and an animation begun inside one waits for it to
 *  end, so the screen stayed black until then (700 ms, measured 2026-12-16). Decided
 *  once per screen; adding the class later would play it late. */
export function usePageIn(key: string): string {
  const was = useRef<{ key: string; cls: string } | null>(null);
  if (was.current?.key !== key) was.current = { key, cls: gliding ? '' : 'pnx-page' };
  return was.current.cls;
}

let waiting: (() => void) | null = null;

/** Make the change a glide is still holding, now. The browser takes its picture of the old screen
 *  first, so a glide's change lands a frame or more after it was asked for; anything done straight
 *  away in that gap was then undone by it. Ctrl+Shift+O just after Primnox Web opened on the
 *  Library went to a new chat and back to the Library (about 1 try in 100, 2026-12-22). */
export function settleGlide(): void {
  waiting?.();
}

/* The whole window going from one layout to another: the sidebar folding, a
 * screen opening, a panel closing. The sidebar and the page beside it keep their
 * places in the picture and stretch to the new size (motion.css, "Glide");
 * changing the width itself would re-wrap every line of a long chat on each frame. */
export function glide(update: () => void, kind: 'screen' | 'fold' = 'screen'): void {
  const doc = document as Doc;
  settleGlide();
  // A shortcut goes straight there: someone flicking between screens with Alt+1 and Alt+2 was
  // waiting 300 ms for each.
  if (!doc.startViewTransition || prefersReducedMotion() || byShortcut() || document.visibilityState === 'hidden') {
    update();
    return;
  }
  const root = document.documentElement;
  // Counted: a second glide starts before the first one's `finished` is told.
  gliding++;
  root.dataset.pnxGlide = kind;
  let done = false;
  const now = () => {
    waiting = null;
    done = true;
    update();
  };
  const run = () => {
    if (waiting === now) waiting = null; // not a newer glide's
    if (done) return;
    done = true;
    flushSync(update);
  };
  waiting = now;
  const end = () => {
    if (--gliding === 0) delete root.dataset.pnxGlide;
  };
  try {
    const t = doc.startViewTransition(run);
    t.ready.catch(calledOff);
    t.finished.then(end, end);
  } catch {
    end();
    run();
  }
}

/** Something that moved without leaving the page (the message box, from the middle
 *  of home to the foot of the chat) travels there from where it was. */
export function travel(el: HTMLElement | null | undefined, from: DOMRect | null, ms = 420): void {
  if (!el?.animate || !from || prefersReducedMotion()) return;
  const to = el.getBoundingClientRect();
  const dx = from.left + from.width / 2 - (to.left + to.width / 2);
  const dy = from.top + from.height / 2 - (to.top + to.height / 2);
  if (!from.height || !to.height || (Math.abs(dx) < 2 && Math.abs(dy) < 2)) return;
  // A long way to go: on the usual curve it was nearly there in the first few frames, which
  // looked like a jump. This one starts at once too, but is seen crossing (--pnx-ease-travel).
  el.animate([{ translate: `${dx}px ${dy}px` }, { translate: '0 0' }], { duration: ms, easing: 'cubic-bezier(0.32, 0.72, 0, 1)' });
}

/** One thing becoming the head of the screen it opens, when that screen has to be fetched first.
 *  The picture of the old screen holds until `to` is there, or briefly: never longer than
 *  OPEN_WAIT_MS, since nothing on the page answers meanwhile. */
const OPEN_WAIT_MS = 450;
export const openInto = (from: HTMLElement | null, to: string, update: () => Promise<unknown>): Promise<unknown> =>
  become(from, to, update, 'pnxOpen', '');

/** The way back: a chat you leave for Home becomes its tile on the desk again. One that isn't on
 *  the desk (an old chat) just leaves, and nothing waits for it. A shortcut goes straight there. */
export function foldInto(from: HTMLElement | null, key: string, update: () => Promise<unknown>): Promise<unknown> {
  const box = from?.getBoundingClientRect();
  // Scrolled away, there is nothing on screen to come from.
  const seen = !!box && box.bottom > 48 && box.top < window.innerHeight;
  if (!seen || byShortcut()) return update();
  return become(from, `.pnx-tile[data-thing="${CSS.escape(key)}"]`, update, 'pnxFold', key, '.pnx-board[data-ready]');
}

/** `settled`: once this is on the page, what isn't there isn't coming. */
function become(from: HTMLElement | null, to: string, update: () => Promise<unknown>, mark: 'pnxOpen' | 'pnxFold', value: string, settled?: string): Promise<unknown> {
  const doc = document as unknown as { startViewTransition?: (update: () => Promise<void>) => VT };
  if (!doc.startViewTransition || !from || prefersReducedMotion() || isSafari()) return update();
  from.style.setProperty('view-transition-name', NAME);
  document.documentElement.dataset[mark] = value;
  gliding++;
  let opened: Promise<unknown> = Promise.resolve();
  const end = () => {
    gliding--;
    delete document.documentElement.dataset[mark];
    from.style.removeProperty('view-transition-name');
    document.querySelector<HTMLElement>(to)?.style.removeProperty('view-transition-name');
  };
  const t = doc.startViewTransition(async () => {
    opened = update();
    opened.catch(calledOff);
    from.style.removeProperty('view-transition-name');
    const until = Date.now() + OPEN_WAIT_MS;
    // Frames do not run while the picture holds, so this counts time instead.
    while (!document.querySelector(to) && !(settled && document.querySelector(settled)) && Date.now() < until) await new Promise((r) => window.setTimeout(r, 16));
    document.querySelector<HTMLElement>(to)?.style.setProperty('view-transition-name', NAME);
  });
  t.ready.catch(calledOff);
  t.finished.then(end, end);
  return opened;
}
