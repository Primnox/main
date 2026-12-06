import { useEffect, useRef, useState, type RefObject } from 'react';

/* Moving through a long transcript by what's in it (tracker 1.19):
 *
 *   Alt+↑ / Alt+↓              your previous / next message
 *   Alt+Shift+↑ / Alt+Shift+↓  previous / next tool step
 *   Alt+E                      the latest error, then the one before it
 *
 * "Previous" and "next" are counted from what is on screen, not from the last
 * jump, so scrolling by hand and then jumping does what it looks like it will.
 * Marked elements carry data-jump="prompt" | "tool" | "error". The element
 * landed on gets a brief lilac ring (styles/motion.css, pnx-landed).
 */

export type JumpKind = 'prompt' | 'tool' | 'error';
export const JUMP_SAY: Record<JumpKind, { at: string; earlier: string; later: string; none: string }> = {
  prompt: { at: 'Your message', earlier: 'No earlier message from you.', later: 'No later message from you.', none: 'No messages from you yet.' },
  tool: { at: 'Tool step', earlier: 'No earlier tool step.', later: 'No later tool step.', none: 'No tool steps in this conversation.' },
  error: { at: 'Error', earlier: 'No earlier error.', later: 'No later error.', none: 'No errors in this conversation.' },
};

/** Which key this is, or null when it isn't a jump (or belongs to typing). */
export function jumpFor(e: {
  key: string; code?: string; altKey: boolean; ctrlKey: boolean; metaKey: boolean; shiftKey: boolean; target: EventTarget | null;
}): { kind: JumpKind; dir: -1 | 1 } | null {
  if (!e.altKey || e.ctrlKey || e.metaKey) return null;
  const t = e.target as HTMLElement | null;
  /* In a box with text in it, Alt+arrows belong to the text (word and
     paragraph moves on macOS). An empty composer is fair game. */
  if (t && (t.isContentEditable || ((t.tagName === 'TEXTAREA' || t.tagName === 'INPUT') && (t as HTMLInputElement).value))) return null;
  if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
    return { kind: e.shiftKey ? 'tool' : 'prompt', dir: e.key === 'ArrowUp' ? -1 : 1 };
  }
  // e.code, because Alt+E types "´" on macOS and e.key says so.
  if (!e.shiftKey && (e.code === 'KeyE' || e.key.toLowerCase() === 'e')) return { kind: 'error', dir: -1 };
  return null;
}

/** Where a landed element sits below the top of the transcript. */
export const GAP = 12;

/** Index in `tops` (element tops relative to the scroller's visible top) to go
 *  to, or -1. A small slack keeps an element already at the top (where a jump
 *  leaves it, GAP down) from being picked again. */
export function pickJump(tops: number[], dir: -1 | 1, slack = 8): number {
  const at = tops.map((t) => t - GAP);
  if (dir < 0) {
    for (let i = at.length - 1; i >= 0; i--) if (at[i] < -slack) return i;
    return -1;
  }
  for (let i = 0; i < at.length; i++) if (at[i] > slack) return i;
  return -1;
}

/** pickJump, plus the two cases it gets wrong on its own:
 *  - presses while the last jump is still scrolling step on from where it
 *    landed, not from wherever the scroll happens to be;
 *  - at the end of the transcript, Alt+↑ goes to the latest one on screen,
 *    rather than past everything visible. */
export function chooseJump(o: {
  tops: number[]; dir: -1 | 1; viewHeight: number; atEnd: boolean; lastIndex: number | null; slack?: number;
}): number {
  const slack = o.slack ?? 8;
  if (o.lastIndex != null && o.lastIndex >= 0 && o.lastIndex < o.tops.length) {
    const i = o.lastIndex + o.dir;
    return i >= 0 && i < o.tops.length ? i : -1;
  }
  if (o.atEnd && o.dir < 0) {
    let c = -1;
    for (let i = 0; i < o.tops.length; i++) if (o.tops[i] < o.viewHeight - 24) c = i;
    if (c >= 0 && o.tops[c] - GAP > slack) return c;
  }
  return pickJump(o.tops, o.dir, slack);
}

/* How long after a jump a press counts on from it: about a smooth scroll. */
const SETTLE_MS = 700;

const reduced = () => typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

export function useTranscriptJumps(scroller: RefObject<HTMLElement>, enabled = true) {
  /* What the last jump did, said on screen for a moment and to screen
     readers; n changes every time, so the same words twice still show. */
  const [said, setSaidState] = useState<{ text: string; n: number } | null>(null);
  const clear = useRef<number | undefined>(undefined);
  const last = useRef<{ kind: JumpKind; el: HTMLElement; at: number; rest: number } | null>(null);
  const setSaid = (text: string) => {
    window.clearTimeout(clear.current);
    setSaidState((o) => ({ text, n: (o?.n ?? 0) + 1 }));
    clear.current = window.setTimeout(() => setSaidState(null), 1800);
  };
  useEffect(() => () => window.clearTimeout(clear.current), []);
  useEffect(() => {
    if (!enabled) return;
    const onKey = (e: KeyboardEvent) => {
      const box = scroller.current;
      // Hidden views (another tab, a closed pane) keep their DOM; skip them.
      if (!box || !box.getClientRects().length || e.defaultPrevented) return;
      // A dialog on top owns the keys.
      if (document.querySelector('[role="dialog"][aria-modal="true"], [role="alertdialog"]')) return;
      const want = jumpFor(e);
      if (!want) return;
      const marks = [...box.querySelectorAll<HTMLElement>(`[data-jump="${want.kind}"]`)].filter((el) => el.getClientRects().length);
      e.preventDefault();
      const say = JUMP_SAY[want.kind];
      if (!marks.length) {
        setSaid(say.none);
        return;
      }
      const top = box.getBoundingClientRect().top;
      const prev = last.current;
      /* Counting on from the last landing: while its scroll is still running,
         or for as long as nobody has scrolled away from where it left off. */
      const still = prev && (Date.now() - prev.at < SETTLE_MS || Math.abs(box.scrollTop - prev.rest) <= 2);
      const recent = prev && prev.kind === want.kind && still ? marks.indexOf(prev.el) : -1;
      const i = chooseJump({
        tops: marks.map((m) => m.getBoundingClientRect().top - top),
        dir: want.dir,
        viewHeight: box.clientHeight,
        atEnd: box.scrollHeight - box.scrollTop - box.clientHeight < 4,
        lastIndex: recent >= 0 ? recent : null,
      });
      if (i < 0) {
        setSaid(want.dir < 0 ? say.earlier : say.later);
        return;
      }
      const el = marks[i];
      const goal = box.scrollTop + el.getBoundingClientRect().top - top - GAP;
      box.scrollTo({ top: goal, behavior: reduced() ? 'auto' : 'smooth' });
      // Where the scroll will come to rest: the last ones can't reach the top.
      const rest = Math.max(0, Math.min(goal, box.scrollHeight - box.clientHeight));
      last.current = { kind: want.kind, el, at: Date.now(), rest };
      el.classList.remove('pnx-landed');
      void el.offsetWidth; // restart the ring on a second landing
      el.classList.add('pnx-landed');
      window.setTimeout(() => el.classList.remove('pnx-landed'), 1300);
      setSaid(`${say.at} ${i + 1} of ${marks.length}.`);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [scroller, enabled]);
  return said;
}
