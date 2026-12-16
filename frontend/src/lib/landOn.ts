import { scrollBehavior } from './motionPrefs';

/* Scroll `box` until `el` sits `gap` below its top, and stay with it.
 *
 * Messages far off screen are not laid out until they are near it (content-visibility),
 * so their heights are guesses, and the place aimed for moves as the ones passed on the
 * way are drawn: going to the second of five long messages stopped at the first. So
 * when the scroll comes to rest it looks again, and goes the rest of the way. A wheel,
 * touch or key in between is the person taking over. */
const TRIES = 5;

export function landOn(box: HTMLElement, el: HTMLElement, gap: number): void {
  let left = TRIES;
  let timer = 0;
  const off = () => el.getBoundingClientRect().top - box.getBoundingClientRect().top - gap;
  const stop = () => {
    window.clearTimeout(timer);
    box.removeEventListener('scrollend', look);
    for (const e of ['wheel', 'touchstart', 'pointerdown', 'keydown']) window.removeEventListener(e, stop, true);
  };
  const go = () => {
    left--;
    box.scrollTo({ top: box.scrollTop + off(), behavior: scrollBehavior() });
    window.clearTimeout(timer);
    // For browsers without `scrollend`, and for a scroll that had nowhere to go.
    timer = window.setTimeout(look, 900);
  };
  function look() {
    const d = off();
    const atEnd = d > 0 && box.scrollHeight - box.scrollTop - box.clientHeight < 2;
    const atTop = d < 0 && box.scrollTop < 1;
    if (!el.isConnected || !left || Math.abs(d) <= 3 || atEnd || atTop) return stop();
    go();
  }
  box.addEventListener('scrollend', look);
  go();
  // After this press has finished: it is what asked to go.
  window.setTimeout(() => {
    for (const e of ['wheel', 'touchstart', 'pointerdown', 'keydown']) window.addEventListener(e, stop, { capture: true, once: true });
    if (!left || Math.abs(off()) <= 3) look();
  }, 0);
}
