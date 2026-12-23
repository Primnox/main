/* StudyStage: the lesson card and its prediction card, as the design board's
 * lesson canvas draws them.
 *
 * What it owns: which beat and step is showing, play and pause, the learner's
 * answers to predictions, and the "try your own value" box. What it never
 * does: lay anything out or decide what is correct. Frames arrive with
 * coordinates and predictions arrive with their answer; both were computed by
 * the backend's engines.
 *
 * A prediction holds the lesson: Next and Play stop at it until the learner
 * answers or skips, because the beat after it is the reveal.
 */
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { Button, Tooltip, makeStyles, mergeClasses } from '@fluentui/react-components';
import { GooSpinner } from '../components/GooSpinner';
import { PnxSpeaker16 } from '../icons';
import { BOARD, StudyLinkLine, StudyShape } from './shapes';
import { StudyChoices } from './StudyChoices';
import { CARD_W, fitFrame } from './StudyFigure';
import { usePrefersReducedMotion } from './motion';
import { STUDY_FONT, STUDY_MONO, useStudyVars, v } from './palette';
import type { StudyFrame, StudyLesson, StudyObject, StudyStyle } from './types';

const ENGINE_NAMES: Record<string, string> = {
  avl: 'AVL engine',
  sorting: 'sorting engine',
  search: 'binary search engine',
  linear: 'stack and queue engine',
  graph: 'graph engine',
  maths: 'maths engine',
};
/* Engines that lay out what the model said rather than compute it. */
const GENERAL = new Set(['diagram', 'sequence']);

/* The lesson card's title: what is drawn, not the lesson's whole name. */
export function engineTitle(lesson: StudyLesson): string {
  const engine = lesson.engine as { name?: string; params?: Record<string, unknown>; ops?: { op?: string; args?: Record<string, unknown> }[] } | null;
  switch (engine?.name) {
    case 'avl': return 'AVL tree';
    case 'search': return 'Binary search';
    case 'graph': return 'Graph';
    case 'linear': return engine.params?.kind === 'queue' ? 'Queue'
      : engine.params?.kind === 'both' ? 'Stack and queue' : 'Stack';
    case 'sorting': {
      const algo = String(engine.ops?.[0]?.args?.algorithm ?? 'insertion');
      return `${algo[0].toUpperCase()}${algo.slice(1)} sort`;
    }
    case 'maths': return engine.ops?.some((o) => o.op === 'plot') ? 'Function plot' : 'Worked steps';
    default: return lesson.title;
  }
}

/* The board sets a caption's first sentence in full weight and the rest
   quieter: the lead says what happened, the rest says why. */
export function splitLead(text: string): [string, string] {
  const m = text.match(/^(.+?[.!?])\s+([\s\S]+)$/);
  return m ? [m[1], m[2]] : [text, ''];
}

const DRAWING_H = 228;
/* A hand-drawn lesson keeps every picture on the board as it builds up, so
   it gets a taller board: at 228 six sketches shrank to thumbnails. */
const SKETCH_DRAWING_H = 340;
const useStyles = makeStyles({
  root: {
    width: `${CARD_W}px`,
    maxWidth: '100%',
    display: 'flex',
    flexDirection: 'column',
    fontFamily: STUDY_FONT,
    color: v('text'),
  },
  card: {
    position: 'relative',
    backgroundColor: v('card'),
    border: `1px solid ${v('focusBorder')}`,
    borderRadius: '16px',
    boxShadow: v('cardShadow'),
  },
  lesson: { minHeight: '404px', display: 'flex', flexDirection: 'column' },
  head: {
    height: '52px',
    flex: 'none',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: '0 16px',
    borderBottom: `1px solid ${v('rule')}`,
  },
  headLeft: { display: 'flex', alignItems: 'center', columnGap: '10px', minWidth: 0 },
  title: { fontWeight: 600, fontSize: '14px', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' },
  step: { fontFamily: STUDY_MONO, fontWeight: 500, fontSize: '12px', color: v('text3'), whiteSpace: 'nowrap' },
  chip: {
    display: 'inline-flex',
    alignItems: 'center',
    columnGap: '6px',
    height: '24px',
    padding: '0 10px',
    borderRadius: '12px',
    fontSize: '12px',
    whiteSpace: 'nowrap',
    backgroundColor: v('brandChip'),
    color: v('brandText'),
  },
  drawing: {
    position: 'relative',
    height: `${DRAWING_H}px`,
    flex: 'none',
    outlineStyle: 'none',
    ':focus-visible': { boxShadow: `inset 0 0 0 2px ${v('brand')}` },
  },
  drawingBoard: {
    backgroundColor: BOARD.paper,
    backgroundImage: `linear-gradient(${BOARD.grid} 1px, transparent 1px), linear-gradient(90deg, ${BOARD.grid} 1px, transparent 1px)`,
    backgroundSize: '28px 28px',
  },
  svg: { display: 'block', width: '100%', height: '100%' },
  linksAfterMove: {
    animationName: { from: { opacity: 0 }, to: { opacity: 1 } },
    animationDuration: '250ms',
    animationDelay: '400ms',
    animationFillMode: 'both',
    '@media (prefers-reduced-motion: reduce)': { animationName: 'none' },
  },
  caption: { margin: 0, padding: '0 18px', fontSize: '15px', lineHeight: '23px', color: v('text') },
  lead: { fontWeight: 600 },
  rest: { color: v('text2') },
  controls: {
    marginTop: 'auto',
    padding: '14px 16px',
    display: 'flex',
    alignItems: 'center',
    columnGap: '10px',
  },
  ctl: {
    minWidth: '34px',
    width: '34px',
    height: '34px',
    padding: 0,
    borderRadius: '12px',
    border: 'none',
    backgroundColor: v('raised'),
    color: v('text3'),
    ':hover': { backgroundColor: v('raised'), color: v('text') },
    ':hover:active': { backgroundColor: v('raised'), color: v('text') },
  },
  ctlOn: { backgroundColor: v('brandChip'), color: v('brandText'), ':hover': { backgroundColor: v('brandChip'), color: v('brandText') } },
  play: {
    backgroundColor: v('brand'),
    color: v('onBrand'),
    ':hover': { backgroundColor: v('brand'), color: v('onBrand'), opacity: 0.92 },
    ':hover:active': { backgroundColor: v('brand'), color: v('onBrand') },
  },
  bars: { flex: 1, display: 'flex', columnGap: '4px', minWidth: 0 },
  bar: {
    flex: 1,
    minWidth: '6px',
    height: '16px',
    padding: '6px 0',
    border: 'none',
    backgroundColor: 'transparent',
    backgroundClip: 'content-box',
    cursor: 'pointer',
    borderRadius: '2px',
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '2px' },
  },
  barFuture: { backgroundColor: v('line') },
  barDone: { backgroundColor: v('brand') },
  barNow: { backgroundColor: v('text') },
  tryLabel: { display: 'flex', alignItems: 'center', columnGap: '6px', fontSize: '12px', color: v('text3') },
  tryInput: {
    width: '44px',
    height: '30px',
    boxSizing: 'border-box',
    borderRadius: '8px',
    border: `1px solid ${v('line')}`,
    backgroundColor: v('input'),
    color: v('text'),
    textAlign: 'center',
    fontFamily: STUDY_MONO,
    fontWeight: 600,
    fontSize: '13px',
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '1px' },
    '::placeholder': { color: v('text3') },
  },
  note: { padding: '0 18px 14px', fontSize: '12px', color: v('text3'), display: 'flex', alignItems: 'center', columnGap: '8px' },
  ending: { padding: '0 18px 16px', fontSize: '13px', lineHeight: '19px', color: v('text2') },
  held: { padding: '0 18px 14px', fontSize: '12px', color: v('brandText') },
  tryGo: {
    minWidth: 0, height: '30px', padding: '0 10px', borderRadius: '8px', border: `1px solid ${v('line')}`,
    backgroundColor: v('raised'), color: v('text'), fontFamily: STUDY_FONT, fontSize: '12px', fontWeight: 600,
    ':hover': { backgroundColor: v('raised'), color: v('text'), border: `1px solid ${v('nodeLine')}` },
  },
  error: { padding: '0 18px 14px', fontSize: '12px', color: v('alert') },
  connector: { alignSelf: 'center', width: '2px', height: '24px', backgroundColor: v('brandLine') },
  predict: { padding: '16px', display: 'flex', flexDirection: 'column' },
  predictHead: { display: 'flex', alignItems: 'center', justifyContent: 'space-between' },
  predictTitle: { fontWeight: 600, fontSize: '14px' },
  predictNote: { fontSize: '12px', color: v('text3') },
  predictRight: { display: 'flex', alignItems: 'center', columnGap: '4px' },
  question: { marginTop: '4px', fontSize: '13px', color: v('text2') },
  predictFoot: { marginTop: '12px', display: 'flex', alignItems: 'center', justifyContent: 'space-between', columnGap: '12px', minHeight: '24px' },
  feedback: { fontSize: '13px', color: v('text2') },
  skip: {
    minWidth: 0,
    height: '24px',
    padding: '0 8px',
    borderRadius: '8px',
    border: 'none',
    backgroundColor: 'transparent',
    color: v('text3'),
    fontFamily: STUDY_FONT,
    fontSize: '13px',
    ':hover': { backgroundColor: v('raised'), color: v('text') },
    ':hover:active': { backgroundColor: v('raised'), color: v('text') },
  },
  empty: { color: v('text3'), fontFamily: STUDY_FONT, fontSize: '14px' },
});

const PrevIcon = () => (
  <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><path d="M10 3L5 8l5 5" /></svg>
);
const NextIcon = () => (
  <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><path d="M6 3l5 5-5 5" /></svg>
);
const PlayIcon = () => (
  <svg width="14" height="14" viewBox="0 0 14 14" fill="currentColor" aria-hidden="true"><path d="M3 1.5v11l9-5.5z" /></svg>
);
const PauseIcon = () => (
  <svg width="14" height="14" viewBox="0 0 14 14" fill="currentColor" aria-hidden="true"><path d="M3 1.5h3v11H3zM8 1.5h3v11H8z" /></svg>
);

/* A voice for the lesson, when this computer has one. */
export interface StudyVoice {
  on: boolean;
  onToggle: (on: boolean) => void;
  /* Say `text`, then call `done`. Returns what stops it (and `done` then never comes). */
  say: (text: string, done: () => void) => () => void;
  /* The learner is talking: say nothing and stay where it is. */
  hold?: boolean;
}

export interface StudyStageProps {
  lesson: StudyLesson;
  /* "clean" is the board's look; "whiteboard" is the hand-drawn alternative. */
  style?: StudyStyle;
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
  /* "Try your own value": the box's label ("Insert", "Find", "Push") and what
     to do with the value. Omit for lessons whose engine takes none. */
  tryLabel?: string | null;
  onTryValue?: (value: string) => Promise<void>;
  /* Beside the prediction's title; true to what the app does with answers. */
  predictionNote?: string;
  /* Under the last step, once it is reached: what comes after the lesson. */
  ending?: ReactNode;
  /* Read each step aloud. While it plays, a step lasts as long as its words. */
  voice?: StudyVoice;
}

export function StudyStage({
  lesson, style = 'clean', initialBeat = 0, autoPlay = false, onBeatChange,
  initialAnswers, onAnswer, pending = false, selected = [], onSelect, pins = [],
  tryLabel = null, onTryValue, predictionNote = 'Saved to your progress', ending, voice,
}: StudyStageProps) {
  const s = useStyles();
  const vars = useStudyVars();
  const reduced = usePrefersReducedMotion();

  // Beats can be saved out of order while they are written; play them in order.
  const beats = useMemo(() => [...lesson.beats].sort((a, b) => a.index - b.index), [lesson.beats]);
  const [beatIndex, setBeatIndex] = useState(Math.min(Math.max(initialBeat, 0), Math.max(beats.length - 1, 0)));
  const [stepIndex, setStepIndex] = useState(0);
  const [playing, setPlaying] = useState(autoPlay);
  const [answers, setAnswers] = useState<Record<number, number | 'skipped'>>(() => ({ ...initialAnswers }));
  const [tryValue, setTryValue] = useState('');
  const [trying, setTrying] = useState(false);
  const [tryError, setTryError] = useState<string | null>(null);
  // For the voice: whether anything has been pressed yet, what of this step has
  // been read, and what there is to say about an answer.
  const [pressed, setPressed] = useState(autoPlay);
  const [heard, setHeard] = useState<{ beat: number; lines: string[] }>({ beat: -1, lines: [] });
  const [verdict, setVerdict] = useState<{ beat: number; text: string } | null>(null);

  useEffect(() => {
    onBeatChange?.(beatIndex);
    // Reporting the beat, not re-subscribing when the parent passes a new
    // function each render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [beatIndex]);

  const current = beats[beatIndex];
  const frames = current?.frames ?? [];
  const frame: StudyFrame | undefined = frames[Math.min(stepIndex, frames.length - 1)];
  const drawH = useMemo(
    () => (beats.some((b) => b.frames.some((f) => f.objects.some((o) => o.shape === 'sketch'))) ? SKETCH_DRAWING_H : DRAWING_H),
    [beats],
  );
  const predict = current?.beat.predict ?? null;
  const waiting = !!predict && answers[beatIndex] === undefined;
  const atEnd = beatIndex >= beats.length - 1 && stepIndex >= frames.length - 1;
  const heldAtPrediction = waiting && stepIndex >= frames.length - 1;

  /* The fit glides between frames with everything else, so a rescale reads as
     a camera move. */
  const fit = useMemo(() => fitFrame(frame?.objects ?? [], CARD_W, drawH), [frame, drawH]);
  const dx = Math.round(fit.tx);
  const fitKey = `${Math.round(fit.tx)},${Math.round(fit.ty)},${fit.k.toFixed(3)}`;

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
      else if (at !== `${o.x},${o.y}@${fitKey}`) shifted = true;
    }
    return { appearing: fresh, moved: shifted };
    // Keyed to the step shown, not the frame object: a parent re-rendering
    // with a fresh copy of the same lesson must not cut a draw-in short.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [beatIndex, stepIndex, fitKey]);
  useEffect(() => {
    shownBefore.current = new Map((frame?.objects ?? []).map((o) => [o.id, `${o.x},${o.y}@${fitKey}`]));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [beatIndex, stepIndex, fitKey]);

  const goTo = (beat: number, step = 0) => {
    setBeatIndex(Math.min(Math.max(beat, 0), beats.length - 1));
    setStepIndex(step);
    setPressed(true);
    setHeard({ beat: -1, lines: [] });
    setVerdict(null);
  };
  const next = () => {
    setPressed(true);
    if (stepIndex < frames.length - 1) setStepIndex(stepIndex + 1);
    else if (!waiting && beatIndex < beats.length - 1) goTo(beatIndex + 1);
  };
  /* The arrows from the start, before anything is clicked: the buttons promise
     them. Only when nothing has the focus, so a field, menu or list keeps its own. */
  const keys = useRef({ next, previous: () => {} });
  useEffect(() => {
    const down = (e: KeyboardEvent) => {
      if (e.target !== document.body || e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return;
      if (e.key === 'ArrowRight') keys.current.next();
      else if (e.key === 'ArrowLeft') keys.current.previous();
      else return;
      e.preventDefault();
    };
    window.addEventListener('keydown', down);
    return () => window.removeEventListener('keydown', down);
  }, []);

  const previous = () => {
    if (stepIndex > 0) setStepIndex(stepIndex - 1);
    else if (beatIndex > 0) goTo(beatIndex - 1, Math.max((beats[beatIndex - 1]?.frames.length ?? 1) - 1, 0));
  };
  keys.current = { next, previous };

  /* ── the voice ──
     A step is read when it comes up, then its question once the drawing has got
     that far, then what became of the answer. A lesson opened with the voice on
     says nothing until something is pressed: a computer that starts talking by
     itself is a fright. */
  const loud = !!voice?.on;
  const hold = loud && !!voice?.hold;
  const awake = pressed && loud && !hold;
  const over = (what: string) => heard.beat === beatIndex && heard.lines.includes(what);
  const [line, text]: [string, string] = !awake || !current ? ['', '']
    : verdict?.beat === beatIndex && !over('verdict') ? ['verdict', verdict.text]
      : !over('step') ? ['step', current.beat.say]
        : heldAtPrediction && predict && !over('question')
          ? ['question', `${predict.question} ${predict.choices.map((c, i) => `${i + 1}: ${c.text}.`).join(' ')}`] : ['', ''];
  const say = useRef(voice?.say);
  say.current = voice?.say;
  useEffect(() => {
    if (!line) return;
    return say.current?.(text, () => setHeard((h) => ({ beat: beatIndex, lines: [...(h.beat === beatIndex ? h.lines : []), line] })));
  }, [line, text, beatIndex]);

  /* Playback: steps at their offsets, beats at their duration (or as long as
     the voice needs), and a stop at any prediction the learner hasn't
     answered, which goes on by itself once they have. */
  const stoppedToAsk = useRef(-1);
  useEffect(() => {
    if (!playing || !current) return;
    const offsets = current.step_offsets?.length ? current.step_offsets : [0];
    const lastStep = stepIndex >= frames.length - 1;
    if (hold || (lastStep && line)) return;     // someone is still talking
    if (lastStep && (waiting || beatIndex >= beats.length - 1)) {
      stoppedToAsk.current = waiting ? beatIndex : -1;
      setPlaying(false);
      return;
    }
    const delay = lastStep && loud ? 0.6 : lastStep
      ? Math.max((current.duration_s ?? 0) - (offsets[stepIndex] ?? 0), 0.4)
      : Math.max((offsets[stepIndex + 1] ?? 0) - (offsets[stepIndex] ?? 0), 0.4);
    const timer = window.setTimeout(next, delay * 1000);
    return () => window.clearTimeout(timer);
    // `next` closes over the same state these deps describe.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, beatIndex, stepIndex, waiting, current, loud, hold, line]);

  const goOn = (text: string) => {
    if (loud) {
      setPressed(true);
      // Answered before it was all read: what is left of it needs no saying.
      setHeard({ beat: beatIndex, lines: ['step', 'question'] });
      setVerdict({ beat: beatIndex, text });
    }
    if (stoppedToAsk.current === beatIndex) setPlaying(true);
    stoppedToAsk.current = -1;
  };
  const answer = (i: number) => {
    if (!predict || answers[beatIndex] !== undefined) return;
    setAnswers({ ...answers, [beatIndex]: i });
    onAnswer?.(beatIndex, i);
    goOn(i === predict.answer ? 'Right. Watch it happen next.' : `Not quite. The answer is ${predict.choices[predict.answer]?.text}. Watch why next.`);
  };
  const skip = () => {
    setAnswers({ ...answers, [beatIndex]: 'skipped' });
    goOn(predict ? `The answer: ${predict.choices[predict.answer]?.text}.` : '');
  };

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

  const submitTry = async () => {
    const value = tryValue.trim();
    if (!value || !onTryValue || trying) return;
    setTrying(true);
    setTryError(null);
    try {
      await onTryValue(value);
      setTryValue('');
    } catch (e) {
      setTryError(e instanceof Error ? e.message : 'That value couldn’t be added.');
    } finally {
      setTrying(false);
    }
  };

  const answered = answers[beatIndex];
  const engineName = lesson.engine ? ENGINE_NAMES[lesson.engine.name] ?? `${lesson.engine.name} engine` : null;

  if (!current || !frame) {
    return <p className={s.empty} style={vars}>This lesson has nothing to show yet.</p>;
  }

  const [lead, rest] = splitLead(current.beat.say);
  const title = engineTitle(lesson);
  const correct = predict ? predict.answer : -1;

  return (
    <div className={s.root} style={vars} data-study-stage="">
      <section
        className={mergeClasses(s.card, s.lesson)}
        aria-label={`${title}, step ${beatIndex + 1} of ${beats.length}`}
        data-canvas-part="lesson"
        /* On the whole card, not the drawing alone: after a click on Next the
           button has the focus, and the arrow its own label promises did nothing. */
        onKeyDown={(e) => {
          const target = e.target as HTMLElement;
          if (target.tagName === 'INPUT' || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return;
          if (e.key === 'ArrowRight') { e.preventDefault(); next(); }
          if (e.key === 'ArrowLeft') { e.preventDefault(); previous(); }
          if (e.key === 'Escape' && onSelect && selected.length) { e.preventDefault(); onSelect([]); }
        }}
      >
        <div className={s.head}>
          <div className={s.headLeft}>
            <span className={s.title}>{title}</span>
            <span className={s.step}>step {beatIndex + 1} / {beats.length}</span>
          </div>
          <span className={s.chip}>
            {lesson.engine && GENERAL.has(lesson.engine.name) ? 'From your model, laid out by Primnox'
              : engineName ? `Computed by the ${engineName}` : 'Drawn from the lesson plan'}
          </span>
        </div>

        <div
          className={mergeClasses(s.drawing, style === 'whiteboard' && s.drawingBoard)}
          style={drawH === DRAWING_H ? undefined : { height: `${drawH}px` }}
          tabIndex={0}
          role="group"
          aria-label="Drawing. Use the left and right arrow keys to step through the lesson."
          aria-keyshortcuts="ArrowLeft ArrowRight"
        >
          <svg
            className={s.svg}
            viewBox={`0 0 ${CARD_W} ${drawH}`}
            preserveAspectRatio="xMidYMid meet"
            role="img"
            aria-label={current.beat.say}
          >
            <g
              data-frame-offset={dx}
              data-frame-scale={fit.k.toFixed(3)}
              style={{
                transform: `translate(${fit.tx}px, ${fit.ty}px) scale(${fit.k})`,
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
                  drawSeconds={Math.max((current.duration_s ?? 6) * 0.7, 1.5)}
                />
              ))}
            </g>
          </svg>
        </div>

        <p className={s.caption} aria-live="polite">
          <b className={s.lead}>{lead}</b>
          {rest && <> <span className={s.rest}>{rest}</span></>}
        </p>

        <div className={s.controls}>
          <Tooltip content="Previous step (←)" relationship="description" withArrow>
            <Button
              className={s.ctl}
              icon={<PrevIcon />}
              onClick={previous}
              disabled={beatIndex === 0 && stepIndex === 0}
              aria-label="Previous step"
            />
          </Tooltip>
          <Tooltip content={playing ? 'Pause' : 'Play the lesson'} relationship="description" withArrow>
            <Button
              className={mergeClasses(s.ctl, s.play)}
              icon={playing ? <PauseIcon /> : <PlayIcon />}
              onClick={() => { setPlaying(!playing); setPressed(!playing); }}
              disabled={!playing && (atEnd || heldAtPrediction)}
              aria-label={playing ? 'Pause' : 'Play'}
            />
          </Tooltip>
          <Tooltip content="Next step (→)" relationship="description" withArrow>
            <Button
              className={s.ctl}
              icon={<NextIcon />}
              onClick={next}
              disabled={atEnd || heldAtPrediction}
              aria-label="Next step"
            />
          </Tooltip>
          {voice && (
            <Tooltip content={loud ? 'Stop reading aloud' : 'Read the lesson aloud, with the voice on this computer'} relationship="description" withArrow>
              <Button
                className={mergeClasses(s.ctl, loud && s.ctlOn)}
                icon={<PnxSpeaker16 />}
                onClick={() => {
                  voice.onToggle(!loud);
                  if (loud) return;
                  setPressed(true);
                  setHeard({ beat: -1, lines: [] });
                  // At the end, or at a question, there is nothing to play, only to read.
                  if (!atEnd && !heldAtPrediction) setPlaying(true);
                }}
                aria-pressed={loud}
                aria-label="Read aloud"
              />
            </Tooltip>
          )}
          <div className={s.bars} role="group" aria-label="Lesson steps">
            {beats.map((b, i) => (
              <button
                key={b.index}
                type="button"
                aria-label={`Go to step ${i + 1}`}
                aria-current={i === beatIndex ? 'step' : undefined}
                className={mergeClasses(s.bar, i < beatIndex ? s.barDone : i === beatIndex ? s.barNow : s.barFuture)}
                onClick={() => goTo(i)}
              />
            ))}
          </div>
          {tryLabel && onTryValue && (
            <label className={s.tryLabel}>
              {tryLabel}
              <input
                className={s.tryInput}
                aria-label={`${tryLabel} a value of your own`}
                value={tryValue}
                placeholder={tryLabel === 'Push' || tryLabel === 'Enqueue' ? 'x' : '25'}
                maxLength={12}
                disabled={trying || pending}
                onChange={(e) => setTryValue(e.target.value)}
                onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); void submitTry(); } }}
              />
              {tryValue.trim() && (
                <Button className={s.tryGo} onClick={() => void submitTry()} disabled={trying || pending}>Add</Button>
              )}
            </label>
          )}
        </div>
        {tryError && <div className={s.error} role="alert">{tryError}</div>}
        {heldAtPrediction && !pending && (
          <div className={s.held}>Answer the prediction below, or skip it, to go on.</div>
        )}
        {atEnd && !pending && !heldAtPrediction && ending && <div className={s.ending}>{ending}</div>}
        {trying && (
          <div className={s.note} role="status"><GooSpinner size="extra-tiny" />Working out the new steps…</div>
        )}
        {pending && atEnd && (
          <div className={s.note} role="status"><GooSpinner size="extra-tiny" />Writing the next step…</div>
        )}
      </section>

      {predict && (
        <>
          <div className={s.connector} aria-hidden="true" />
          <section className={mergeClasses(s.card, s.predict)} aria-label="Predict before you see it" data-canvas-part="predict">
            <div className={s.predictHead}>
              <div className={s.predictTitle}>Predict before you see it</div>
              <span className={s.predictRight}>
                <span className={s.predictNote}>{predictionNote}</span>
                {answered === undefined && (
                  <Button className={s.skip} onClick={skip}>Skip</Button>
                )}
              </span>
            </div>
            <div className={s.question}>{predict.question}</div>
            <StudyChoices
              key={beatIndex}
              choices={predict.choices.map((c) => c.text)}
              picked={typeof answered === 'number' ? answered : undefined}
              answer={answered !== undefined ? correct : undefined}
              locked={answered !== undefined}
              onPick={answer}
            />
            {answered !== undefined && (
              <div className={s.predictFoot}>
                <span className={s.feedback} aria-live="polite">
                  {answered === 'skipped'
                    ? `The answer: ${predict.choices[correct]?.text}.`
                    : answered === correct
                      ? 'Right. Watch it happen next.'
                      : `Not quite. The answer is ${predict.choices[correct]?.text}. Watch why next.`}
                </span>
                {answered !== correct && (
                  <Button
                    className={s.skip}
                    onClick={() => {
                      const rest = { ...answers };
                      delete rest[beatIndex];
                      setAnswers(rest);
                    }}
                  >
                    Try again
                  </Button>
                )}
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}
