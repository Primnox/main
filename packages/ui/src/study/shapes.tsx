/* One drawn object, and the lines between objects.
 *
 * Objects are positioned with a CSS transform so that, when the same id moves
 * between frames (a node after a rotation), the browser glides it instead of
 * jumping. A newly appearing object draws its stroke from start to end.
 *
 * Two looks. "clean" is the design board's lesson canvas: dark discs, Geist
 * Mono keys, the engine's badge beside each node, red for what is out of
 * balance, periwinkle for what just changed. "whiteboard" is a hand-drawn
 * marker look on paper, kept as an alternative.
 */
import { makeStyles, mergeClasses } from '@fluentui/react-components';
import type { CSSProperties, KeyboardEvent, MouseEvent } from 'react';
import { MATHS_SHAPES, MathsShape } from './maths';
import { StudySketchShape } from './StudySketchShape';
import { BOARD, STUDY_FONT, STUDY_HAND, STUDY_MONO, v } from './palette';
import { ellipsePath, linePath, rectPath, seedFrom } from './strokes';
import type { StudyLink, StudyObject, StudyStyle } from './types';

export { BOARD } from './palette';


const useStyles = makeStyles({
  stroke: { fill: 'none', strokeLinecap: 'round', strokeLinejoin: 'round' },
  // ── clean (the board) ──
  cleanNode: { fill: v('raised'), stroke: v('nodeLine'), strokeWidth: '2px' },
  cleanChanged: { fill: v('brandSoft'), stroke: v('brand') },
  cleanAlert: { fill: v('alertSoft'), stroke: v('alert') },
  cleanVisited: { fill: v('brandSoft'), stroke: v('brandLine') },
  cleanFrontier: { stroke: v('brand'), strokeDasharray: '4 4' },
  cleanNote: { fill: v('card'), stroke: v('cardBorder'), strokeWidth: '1px' },
  glow: { fill: 'none', stroke: v('alertGlow'), strokeWidth: '6px' },
  cleanKey: { fill: v('text'), fontFamily: STUDY_MONO, fontWeight: 700, fontSize: '17px' },
  cleanCell: { fill: v('text'), fontFamily: STUDY_MONO, fontWeight: 600, fontSize: '15px' },
  cleanSmall: { fill: v('text3'), fontFamily: STUDY_MONO, fontWeight: 500, fontSize: '11px' },
  cleanProse: { fill: v('text2'), fontFamily: STUDY_FONT, fontSize: '12px' },
  cleanLabel: { fill: v('text3'), fontFamily: STUDY_FONT, fontSize: '11px' },
  // A diagram part or a sequence actor: a name, not a key, so the sans face.
  cleanName: { fill: v('text'), fontFamily: STUDY_FONT, fontWeight: 600, fontSize: '13px' },
  lifeline: { stroke: v('nodeLine'), strokeWidth: '1.5px', strokeDasharray: '4 5' },
  lifelineBoard: { stroke: BOARD.inkSoft, strokeWidth: '1.5px', strokeDasharray: '5 6' },
  badge: { fill: v('text3'), fontFamily: STUDY_MONO, fontWeight: 500, fontSize: '12px' },
  badgeAlert: { fill: v('alert'), fontWeight: 700 },
  pointer: { fill: v('brand'), stroke: 'none' },
  // ── whiteboard ──
  boardInk: { stroke: BOARD.ink, strokeWidth: '2.5px' },
  boardFill: { fill: BOARD.card, fillOpacity: 0.55 },
  boardHighlight: { stroke: BOARD.alert, strokeWidth: '3.5px' },
  boardNote: { stroke: BOARD.note },
  boardText: { fill: BOARD.ink, fontFamily: STUDY_HAND, fontSize: '15px' },
  boardBadge: { fill: BOARD.inkSoft, fontFamily: STUDY_HAND, fontSize: '12px' },
  // ── both ──
  draw: {
    strokeDasharray: 1,
    animationName: { from: { strokeDashoffset: 1 }, to: { strokeDashoffset: 0 } },
    animationDuration: '700ms',
    animationTimingFunction: 'ease-out',
    animationFillMode: 'both',
    // Less motion: shown finished, with no stroke-by-stroke drawing.
    '@media (prefers-reduced-motion: reduce)': { animationName: 'none' },
  },
  selectable: {
    cursor: 'pointer',
    outlineStyle: 'none',
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '4px' },
  },
  // Dashed, so a selection never reads as the engine's solid highlight.
  ring: { fill: 'none', strokeWidth: '2px', strokeDasharray: '4 4', stroke: v('brandLine') },
  ringBoard: { stroke: BOARD.accent },
  pinDot: { fill: v('brand') },
  pinText: { fill: v('onBrand'), fontFamily: STUDY_FONT, fontSize: '11px', fontWeight: 600 },
});

const ROUND = new Set(['tree_node', 'graph_node']);
const BOXED = new Set(['array_cell', 'queue_slot', 'stack_frame', 'part', 'actor', 'box', 'callout', 'code_block', 'source_card']);
/* Drawn names rather than keys. */
const NAMED = new Set(['part', 'actor']);
/* Structure with nothing to point at: a lifeline, or the end of an arrow. */
const PASSIVE = new Set(['lifeline', 'anchor']);
/* Shapes that hold a sentence rather than a key: text starts at the left edge
   and wraps to the box. */
const PROSE = new Set(['box', 'callout', 'code_block', 'source_card']);
const TEXT_INSET = 12;
const LINE_HEIGHT = 18;

/* Greedy word wrap by an average glyph width. The backend caps a shape's
   characters, so this only has to split a short note across a few lines. */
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

/* A diagram part's label on one line, or two balanced ones past 14
   characters: the same split as the backend's layout.part_lines, which sized
   the box for it. */
const NAME_WRAP = 14;
const NAME_LINE_H = 16;
export function nameLines(text: string): string[] {
  const words = text.split(/\s+/).filter(Boolean);
  if (text.length <= NAME_WRAP || words.length < 2) return [text];
  let best = 1;
  let bestLen = Infinity;
  for (let k = 1; k < words.length; k++) {
    const len = Math.max(words.slice(0, k).join(' ').length, words.slice(k).join(' ').length);
    if (len < bestLen) { best = k; bestLen = len; }
  }
  return [words.slice(0, best).join(' '), words.slice(best).join(' ')];
}

/* A name like "Charlie" in a small node would spill over the outline at the
   normal size, so text in a round or boxed engine shape shrinks to fit. */
const GLYPH_RATIO = 0.62;
const FIT_INSET = 10;

function fitStyle(obj: StudyObject, base: number, chars = obj.text.length): CSSProperties | undefined {
  if (!ROUND.has(obj.shape) && !BOXED.has(obj.shape)) return undefined;
  const needed = chars * base * GLYPH_RATIO;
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
    case 'part':
      return obj.text;
    case 'actor':
      return obj.text;
    case 'lifeline':
    case 'anchor':
      return '';
    case 'formula':
      return obj.text;
    case 'point':
      return `Point ${obj.text}`;
    case 'curve':
      return `Curve ${obj.text}`;
    case 'sketch':
      return obj.text ? `Drawing: ${obj.text}` : 'Drawing';
    case 'move':
    case 'axis':
    case 'grid':
    case 'tick':
      return '';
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
  /* Seconds the beat gives a freehand sketch to draw itself in. */
  drawSeconds?: number;
}

const SELECT_PAD = 6;
/* Taken out, in Simulate: still there to put back, but not part of it. */
const OFF = 0.3;
const PIN_R = 9;
const GLOW_PAD = 3;
const BADGE_GAP = 6;

export function StudyShape({ obj, style, highlighted, appearing, reduced, onToggle, selected = false, pin, drawSeconds }: ShapeProps) {
  const s = useStyles();
  if (obj.shape === 'sketch') {
    return <StudySketchShape obj={obj} style={style} highlighted={highlighted} appearing={appearing} reduced={reduced}
      drawSeconds={drawSeconds} onToggle={onToggle} selected={selected} pin={pin} />;
  }
  if (MATHS_SHAPES.has(obj.shape)) {
    return <MathsShape obj={obj} style={style} highlighted={highlighted} appearing={appearing} reduced={reduced}
      onToggle={onToggle} selected={selected} />;
  }
  const board = style === 'whiteboard';
  const seed = seedFrom(`${obj.id}:${obj.shape}`);
  const library = obj.kind === 'library';
  const alert = obj.tone === 'alert';
  const animate = appearing && !reduced;
  const round = ROUND.has(obj.shape);

  const outlineClass = board
    ? mergeClasses(s.stroke, s.boardInk, library && s.boardNote, (highlighted || alert) && s.boardHighlight, animate && s.draw)
    : mergeClasses(
        s.stroke,
        library ? s.cleanNote : s.cleanNode,
        obj.tone === 'visited' && s.cleanVisited,
        obj.tone === 'frontier' && s.cleanFrontier,
        highlighted && s.cleanChanged,
        alert && s.cleanAlert,
        animate && s.draw,
      );

  let outline: string | null = null;
  if (round) {
    outline = ellipsePath(obj.w / 2, obj.h / 2, obj.w / 2, obj.h / 2, style, seed);
  } else if (BOXED.has(obj.shape)) {
    outline = board ? rectPath(0, 0, obj.w, obj.h, style, seed) : roundedRect(obj.w, obj.h, library ? 10 : 8);
  }

  if (PASSIVE.has(obj.shape)) {
    return (
      <g data-object-id={obj.id} data-shape={obj.shape} data-highlighted={highlighted ? 'true' : 'false'}
        style={{ transform: `translate(${obj.x}px, ${obj.y}px)` }} aria-hidden="true">
        {obj.shape === 'lifeline' && <line x1={0} y1={0} x2={0} y2={obj.h} className={board ? s.lifelineBoard : s.lifeline} />}
      </g>
    );
  }

  const textClass = board ? s.boardText
    : NAMED.has(obj.shape) ? s.cleanName
    : round ? s.cleanKey
    : obj.shape === 'label' ? s.cleanLabel
    : PROSE.has(obj.shape) ? s.cleanProse
    : s.cleanCell;
  const baseFont = board ? 15 : round ? 17 : NAMED.has(obj.shape) ? 13 : 15;

  return (
    <g
      data-object-id={obj.id}
      data-shape={obj.shape}
      data-highlighted={highlighted ? 'true' : 'false'}
      data-tone={obj.tone || undefined}
      data-animate={animate ? 'true' : 'false'}
      data-selected={selected ? 'true' : 'false'}
      className={onToggle ? s.selectable : undefined}
      style={{
        transform: `translate(${obj.x}px, ${obj.y}px)`,
        transition: reduced ? undefined : 'transform 450ms cubic-bezier(0.2, 0.8, 0.2, 1)',
        opacity: obj.tone === 'off' ? OFF : undefined,
      }}
      {...(onToggle ? {
        role: 'button',
        tabIndex: 0,
        'aria-pressed': selected,
        'aria-label': objectLabel(obj) + (obj.badge && obj.shape === 'tree_node' ? `, balance ${obj.badge}` : ''),
        onClick: (e: MouseEvent) => { e.stopPropagation(); onToggle(obj.id); },
        onKeyDown: (e: KeyboardEvent) => {
          if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); e.stopPropagation(); onToggle(obj.id); }
        },
      } : {})}
    >
      {alert && !board && round && (
        <ellipse cx={obj.w / 2} cy={obj.h / 2} rx={obj.w / 2 + GLOW_PAD} ry={obj.h / 2 + GLOW_PAD} className={s.glow} />
      )}
      {selected && (round
        ? <ellipse cx={obj.w / 2} cy={obj.h / 2} rx={obj.w / 2 + SELECT_PAD} ry={obj.h / 2 + SELECT_PAD}
            className={mergeClasses(s.ring, board && s.ringBoard)} />
        : <rect x={-SELECT_PAD} y={-SELECT_PAD} width={obj.w + SELECT_PAD * 2} height={obj.h + SELECT_PAD * 2}
            rx={8} className={mergeClasses(s.ring, board && s.ringBoard)} />)}
      {/* The whiteboard keeps a translucent fill under its wobbly stroke; the
          clean look fills the outline path itself. */}
      {outline && board && <path d={outline} className={s.boardFill} stroke="none" />}
      {outline && <path d={outline} className={outlineClass} pathLength={1} />}
      {obj.shape === 'pointer' && (
        <path
          d={`M${obj.w / 2},0 L${obj.w},${obj.h * 0.55} L0,${obj.h * 0.55} Z`}
          className={board ? mergeClasses(s.stroke, s.boardInk) : s.pointer}
        />
      )}
      {obj.text && PROSE.has(obj.shape) && (() => {
        const lines = wrapText(obj.text, obj.w - TEXT_INSET * 2, board ? 8.4 : 6.6);
        const top = obj.h / 2 - ((lines.length - 1) * LINE_HEIGHT) / 2;
        return (
          <text className={textClass} x={TEXT_INSET} textAnchor="start" dominantBaseline="central">
            {lines.map((line, i) => (
              <tspan key={i} x={TEXT_INSET} y={top + i * LINE_HEIGHT}>{line}</tspan>
            ))}
          </text>
        );
      })()}
      {obj.text && obj.shape === 'part' && nameLines(obj.text).length > 1 && (() => {
        const lines = nameLines(obj.text);
        const top = obj.h / 2 - ((lines.length - 1) * NAME_LINE_H) / 2;
        return (
          <text className={textClass} textAnchor="middle" dominantBaseline="central"
            style={fitStyle(obj, baseFont, Math.max(...lines.map((l) => l.length)))}>
            {lines.map((line, i) => <tspan key={i} x={obj.w / 2} y={top + i * NAME_LINE_H}>{line}</tspan>)}
          </text>
        );
      })()}
      {obj.text && !PROSE.has(obj.shape) && !(obj.shape === 'part' && nameLines(obj.text).length > 1) && (
        <text
          className={obj.shape === 'pointer' ? (board ? s.boardText : s.cleanSmall) : textClass}
          style={obj.shape === 'pointer' ? undefined : fitStyle(obj, baseFont)}
          x={obj.shape === 'label' ? 0 : obj.w / 2}
          y={obj.shape === 'pointer' ? obj.h + 12 : obj.h / 2}
          textAnchor={obj.shape === 'label' ? 'start' : 'middle'}
          dominantBaseline="central"
        >
          {obj.text}
        </text>
      )}
      {obj.badge && (
        <text
          data-badge={obj.badge}
          className={board ? s.boardBadge : mergeClasses(s.badge, alert && s.badgeAlert)}
          x={obj.w + BADGE_GAP}
          y={-4}
          dominantBaseline="hanging"
        >
          {obj.badge}
        </text>
      )}
      {pin && (
        <g data-pin={pin} aria-hidden="true">
          <circle cx={obj.w} cy={obj.h} r={PIN_R} className={s.pinDot} />
          <text x={obj.w} y={obj.h} textAnchor="middle" dominantBaseline="central" className={s.pinText}>{pin}</text>
        </g>
      )}
    </g>
  );
}

function roundedRect(w: number, h: number, r: number): string {
  return `M${r},0 H${w - r} Q${w},0 ${w},${r} V${h - r} Q${w},${h} ${w - r},${h} H${r} Q0,${h} 0,${h - r} V${r} Q0,0 ${r},0 Z`;
}

const useLinkStyles = makeStyles({
  line: { fill: 'none', strokeLinecap: 'round' },
  edgeBoard: { stroke: BOARD.inkSoft, strokeWidth: '2px' },
  edgeClean: { stroke: v('nodeLine'), strokeWidth: '2px' },
  connectBoard: { stroke: BOARD.note, strokeWidth: '2px', strokeDasharray: '6 5' },
  connectClean: { stroke: v('brand'), strokeWidth: '2px', strokeDasharray: '6 6' },
  arrowBoard: { fill: BOARD.inkSoft },
  arrowClean: { fill: v('nodeLine') },
  nowClean: { stroke: v('brand') },
  nowArrowClean: { fill: v('brand') },
  nowBoard: { stroke: BOARD.accent },
  nowArrowBoard: { fill: BOARD.accent },
  labelBack: { fill: v('card') },
  labelBackBoard: { fill: BOARD.paper },
  labelBoard: { fill: BOARD.note, fontFamily: STUDY_HAND, fontSize: '13px' },
  labelClean: { fill: v('text3'), fontFamily: STUDY_FONT, fontSize: '11px' },
});

const ARROW = 9;
const LABEL_CHAR_W = 6;

/* Where the line from an object's centre towards (tx, ty) leaves its outline. */
function edgePoint(o: StudyObject, tx: number, ty: number): [number, number] {
  const cx = o.x + o.w / 2;
  const cy = o.y + o.h / 2;
  const dx = tx - cx;
  const dy = ty - cy;
  if (!dx && !dy) return [cx, cy];
  if (ROUND.has(o.shape)) {
    const t = 1 / Math.sqrt((dx / (o.w / 2)) ** 2 + (dy / (o.h / 2)) ** 2);
    return [cx + dx * t, cy + dy * t];
  }
  const t = Math.min((o.w / 2) / Math.abs(dx || 1e-9), (o.h / 2) / Math.abs(dy || 1e-9));
  return [cx + dx * t, cy + dy * t];
}

export function StudyLinkLine({ link, from, to, style }: {
  link: StudyLink; from: StudyObject; to: StudyObject; style: StudyStyle;
}) {
  const s = useLinkStyles();
  const board = style === 'whiteboard';
  const edge = link.kind === 'edge';
  // Centre to centre, cut at each outline, so the line works for a tree, a
  // graph with edges inside one layer, and a note pointing at a node alike.
  const [x1, y1] = edgePoint(from, to.x + to.w / 2, to.y + to.h / 2);
  const [x2, y2] = edgePoint(to, from.x + from.w / 2, from.y + from.h / 2);
  const d = linePath(x1, y1, x2, y2, style, seedFrom(`${link.src}>${link.dst}`));
  const now = link.tone === 'now';
  const cls = mergeClasses(s.line, edge ? (board ? s.edgeBoard : s.edgeClean) : (board ? s.connectBoard : s.connectClean),
    now && (board ? s.nowBoard : s.nowClean));
  const angle = Math.atan2(y2 - y1, x2 - x1);
  const head = link.directed
    ? `M${x2},${y2} L${x2 - ARROW * Math.cos(angle - 0.45)},${y2 - ARROW * Math.sin(angle - 0.45)} `
      + `L${x2 - ARROW * Math.cos(angle + 0.45)},${y2 - ARROW * Math.sin(angle + 0.45)} Z`
    : null;
  return (
    <g opacity={link.tone === 'off' ? OFF : undefined} data-link={`${link.src}>${link.dst}`} data-directed={link.directed ? 'true' : undefined} data-tone={link.tone || undefined}>
      <path d={d} className={cls} />
      {head && <path d={head} className={mergeClasses(board ? s.arrowBoard : s.arrowClean, now && (board ? s.nowArrowBoard : s.nowArrowClean))} />}
      {link.label && (
        <>
          {/* A backing the colour of the card, so a label crossing a line or
              another arrow stays readable. */}
          <rect
            x={(x1 + x2) / 2 - (link.label.length * LABEL_CHAR_W) / 2 - 3}
            y={(y1 + y2) / 2 - 6 - 11}
            width={link.label.length * LABEL_CHAR_W + 6}
            height={14}
            rx={3}
            className={board ? s.labelBackBoard : s.labelBack}
          />
          <text className={board ? s.labelBoard : s.labelClean} x={(x1 + x2) / 2} y={(y1 + y2) / 2 - 6} textAnchor="middle">
            {link.label}
          </text>
        </>
      )}
    </g>
  );
}
