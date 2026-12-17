import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import type { MutableRefObject, PointerEvent as ReactPointerEvent, ReactNode } from 'react';
import { Tooltip, makeStyles, mergeClasses } from '@fluentui/react-components';
import { STUDY_FONT, STUDY_MONO, studyVar as v } from '@primnox/ui';

/* The lesson canvas's surface: the board's dotted plane that pans and zooms,
 * with the cards placed on it in canvas units (the board's own coordinates),
 * and the fixed controls that float above it.
 *
 * Cards are ordinary positioned HTML, so text stays text and Fluent controls
 * keep their keyboard behaviour; the plane only applies one transform. The
 * minimap and the connector lines read the cards' real boxes after layout,
 * so neither has to be told where anything is.
 */

export type CanvasTool = 'select' | 'pan' | 'connect';

export interface ConnectorEnd {
  selector: string;
  side: 'left' | 'right' | 'top' | 'bottom' | 'center';
  /* Where along that side, 0..1 (default the middle). */
  at?: number;
}

export interface ConnectorSpec {
  id: string;
  from: ConnectorEnd;
  to: ConnectorEnd;
  tone: 'source' | 'branch' | 'muted';
  endDot?: boolean;
}

export interface CanvasApi {
  /* The middle of what is on screen, in canvas units. */
  viewCenter: () => { x: number; y: number };
  zoom: () => number;
  /* Whether a box in board units is wholly on screen. */
  shows: (x: number, y: number, w: number, h: number) => boolean;
}

/* The board's plane: 1376 x 856 at 100%, a 64px rail to the left of it. */
export const BOARD_W = 1376;
export const BOARD_H = 856;
const ZOOM_MIN = 0.5;
const ZOOM_MAX = 2;
/* The first view never shrinks below this: under it the cards' text is too
   small to read, and a view you pan is better than a board you can't read. */
const FIT_MIN = 0.85;
/* In board units: the lesson path starts at 20; the lesson card spans 316-836. */
const PATH_LEFT = 20;
const CARD_RIGHT = 836;
const CARD_CENTER = 576;
const EDGE = 8;
const ZOOM_STEP = 0.1;
const DOT_GAP = 22;
const DRAG_SLOP = 4;
const MINI_W = 160;
/* Below this canvas width the minimap would sit on the cards; it goes, and the
   zoom controls take its corner. */
const MINIMAP_MIN_W = 1000;
const MINI_H = 92;
/* Where the cards start at 100% (COL in StudyView.tsx). */
const CARDS_TOP = 76;

const useStyles = makeStyles({
  root: {
    flex: 1,
    minWidth: 0,
    minHeight: 0,
    position: 'relative',
    overflow: 'hidden',
    borderTopLeftRadius: '16px',
    backgroundColor: v('canvas'),
    backgroundImage: `radial-gradient(${v('dot')} 1px, transparent 1px)`,
    fontFamily: STUDY_FONT,
    color: v('text'),
    touchAction: 'none',
  },
  panning: { cursor: 'grabbing' },
  panTool: { cursor: 'grab' },
  content: { position: 'absolute', left: 0, top: 0, transformOrigin: '0 0' },
  wires: { position: 'absolute', left: 0, top: 0, pointerEvents: 'none', overflow: 'visible' },
  card: {
    backgroundColor: v('card'),
    border: `1px solid ${v('cardBorder')}`,
    borderRadius: '16px',
    boxShadow: v('cardShadow'),
  },
  zoom: {
    position: 'absolute',
    right: '208px',
    // Clear of the ask box, which is 110 px from the bottom to its top edge.
    bottom: '124px',
    display: 'flex',
    alignItems: 'center',
    columnGap: '2px',
    padding: '4px',
    borderRadius: '12px',
    zIndex: 3,
  },
  zoomBtn: {
    width: '28px',
    height: '28px',
    borderRadius: '12px',
    border: 0,
    backgroundColor: 'transparent',
    color: v('text3'),
    display: 'grid',
    placeItems: 'center',
    cursor: 'pointer',
    fontSize: '15px',
    fontFamily: STUDY_FONT,
    ':hover': { backgroundColor: v('raised'), color: v('text') },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '1px' },
  },
  fitBtn: { width: 'auto', padding: '0 8px', fontSize: '12px', fontWeight: 600, fontFamily: STUDY_FONT },
  zoomValue: { fontFamily: STUDY_MONO, fontWeight: 500, fontSize: '12px', color: v('text2'), padding: '0 4px', minWidth: '40px', textAlign: 'center' },
  mini: {
    position: 'absolute',
    right: '20px',
    // Clear of the ask box, which is 110 px from the bottom to its top edge.
    bottom: '124px',
    width: '176px',
    height: '108px',
    padding: '8px',
    boxSizing: 'border-box',
    borderRadius: '12px',
    zIndex: 3,
  },
  miniInner: {
    position: 'relative',
    width: '100%',
    height: '100%',
    borderRadius: '8px',
    backgroundColor: v('minimap'),
    overflow: 'hidden',
    cursor: 'pointer',
    border: 0,
    padding: 0,
    display: 'block',
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '2px' },
  },
  miniItem: { position: 'absolute', borderRadius: '2px', backgroundColor: v('line') },
  miniLesson: { backgroundColor: v('paperLink') },
  miniSource: { backgroundColor: '#6B6A62' },
  miniNote: { backgroundColor: '#B49A55' },
  miniView: { position: 'absolute', border: `1.5px solid ${v('brand')}`, borderRadius: '4px', boxSizing: 'border-box' },
});

const clamp = (n: number, lo: number, hi: number) => Math.min(Math.max(n, lo), hi);
const round2 = (n: number) => Math.round(n * 100) / 100;

/* The whole board when it fits; otherwise the lesson path and the lesson
   card, and as much to their right as there is room for; in a very narrow
   window, the lesson card alone. */
export function fitView(w: number): { x: number; y: number; zoom: number } {
  const zoom = clamp(Math.floor((w / BOARD_W) * 20) / 20, FIT_MIN, 1);
  // The tools float over the top and don't shrink with the board, so it moves down as much as it shrank.
  const y = Math.round(CARDS_TOP * (1 - zoom));
  if (BOARD_W * zoom <= w) return { x: Math.round((w - BOARD_W * zoom) / 2), y, zoom };
  // As far left as keeps the path's edge in view, so more of the right shows.
  let x = Math.max(EDGE - PATH_LEFT * zoom, w - BOARD_W * zoom);
  if (x + CARD_RIGHT * zoom > w) x = w / 2 - CARD_CENTER * zoom;
  return { x: Math.round(x), y, zoom };
}

interface Box { x: number; y: number; w: number; h: number; kind: string }

function anchor(r: DOMRect | Box, side: ConnectorEnd['side'], at = 0.5): [number, number] {
  const x = 'left' in r ? r.left : r.x;
  const y = 'top' in r ? r.top : r.y;
  const w = 'width' in r ? r.width : r.w;
  const h = 'height' in r ? r.height : r.h;
  switch (side) {
    case 'left': return [x, y + h * at];
    case 'right': return [x + w, y + h * at];
    case 'top': return [x + w * at, y];
    case 'bottom': return [x + w * at, y + h];
    default: return [x + w / 2, y + h / 2];
  }
}

export function StudyCanvas({
  tool, children, overlays, connectors = [], onBackgroundClick, layoutKey, apiRef, style,
}: {
  tool: CanvasTool;
  children: ReactNode;
  overlays?: ReactNode;
  connectors?: ConnectorSpec[];
  onBackgroundClick?: () => void;
  /* Changes when something on the plane may have moved; lines re-measure. */
  layoutKey?: unknown;
  apiRef?: MutableRefObject<CanvasApi | null>;
  style?: React.CSSProperties;
}) {
  const s = useStyles();
  const rootRef = useRef<HTMLDivElement>(null);
  const contentRef = useRef<HTMLDivElement>(null);
  const [view, setView] = useState({ x: 0, y: 0, zoom: 1 });
  const [panning, setPanning] = useState(false);
  const [space, setSpace] = useState(false);
  const [wires, setWires] = useState<{ id: string; d: string; tone: ConnectorSpec['tone']; dot: [number, number] | null }[]>([]);
  const [items, setItems] = useState<Box[]>([]);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const drag = useRef<{ x: number; y: number; vx: number; vy: number; moved: boolean; id: number } | null>(null);
  // Measuring runs after every render; only a real change may cause another.
  const lastMeasure = useRef('');
  // Until the learner pans or zooms, the view follows the window's size.
  const moved = useRef(false);

  useLayoutEffect(() => {
    const root = rootRef.current;
    if (root) setView(fitView(root.clientWidth));
  }, []);

  useEffect(() => {
    const root = rootRef.current;
    if (!root) return;
    const ro = new ResizeObserver(() => {
      setSize({ w: root.clientWidth, h: root.clientHeight });
      if (!moved.current) setView(fitView(root.clientWidth));
    });
    ro.observe(root);
    setSize({ w: root.clientWidth, h: root.clientHeight });
    return () => ro.disconnect();
  }, []);

  const fitToScreen = () => {
    moved.current = false;
    if (rootRef.current) setView(fitView(rootRef.current.clientWidth));
  };

  const zoomAt = useCallback((next: number, cx: number, cy: number) => {
    moved.current = true;
    setView((cur) => {
      const zoom = clamp(round2(next), ZOOM_MIN, ZOOM_MAX);
      // Keep the canvas point under (cx, cy) where it is.
      const px = (cx - cur.x) / cur.zoom;
      const py = (cy - cur.y) / cur.zoom;
      return { zoom, x: cx - px * zoom, y: cy - py * zoom };
    });
  }, []);

  /* Wheel pans; with Ctrl (or a pinch, which arrives as Ctrl+wheel) it zooms.
     Native listener: React's onWheel is passive and can't stop the page. */
  useEffect(() => {
    const root = rootRef.current;
    if (!root) return;
    const onWheel = (e: WheelEvent) => {
      const target = e.target as HTMLElement;
      if (target.closest('[data-canvas-scroll]')) return; // a scrolling list inside a card
      e.preventDefault();
      moved.current = true;
      const rect = root.getBoundingClientRect();
      if (e.ctrlKey || e.metaKey) {
        setView((cur) => {
          const zoom = clamp(round2(cur.zoom * Math.exp(-e.deltaY * 0.0015)), ZOOM_MIN, ZOOM_MAX);
          const cx = e.clientX - rect.left;
          const cy = e.clientY - rect.top;
          const px = (cx - cur.x) / cur.zoom;
          const py = (cy - cur.y) / cur.zoom;
          return { zoom, x: cx - px * zoom, y: cy - py * zoom };
        });
      } else {
        const dx = e.shiftKey ? e.deltaY : e.deltaX;
        const dy = e.shiftKey ? 0 : e.deltaY;
        setView((cur) => ({ ...cur, x: cur.x - dx, y: cur.y - dy }));
      }
    };
    root.addEventListener('wheel', onWheel, { passive: false });
    return () => root.removeEventListener('wheel', onWheel);
  }, []);

  /* Hold Space to pan with the select tool, as in most canvas apps. */
  useEffect(() => {
    const typing = (t: EventTarget | null) => {
      const el = t as HTMLElement | null;
      return !!el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.isContentEditable);
    };
    const down = (e: KeyboardEvent) => { if (e.code === 'Space' && !typing(e.target)) { setSpace(true); } };
    const up = (e: KeyboardEvent) => { if (e.code === 'Space') setSpace(false); };
    window.addEventListener('keydown', down);
    window.addEventListener('keyup', up);
    return () => { window.removeEventListener('keydown', down); window.removeEventListener('keyup', up); };
  }, []);

  const isBackground = (target: EventTarget) => {
    const el = target as HTMLElement;
    return el === rootRef.current || el === contentRef.current || !!el.closest?.('[data-canvas-wires]');
  };

  const onPointerDown = (e: ReactPointerEvent) => {
    const panGesture = tool === 'pan' || space || e.button === 1;
    if (!panGesture && !isBackground(e.target)) return;
    if (e.button !== 0 && e.button !== 1) return;
    drag.current = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y, moved: false, id: e.pointerId };
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
  };
  const onPointerMove = (e: ReactPointerEvent) => {
    const d = drag.current;
    if (!d || d.id !== e.pointerId) return;
    const dx = e.clientX - d.x;
    const dy = e.clientY - d.y;
    if (!d.moved && Math.hypot(dx, dy) < DRAG_SLOP) return;
    d.moved = true;
    moved.current = true;
    setPanning(true);
    setView((cur) => ({ ...cur, x: d.vx + dx, y: d.vy + dy }));
  };
  const onPointerUp = (e: ReactPointerEvent) => {
    const d = drag.current;
    if (!d || d.id !== e.pointerId) return;
    drag.current = null;
    setPanning(false);
    if (!d.moved && isBackground(e.target)) onBackgroundClick?.();
  };

  /* Measure the cards and the connector ends after every layout change. */
  useLayoutEffect(() => {
    const content = contentRef.current;
    if (!content) return;
    const measure = () => {
      const base = content.getBoundingClientRect();
      const z = view.zoom;
      const local = (r: DOMRect): Box => ({
        x: (r.left - base.left) / z, y: (r.top - base.top) / z, w: r.width / z, h: r.height / z, kind: '',
      });
      const found: Box[] = [];
      content.querySelectorAll<HTMLElement>('[data-canvas-item]').forEach((el) => {
        found.push({ ...local(el.getBoundingClientRect()), kind: el.dataset.canvasItem ?? '' });
      });
      const next: typeof wires = [];
      for (const c of connectors) {
        const a = content.querySelector(c.from.selector);
        const b = content.querySelector(c.to.selector);
        if (!a || !b) continue;
        const [x1, y1] = anchor(local(a.getBoundingClientRect()), c.from.side, c.from.at);
        const [x2, y2] = anchor(local(b.getBoundingClientRect()), c.to.side, c.to.at);
        const dx = Math.max(Math.abs(x2 - x1) * 0.45, 24);
        const sx = c.from.side === 'left' ? -1 : 1;
        const ex = c.to.side === 'right' ? 1 : -1;
        next.push({
          id: c.id,
          tone: c.tone,
          d: `M${x1.toFixed(1)} ${y1.toFixed(1)} C ${(x1 + sx * dx).toFixed(1)} ${y1.toFixed(1)}, ${(x2 + ex * dx).toFixed(1)} ${y2.toFixed(1)}, ${x2.toFixed(1)} ${y2.toFixed(1)}`,
          dot: c.endDot ? [x2, y2] : null,
        });
      }
      const key = JSON.stringify([found, next]);
      if (key !== lastMeasure.current) {
        lastMeasure.current = key;
        setItems(found);
        setWires(next);
      }
    };
    measure();
    // Cards change size as text wraps or answers arrive.
    const ro = new ResizeObserver(measure);
    content.querySelectorAll('[data-canvas-item]').forEach((el) => ro.observe(el));
    return () => ro.disconnect();
    // The connector list is rebuilt by the parent each render; its content,
    // not its identity, is what matters, and layoutKey carries that.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [layoutKey, view.zoom, children]);

  if (apiRef) {
    apiRef.current = {
      viewCenter: () => ({ x: (size.w / 2 - view.x) / view.zoom, y: (size.h / 2 - view.y) / view.zoom }),
      zoom: () => view.zoom,
      shows: (x, y, w, h) => {
        const left = -view.x / view.zoom;
        const top = -view.y / view.zoom;
        return x >= left && y >= top && x + w <= left + size.w / view.zoom && y + h <= top + size.h / view.zoom;
      },
    };
  }

  // The minimap shows the cards and what part of the plane is on screen.
  const bounds = items.reduce(
    (b, it) => ({ x0: Math.min(b.x0, it.x), y0: Math.min(b.y0, it.y), x1: Math.max(b.x1, it.x + it.w), y1: Math.max(b.y1, it.y + it.h) }),
    { x0: 0, y0: 0, x1: BOARD_W, y1: BOARD_H },
  );
  const bw = bounds.x1 - bounds.x0;
  const bh = bounds.y1 - bounds.y0;
  const scale = Math.min(MINI_W / bw, MINI_H / bh);
  const mini = (x: number, y: number, w: number, h: number) => ({
    left: `${(x - bounds.x0) * scale}px`, top: `${(y - bounds.y0) * scale}px`, width: `${Math.max(w * scale, 2)}px`, height: `${Math.max(h * scale, 2)}px`,
  });
  const visible = { x: -view.x / view.zoom, y: -view.y / view.zoom, w: size.w / view.zoom, h: size.h / view.zoom };

  const strokeFor = (tone: ConnectorSpec['tone']) =>
    tone === 'branch' ? { stroke: v('brand'), strokeDasharray: '6 6' }
      : tone === 'source' ? { stroke: v('brandLine') }
        : { stroke: v('nodeLine') };

  return (
    <div
      ref={rootRef}
      className={mergeClasses(s.root, panning && s.panning, !panning && (tool === 'pan' || space) && s.panTool)}
      style={{
        ...style,
        backgroundSize: `${DOT_GAP * view.zoom}px ${DOT_GAP * view.zoom}px`,
        backgroundPosition: `${view.x}px ${view.y}px`,
      }}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onPointerCancel={onPointerUp}
      data-canvas-root=""
      data-zoom={view.zoom}
    >
      <div
        ref={contentRef}
        className={s.content}
        style={{ transform: `translate(${view.x}px, ${view.y}px) scale(${view.zoom})`, width: `${BOARD_W}px`, height: `${BOARD_H}px` }}
      >
        <svg className={s.wires} width={BOARD_W} height={BOARD_H} aria-hidden="true" data-canvas-wires="">
          {wires.map((w) => (
            <g key={w.id} data-wire={w.id}>
              <path d={w.d} fill="none" strokeWidth={2} {...strokeFor(w.tone)} />
              {w.dot && <circle cx={w.dot[0]} cy={w.dot[1]} r={4} fill={v('brand')} />}
            </g>
          ))}
        </svg>
        {children}
      </div>

      {overlays}

      <div className={mergeClasses(s.card, s.zoom)} role="group" aria-label="Zoom" style={size.w < MINIMAP_MIN_W ? { right: 20 } : undefined}>
        <button type="button" className={s.zoomBtn} aria-label="Zoom out" onClick={() => zoomAt(view.zoom - ZOOM_STEP, size.w / 2, size.h / 2)}>−</button>
        <span className={s.zoomValue} aria-live="polite">{Math.round(view.zoom * 100)}%</span>
        <button type="button" className={s.zoomBtn} aria-label="Zoom in" onClick={() => zoomAt(view.zoom + ZOOM_STEP, size.w / 2, size.h / 2)}>+</button>
        <Tooltip content="Back to the whole lesson" relationship="description" withArrow>
          <button type="button" className={mergeClasses(s.zoomBtn, s.fitBtn)} onClick={fitToScreen}>Fit</button>
        </Tooltip>
      </div>

      {size.w >= MINIMAP_MIN_W && <div className={mergeClasses(s.card, s.mini)}>
        <button
          type="button"
          className={s.miniInner}
          aria-label="Minimap: click to move the view there"
          onClick={(e) => {
            const r = (e.currentTarget as HTMLElement).getBoundingClientRect();
            const cx = (e.clientX - r.left) / scale + bounds.x0;
            const cy = (e.clientY - r.top) / scale + bounds.y0;
            moved.current = true;
            setView((cur) => ({ ...cur, x: size.w / 2 - cx * cur.zoom, y: size.h / 2 - cy * cur.zoom }));
          }}
        >
          {items.map((it, i) => (
            <i
              key={i}
              className={mergeClasses(s.miniItem, it.kind === 'lesson' && s.miniLesson, it.kind === 'source' && s.miniSource, it.kind === 'note' && s.miniNote)}
              style={mini(it.x, it.y, it.w, it.h)}
            />
          ))}
          <i className={s.miniView} style={mini(visible.x, visible.y, visible.w, visible.h)} />
        </button>
      </div>}
    </div>
  );
}
