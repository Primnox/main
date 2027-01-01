/* Something long that opens folded to its first lines: what you pasted into a chat, a brief in Code.
 *
 * Its words all stay in the page, so copying and a screen reader have them. Ctrl+F found them too and then showed
 * nothing: the chat went to the place, and the place was cut off. So whoever is about to go to some words says so
 * (reveal), and the fold they are in opens first. */
import { useEffect, useLayoutEffect, useRef, useState, type RefObject } from 'react';

const REVEAL = 'primnox:reveal';

/** Opens whatever `node` is folded away in, before this returns, so that its place can be measured. */
export function reveal(node: Node | null | undefined): void {
  const el = node instanceof Element ? node : node?.parentElement;
  el?.dispatchEvent(new Event(REVEAL, { bubbles: true }));
}

/** `limit` is the height it folds to, in pixels. What is only a little longer isn't folded: two lines aren't worth a button. */
export function useFold(box: RefObject<HTMLElement>, words: string, limit: (el: HTMLElement) => number): { folds: boolean; folded: boolean; toggle: () => void } {
  const [folds, setFolds] = useState(false);
  const [open, setOpen] = useState(false);
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return undefined;
    const measure = () => setFolds(el.scrollHeight > limit(el) * 1.2);
    measure();
    // A window made wider can have room for all of it.
    if (typeof ResizeObserver === 'undefined') return undefined;
    const seen = new ResizeObserver(measure);
    seen.observe(el);
    return () => seen.disconnect();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `limit` is written where it is used, a new function each time
  }, [words]);
  const folded = folds && !open;
  const shut = useRef(folded);
  useLayoutEffect(() => {
    shut.current = folded;
    box.current?.style.removeProperty('max-height');
  }, [box, folded]);
  useEffect(() => {
    const el = box.current;
    /* By hand first: search asks from an effect, where React draws nothing until it is over, and measures right after. */
    const show = () => {
      if (!shut.current || !el) return;
      el.style.maxHeight = 'none';
      setOpen(true);
    };
    el?.addEventListener(REVEAL, show);
    return () => el?.removeEventListener(REVEAL, show);
  }, [box]);
  return { folds, folded, toggle: () => setOpen((o) => !o) };
}
