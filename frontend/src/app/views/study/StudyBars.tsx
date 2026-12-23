import { forwardRef, useEffect, useImperativeHandle, useMemo, useRef, useState } from 'react';
import { Tooltip, makeStyles, mergeClasses } from '@fluentui/react-components';
import { PnxRecordStop20, STUDY_FONT, STUDY_MONO, splitLead, studyVar as v, type StudyLesson } from '@primnox/ui';
import type { CanvasTool } from './StudyCanvas';
import { markedLines, snippetFor } from './codeSnippets';
import { citationOf } from './StudyCards';
import { errorText } from '../../../lib/crs';
import { useListening, whyNotListen, type Heard } from '../../listening';

/* The lesson canvas's floating controls (tool bar, ask bar) and its two other
 * formats (Text, Code), drawn as the design board draws them. */

export type LessonFormat = 'visual' | 'story' | 'text' | 'code' | 'simulate';

const useStyles = makeStyles({
  card: {
    backgroundColor: v('card'),
    border: `1px solid ${v('cardBorder')}`,
    borderRadius: '16px',
    boxShadow: v('cardShadow'),
    fontFamily: STUDY_FONT,
    color: v('text'),
  },
  toolbar: {
    position: 'absolute',
    left: '50%',
    top: '16px',
    transform: 'translateX(-50%)',
    display: 'flex',
    alignItems: 'center',
    columnGap: '4px',
    padding: '4px',
    borderRadius: '12px',
    zIndex: 3,
    whiteSpace: 'nowrap',
  },
  tool: {
    width: '32px',
    height: '32px',
    borderRadius: '12px',
    border: 0,
    backgroundColor: 'transparent',
    color: v('text3'),
    display: 'grid',
    placeItems: 'center',
    cursor: 'pointer',
    ':hover': { backgroundColor: v('raised'), color: v('text') },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '1px' },
  },
  toolOn: { backgroundColor: v('toolOn'), color: v('text'), ':hover': { backgroundColor: v('toolOn') } },
  sep: { width: '1px', height: '20px', backgroundColor: v('line'), margin: '0 6px' },
  seg: {
    height: '32px',
    padding: '0 12px',
    border: 0,
    borderRadius: '8px',
    backgroundColor: 'transparent',
    color: v('text2'),
    fontSize: '13px',
    fontWeight: 500,
    fontFamily: STUDY_FONT,
    cursor: 'pointer',
    display: 'flex',
    alignItems: 'center',
    columnGap: '6px',
    ':hover': { backgroundColor: v('raised') },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '1px' },
    ':disabled': { cursor: 'default', opacity: 0.45, ':hover': { backgroundColor: 'transparent' } },
  },
  segOn: { backgroundColor: v('brand'), color: v('onBrand'), fontWeight: 600, ':hover': { backgroundColor: v('brand') } },
  ask: {
    position: 'absolute',
    left: '50%',
    bottom: '20px',
    transform: 'translateX(-50%)',
    width: '680px',
    maxWidth: 'calc(100% - 40px)',
    boxSizing: 'border-box',
    display: 'flex',
    flexDirection: 'column',
    rowGap: '8px',
    padding: '10px 10px 10px 14px',
    borderRadius: '16px',
    backgroundColor: v('card'),
    border: `1px solid ${v('askBorder')}`,
    boxShadow: v('askShadow'),
    zIndex: 4,
    fontFamily: STUDY_FONT,
  },
  askChips: { display: 'flex', flexWrap: 'wrap', gap: '6px', alignItems: 'center', minHeight: '24px' },
  askLbl: { fontSize: '12px', color: v('text3') },
  chip: {
    display: 'inline-flex', alignItems: 'center', columnGap: '6px', height: '24px', padding: '0 10px', borderRadius: '12px',
    fontSize: '12px', whiteSpace: 'nowrap', border: 0, fontFamily: STUDY_FONT, cursor: 'pointer',
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '1px' },
  },
  chipObject: { backgroundColor: v('alertSoft'), color: v('alertText') },
  chipNote: { backgroundColor: v('brandChip'), color: v('brandText') },
  chipBtnReturn: { cursor: 'pointer', border: `1px solid ${v('cardBorder')}`, backgroundColor: v('card'), color: v('text'), maxWidth: '100%', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  askRow: { display: 'flex', alignItems: 'center', columnGap: '8px' },
  askInput: {
    flex: 1, minWidth: 0, height: '36px', border: 0, backgroundColor: 'transparent', color: v('text'),
    fontSize: '15px', fontFamily: STUDY_FONT, outlineStyle: 'none',
    '::placeholder': { color: v('text3') },
  },
  voice: {
    width: '36px', height: '36px', borderRadius: '12px', border: 0, backgroundColor: 'transparent', color: v('text3'),
    display: 'grid', placeItems: 'center',
    cursor: 'pointer',
    ':hover': { color: v('text') },
    ':disabled': { opacity: 0.5, cursor: 'default', ':hover': { color: v('text3') } },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '2px' },
  },
  /* The ring is how loud it hears you: proof that the right microphone is on. */
  voiceOn: {
    backgroundColor: v('brandSoft'), color: v('brand'),
    boxShadow: `0 0 0 calc(1px + var(--level, 0) * 7px) ${v('brandSoft')}`,
    ':hover': { color: v('brand') },
  },
  send: {
    width: '36px', height: '36px', borderRadius: '12px', border: 0, backgroundColor: v('brand'), color: v('onBrand'),
    display: 'grid', placeItems: 'center', cursor: 'pointer',
    ':disabled': { opacity: 0.5, cursor: 'default' },
    ':focus-visible': { outline: `2px solid ${v('text')}`, outlineOffset: '2px' },
  },
  askStatus: { fontSize: '12px', color: v('text3') },
  askError: { fontSize: '12px', color: v('alert') },
  // ── text and code formats ──
  doc: { width: '520px', boxSizing: 'border-box', border: `1px solid ${v('focusBorder')}` },
  docHead: { height: '52px', display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '0 16px', borderBottom: `1px solid ${v('rule')}` },
  docTitle: { fontWeight: 600, fontSize: '14px' },
  docStep: { fontFamily: STUDY_MONO, fontWeight: 500, fontSize: '12px', color: v('text3') },
  docBody: { padding: '12px 10px 16px', display: 'flex', flexDirection: 'column', rowGap: '2px' },
  para: {
    display: 'flex', columnGap: '10px', alignItems: 'flex-start', textAlign: 'left', border: 0, borderRadius: '12px',
    padding: '8px', backgroundColor: 'transparent', color: v('text2'), fontFamily: STUDY_FONT, fontSize: '14px',
    lineHeight: '22px', cursor: 'pointer',
    ':hover': { backgroundColor: v('raised') },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '-2px' },
  },
  paraNow: { backgroundColor: v('brandSoft'), color: v('text'), ':hover': { backgroundColor: v('brandSoft') } },
  paraNum: { fontFamily: STUDY_MONO, fontSize: '12px', color: v('text3'), minWidth: '18px', paddingTop: '2px' },
  paraCite: { display: 'block', marginTop: '2px', fontSize: '12px', lineHeight: '18px', color: v('text3'), overflowWrap: 'anywhere' },
  code: { margin: 0, padding: '12px 0', fontFamily: STUDY_MONO, fontSize: '13px', lineHeight: '21px', overflowX: 'auto' },
  codeLine: { display: 'flex', padding: '0 16px', whiteSpace: 'pre' },
  codeOn: { backgroundColor: v('brandSoft'), boxShadow: `inset 3px 0 ${v('brand')}` },
  lineNo: { color: v('text3'), width: '28px', flex: 'none', textAlign: 'right', marginRight: '14px', userSelect: 'none' },
  codeFoot: { padding: '12px 16px 16px', borderTop: `1px solid ${v('rule')}`, fontSize: '14px', lineHeight: '22px' },
  lead: { fontWeight: 600 },
  rest: { color: v('text2') },
  docNav: { marginTop: '10px', display: 'flex', columnGap: '8px' },
  navBtn: {
    height: '30px', padding: '0 12px', borderRadius: '8px', border: 0, backgroundColor: v('raised'), color: v('text2'),
    fontFamily: STUDY_FONT, fontSize: '13px', cursor: 'pointer',
    ':disabled': { opacity: 0.45, cursor: 'default' },
    ':hover': { color: v('text') },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '1px' },
  },
});

const icon = (d: string) => (
  <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d={d} /></svg>
);

const FORMATS: { id: LessonFormat; label: string }[] = [
  { id: 'visual', label: 'Visual' },
  { id: 'story', label: 'Story' },
  { id: 'text', label: 'Text' },
  { id: 'code', label: 'Code' },
  { id: 'simulate', label: 'Simulate' },
];

export function CanvasToolbar({
  tool, onTool, format, onFormat, onAddNote, onBranch, missing = {},
}: {
  tool: CanvasTool;
  onTool: (t: CanvasTool) => void;
  format: LessonFormat;
  onFormat: (f: LessonFormat) => void;
  onAddNote: () => void;
  onBranch: () => void;
  /* The formats this lesson can't be shown in, and why. */
  missing?: Partial<Record<LessonFormat, string>>;
}) {
  const s = useStyles();
  const toolBtn = (t: CanvasTool, label: string, d: string) => (
    <Tooltip content={label} relationship="label" withArrow>
      <button type="button" className={mergeClasses(s.tool, tool === t && s.toolOn)} aria-pressed={tool === t} onClick={() => onTool(t)}>
        {icon(d)}
      </button>
    </Tooltip>
  );
  return (
    <div className={mergeClasses(s.card, s.toolbar)} role="toolbar" aria-label="Canvas tools">
      {toolBtn('select', 'Select', 'M3 2l9 5-4 1-1 4z')}
      {toolBtn('pan', 'Pan (or hold Space)', 'M8 2v12M2 8h12M8 2L6 4M8 2l2 2M8 14l-2-2M8 14l2-2M2 8l2-2M2 8l2 2M14 8l-2-2M14 8l-2 2')}
      <Tooltip content="Connect a note to the drawing" relationship="label" withArrow>
        <button type="button" className={mergeClasses(s.tool, tool === 'connect' && s.toolOn)} aria-pressed={tool === 'connect'} onClick={() => onTool('connect')}>
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><circle cx="3.5" cy="12.5" r="1.5" /><circle cx="12.5" cy="3.5" r="1.5" /><path d="M5 11l6-6" /></svg>
        </button>
      </Tooltip>
      <Tooltip content="Add note" relationship="label" withArrow>
        <button type="button" className={s.tool} onClick={onAddNote}>
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><path d="M3 3h10v6l-4 4H3z" /><path d="M9 13V9h4" /></svg>
        </button>
      </Tooltip>
      <div className={s.sep} aria-hidden="true" />
      <div role="radiogroup" aria-label="Lesson format" style={{ display: 'flex', columnGap: 4 }}>
        {FORMATS.map((f) => {
          const usable = !missing[f.id];
          const button = (
            <button
              key={f.id}
              type="button"
              role="radio"
              aria-checked={format === f.id}
              disabled={!usable}
              className={mergeClasses(s.seg, format === f.id && s.segOn)}
              onClick={() => onFormat(f.id)}
            >
              {f.label}
            </button>
          );
          return usable ? button : (
            <Tooltip key={f.id} content={missing[f.id] ?? ''} relationship="description" withArrow>
              <span>{button}</span>
            </Tooltip>
          );
        })}
      </div>
      <div className={s.sep} aria-hidden="true" />
      <Tooltip content="Ask a side question about this step" relationship="description" withArrow>
        <button type="button" className={s.seg} onClick={onBranch}>
          <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><circle cx="4" cy="3.5" r="1.5" /><circle cx="4" cy="12.5" r="1.5" /><circle cx="12" cy="6" r="1.5" /><path d="M4 5v6M12 7.5c0 2.5-3 2.5-8 3.5" /></svg>
          Branch
        </button>
      </Tooltip>
    </div>
  );
}

export const AskBar = forwardRef<HTMLInputElement, {
  selection: { id: string; label: string }[];
  onRemove: (id: string) => void;
  onAsk: (question: string) => Promise<void>;
  disabled: boolean;
  /* After a question, the step it was asked from, so the learner can go back to
     it from the bar. Null when there is nothing to return to. */
  returnTo?: { step: number; caption: string } | null;
  onReturn?: () => void;
  /* Turns a recording into words. Without it there is no microphone. */
  onHear?: (wav: ArrayBuffer) => Promise<Heard>;
  /* Whether a question is being asked, from turning the microphone on (or
     sending it) to having its answer. */
  onTalking?: (talking: boolean) => void;
  /* The lesson asked about: a question half said about one isn't asked of the next. */
  lessonId?: string;
}>(function AskBar({ selection, onRemove, onAsk, disabled, returnTo, onReturn, onHear, onTalking, lessonId }, ref) {
  const s = useStyles();
  const [question, setQuestion] = useState('');
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [check, setCheck] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  useImperativeHandle(ref, () => input.current as HTMLInputElement, []);
  const submit = async (q = question.trim()) => {
    if (!q || asking) return;
    setCheck(false);
    setAsking(true);
    setError(null);
    try {
      await onAsk(q);
      setQuestion('');
    } catch (e) {
      setError(errorText(e, 'Couldn’t ask that just now.'));
    } finally {
      setAsking(false);
    }
  };
  const voice = useListening({
    hear: onHear ?? (() => Promise.reject(new Error('This can’t be asked by voice. Type your question instead.'))),
    onHeard: ({ text, sure }) => {
      const typed = question.trim();
      setQuestion(typed ? `${typed} ${text}` : text);
      // Heard clearly, it is asked: speaking and then having to press Send is
      // half a voice. A doubtful one, or one that joins words already typed, is
      // left to be looked at.
      if (sure && !typed && !disabled) { void submit(text); return; }
      setCheck(true);
      requestAnimationFrame(() => input.current?.focus());
    },
  });
  const { cancel } = voice;
  useEffect(() => { if (disabled) cancel(); }, [disabled, cancel]);
  useEffect(() => cancel, [lessonId, cancel]);
  const on = voice.now.state;
  // Whatever is being read aloud stops, or the microphone hears that too; and it
  // stays quiet until the answer is there to be read.
  const talking = useRef(onTalking);
  talking.current = onTalking;
  const busy = on !== 'off' || asking;
  useEffect(() => { talking.current?.(busy); }, [busy]);
  const cannot = useMemo(whyNotListen, []);
  const trouble = error ?? voice.error;
  return (
    <form className={s.ask} aria-label="Ask" onSubmit={(e) => { e.preventDefault(); void submit(); }}
      onKeyDown={(e) => { if (e.key === 'Escape' && on !== 'off') { e.preventDefault(); e.stopPropagation(); cancel(); } }}>
      <div className={s.askChips}>
        <span className={s.askLbl}>{selection.length ? 'Asking about' : 'Asking about this step'}</span>
        {selection.map((sel) => (
          <button key={sel.id} type="button" className={mergeClasses(s.chip, sel.id.startsWith('note:') ? s.chipNote : s.chipObject)}
            aria-label={`Remove ${sel.label}`} onClick={() => onRemove(sel.id)}>
            {sel.label} ✕
          </button>
        ))}
        {returnTo && onReturn && (
          <button type="button" className={mergeClasses(s.chip, s.chipBtnReturn)} onClick={onReturn}
            aria-label={`Back to step ${returnTo.step + 1}: ${returnTo.caption}`}>
            Back to step {returnTo.step + 1}{returnTo.caption ? ` · ${returnTo.caption}` : ''}
          </button>
        )}
        {asking && <span className={s.askStatus} role="status">Answering from what the drawing shows…</span>}
        {on !== 'off' && (
          <span className={s.askStatus} role="status">
            {on === 'asking' ? 'Waiting for the microphone…'
              : on === 'listening' ? 'Listening. It ends when you stop speaking; Esc cancels.'
                : voice.now.state === 'getting' ? `Getting speech recognition, only this once: ${voice.now.got} of ${voice.now.size} MB. Your question waits.`
                  : 'Working out what you said…'}
          </span>
        )}
        {check && on === 'off' && !asking && !trouble && <span className={s.askStatus} role="status">Check the words, then send.</span>}
        {trouble && <span className={s.askError} role="alert">{trouble}</span>}
      </div>
      <div className={s.askRow}>
        <input
          ref={input}
          className={s.askInput}
          value={question}
          onChange={(e) => { setQuestion(e.target.value); setCheck(false); voice.clearError(); }}
          placeholder="Ask about what’s selected, or click anything on the drawing"
          aria-label="Ask about what’s selected"
          maxLength={500}
          disabled={disabled || asking}
        />
        {onHear && (
          <Tooltip content={cannot ?? (on === 'off' ? 'What you say stays on your computer' : on === 'listening' ? 'Asks what you said so far' : 'Doesn’t ask it')} relationship="description" withArrow>
            <span>
              <button ref={voice.meter} type="button" className={mergeClasses(s.voice, on === 'listening' && s.voiceOn)}
                aria-label={on === 'off' ? 'Ask by voice' : on === 'listening' ? 'Stop and ask' : 'Cancel'}
                disabled={!!cannot || disabled || asking} onClick={() => { setError(null); if (on === 'off' || on === 'listening') voice.start(); else cancel(); }}>
                {on !== 'off' ? <PnxRecordStop20 /> : (
                  <svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" strokeWidth="1.5" aria-hidden="true"><rect x="6.5" y="2" width="5" height="9" rx="2.5" /><path d="M3.5 8.5a5.5 5.5 0 0011 0M9 14v2" /></svg>
                )}
              </button>
            </span>
          </Tooltip>
        )}
        <button type="submit" className={s.send} aria-label="Send" disabled={disabled || asking || !question.trim()}>
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="M8 13V3M3.5 7.5L8 3l4.5 4.5" /></svg>
        </button>
      </div>
    </form>
  );
});

/* ── Text: the same lesson as prose, one paragraph a step ───────────────── */
export function TextLesson({ lesson, step, onStep }: { lesson: StudyLesson; step: number; onStep: (i: number) => void }) {
  const s = useStyles();
  const beats = [...lesson.beats].sort((a, b) => a.index - b.index);
  return (
    <section className={mergeClasses(s.card, s.doc)} aria-label={`${lesson.title}, as text`} data-canvas-part="lesson">
      <div className={s.docHead}>
        <span className={s.docTitle}>{lesson.title}</span>
        <span className={s.docStep}>step {Math.min(step + 1, beats.length)} / {beats.length}</span>
      </div>
      <div className={s.docBody}>
        {beats.map((b, i) => (
          <button key={b.index} type="button" className={mergeClasses(s.para, i === step && s.paraNow)}
            aria-current={i === step ? 'step' : undefined} onClick={() => onStep(i)}>
            <span className={s.paraNum}>{i + 1}</span>
            <span>
              {b.beat.say}
              {(b.beat.sources ?? []).length > 0 && (
                <span className={s.paraCite}>
                  {[...new Set(b.beat.sources.map((src) => {
                    const c = citationOf(lesson.material, src);
                    return `${c.name ?? 'Source'}, ${c.where}`;
                  }))].join('; ')}
                </span>
              )}
            </span>
          </button>
        ))}
      </div>
    </section>
  );
}

/* ── Code: the engine's operation, the current step's lines marked ──────── */
export function CodeLesson({ lesson, step, onStep }: { lesson: StudyLesson; step: number; onStep: (i: number) => void }) {
  const s = useStyles();
  const snippet = snippetFor(lesson);
  const beats = [...lesson.beats].sort((a, b) => a.index - b.index);
  const beat = beats[Math.min(step, beats.length - 1)];
  if (!snippet || !beat) return null;
  const marked = markedLines(snippet, beat.frames.map((f) => f.kind ?? '').filter(Boolean));
  const [lead, rest] = splitLead(beat.beat.say);
  return (
    <section className={mergeClasses(s.card, s.doc)} aria-label={`${snippet.title} in Python`} data-canvas-part="lesson">
      <div className={s.docHead}>
        <span className={s.docTitle}>Python · {snippet.title}</span>
        <span className={s.docStep}>step {step + 1} / {beats.length}</span>
      </div>
      <pre className={s.code} aria-label="Code, with this step's lines marked">
        {snippet.lines.map((line, i) => (
          <div key={i} className={mergeClasses(s.codeLine, marked.has(i + 1) && s.codeOn)} data-marked={marked.has(i + 1) ? 'true' : undefined}>
            <span className={s.lineNo}>{i + 1}</span>{line}
          </div>
        ))}
      </pre>
      <div className={s.codeFoot}>
        <span className={s.lead}>{lead}</span>{rest && <> <span className={s.rest}>{rest}</span></>}
        <div className={s.docNav}>
          <button type="button" className={s.navBtn} disabled={step === 0} onClick={() => onStep(step - 1)}>Previous step</button>
          <button type="button" className={s.navBtn} disabled={step >= beats.length - 1} onClick={() => onStep(step + 1)}>Next step</button>
        </div>
      </div>
    </section>
  );
}
