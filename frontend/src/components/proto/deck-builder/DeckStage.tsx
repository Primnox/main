import { memo, useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { makeStyles, tokens } from '@fluentui/react-components';
import { AgentCursor } from './AgentCursor';
import { CANVAS, SLIDE_FONTS, type Finding, type SceneBox, type SceneSlide } from './scene';
import {
  FIRST_GAP_GUESS, actionsForFindings, actionsForSlide, atSpeed, catchUpSpeed,
  nextGap, paceFor, seeded, totalMs, type Action, type Point,
} from './timeline';

/* ── Drawing a slide ───────────────────────────────────────────────────────
 * One component draws a slide at any size, fully built or part-way. The
 * finished deck, the thumbnails and the live stage are all this, so a
 * thumbnail can never disagree with the slide it stands for. */

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

export type BoxState = { drawn: number; typed: number };
export const FULL: BoxState = { drawn: 1, typed: Number.POSITIVE_INFINITY };

function units(box: SceneBox): string[] {
  if (box.kind === 'title' || box.kind === 'metric') return [...(box.text ?? '')];
  if (box.kind === 'bullets') return (box.lines ?? []).flatMap((l, i) => [...l.split(' ').map((w) => w + ' '), ...(i < (box.lines?.length ?? 0) - 1 ? ['\n'] : [])]);
  return (box.text ?? '').split(' ').map((w) => w + ' ');
}

function BoxView({ box, state, scale, caret }: {
  box: SceneBox; state: BoxState; scale: number; caret: boolean;
}) {
  if (state.drawn <= 0) return null;
  const dragging = state.drawn < 1;
  const shown = units(box).slice(0, state.typed).join('');
  const style: React.CSSProperties = {
    position: 'absolute',
    left: box.x * scale,
    top: box.y * scale,
    width: box.w * scale * (dragging ? state.drawn : 1),
    height: box.h * scale * (dragging ? state.drawn : 1),
    boxSizing: 'border-box',
    backgroundColor: dragging ? undefined : box.fill,
    border: !dragging && box.stroke ? `${(box.strokeWidth ?? 1) * scale}px solid ${box.stroke}` : undefined,
    // The build's own marks are the cursor's colour, not the slide's.
    outline: dragging ? '1px dashed #8E95E1' : undefined,
    borderRadius: box.shape === 'ellipse' ? '50%' : (box.radius ?? 0) * scale,
    opacity: dragging ? 1 : box.opacity ?? 1,
    color: box.color,
    fontFamily: SLIDE_FONTS[box.font],
    fontWeight: box.weight ?? 400,
    fontSize: box.size * scale,
    lineHeight: box.lineHeight ?? (box.kind === 'title' || box.kind === 'metric' ? 1.1 : 1.35),
    letterSpacing: box.tracking ? `${box.tracking}em` : undefined,
    textTransform: box.upper ? 'uppercase' : undefined,
    textAlign: box.align ?? 'left',
    whiteSpace: 'pre-wrap',
    transition: 'background-color 150ms ease-out, opacity 150ms ease-out',
  };
  if (box.kind === 'bullets') {
    const lines = shown.split('\n');
    return (
      <div style={style}>
        {lines.map((line, i) => (
          <div key={i} style={{ display: 'flex', gap: 12 * scale, marginBottom: 10 * scale }}>
            <span style={{ color: box.marker ?? box.color }}>•</span>
            <span>{line}{caret && i === lines.length - 1 ? <Caret /> : null}</span>
          </div>
        ))}
      </div>
    );
  }
  return <div style={style}>{shown}{caret ? <Caret /> : null}</div>;
}

function Caret() {
  return <span style={{ display: 'inline-block', width: '0.06em', height: '0.9em', marginLeft: '0.04em', verticalAlign: '-0.1em', backgroundColor: '#8E95E1' }} />;
}

export const SlideView = memo(function SlideView({ slide, width, states, typing, circles }: {
  slide: SceneSlide;
  width: number;
  states?: Record<string, BoxState>;
  typing?: string | null;
  circles?: { boxId: string; progress: number; label: string }[];
}) {
  const scale = width / CANVAS.w;
  /* The checker's marks must be visible on the slide they sit on: Fluent's
     dark-theme warning orange is 1.85:1 on the paper theme, so a light slide
     gets the light-theme pair. */
  const light = luminance(slide.bg) > 0.5;
  const ring = light ? '#bc4b09' : '#faa06b';
  const chipBg = light ? '#fff9f5' : '#4a1e04';
  return (
    <div style={{ position: 'relative', width, height: CANVAS.h * scale, backgroundColor: slide.bg, overflow: 'hidden' }}>
      {slide.boxes.map((b) => (
        <BoxView key={b.id} box={b} scale={scale} state={states?.[b.id] ?? FULL} caret={typing === b.id} />
      ))}
      {circles?.map((c) => {
        const b = slide.boxes.find((x) => x.id === c.boxId);
        if (!b) return null;
        const pad = 14;
        const w = (b.w + pad * 2) * scale;
        const h = (b.h + pad * 2) * scale;
        const perim = Math.PI * (w + h) / 2 * 1.1;
        return (
          <div key={c.boxId}>
            <svg style={{ position: 'absolute', left: (b.x - pad) * scale, top: (b.y - pad) * scale, overflow: 'visible' }} width={w} height={h}>
              <ellipse cx={w / 2} cy={h / 2} rx={w / 2} ry={h / 2} fill="none" stroke={ring} strokeWidth={2}
                       strokeDasharray={perim} strokeDashoffset={perim * (1 - c.progress)} />
            </svg>
            {c.progress >= 1 && (
              <span style={{ position: 'absolute', left: (b.x + b.w - 180) * scale, top: (b.y - pad) * scale - 22, padding: '2px 8px', borderRadius: 9, background: chipBg, color: ring, font: `600 11px/16px ${SLIDE_FONTS.body}`, whiteSpace: 'nowrap' }}>
                {c.label}
              </span>
            )}
          </div>
        );
      })}
    </div>
  );
});

/* ── Playing the build ─────────────────────────────────────────────────── */

export type Job =
  | { kind: 'slide'; slide: SceneSlide }
  | { kind: 'check'; slide: SceneSlide; findings: Finding[] }
  | { kind: 'fix'; slide: SceneSlide; boxIds: string[] };

const easeOut = (t: number) => 1 - Math.pow(1 - t, 3);          // ≈ Fluent curveDecelerateMid
const easeInOut = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

function frames(ms: number, onFrame: (t: number) => void, cancelled: () => boolean): Promise<void> {
  return new Promise((resolve) => {
    if (ms <= 0) { onFrame(1); resolve(); return; }
    const start = performance.now();
    const tick = (now: number) => {
      if (cancelled()) { resolve(); return; }
      const t = Math.min(1, (now - start) / ms);
      onFrame(t);
      if (t < 1) requestAnimationFrame(tick); else resolve();
    };
    requestAnimationFrame(tick);
  });
}

export function useDeckPlayer({ instant, onJobStart, onJobDone }: {
  instant: boolean;
  onJobStart?: (job: Job) => void;
  onJobDone?: (job: Job) => void;
}) {
  const [slide, setSlide] = useState<SceneSlide | null>(null);
  const [states, setStates] = useState<Record<string, BoxState>>({});
  const [cursorVisible, setCursorVisible] = useState(false);
  /* Position and press state live in refs and are painted straight onto the
     cursor element by the stage (see AgentCursor). Only visibility is state. */
  const cursorPos = useRef({ x: 900, y: 500, pressed: false });
  const paint = useRef<(() => void) | null>(null);
  const setCursor = useCallback((c: { x?: number; y?: number; pressed?: boolean; visible?: boolean }) => {
    cursorPos.current = {
      x: c.x ?? cursorPos.current.x,
      y: c.y ?? cursorPos.current.y,
      pressed: c.pressed ?? cursorPos.current.pressed,
    };
    if (c.visible !== undefined) setCursorVisible(c.visible);
    paint.current?.();
  }, []);
  const [typing, setTyping] = useState<string | null>(null);
  const [circles, setCircles] = useState<{ boxId: string; progress: number; label: string }[]>([]);
  const slideRef = useRef<SceneSlide | null>(null);
  const queue = useRef<Job[]>([]);
  const running = useRef(false);
  const generation = useRef(0);
  const instantRef = useRef(instant);
  instantRef.current = instant;
  const rand = useRef(seeded(7));
  const at = useRef<Point>({ x: 900, y: 500 });
  const onDone = useRef(onJobDone);
  onDone.current = onJobDone;
  const onStart = useRef(onJobStart);
  onStart.current = onJobStart;

  const finishInstantly = useCallback((job: Job) => {
    if (job.kind === 'slide' || job.kind === 'fix') {
      setSlide(job.slide);
      setStates(Object.fromEntries(job.slide.boxes.map((b) => [b.id, FULL])));
    }
    setCircles([]);
    setTyping(null);
    setCursor({ visible: false });
    onDone.current?.(job);
  }, [setCursor]);

  const run = useCallback(async (actions: Action[], gen: number) => {
    const dead = () => gen !== generation.current || instantRef.current;
    for (const a of actions) {
      if (dead()) return;
      if (a.kind === 'move') {
        const from = at.current;
        const to = a.to;
        const dx = to.x - from.x; const dy = to.y - from.y;
        // Control point off the straight line: a hand moves in a curve.
        const cx = from.x + dx / 2 - dy * a.arc;
        const cy = from.y + dy / 2 + dx * a.arc;
        await frames(a.ms, (t) => {
          const e = easeOut(t);
          const x = (1 - e) ** 2 * from.x + 2 * (1 - e) * e * cx + e * e * to.x;
          const y = (1 - e) ** 2 * from.y + 2 * (1 - e) * e * cy + e * e * to.y;
          setCursor({ x, y, pressed: false });
        }, dead);
        setCursor({ visible: true });
        // Overshoot and settle: 4pt past, then back. Scaled with the move, so
        // a fast build does not spend its time settling.
        const len = Math.hypot(dx, dy) || 1;
        const ox = to.x + (dx / len) * 4; const oy = to.y + (dy / len) * 4;
        await frames(Math.min(90, a.ms * 0.25), (t) => {
          setCursor({ x: ox + (to.x - ox) * t, y: oy + (to.y - oy) * t });
        }, dead);
        at.current = to;
      } else if (a.kind === 'press') {
        setCursor({ pressed: true });
        await frames(a.ms, () => undefined, dead);
      } else if (a.kind === 'drag') {
        const box = slideRef.current?.boxes.find((b) => b.id === a.boxId);
        if (!box) continue;
        await frames(a.ms, (t) => {
          const e = easeInOut(t);
          setStates((s) => ({ ...s, [a.boxId]: { drawn: Math.max(0.02, e), typed: 0 } }));
          setCursor({ x: box.x + box.w * e, y: box.y + box.h * e, pressed: true });
        }, dead);
        setCursor({ pressed: false });
        at.current = { x: box.x + box.w, y: box.y + box.h };
      } else if (a.kind === 'type') {
        setTyping(a.boxId);
        let shown = -1;
        await frames(a.ms, (t) => {
          // Re-render only when another letter or word appears.
          const n = Math.ceil(a.units * t);
          if (n !== shown) {
            shown = n;
            setStates((s) => ({ ...s, [a.boxId]: { drawn: 1, typed: n } }));
          }
        }, dead);
        setTyping(null);
      } else if (a.kind === 'pause') {
        await frames(a.ms, () => undefined, dead);
      } else if (a.kind === 'circle') {
        await frames(a.ms, (t) => {
          setCircles([{ boxId: a.boxId, progress: easeOut(t), label: a.label }]);
        }, dead);
      } else if (a.kind === 'burst') {
        const boxes = (slideRef.current?.boxes ?? []).filter((b) => a.boxIds.includes(b.id));
        const total = boxes.map((b) => units(b).length);
        let last = -1;
        await frames(a.ms, (t) => {
          const step = Math.ceil(t * 8);           // eight re-renders, not one per frame
          if (step === last) return;
          last = step;
          setStates((s) => {
            const next = { ...s };
            boxes.forEach((b, i) => { next[b.id] = { drawn: 1, typed: Math.ceil(total[i] * t) }; });
            return next;
          });
        }, dead);
      } else if (a.kind === 'clear') {
        setCircles([]);
        setStates((s) => ({ ...s, [a.boxId]: { drawn: 1, typed: 0 } }));
      }
    }
  }, [setCursor]);

  const pump = useCallback(async () => {
    if (running.current) return;
    running.current = true;
    while (queue.current.length) {
      const job = queue.current.shift()!;
      const gen = generation.current;
      onStart.current?.(job);
      if (instantRef.current) { finishInstantly(job); continue; }
      const speed = catchUpSpeed(queue.current.length + 1);
      if (job.kind === 'slide') {
        slideRef.current = job.slide;
        setSlide(job.slide);
        setStates(Object.fromEntries(job.slide.boxes.filter((b) => b.chrome).map((b) => [b.id, FULL])));
        const normal = actionsForSlide(job.slide, at.current, { speed: 1, rand: rand.current });
        const pace = paceFor(totalMs(normal), gap.current, queue.current.length + 1, normal.length);
        setPaceShown(pace);
        await run(atSpeed(normal, pace), gen);
      } else if (job.kind === 'check') {
        await run(actionsForFindings(job.slide, job.findings, { speed }), gen);
      } else {
        slideRef.current = job.slide;
        setSlide(job.slide);
        const boxes = job.slide.boxes.filter((b) => job.boxIds.includes(b.id));
        const actions: Action[] = boxes.flatMap((b) => [
          { kind: 'move', to: { x: b.x + 4, y: b.y + 4 }, ms: 320 / speed, arc: 0.08 } as Action,
          { kind: 'type', boxId: b.id, units: units(b).length, ms: (units(b).length / 11) * 1000 / speed } as Action,
        ]);
        await run(actions, gen);
      }
      if (instantRef.current) finishInstantly(job); else onDone.current?.(job);
    }
    running.current = false;
  }, [finishInstantly, run]);

  // How fast slides are really arriving, so the drawing can keep pace.
  const gap = useRef(FIRST_GAP_GUESS);
  const lastArrival = useRef<number | null>(null);
  const push = useCallback((job: Job) => {
    if (job.kind === 'slide') {
      const now = performance.now();
      if (lastArrival.current !== null) gap.current = nextGap(gap.current, now - lastArrival.current);
      lastArrival.current = now;
    }
    queue.current.push(job);
    void pump();
  }, [pump]);

  /* Skip: whatever is mid-animation lands in its final state, and so does
     everything already queued. `instant` staying true afterwards is what
     makes Skip sticky for the rest of this deck. */
  useLayoutEffect(() => {
    if (!instant) return;
    generation.current += 1;
    const pending = queue.current.splice(0);
    const current = slideRef.current;
    if (current) {
      setStates(Object.fromEntries(current.boxes.map((b) => [b.id, FULL])));
    }
    setCircles([]);
    setTyping(null);
    setCursor({ visible: false });
    for (const job of pending) finishInstantly(job);
  }, [instant, finishInstantly, setCursor]);

  /* Stop: every slide that has ARRIVED is complete data, so it lands whole.
     Nothing is left half-drawn and nothing further is drawn. */
  const flush = useCallback(() => {
    generation.current += 1;
    const pending = queue.current.splice(0);
    running.current = false;
    const current = slideRef.current;
    if (current) setStates(Object.fromEntries(current.boxes.map((b) => [b.id, FULL])));
    setCircles([]); setTyping(null);
    setCursor({ visible: false });
    for (const job of pending) finishInstantly(job);
  }, [finishInstantly, setCursor]);

  const reset = useCallback(() => {
    generation.current += 1;
    queue.current = [];
    running.current = false;
    rand.current = seeded(7);
    gap.current = FIRST_GAP_GUESS;
    lastArrival.current = null;
    at.current = { x: 900, y: 500 };
    slideRef.current = null;
    setSlide(null); setStates({}); setCircles([]); setTyping(null);
    setCursor({ x: 900, y: 500, pressed: false, visible: false });
  }, [setCursor]);

  const show = useCallback((s: SceneSlide) => {
    slideRef.current = s;
    setSlide(s);
    setStates(Object.fromEntries(s.boxes.map((b) => [b.id, FULL])));
  }, []);

  const [queued, setQueued] = useState(0);
  const [paceShown, setPaceShown] = useState(1);
  useEffect(() => {
    const id = window.setInterval(() => setQueued(queue.current.length), 200);
    return () => window.clearInterval(id);
  }, []);

  return { slide, states, cursorVisible, cursorPos, paint, typing, circles, push, reset, show, flush,
           queued, pace: paceShown };
}

const useStyles = makeStyles({
  stage: {
    position: 'relative',
    width: '100%',
    aspectRatio: '16 / 9',
    borderRadius: tokens.borderRadiusLarge,
    overflow: 'hidden',
    backgroundColor: tokens.colorNeutralBackground3,
    boxShadow: tokens.shadow4,
  },
  empty: {
    position: 'absolute',
    inset: 0,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    color: tokens.colorNeutralForeground3,
    fontSize: tokens.fontSizeBase200,
  },
});

export function DeckStage({ player, placeholder, still }: {
  player: ReturnType<typeof useDeckPlayer>;
  placeholder?: React.ReactNode;
  // A finished deck: the stage is a viewer and draws this slide as it is.
  still?: SceneSlide;
}) {
  const s = useStyles();
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setWidth(e.contentRect.width));
    ro.observe(el);
    setWidth(el.getBoundingClientRect().width);
    return () => ro.disconnect();
  }, []);
  const scale = width / CANVAS.w;
  const live = player;
  const slide = still ?? live.slide;
  const states = still ? undefined : live.states;
  const { cursorVisible, typing, circles } = live;
  const cursorEl = useRef<HTMLDivElement>(null);
  const scaleRef = useRef(scale);
  scaleRef.current = scale;
  useLayoutEffect(() => {
    const draw = () => {
      const el = cursorEl.current;
      if (!el) return;
      const { x, y, pressed } = live.cursorPos.current;
      el.style.transform =
        `translate(${x * scaleRef.current}px, ${y * scaleRef.current}px) scale(${pressed ? 0.9 : 1})`;
    };
    live.paint.current = draw;
    draw();
  });
  return (
    <div ref={ref} className={s.stage} data-slide={slide?.index ?? 'none'} data-width={Math.round(width)}>
      {slide && width > 0 ? (
        <SlideView slide={slide} width={width} states={states} typing={still ? null : typing}
                   circles={still ? [] : circles} />
      ) : (
        <div className={s.empty}>{placeholder}</div>
      )}
      {!still && cursorVisible && width > 0 && <AgentCursor ref={cursorEl} />}
    </div>
  );
}
