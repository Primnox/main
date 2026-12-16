import { useId, useRef, type RefObject } from 'react';
import { mergeClasses } from '@fluentui/react-components';
import { useLivelyDrop } from './useLivelyDrop';

/* The Primnox drop: the app's presence, resting and breathing, on Home and where you sign in.
 * The same drop gathers and ripples in the loaders. It leans towards the pointer and dips as
 * you type, anywhere inside `root`. Decorative. */
export function Drop({ root, className }: { root: RefObject<HTMLElement>; className?: string }) {
  const ref = useRef<HTMLDivElement>(null);
  // useId gives ":r1:"; a colon in url(#…) is read as part of a URL scheme.
  const goo = `pnx-pdrop-goo-${useId().replace(/[^a-zA-Z0-9_-]/g, '')}`;
  useLivelyDrop(root, ref, true);
  return (
    <div ref={ref} className={mergeClasses('pnx-pdrop-wrap', className)} aria-hidden="true">
      <span className="pnx-pdrop-glow" />
      <div className="pnx-pdrop" style={{ filter: `url(#${goo})` }}>
        <i className="sat a" />
        <i className="core" />
        <i className="sat b" />
      </div>
      <svg width="0" height="0" style={{ position: 'absolute' }} focusable="false">
        <defs>
          <filter id={goo} x="-50%" y="-50%" width="200%" height="200%">
            <feGaussianBlur in="SourceGraphic" stdDeviation="7" result="b" />
            <feColorMatrix in="b" mode="matrix" values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 22 -9" result="m" />
            <feComposite in="SourceGraphic" in2="m" operator="atop" />
          </filter>
        </defs>
      </svg>
    </div>
  );
}
