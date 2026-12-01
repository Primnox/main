/* The maths engine's shapes: typeset lines of working and a sketched plot.
 *
 * A formula is the backend's LaTeX, typeset by KaTeX inside the SVG, left
 * aligned in the box the layout sized for it. Layout estimates that width
 * from the plain text; a line that typesets wider is scaled down to fit
 * rather than running into the moves beside it. Everything else (axes, grid,
 * curve, tick labels, marked points) is coordinates and path data the backend
 * computed, drawn as given.
 */
import { makeStyles, mergeClasses } from '@fluentui/react-components';
import katex from 'katex';
import 'katex/dist/katex.min.css';
import { useLayoutEffect, useMemo, useRef, useState } from 'react';
import type { KeyboardEvent, MouseEvent } from 'react';
import { BOARD, STUDY_FONT, STUDY_MONO, v } from './palette';
import type { StudyObject, StudyStyle } from './types';

const { ink: INK, inkSoft: INK_SOFT, accent: ACCENT, grid: GRID } = BOARD;

export const MATHS_SHAPES = new Set(['formula', 'move', 'axis', 'grid', 'curve', 'tick', 'point']);
/* What a learner can pick to ask about: a line of working, a marked point. */
const SELECTABLE = new Set(['formula', 'point']);

const ARROW = 7;
const HIGHLIGHT_PAD = 4;

const useStyles = makeStyles({
  formula: {
    height: '100%',
    display: 'flex',
    alignItems: 'center',
    fontSize: '15px',
    color: v('text'),
    // KaTeX sets its own line height; the box is already sized for a fraction.
    lineHeight: 1,
  },
  formulaBoard: { color: INK },
  formulaInner: { width: 'max-content', whiteSpace: 'nowrap', transformOrigin: 'left center' },
  lit: { fill: v('brandSoft'), stroke: v('brand'), strokeWidth: '1.5px' },
  litBoard: { fill: 'none', stroke: ACCENT, strokeWidth: '2px' },
  move: { fill: v('text3'), fontFamily: STUDY_FONT, fontSize: '11px' },
  moveBoard: { fill: INK_SOFT, fontFamily: "'Segoe Print', 'Bradley Hand', cursive", fontSize: '12px' },
  tick: { fill: v('text3'), fontFamily: STUDY_MONO, fontSize: '11px' },
  tickBoard: { fill: INK_SOFT, fontFamily: "'Segoe Print', 'Bradley Hand', cursive", fontSize: '11px' },
  back: { fill: v('card') },
  backBoard: { fill: BOARD.paper },
  axis: { stroke: v('text3'), strokeWidth: '1.5px', fill: 'none' },
  axisHead: { fill: v('text3') },
  axisBoard: { stroke: INK, strokeWidth: '2px', fill: 'none' },
  axisHeadBoard: { fill: INK },
  grid: { stroke: v('rule'), strokeWidth: '1px', fill: 'none' },
  gridBoard: { stroke: GRID, strokeWidth: '1px', fill: 'none' },
  curve: { stroke: v('brand'), strokeWidth: '2.5px', fill: 'none', strokeLinecap: 'round', strokeLinejoin: 'round' },
  curveBoard: { stroke: ACCENT, strokeWidth: '3px' },
  draw: {
    strokeDasharray: 1,
    animationName: { from: { strokeDashoffset: 1 }, to: { strokeDashoffset: 0 } },
    animationDuration: '1200ms',
    animationTimingFunction: 'ease-in-out',
    animationFillMode: 'both',
    // Less motion: shown finished, with no stroke-by-stroke drawing.
    '@media (prefers-reduced-motion: reduce)': { animationName: 'none' },
  },
  point: { fill: v('text2'), stroke: v('card'), strokeWidth: '2px' },
  pointLit: { fill: v('brand') },
  pointBoard: { fill: INK, stroke: 'none' },
  pointLitBoard: { fill: ACCENT },
  ring: { fill: 'none', strokeWidth: '2px', strokeDasharray: '4 4', stroke: v('brandLine') },
  selectable: {
    cursor: 'pointer',
    outlineStyle: 'none',
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '4px' },
  },
});

/* A line of working typeset by KaTeX, shrunk to its box if it typesets wider. */
function Formula({ obj, board }: { obj: StudyObject; board: boolean }) {
  const s = useStyles();
  const html = useMemo(
    () => katex.renderToString(obj.tex || obj.text, { throwOnError: false, output: 'htmlAndMathml' }),
    [obj.tex, obj.text],
  );
  const inner = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState(1);
  useLayoutEffect(() => {
    const natural = inner.current?.offsetWidth ?? 0;
    setScale(natural > obj.w ? obj.w / natural : 1);
  }, [html, obj.w]);
  return (
    <foreignObject x={0} y={0} width={obj.w} height={obj.h}>
      <div className={mergeClasses(s.formula, board && s.formulaBoard)}>
        <div
          ref={inner}
          className={s.formulaInner}
          data-scale={scale < 1 ? scale.toFixed(3) : undefined}
          style={scale < 1 ? { transform: `scale(${scale})` } : undefined}
          dangerouslySetInnerHTML={{ __html: html }}
        />
      </div>
    </foreignObject>
  );
}

function axisPath(obj: StudyObject): { line: string; head: string } {
  if (obj.h === 0) {
    // The x-axis: left to right, the arrow at the right.
    return { line: `M0,0 H${obj.w}`, head: `M${obj.w},0 L${obj.w - ARROW},${-ARROW / 2} L${obj.w - ARROW},${ARROW / 2} Z` };
  }
  // The y-axis: bottom to top, the arrow at the top.
  return { line: `M0,${obj.h} V0`, head: `M0,0 L${-ARROW / 2},${ARROW} L${ARROW / 2},${ARROW} Z` };
}

export function MathsShape({ obj, style, highlighted, appearing, reduced, onToggle, selected = false }: {
  obj: StudyObject;
  style: StudyStyle;
  highlighted: boolean;
  appearing: boolean;
  reduced: boolean;
  onToggle?: (id: string) => void;
  selected?: boolean;
}) {
  const s = useStyles();
  const board = style === 'whiteboard';
  const animate = appearing && !reduced;
  const selectable = Boolean(onToggle) && SELECTABLE.has(obj.shape);

  let body: JSX.Element | null = null;
  switch (obj.shape) {
    case 'formula':
      body = (
        <>
          {highlighted && (
            <rect x={-HIGHLIGHT_PAD} y={0} width={obj.w + HIGHLIGHT_PAD * 2} height={obj.h} rx={8}
              className={board ? s.litBoard : s.lit} />
          )}
          <Formula obj={obj} board={board} />
        </>
      );
      break;
    case 'move':
      body = <text className={board ? s.moveBoard : s.move} x={0} y={obj.h / 2} dominantBaseline="central">{obj.text}</text>;
      break;
    case 'tick': {
      const start = obj.id === 'f:earlier';
      // A point's label sits where the curve may pass: backed, like an arrow's label.
      const backed = obj.id.endsWith(':label');
      body = (
        <>
          {backed && <rect x={0} y={0} width={obj.w} height={obj.h} rx={3} className={board ? s.backBoard : s.back} />}
          <text className={board ? s.tickBoard : s.tick} x={start ? 0 : obj.w / 2} y={obj.h / 2}
            textAnchor={start ? 'start' : 'middle'} dominantBaseline="central">
            {obj.text}
          </text>
        </>
      );
      break;
    }
    case 'axis': {
      const { line, head } = axisPath(obj);
      body = (
        <>
          <path d={line} className={board ? s.axisBoard : s.axis} />
          <path d={head} className={board ? s.axisHeadBoard : s.axisHead} />
        </>
      );
      break;
    }
    case 'grid':
      body = <path d={obj.path} className={board ? s.gridBoard : s.grid} />;
      break;
    case 'curve':
      body = <path d={obj.path} className={mergeClasses(s.curve, board && s.curveBoard, animate && s.draw)} pathLength={1} />;
      break;
    case 'point':
      body = (
        <circle cx={obj.w / 2} cy={obj.h / 2} r={obj.w / 2}
          className={board ? mergeClasses(s.pointBoard, highlighted && s.pointLitBoard) : mergeClasses(s.point, highlighted && s.pointLit)} />
      );
      break;
    default:
      body = null;
  }

  return (
    <g
      data-object-id={obj.id}
      data-shape={obj.shape}
      data-highlighted={highlighted ? 'true' : 'false'}
      data-animate={animate ? 'true' : 'false'}
      data-selected={selected ? 'true' : 'false'}
      className={selectable ? s.selectable : undefined}
      style={{
        transform: `translate(${obj.x}px, ${obj.y}px)`,
        transition: reduced ? undefined : 'transform 450ms cubic-bezier(0.2, 0.8, 0.2, 1)',
      }}
      {...(selectable && onToggle ? {
        role: 'button',
        tabIndex: 0,
        'aria-pressed': selected,
        'aria-label': obj.shape === 'point' ? `Point ${obj.text}` : obj.text,
        onClick: (e: MouseEvent) => { e.stopPropagation(); onToggle(obj.id); },
        onKeyDown: (e: KeyboardEvent) => {
          if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); e.stopPropagation(); onToggle(obj.id); }
        },
      } : { 'aria-hidden': true })}
    >
      {selected && (
        <rect x={-6} y={-6} width={obj.w + 12} height={obj.h + 12} rx={8} className={s.ring} />
      )}
      {body}
    </g>
  );
}
