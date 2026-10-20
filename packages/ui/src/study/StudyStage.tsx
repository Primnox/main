/* StudyStage: plays a lesson, beat by beat, the drawing in step with its caption.
 *
 * What it owns: which beat and step is showing, play and pause, the learner's
 * answers to predictions, and the style. What it never does: lay anything out
 * or decide what is correct. Frames arrive with coordinates and predictions
 * arrive with their answer; both were computed by the backend's engines.
 *
 * A prediction holds the lesson: Next and Play stop at it until the learner
 * answers or skips, because the beat after it is the reveal.
 */
import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Body1,
  Button,
  Caption1,
  Spinner,
  Subtitle2,
  ToggleButton,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { BOARD, StudyLinkLine, StudyShape } from './shapes';
import type { StudyFrame, StudyLesson, StudyObject, StudyStyle } from './types';

const ENGINE_NAMES: Record<string, string> = {
  avl: 'AVL engine',
  sorting: 'sorting engine',
  search: 'binary search engine',
  linear: 'stack and queue engine',
  graph: 'graph engine',
};
/* The layout already leaves a margin; this only keeps a wobbly stroke's
   overshoot from being clipped at the edge. */
const PAD = 8;

const useStyles = makeStyles({
  root: {
    display: 'flex',
    flexDirection: 'column',
    rowGap: tokens.spacingVerticalM,
    minWidth: 0,
  },
  header: {
    display: 'flex',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'space-between',
    columnGap: tokens.spacingHorizontalM,
    rowGap: tokens.spacingVerticalS,
  },
  titleBlock: { display: 'flex', flexDirection: 'column', rowGap: tokens.spacingVerticalXXS },
  muted: { color: tokens.colorNeutralForeground3 },
  styles: { display: 'flex', columnGap: tokens.spacingHorizontalXS },
  stage: {
    position: 'relative',
    borderRadius: tokens.borderRadiusXLarge,
    overflow: 'hidden',
    outlineOffset: '2px',
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}` },
  },
  stageBoard: {
    backgroundColor: BOARD.paper,
    backgroundImage: `linear-gradient(${BOARD.grid} 1px, transparent 1px), linear-gradient(90deg, ${BOARD.grid} 1px, transparent 1px)`,
    backgroundSize: '28px 28px',
  },
  stageClean: {
    backgroundColor: tokens.colorNeutralBackground2,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  svg: { display: 'block', width: '100%', height: 'auto', maxHeight: '520px' },
  linksAfterMove: {
    animationName: { from: { opacity: 0 }, to: { opacity: 1 } },
    animationDuration: '250ms',
    animationDelay: '400ms',
    animationFillMode: 'both',
  },
  // Under the board, not over it: as an overlay it covered the last array
  // cells of a wide drawing.
  provenance: { color: tokens.colorNeutralForeground3, marginTop: `-${tokens.spacingVerticalS}` },
  caption: { minHeight: '48px', maxWidth: '68ch' },
  controls: {
    display: 'flex',
    flexWrap: 'wrap',
    alignItems: 'center',
    columnGap: tokens.spacingHorizontalS,
    rowGap: tokens.spacingVerticalS,
  },
  scrub: { display: 'flex', flexWrap: 'wrap', columnGap: '4px', rowGap: '4px', flex: '1 1 160px' },
  dot: {
    width: '22px',
    height: '8px',
    minWidth: '22px',
    padding: 0,
    border: 'none',
    borderRadius: tokens.borderRadiusCircular,
    // Foreground tokens, not strokes: Primnox's dark strokes sit within a few
    // shades of the page and the dots vanished. These clear 3:1 in both themes.
    backgroundColor: tokens.colorNeutralForeground3,
    cursor: 'pointer',
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}`, outlineOffset: '2px' },
  },
  dotDone: { backgroundColor: tokens.colorBrandStroke1 },
  // Wider as well as brighter, so where you are isn't carried by colour alone.
  dotNow: { backgroundColor: tokens.colorBrandForeground2, width: '36px', minWidth: '36px' },
  predict: {
    display: 'flex',
    flexDirection: 'column',
    rowGap: tokens.spacingVerticalS,
    padding: tokens.spacingHorizontalM,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorBrandStroke2}`,
    backgroundColor: tokens.colorBrandBackground2,
  },
  choices: { display: 'flex', flexDirection: 'column', rowGap: tokens.spacingVerticalXS },
  choice: { justifyContent: 'flex-start', textAlign: 'left' },
  pending: {
    display: 'flex',
    alignItems: 'center',
    columnGap: tokens.spacingHorizontalS,
    color: tokens.colorNeutralForeground3,
  },
});

function usePrefersReducedMotion(): boolean {
  const query = '(prefers-reduced-motion: reduce)';
  const [reduced, setReduced] = useState(() =>
    typeof window !== 'undefined' && !!window.matchMedia?.(query).matches);
  useEffect(() => {
    const mql = window.matchMedia?.(query);
    if (!mql) return;
    const onChange = () => setReduced(mql.matches);
    mql.addEventListener?.('change', onChange);
    return () => mql.removeEventListener?.('change', onChange);
  }, []);
  return reduced;
}

export interface StudyStageProps {
  lesson: StudyLesson;
  /* Controlled style; omit to let the stage keep its own (whiteboard first). */
  style?: StudyStyle;
  onStyleChange?: (style: StudyStyle) => void;
  initialBeat?: number;
  autoPlay?: boolean;
  /* Where the learner is, for saving progress and resuming there later. */
  onBeatChange?: (index: number) => void;
  /* Predictions already answered (beat index -> choice), for resuming. */
  initialAnswers?: Record<number, number>;
  /* Reports an answer so it can be graded and kept; the stage still shows the
     verdict at once from the plan, which holds the engine-checked answer. */
  onAnswer?: (beat: number, choice: number) => void;
  /* More beats are still being written; the end of what has arrived is not
     the end of the lesson. Pass `key={lessonId}` so a different lesson starts
     fresh rather than inheriting this one's place. */
  pending?: boolean;
  /* Objects picked to ask about. With onSelect, objects become buttons:
     click or Enter toggles one, Esc clears them all. */
  selected?: string[];
  onSelect?: (ids: string[]) => void;
  /* Numbered markers for answers attached to objects. */
  pins?: { id: string; label: string }[];
}

export function StudyStage({
  lesson, style: controlled, onStyleChange, initialBeat = 0, autoPlay = false, onBeatChange,
  initialAnswers, onAnswer, pending = false, selected = [], onSelect, pins = [],
}: StudyStageProps) {
  const s = useStyles();
  const reduced = usePrefersReducedMotion();
  const [own, setOwn] = useState<StudyStyle>('whiteboard');
  const style = controlled ?? own;
  const setStyle = (next: StudyStyle) => (onStyleChange ? onStyleChange(next) : setOwn(next));

  // Beats can be saved out of order while they are written; play them in order.
  const beats = useMemo(() => [...lesson.beats].sort((a, b) => a.index - b.index), [lesson.beats]);
  const [beatIndex, setBeatIndex] = useState(Math.min(Math.max(initialBeat, 0), Math.max(beats.length - 1, 0)));
  const [stepIndex, setStepIndex] = useState(0);
  const [playing, setPlaying] = useState(autoPlay);
  const [answers, setAnswers] = useState<Record<number, number | 'skipped'>>(() => ({ ...initialAnswers }));

  useEffect(() => {
    onBeatChange?.(beatIndex);
    // Reporting the beat, not re-subscribing when the parent passes a new
    // function each render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [beatIndex]);

  const current = beats[beatIndex];
  const frames = current?.frames ?? [];
  const frame: StudyFrame | undefined = frames[Math.min(stepIndex, frames.length - 1)];
  const predict = current?.beat.predict ?? null;
  const waiting = !!predict && answers[beatIndex] === undefined;
  const atEnd = beatIndex >= beats.length - 1 && stepIndex >= frames.length - 1;

  /* One scale for the whole lesson, so the drawing doesn't zoom as it grows. */
  const view = useMemo(() => {
    let w = 0;
    let h = 0;
    for (const b of beats) for (const f of b.frames) { w = Math.max(w, f.width); h = Math.max(h, f.height); }
    const contentW = Math.max(w, 320);
    return { contentW, w: contentW + PAD * 2, h: Math.max(h, 200) + PAD * 2 };
  }, [beats]);
  /* Each frame is laid out from the left margin; centring it in the
     lesson-wide board lets a growing tree grow from the middle. */
  const dx = frame ? Math.round((view.contentW - frame.width) / 2) : 0;

  /* Where everything was before this frame. Anything new draws its stroke in;
     if anything already shown moved, edges fade back in once the nodes have
     glided, rather than snapping to where the nodes are going. */
  const shownBefore = useRef<Map<string, string>>(new Map());
  const { appearing, moved } = useMemo(() => {
    const prev = shownBefore.current;
    const fresh = new Set<string>();
    let shifted = false;
    for (const o of frame?.objects ?? []) {
      const at = prev.get(o.id);
      if (at === undefined) fresh.add(o.id);
      else if (at !== `${o.x + dx},${o.y}`) shifted = true;
    }
    return { appearing: fresh, moved: shifted };
    // Keyed to the step shown, not the frame object: a parent re-rendering
    // with a fresh copy of the same lesson must not cut a draw-in short.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [beatIndex, stepIndex, dx]);
  useEffect(() => {
    shownBefore.current = new Map((frame?.objects ?? []).map((o) => [o.id, `${o.x + dx},${o.y}`]));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [beatIndex, stepIndex, dx]);

  const goTo = (beat: number, step = 0) => {
    setBeatIndex(Math.min(Math.max(beat, 0), beats.length - 1));
    setStepIndex(step);
  };
  const next = () => {
    if (stepIndex < frames.length - 1) setStepIndex(stepIndex + 1);
    else if (!waiting && beatIndex < beats.length - 1) goTo(beatIndex + 1);
  };
  const previous = () => {
    if (stepIndex > 0) setStepIndex(stepIndex - 1);
    else if (beatIndex > 0) goTo(beatIndex - 1, Math.max((beats[beatIndex - 1]?.frames.length ?? 1) - 1, 0));
  };

  /* Playback: steps at their offsets, beats at their duration, and a stop at
     any prediction the learner hasn't answered. */
  useEffect(() => {
    if (!playing || !current) return;
    const offsets = current.step_offsets?.length ? current.step_offsets : [0];
    const lastStep = stepIndex >= frames.length - 1;
    if (lastStep && (waiting || beatIndex >= beats.length - 1)) {
      setPlaying(false);
      return;
    }
    const delay = lastStep
      ? Math.max((current.duration_s ?? 0) - (offsets[stepIndex] ?? 0), 0.4)
      : Math.max((offsets[stepIndex + 1] ?? 0) - (offsets[stepIndex] ?? 0), 0.4);
    const timer = window.setTimeout(next, delay * 1000);
    return () => window.clearTimeout(timer);
    // `next` closes over the same state these deps describe.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, beatIndex, stepIndex, waiting, current]);

  const byId = useMemo(() => {
    const map = new Map<string, StudyObject>();
    for (const o of frame?.objects ?? []) map.set(o.id, o);
    return map;
  }, [frame]);
  const highlighted = new Set(frame?.highlight ?? []);
  const toggle = (id: string) =>
    onSelect?.(selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id]);
  // Several answers can attach to one object; its pin lists them all.
  const pinLabels = useMemo(() => {
    const map = new Map<string, string>();
    for (const p of pins) map.set(p.id, map.has(p.id) ? `${map.get(p.id)},${p.label}` : p.label);
    return map;
  }, [pins]);

  const answered = answers[beatIndex];
  const engineName = lesson.engine ? ENGINE_NAMES[lesson.engine.name] ?? `${lesson.engine.name} engine` : null;

  if (!current || !frame) {
    return <Body1 className={s.muted}>This lesson has nothing to show yet.</Body1>;
  }

  return (
    <section className={s.root} aria-label={`Lesson: ${lesson.title}`}>
      <div className={s.header}>
        <div className={s.titleBlock}>
          <Subtitle2>{lesson.title}</Subtitle2>
          <Caption1 className={s.muted}>Step {beatIndex + 1} of {beats.length}</Caption1>
        </div>
        <div className={s.styles} role="group" aria-label="Drawing style">
          <ToggleButton size="small" checked={style === 'whiteboard'} onClick={() => setStyle('whiteboard')}>Whiteboard</ToggleButton>
          <ToggleButton size="small" checked={style === 'clean'} onClick={() => setStyle('clean')}>Clean</ToggleButton>
        </div>
      </div>

      <div
        className={mergeClasses(s.stage, style === 'whiteboard' ? s.stageBoard : s.stageClean)}
        tabIndex={0}
        role="group"
        aria-label="Drawing. Use the left and right arrow keys to step through the lesson."
        aria-keyshortcuts="ArrowLeft ArrowRight"
        onKeyDown={(e) => {
          if (e.key === 'ArrowRight') { e.preventDefault(); next(); }
          if (e.key === 'ArrowLeft') { e.preventDefault(); previous(); }
          if (e.key === 'Escape' && onSelect && selected.length) { e.preventDefault(); onSelect([]); }
        }}
      >
        <svg
          className={s.svg}
          viewBox={`${-PAD} ${-PAD} ${view.w} ${view.h}`}
          role="img"
          aria-label={current.beat.say}
        >
          <g
            data-frame-offset={dx}
            style={{
              transform: `translate(${dx}px, 0px)`,
              transition: reduced ? undefined : 'transform 450ms cubic-bezier(0.2, 0.8, 0.2, 1)',
            }}
          >
            <g
              key={`links:${beatIndex}:${stepIndex}`}
              className={moved && !reduced ? s.linksAfterMove : undefined}
              data-links-delayed={moved && !reduced ? 'true' : 'false'}
            >
              {frame.links.map((link) => {
                const from = byId.get(link.src);
                const to = byId.get(link.dst);
                return from && to
                  ? <StudyLinkLine key={`${link.kind}:${link.src}>${link.dst}`} link={link} from={from} to={to} style={style} />
                  : null;
              })}
            </g>
            {frame.objects.map((obj) => (
              <StudyShape
                key={obj.id}
                obj={obj}
                style={style}
                highlighted={highlighted.has(obj.id)}
                appearing={appearing.has(obj.id)}
                reduced={reduced}
                selected={selected.includes(obj.id)}
                onToggle={onSelect ? toggle : undefined}
                pin={pinLabels.get(obj.id)}
              />
            ))}
          </g>
        </svg>
      </div>
      <Caption1 className={s.provenance}>
        {engineName ? `Computed by the ${engineName}` : 'Drawn from the lesson plan'}
      </Caption1>

      <Body1 className={s.caption} aria-live="polite">{current.beat.say}</Body1>

      {predict && (
        <div className={s.predict} role="group" aria-label="Predict before you see it">
          <Subtitle2>Predict before you see it</Subtitle2>
          <Body1>{predict.question}</Body1>
          <div className={s.choices}>
            {predict.choices.map((c, i) => (
              <Button
                key={c.text}
                className={s.choice}
                appearance={answered === i ? 'primary' : 'secondary'}
                aria-pressed={answered === i}
                disabled={answered !== undefined}
                onClick={() => { setAnswers({ ...answers, [beatIndex]: i }); onAnswer?.(beatIndex, i); }}
              >
                {c.text}
              </Button>
            ))}
          </div>
          {answered === undefined ? (
            <Button appearance="subtle" onClick={() => setAnswers({ ...answers, [beatIndex]: 'skipped' })}>Skip</Button>
          ) : (
            <Body1 aria-live="polite">
              {answered === 'skipped'
                ? `The answer: ${predict.choices[predict.answer]?.text}.`
                : answered === predict.answer
                  ? 'Right. Watch it happen next.'
                  : `Not quite. The answer is ${predict.choices[predict.answer]?.text}. Watch why next.`}
            </Body1>
          )}
        </div>
      )}

      <div className={s.controls}>
        <Button onClick={previous} disabled={beatIndex === 0 && stepIndex === 0} aria-label="Previous step">Previous</Button>
        <Button
          appearance="primary"
          onClick={() => setPlaying(!playing)}
          disabled={!playing && (atEnd || (waiting && stepIndex >= frames.length - 1))}
        >
          {playing ? 'Pause' : 'Play'}
        </Button>
        <Button onClick={next} disabled={atEnd || (waiting && stepIndex >= frames.length - 1)} aria-label="Next step">Next</Button>
        <div className={s.scrub} role="group" aria-label="Lesson steps">
          {beats.map((b, i) => (
            <button
              key={b.index}
              type="button"
              aria-label={`Go to step ${i + 1}`}
              aria-current={i === beatIndex ? 'step' : undefined}
              className={mergeClasses(s.dot, i < beatIndex && s.dotDone, i === beatIndex && s.dotNow)}
              onClick={() => goTo(i)}
            />
          ))}
        </div>
      </div>
      {pending && atEnd && (
        <div className={s.pending} role="status">
          <Spinner size="extra-tiny" />
          <Caption1>Writing the next step…</Caption1>
        </div>
      )}
    </section>
  );
}
