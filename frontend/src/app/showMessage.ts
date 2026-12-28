import { landOn } from '../lib/landOn';
import { GAP } from './transcriptJump';

/* From a found message to the message itself: its chat is opening, or a long one is still drawing its older messages, so
 * it is waited for, brought to the top and ringed, as a jump in the transcript is (transcriptJump.ts). */

function scrollerOf(el: HTMLElement): HTMLElement | null {
  for (let at = el.parentElement; at; at = at.parentElement) {
    if (/auto|scroll/.test(getComputedStyle(at).overflowY) && at.scrollHeight > at.clientHeight) return at;
  }
  return null;
}

let asked = 0;

export function showMessage(turnId: string, role: 'user' | 'assistant', waitMs = 8000): void {
  const mine = ++asked;                       // a second one asked for meanwhile is the one that counts
  const until = Date.now() + waitMs;
  const find = () => {
    const turn = document.querySelector<HTMLElement>(`[data-turn="${CSS.escape(turnId)}"]`);
    if (!turn?.getClientRects().length) return null;
    return (role === 'assistant' && turn.querySelector<HTMLElement>('[data-reply]')) || turn;
  };
  const land = (el: HTMLElement) => {
    const box = scrollerOf(el);
    if (box) landOn(box, el, GAP);
  };
  const go = () => {
    if (mine !== asked) return;
    const el = find();
    if (!el) {
      if (Date.now() < until) window.setTimeout(go, 80);
      return;
    }
    land(el);
    el.classList.remove('pnx-landed');
    void el.offsetWidth;
    el.classList.add('pnx-landed');
    window.setTimeout(() => el.classList.remove('pnx-landed'), 1300);
    // A chat goes to its newest message once it has opened, and what is drawn above moves the rest down. Not if the
    // person has begun to read somewhere else.
    let theirs = false;
    const took = () => (theirs = true);
    for (const e of ['wheel', 'touchstart', 'pointerdown', 'keydown']) window.addEventListener(e, took, { once: true, capture: true });
    window.setTimeout(() => {
      for (const e of ['wheel', 'touchstart', 'pointerdown', 'keydown']) window.removeEventListener(e, took, true);
      const box = mine === asked && !theirs ? scrollerOf(el) : null;
      if (!box || !el.isConnected) return;
      const off = el.getBoundingClientRect().top - box.getBoundingClientRect().top;
      const end = box.scrollHeight - box.scrollTop - box.clientHeight < 4;
      if (Math.abs(off - GAP) > 40 && !(end && off > 0)) land(el);
    }, 900);
  };
  window.setTimeout(go, 0);
}
