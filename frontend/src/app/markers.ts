/* Drawing the marks (lib/marks.ts) in a chat. Like find, with the browser's own highlights, which
 * colour a passage without touching the page: a finished reply is never drawn again for it. */
import { useEffect, type RefObject } from 'react';
import type { MarginNote } from '../lib/crs';
import { prefersReducedMotion } from '../lib/motionPrefs';
import { marksOf, rangeOfPlace, useMarks, wordsAt } from '../lib/marks';

type Registry = { set: (name: string, h: unknown) => void; delete: (name: string) => void };
const NAME = 'pnx-marker';
/** Words with a note beside them: a line under them, in pencil. */
const NOTED = 'pnx-noted';
const registry = (): Registry | null => {
  const r = typeof CSS !== 'undefined' ? (CSS as unknown as { highlights?: Registry }).highlights : undefined;
  return r && typeof (window as unknown as { Highlight?: unknown }).Highlight === 'function' ? r : null;
};
/** Where the browser can't draw them there is no way to make one. */
export const canMark = (): boolean => !!registry();

const replyOf = (turn: Element) => turn.querySelector('[data-reply]');

/** The chat on the page, while there is one (useMarkers). */
let here: { chatId: string; box: RefObject<HTMLElement> } | null = null;
/** What is marked in a chat, in the order it is read: it goes along with the next message, for the model to know what "explain
 *  what I marked" is about (backend chat/marked.py). Read off the page, because a mark is a place and has no words. */
export function markedNow(chatId: string): string[] {
  const box = here?.chatId === chatId ? here.box.current : null;
  if (!box) return [];
  return [...box.querySelectorAll<HTMLElement>('[data-turn]')].flatMap((turn) => {
    const marks = marksOf(turn.dataset.turn ?? '');
    const reply = marks.length ? replyOf(turn) : null;
    return reply ? marks.flatMap((m) => wordsAt(reply, m) ?? []) : [];
  });
}

/** `shown`: the chat's messages are on the page (Home has none). */
export function useMarkers(scroller: RefObject<HTMLElement>, chatId: string | null, shown: boolean, colour: string | undefined, notes: readonly MarginNote[] = []): void {
  const all = useMarks();
  useEffect(() => {
    if (!chatId || !shown) return undefined;
    const mine = { chatId, box: scroller };
    here = mine;
    return () => {
      if (here === mine) here = null;
    };
  }, [scroller, chatId, shown]);
  useEffect(() => {
    const root = document.documentElement;
    if (colour) root.style.setProperty('--pnx-marker-given', colour);
    return () => void root.style.removeProperty('--pnx-marker-given');
  }, [colour]);
  useEffect(() => {
    const box = scroller.current;
    const to = registry();
    if (!box || !to) return undefined;
    let timer = 0;
    const draw = () => {
      const ranges: Range[] = [];
      const noted: Range[] = [];
      for (const turn of box.querySelectorAll<HTMLElement>('[data-turn]')) {
        const marks = marksOf(turn.dataset.turn ?? '');
        const beside = notes.filter((n) => n.turn_id === turn.dataset.turn);
        const reply = marks.length || beside.length ? replyOf(turn) : null;
        if (!reply) continue;
        for (const m of marks) ranges.push(...[rangeOfPlace(reply, m)].filter((r): r is Range => !!r));
        for (const n of beside) noted.push(...[rangeOfPlace(reply, n)].filter((r): r is Range => !!r));
      }
      for (const [name, all] of [[NAME, ranges], [NOTED, noted]] as const) {
        if (!all.length) {
          to.delete(name);
          continue;
        }
        const h = new (window as unknown as { Highlight: new (...r: Range[]) => { priority: number } }).Highlight(...all);
        h.priority = -1; // what you are looking for shows over what you marked
        to.set(name, h);
      }
    };
    draw();
    // Older messages coming in, a diagram that has just been drawn: looked at again once it is quiet.
    const watch = new MutationObserver(() => {
      window.clearTimeout(timer);
      timer = window.setTimeout(draw, 250);
    });
    if (Object.keys(all).length || notes.length) watch.observe(box, { childList: true, subtree: true, characterData: true });
    return () => {
      window.clearTimeout(timer);
      watch.disconnect();
      to.delete(NAME);
      to.delete(NOTED);
    };
  }, [scroller, chatId, shown, all, notes]);
}

const LINE_MS = 230;
/** The marker going over the words, a line at a time; `done` when it has. The highlight itself can't
 *  be animated, so this is laid over it and taken away. */
export function drawOver(range: Range, done: () => void): void {
  const lines: { left: number; right: number; top: number; bottom: number }[] = [];
  for (const r of prefersReducedMotion() || !range.getClientRects ? [] : range.getClientRects()) {
    if (r.width < 1) continue;
    const last = lines[lines.length - 1];
    if (last && Math.abs(last.top - r.top) < 6) {
      last.left = Math.min(last.left, r.left);
      last.right = Math.max(last.right, r.right);
      last.bottom = Math.max(last.bottom, r.bottom);
    } else lines.push({ left: r.left, right: r.right, top: r.top, bottom: r.bottom });
  }
  if (!lines.length || lines.length > 12) {
    done();
    return;
  }
  const over = document.createElement('div');
  over.setAttribute('aria-hidden', 'true');
  const each = Math.min(LINE_MS, 700 / lines.length);
  lines.forEach((l, i) => {
    const s = document.createElement('i');
    s.className = 'pnx-marker-stroke';
    s.style.cssText = `left:${l.left}px;top:${l.top}px;width:${l.right - l.left}px;height:${l.bottom - l.top}px;animation-duration:${each}ms;animation-delay:${i * each}ms`;
    over.append(s);
  });
  document.body.append(over);
  window.setTimeout(() => {
    done();
    over.remove();
  }, lines.length * each + 30);
}
