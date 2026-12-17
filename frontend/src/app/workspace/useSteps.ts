/* Undo for a file kept as one value: every step is the whole of it as it was, which costs little
 * because steps share all they didn't change. */
import { useCallback, useRef, useState } from 'react';

export function useSteps<T>(first: T, changed: () => void) {
  const [now, setNow] = useState(first);
  const past = useRef<T[]>([]);
  const future = useRef<T[]>([]);
  const ref = useRef(first);
  const last = useRef({ tag: '', at: 0 });
  const put = (v: T) => { ref.current = v; setNow(v); };
  /** A step. Steps with the same `tag`, close together, are one: words typed, a colour dragged.
   *  A tag that starts with # is one drag, however long it is held still. */
  const set = useCallback((to: (was: T) => T, tag = '') => {
    const was = ref.current;
    const v = to(was);
    if (v === was) return;
    const t = Date.now();
    if (!tag || tag !== last.current.tag || (tag[0] !== '#' && t - last.current.at > 1200)) {
      past.current.push(was);
      if (past.current.length > 300) past.current.shift();
    }
    last.current = { tag, at: t };
    future.current = [];
    put(v);
    changed();
  }, [changed]);
  const go = (from: T[], to: T[]) => {
    const v = from.pop();
    if (v === undefined) return;
    to.push(ref.current);
    last.current = { tag: '', at: 0 };
    put(v);
    changed();
  };
  return {
    now, ref, set,
    undo: () => go(past.current, future.current),
    redo: () => go(future.current, past.current),
    canUndo: past.current.length > 0,
    canRedo: future.current.length > 0,
    /** Start over from what came from somewhere else. */
    reset: (v: T) => { past.current = []; future.current = []; put(v); },
  };
}
