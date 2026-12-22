/* One drawing from a lesson or a review question, fitted to a card. When the
 * frame changes, what is in both glides to its new place, as in a lesson, so
 * "what happened" is seen and not only read. */
import { useEffect, useMemo, useRef } from 'react';
import { makeStyles } from '@fluentui/react-components';
import { StudyLinkLine, StudyShape } from './shapes';
import { useStudyVars } from './palette';
import { usePrefersReducedMotion } from './motion';
import type { StudyFrame, StudyObject } from './types';

export const CARD_W = 520;
/* Room kept around the drawing, and for what sticks out of a shape's box:
   a balance badge to the right, a pointer's label below. */
const FIT_PAD = 18;
const BADGE_ROOM = 30;
const LABEL_ROOM = 16;

/* How a frame sits in a `w` by `h` card: at full size when it fits, as the
   board draws it, scaled down only when a drawing outgrows the card, and
   centred so a growing drawing grows from the middle. */
export function fitFrame(objs: StudyObject[], w: number, h: number): { k: number; tx: number; ty: number } {
  if (!objs.length) return { k: 1, tx: 0, ty: 0 };
  let x0 = Infinity; let y0 = Infinity; let x1 = -Infinity; let y1 = -Infinity;
  for (const o of objs) {
    x0 = Math.min(x0, o.x);
    y0 = Math.min(y0, o.y);
    x1 = Math.max(x1, o.x + o.w + (o.badge ? BADGE_ROOM : 0));
    y1 = Math.max(y1, o.y + o.h + (o.shape === 'pointer' ? LABEL_ROOM : 0));
  }
  const bw = Math.max(x1 - x0, 1);
  const bh = Math.max(y1 - y0, 1);
  const k = Math.min(1, (w - FIT_PAD * 2) / bw, (h - FIT_PAD * 2) / bh);
  const root = objs.filter((o) => o.shape === 'tree_node').sort((a, b) => a.y - b.y)[0];
  if (root) {
    // A tree hangs from the top with its root on the card's centre line, as
    // the board draws it, so the root stays put while the tree grows; it
    // only slides sideways when a lopsided tree would leave the card.
    const centred = w / 2 - (root.x + root.w / 2) * k;
    const leftmost = FIT_PAD - x0 * k; // any further left and the left edge leaves the card
    const rightmost = w - FIT_PAD - x1 * k;
    return { k, tx: Math.min(Math.max(centred, leftmost), rightmost), ty: FIT_PAD - y0 * k };
  }
  return { k, tx: (w - bw * k) / 2 - x0 * k, ty: (h - bh * k) / 2 - y0 * k };
}

const MIN_H = 228;
const MAX_H = 340;
/* A traversal's queue or stack is drawn under the graph once it is shown. */
const ROW_BELOW = 90;

/* How tall a card's drawing has to be for this frame to be read. */
export function figureHeight(frame: StudyFrame): number {
  if (!frame.objects.length) return 0;
  const top = Math.min(...frame.objects.map((o) => o.y));
  const bottom = Math.max(...frame.objects.map((o) => o.y + o.h));
  const more = frame.objects.some((o) => o.shape === 'graph_node') ? ROW_BELOW : 0;
  return Math.min(Math.max(bottom - top + more + FIT_PAD * 2, MIN_H), MAX_H);
}

const useStyles = makeStyles({
  svg: { display: 'block', width: '100%', height: 'auto' },
  linksAfterMove: {
    animationName: { from: { opacity: 0 }, to: { opacity: 1 } },
    animationDuration: '250ms',
    animationDelay: '400ms',
    animationFillMode: 'both',
    '@media (prefers-reduced-motion: reduce)': { animationName: 'none' },
  },
});

export function StudyFigure({ frame, label, height = MIN_H, onPick }: {
  frame: StudyFrame;
  label: string;
  height?: number;
  /* Clicking an object: in Simulate, the graph node to start at or the part to take out. */
  onPick?: (id: string) => void;
}) {
  const s = useStyles();
  const vars = useStudyVars();
  const reduced = usePrefersReducedMotion();
  const fit = useMemo(() => fitFrame(frame.objects, CARD_W, height), [frame, height]);
  const byId = useMemo(() => new Map(frame.objects.map((o) => [o.id, o])), [frame]);
  const highlighted = new Set(frame.highlight ?? []);
  // The frame before this one: what it had glides, what it hadn't draws in.
  const last = useRef<StudyFrame>(frame);
  const previous = useRef<StudyFrame | null>(null);
  if (last.current !== frame) {
    previous.current = last.current;
    last.current = frame;
  }
  const before = previous.current ? new Set(previous.current.objects.map((o) => o.id)) : null;
  useEffect(() => () => { previous.current = null; }, []);
  return (
    <svg className={s.svg} viewBox={`0 0 ${CARD_W} ${height}`} preserveAspectRatio="xMidYMid meet" role={onPick ? 'group' : 'img'} aria-label={label} style={vars}>
      <g
        style={{
          transform: `translate(${fit.tx}px, ${fit.ty}px) scale(${fit.k})`,
          transition: reduced ? undefined : 'transform 450ms cubic-bezier(0.2, 0.8, 0.2, 1)',
        }}
      >
        <g key={before ? 'after' : 'first'} className={before && !reduced ? s.linksAfterMove : undefined}>
          {frame.links.map((link) => {
            const from = byId.get(link.src);
            const to = byId.get(link.dst);
            return from && to
              ? <StudyLinkLine key={`${link.kind}:${link.src}>${link.dst}`} link={link} from={from} to={to} style="clean" />
              : null;
          })}
        </g>
        {frame.objects.map((obj) => (
          <StudyShape key={obj.id} obj={obj} style="clean" highlighted={highlighted.has(obj.id)}
            appearing={!!before && !before.has(obj.id)} reduced={reduced} drawSeconds={1.5} onToggle={onPick} />
        ))}
      </g>
    </svg>
  );
}
