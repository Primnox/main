/* A freehand sketch: the model's own picture, drawn stroke by stroke.
 *
 * Whiteboard style draws each stroke as a marker would, in order, one after
 * the other within the beat (stroke-dashoffset per stroke), with the seeded
 * wobble of strokes.ts; clean style draws the same strokes crisp. The words
 * are handwritten labels that appear when the pen has finished. With less
 * motion, or when the sketch was already on the board, it is simply there.
 * Everything drawn passes through sketch.ts first.
 */
import { makeStyles, mergeClasses } from '@fluentui/react-components';
import type { KeyboardEvent, MouseEvent } from 'react';
import { useMemo } from 'react';
import { BOARD, STUDY_FONT, v } from './palette';
import { cleanSketch, planStrokes } from './sketch';
import type { StudyObject, StudyStyle } from './types';

const HAND = "'Segoe Print', 'Bradley Hand', 'Chalkboard SE', 'Comic Sans MS', 'Comic Neue', cursive";

const useStyles = makeStyles({
  stroke: { fill: 'none', strokeLinecap: 'round', strokeLinejoin: 'round' },
  inkBoard: { stroke: BOARD.ink },
  inkClean: { stroke: v('text') },
  litBoard: { stroke: BOARD.alert },
  litClean: { stroke: v('brand') },
  draw: {
    strokeDasharray: 1,
    animationName: { from: { strokeDashoffset: 1 }, to: { strokeDashoffset: 0 } },
    animationTimingFunction: 'ease-in-out',
    animationFillMode: 'both',
    '@media (prefers-reduced-motion: reduce)': { animationName: 'none' },
  },
  word: { textAnchor: 'middle', dominantBaseline: 'central' },
  wordBoard: { fill: BOARD.ink, fontFamily: HAND },
  wordClean: { fill: v('text'), fontFamily: STUDY_FONT, fontWeight: 600 },
  wordIn: {
    animationName: { from: { opacity: 0 }, to: { opacity: 1 } },
    animationDuration: '300ms',
    animationFillMode: 'both',
    '@media (prefers-reduced-motion: reduce)': { animationName: 'none' },
  },
  selectable: {
    cursor: 'pointer',
    outlineStyle: 'none',
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '4px' },
  },
  ring: { fill: 'none', strokeWidth: '2px', strokeDasharray: '4 4', stroke: v('brandLine') },
  ringBoard: { stroke: BOARD.accent },
  pinDot: { fill: v('brand') },
  pinText: { fill: v('onBrand'), fontFamily: STUDY_FONT, fontSize: '11px', fontWeight: 600 },
});

/* Lettering sizes, in box units; a word wider than the box shrinks to fit. */
const WORD_SIZE = { small: 9, normal: 12, big: 17 } as const;
const GLYPH = 0.62;
const WORD_ROOM = 92;
const INK_PX = { whiteboard: 2.6, clean: 2.2 };
const SELECT_PAD = 6;
const PIN_R = 9;

export function StudySketchShape({ obj, style, highlighted, appearing, reduced, drawSeconds, onToggle, selected = false, pin }: {
  obj: StudyObject;
  style: StudyStyle;
  highlighted: boolean;
  appearing: boolean;
  reduced: boolean;
  /* How long the beat has for the drawing, in seconds; strokes are squeezed into it. */
  drawSeconds?: number;
  onToggle?: (id: string) => void;
  selected?: boolean;
  pin?: string;
}) {
  const s = useStyles();
  const board = style === 'whiteboard';
  const animate = appearing && !reduced;
  const side = Math.max(Math.min(obj.w, obj.h), 1);
  const k = side / 100;
  const budget = drawSeconds && drawSeconds > 0 ? drawSeconds * 1000 : undefined;
  // The sketch is a pure function of its data, id and style: the same each replay.
  const plan = useMemo(() => {
    const clean = cleanSketch(obj.sketch);
    return { clean, ...planStrokes(obj.id, clean, style, budget) };
  }, [obj.sketch, obj.id, style, budget]);
  const lit = highlighted || obj.tone === 'alert';
  const ink = mergeClasses(s.stroke, board ? (lit ? s.litBoard : s.inkBoard) : (lit ? s.litClean : s.inkClean));
  const label = obj.text ? `Drawing: ${obj.text}` : 'Drawing';

  return (
    <g
      data-object-id={obj.id}
      data-shape="sketch"
      data-highlighted={highlighted ? 'true' : 'false'}
      data-animate={animate ? 'true' : 'false'}
      data-selected={selected ? 'true' : 'false'}
      data-strokes={plan.strokes.length}
      className={onToggle ? s.selectable : undefined}
      style={{
        transform: `translate(${obj.x}px, ${obj.y}px)`,
        transition: reduced ? undefined : 'transform 450ms cubic-bezier(0.2, 0.8, 0.2, 1)',
      }}
      {...(onToggle ? {
        role: 'button',
        tabIndex: 0,
        'aria-pressed': selected,
        'aria-label': label,
        onClick: (e: MouseEvent) => { e.stopPropagation(); onToggle(obj.id); },
        onKeyDown: (e: KeyboardEvent) => {
          if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); e.stopPropagation(); onToggle(obj.id); }
        },
      } : {})}
    >
      {selected && (
        <rect x={-SELECT_PAD} y={-SELECT_PAD} width={obj.w + SELECT_PAD * 2} height={obj.h + SELECT_PAD * 2}
          rx={8} className={mergeClasses(s.ring, board && s.ringBoard)} />
      )}
      {/* Gives the whole box to a click, not only the thin lines. */}
      {onToggle && <rect width={obj.w} height={obj.h} fill="transparent" />}
      <g transform={`scale(${k})`}>
        {plan.strokes.map((st, i) => (
          <path
            key={i}
            d={st.d}
            data-stroke={i}
            className={mergeClasses(ink, animate && s.draw)}
            strokeWidth={(INK_PX[style] + (lit ? 0.8 : 0)) / k}
            pathLength={1}
            style={animate ? { animationDuration: `${st.durationMs}ms`, animationDelay: `${st.delayMs}ms` } : undefined}
          />
        ))}
        {plan.clean.words.map((w, i) => {
          const size = WORD_SIZE[w.size as keyof typeof WORD_SIZE] ?? WORD_SIZE.normal;
          const fit = Math.min(size, WORD_ROOM / (w.text.length * GLYPH));
          return (
            <text
              key={i}
              x={w.x}
              y={w.y}
              data-word={w.text}
              className={mergeClasses(s.word, board ? s.wordBoard : s.wordClean, animate && s.wordIn)}
              style={{
                fontSize: `${fit.toFixed(2)}px`,
                ...(animate ? { animationDelay: `${plan.endMs + i * 120}ms` } : {}),
              }}
            >
              {w.text}
            </text>
          );
        })}
      </g>
      {pin && (
        <g data-pin={pin} aria-hidden="true">
          <circle cx={obj.w} cy={obj.h} r={PIN_R} className={s.pinDot} />
          <text x={obj.w} y={obj.h} textAnchor="middle" dominantBaseline="central" className={s.pinText}>{pin}</text>
        </g>
      )}
    </g>
  );
}
