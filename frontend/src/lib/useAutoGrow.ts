import { useLayoutEffect, type DependencyList, type RefObject } from 'react';

/* A textarea as tall as its text (Fluent's own max-height caps it).
 *
 * Measuring means letting go of the height for a moment. Two things must not
 * show: the transition must start from the old height, not from `auto`, and the
 * page around the box must not move while it is short, or the transcript above
 * gains room, clamps its scroll position and is left short of the end. */
export function useAutoGrow(ref: RefObject<HTMLTextAreaElement>, deps: DependencyList) {
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const wrap = el.parentElement;
    const previous = el.style.height;
    if (wrap && wrap.offsetHeight) wrap.style.minHeight = `${wrap.offsetHeight}px`;
    el.style.transition = 'none';
    el.style.height = 'auto';
    const next = `${el.scrollHeight}px`;
    el.style.height = previous;
    void el.offsetHeight; // settle at the old height before the transition returns
    el.style.transition = '';
    if (wrap) wrap.style.minHeight = '';
    el.style.height = next;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
}
