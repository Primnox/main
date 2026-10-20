/* One drawn object, and the lines between objects.
 *
 * Objects are positioned with a CSS transform so that, when the same id moves
 * between frames (a node after a rotation), the browser glides it instead of
 * jumping. A newly appearing object draws its stroke from start to end.
 */
import { makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import type { CSSProperties, KeyboardEvent, MouseEvent } from 'react';
import { ellipsePath, linePath, rectPath, seedFrom } from './strokes';
import type { StudyLink, StudyObject, StudyStyle } from './types';

/* The whiteboard is a physical-board metaphor, so it keeps its own ink and
   paper in either app theme; the clean style uses the theme's tokens. */
export const BOARD = {
  paper: '#F6F4EE',
  grid: '#E9E5DB',
  ink: '#2A2A30',
  inkSoft: '#6B6A70',
  accent: '#4457C8',
  alert: '#C2453F',
  // Dark enough for 4.5:1 on the paper: it colours label text as well as lines.
  note: '#8A5A12',
  card: '#FFFFFF',
} as const;

const useStyles = makeStyles({
  stroke: { fill: 'none', strokeLinecap: 'round', strokeLinejoin: 'round' },
  boardInk: { stroke: BOARD.ink, strokeWidth: '2.5px' },
  // StrokeAccessible, not Stroke1: Primnox's dark strokes sit a few shades off
  // the page (1.2:1) and the drawing vanished; this one is made for 3:1.
  cleanInk: { stroke: tokens.colorNeutralStrokeAccessible, strokeWidth: '1.5px' },
  boardFill: { fill: BOARD.card, fillOpacity: 0.55 },
  cleanFill: { fill: tokens.colorNeutralBackground1 },
  highlightBoard: { stroke: BOARD.alert, strokeWidth: '3.5px' },
  highlightClean: { stroke: tokens.colorBrandStroke1, strokeWidth: '2.5px' },
  noteBoard: { stroke: BOARD.note },
  draw: {
    strokeDasharray: 1,
    animationName: { from: { strokeDashoffset: 1 }, to: { strokeDashoffset: 0 } },
    animationDuration: '700ms',
    animationTimingFunction: 'ease-out',
    animationFillMode: 'both',
  },
  textBoard: {
    fill: BOARD.ink,
    fontFamily: "'Segoe Print', 'Bradley Hand', 'Comic Neue', cursive",
    fontSize: '15px',
  },
  textClean: {
    fill: tokens.colorNeutralForeground1,
    fontFamily: tokens.fontFamilyBase,
    fontSize: tokens.fontSizeBase300,
    fontWeight: tokens.fontWeightSemibold,
  },
  textMono: { fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase200 },
  selectable: {
    cursor: 'pointer',
    outlineStyle: 'none',
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}`, outlineOffset: '4px' },
  },
  // Dashed, so a selection never reads as the engine's solid highlight.
  ring: { fill: 'none', strokeWidth: '2px', strokeDasharray: '5 4' },
  ringBoard: { stroke: BOARD.accent },
  ringClean: { stroke: tokens.colorBrandStroke1 },
  pinDot: { fill: tokens.colorBrandBackground },
  pinText: {
    fill: tokens.colorNeutralForegroundOnBrand,
    fontFamily: tokens.fontFamilyBase,
    fontSize: '11px',
    fontWeight: tokens.fontWeightSemibold,
  },
  label: { fontSize: tokens.fontSizeBase200 },
});

const ROUND = new Set(['tree_node', 'graph_node']);
const BOXED = new Set(['array_cell', 'queue_slot', 'stack_frame', 'box', 'callout', 'code_block', 'source_card']);
/* Shapes that hold a sentence rather than a key: text starts at the left edge
   and wraps to the box. */
const PROSE = new Set(['box', 'callout', 'code_block', 'source_card']);
const TEXT_INSET = 12;
const LINE_HEIGHT = 18;

/* Greedy word wrap by an average glyph width. The backend caps a shape's
   characters, so this only has to split a short note across two or three
   lines; it never has to fit a paragraph. */
export function wrapText(text: string, width: number, charWidth: number): string[] {
  const perLine = Math.max(Math.floor(width / charWidth), 4);
  const lines: string[] = [];
  let line = '';
  for (const word of text.split(/\s+/).filter(Boolean)) {
    const next = line ? `${line} ${word}` : word;
    if (next.length > perLine && line) {
      lines.push(line);
      line = word;
    } else {
      line = next;
    }
  }
  if (line) lines.push(line);
  return lines;
}

/* A name like "Charlie" in a 48px graph node spills over the outline at the
   normal size, so text in a round or boxed engine shape shrinks to fit. */
const BASE_FONT_PX = { board: 15, clean: 14 };
const GLYPH_RATIO = 0.62;
const FIT_INSET = 10;

function fitStyle(obj: StudyObject, board: boolean): CSSProperties | undefined {
  if (!ROUND.has(obj.shape) && !BOXED.has(obj.shape)) return undefined;
  const base = board ? BASE_FONT_PX.board : BASE_FONT_PX.clean;
  const needed = obj.text.length * base * GLYPH_RATIO;
  const room = obj.w - FIT_INSET;
  return needed > room ? { fontSize: `${Math.max((base * room) / needed, 8).toFixed(1)}px` } : undefined;
}

/* What a screen reader and the ask bar call an object. */
export function objectLabel(obj: StudyObject): string {
  if (obj.id === 'ellipsis') return 'Hidden cells';
  switch (obj.shape) {
    case 'tree_node':
    case 'graph_node':
      return `Node ${obj.text}`;
    case 'array_cell':
      return `Cell ${obj.id.slice(1)} (${obj.text})`;
    case 'pointer':
      return `${obj.text || obj.id.slice(2)} pointer`;
    case 'stack_frame':
    case 'queue_slot':
      return `Item ${obj.text}`;
    default:
      return `Note: ${obj.text.length > 40 ? `${obj.text.slice(0, 39)}…` : obj.text}`;
  }
}

interface ShapeProps {
  obj: StudyObject;
  style: StudyStyle;
  highlighted: boolean;
  appearing: boolean;
  reduced: boolean;
  /* Set when the learner can pick objects to ask about. */
  onToggle?: (id: string) => void;
  selected?: boolean;
  /* The number of an answer attached to this object. */
  pin?: string;
}

const SELECT_PAD = 5;
const PIN_R = 9;

export function StudyShape({ obj, style, highlighted, appearing, reduced, onToggle, selected = false, pin }: ShapeProps) {
  const s = useStyles();
  const board = style === 'whiteboard';
  const seed = seedFrom(`${obj.id}:${obj.shape}`);
  const ink = mergeClasses(
    s.stroke,
    board ? s.boardInk : s.cleanInk,
    board && obj.kind === 'library' && s.noteBoard,
    highlighted && (board ? s.highlightBoard : s.highlightClean),
    appearing && !reduced && s.draw,
  );
  const fill = board ? s.boardFill : s.cleanFill;
  const text = mergeClasses(board ? s.textBoard : s.textClean,
    obj.shape === 'code_block' && s.textMono,
    (obj.shape === 'pointer' || obj.shape === 'label') && s.label);

  let outline: string | null = null;
  if (ROUND.has(obj.shape)) {
    outline = ellipsePath(obj.w / 2, obj.h / 2, obj.w / 2, obj.h / 2, style, seed);
  } else if (BOXED.has(obj.shape)) {
    outline = rectPath(0, 0, obj.w, obj.h, style, seed);
  } else if (obj.shape === 'pointer') {
    outline = `M${obj.w / 2},0 L${obj.w},${obj.h * 0.55} L0,${obj.h * 0.55} Z`;
  }

  return (
    <g
      data-object-id={obj.id}
      data-shape={obj.shape}
      data-highlighted={highlighted ? 'true' : 'false'}
      data-animate={appearing && !reduced ? 'true' : 'false'}
      data-selected={selected ? 'true' : 'false'}
      className={onToggle ? s.selectable : undefined}
      style={{
        transform: `translate(${obj.x}px, ${obj.y}px)`,
        transition: reduced ? undefined : 'transform 450ms cubic-bezier(0.2, 0.8, 0.2, 1)',
      }}
      {...(onToggle ? {
        role: 'button',
        tabIndex: 0,
        'aria-pressed': selected,
        'aria-label': objectLabel(obj),
        onClick: (e: MouseEvent) => { e.stopPropagation(); onToggle(obj.id); },
        onKeyDown: (e: KeyboardEvent) => {
          if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); e.stopPropagation(); onToggle(obj.id); }
        },
      } : {})}
    >
      {selected && (ROUND.has(obj.shape)
        ? <ellipse cx={obj.w / 2} cy={obj.h / 2} rx={obj.w / 2 + SELECT_PAD} ry={obj.h / 2 + SELECT_PAD}
            className={mergeClasses(s.ring, board ? s.ringBoard : s.ringClean)} />
        : <rect x={-SELECT_PAD} y={-SELECT_PAD} width={obj.w + SELECT_PAD * 2} height={obj.h + SELECT_PAD * 2}
            rx={6} className={mergeClasses(s.ring, board ? s.ringBoard : s.ringClean)} />)}
      {outline && (
        <>
          <path d={outline} className={fill} stroke="none" />
          <path d={outline} className={ink} pathLength={1} />
        </>
      )}
      {obj.text && PROSE.has(obj.shape) && (() => {
        const lines = wrapText(obj.text, obj.w - TEXT_INSET * 2, board ? 8.4 : 7.4);
        const top = obj.h / 2 - ((lines.length - 1) * LINE_HEIGHT) / 2;
        return (
          <text className={text} x={TEXT_INSET} textAnchor="start" dominantBaseline="central">
            {lines.map((line, i) => (
              <tspan key={i} x={TEXT_INSET} y={top + i * LINE_HEIGHT}>{line}</tspan>
            ))}
          </text>
        );
      })()}
      {obj.text && !PROSE.has(obj.shape) && (
        <text
          className={text}
          style={fitStyle(obj, board)}
          x={obj.w / 2}
          y={obj.shape === 'pointer' ? obj.h + 12 : obj.h / 2}
          textAnchor="middle"
          dominantBaseline="central"
        >
          {obj.text}
        </text>
      )}
      {pin && (
        <g data-pin={pin} aria-hidden="true">
          <circle cx={obj.w} cy={0} r={PIN_R} className={s.pinDot} />
          <text x={obj.w} y={0} textAnchor="middle" dominantBaseline="central" className={s.pinText}>{pin}</text>
        </g>
      )}
    </g>
  );
}

const useLinkStyles = makeStyles({
  line: { fill: 'none', strokeLinecap: 'round' },
  edgeBoard: { stroke: BOARD.inkSoft, strokeWidth: '2px' },
  edgeClean: { stroke: tokens.colorNeutralForeground4, strokeWidth: '1.5px' },
  connectBoard: { stroke: BOARD.note, strokeWidth: '2px', strokeDasharray: '6 5' },
  connectClean: { stroke: tokens.colorBrandStroke2, strokeWidth: '1.5px', strokeDasharray: '5 4' },
  labelBoard: { fill: BOARD.note, fontFamily: "'Segoe Print', 'Bradley Hand', cursive", fontSize: '13px' },
  labelClean: { fill: tokens.colorNeutralForeground2, fontFamily: tokens.fontFamilyBase, fontSize: tokens.fontSizeBase200 },
});

export function StudyLinkLine({ link, from, to, style }: {
  link: StudyLink; from: StudyObject; to: StudyObject; style: StudyStyle;
}) {
  const s = useLinkStyles();
  const board = style === 'whiteboard';
  // Structure edges run parent-bottom to child-top; plan connections join the
  // nearest sides, so a callout's line meets the node it points at.
  const edge = link.kind === 'edge';
  const x1 = from.x + from.w / 2;
  const x2 = to.x + to.w / 2;
  let y1 = from.y + from.h / 2;
  let y2 = to.y + to.h / 2;
  if (edge) {
    y1 = from.y + from.h;
    y2 = to.y;
  }
  const d = linePath(x1, y1, x2, y2, style, seedFrom(`${link.src}>${link.dst}`));
  const cls = mergeClasses(s.line, edge ? (board ? s.edgeBoard : s.edgeClean) : (board ? s.connectBoard : s.connectClean));
  return (
    <g data-link={`${link.src}>${link.dst}`}>
      <path d={d} className={cls} />
      {link.label && (
        <text className={board ? s.labelBoard : s.labelClean} x={(x1 + x2) / 2} y={(y1 + y2) / 2 - 6} textAnchor="middle">
          {link.label}
        </text>
      )}
    </g>
  );
}
