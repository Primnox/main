/* What the desk's drawings do when you point at one: a bead of the tile's own colour runs along the
 * heavy line, and one part of the drawing gives a little (a wheel turns, bars stretch, steam rises).
 * Then it rests. Take the pointer away and both go back the way they came, so nothing jumps.
 *
 * Only a tile whose chat or session is at work keeps the bead running (styles/desk.css, "Ink"). */
import { Children, cloneElement, Fragment, isValidElement, type CSSProperties, type ReactElement, type ReactNode } from 'react';

type Give = { by?: string; turn?: string; grow?: string; from?: string; after?: number };

/** Props for the part of a drawing that moves. `by` is a translate and `from` the point it turns or
 *  grows about, both in the drawing's own units; `after` is how long it waits, in ms. */
export function give({ by, turn, grow, from, after }: Give, props: { className?: string } = {}) {
  const style: Record<string, string> = {};
  if (by) style['--by'] = by;
  if (turn) style['--turn'] = turn;
  if (grow) style['--grow'] = grow;
  if (from) style.transformOrigin = from;
  if (after) style['--after'] = `${after}ms`;
  return { ...props, className: props.className ? `${props.className} pnx-give` : 'pnx-give', style: style as CSSProperties };
}

type Drawn = ReactElement<{ className?: string; style?: CSSProperties; children?: ReactNode; stroke?: string }>;
const has = (el: Drawn, name: string) => !!el.props.className?.split(' ').includes(name);

/** A drawing with a bead waiting in each of its heavy lines. */
export function inked(node: ReactNode): ReactNode {
  return Children.map(node, (child) => {
    if (!isValidElement(child)) return child;
    const el = child as Drawn;
    if (has(el, 'pnx-draw')) {
      const moves = has(el, 'pnx-give');
      // The line and its bead move as one, so what moves is the pair.
      return (
        <g className={moves ? 'pnx-give' : undefined} style={moves ? el.props.style : undefined}>
          {cloneElement(el, { className: 'pnx-draw', style: undefined })}
          {cloneElement(el, { className: 'pnx-bead', style: undefined })}
        </g>
      );
    }
    if (!el.props.children) return el;
    const inside = inked(el.props.children);
    return el.type === Fragment ? <>{inside}</> : cloneElement(el, undefined, inside);
  });
}
