import { useCallback, useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { makeStyles, mergeClasses } from '@fluentui/react-components';
import { CardLinesSkeleton, GooSpinner, STUDY_FONT, STUDY_MONO, StudyChoices, StudyFigure, figureHeight, studyVar as v } from '@primnox/ui';
import { api, errorText, type CourseExams, type Exam, type ExamQuestion, type ExamSummary } from '../../../lib/crs';

/* A practice exam on a course: its questions are written from the course's own
 * pages, it is taken in one go against the clock, and marked at the end.
 *
 * Like the real thing, nothing says how it is going until it is handed in.
 * Then every question comes with the page that proves its answer, and every
 * topic that was missed with the lesson that teaches it.
 */

const POLL_MS = 2000;

const useStyles = makeStyles({
  main: {
    flex: 1, minWidth: 0, minHeight: 0, overflowY: 'auto', boxSizing: 'border-box', padding: '28px 24px 40px',
    display: 'flex', flexDirection: 'column', alignItems: 'center',
    backgroundColor: v('canvas'), borderTopLeftRadius: '16px', fontFamily: STUDY_FONT, color: v('text'), lineHeight: 'normal',
  },
  col: { width: '100%', maxWidth: '640px', display: 'flex', flexDirection: 'column', rowGap: '18px' },
  card: { backgroundColor: v('card'), border: `1px solid ${v('focusBorder')}`, borderRadius: '16px', boxShadow: v('cardShadow'), overflow: 'hidden' },
  // ── taking it ──
  top: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', columnGap: '14px' },
  time: { fontFamily: STUDY_MONO, fontWeight: 500, fontSize: '13px', color: v('text2'), whiteSpace: 'nowrap', fontVariantNumeric: 'tabular-nums' },
  over: { color: v('amber') },
  numbers: { display: 'flex', flexWrap: 'wrap', columnGap: '6px', rowGap: '6px', margin: 0, padding: 0, listStyleType: 'none' },
  number: {
    minWidth: '32px', height: '32px', padding: '0 6px', textAlign: 'center', borderRadius: '8px', border: `1px solid ${v('line')}`, backgroundColor: 'transparent',
    color: v('text2'), fontFamily: STUDY_MONO, fontWeight: 600, fontSize: '12px', cursor: 'pointer', boxSizing: 'border-box',
    ':hover': { border: `1px solid ${v('nodeLine')}` },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '2px' },
  },
  numberDone: { backgroundColor: v('brandChip'), border: `1px solid ${v('brandLine')}`, color: v('brandText') },
  numberNow: { border: `2px solid ${v('brand')}`, color: v('text'), ':hover': { border: `2px solid ${v('brand')}` } },
  numberMissed: { backgroundColor: v('alertSoft'), border: `1px solid ${v('alert')}`, color: v('alertText') },
  figure: { borderBottom: `1px solid ${v('rule')}` },
  body: { padding: '18px' },
  of: { fontSize: '13px', color: v('text3') },
  question: { margin: '4px 0 0', fontSize: '17px', lineHeight: '25px', fontWeight: 600, outlineStyle: 'none', overflowWrap: 'anywhere' },
  actions: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', columnGap: '10px', rowGap: '10px' },
  btn: {
    display: 'inline-flex', alignItems: 'center', justifyContent: 'center', columnGap: '8px', height: '40px', padding: '0 18px',
    borderRadius: '99px', border: `1px solid ${v('line')}`, backgroundColor: v('raised'), color: v('text'), fontSize: '14px',
    fontWeight: 600, fontFamily: STUDY_FONT, cursor: 'pointer',
    ':hover': { border: `1px solid ${v('nodeLine')}` },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '2px' },
    ':disabled': { opacity: 0.55, cursor: 'default' },
  },
  small: { height: '32px', padding: '0 14px', fontSize: '13px', flex: 'none' },
  primary: { backgroundColor: v('brand'), border: `1px solid ${v('brand')}`, color: v('onBrand'), ':hover': { border: `1px solid ${v('brand')}`, opacity: 0.92 } },
  push: { marginLeft: 'auto' },
  quiet: {
    border: 0, backgroundColor: 'transparent', color: v('text3'), fontFamily: STUDY_FONT, fontSize: '13px', cursor: 'pointer',
    minHeight: '32px', padding: '4px 8px', borderRadius: '8px',
    ':hover': { color: v('text'), backgroundColor: v('raised') },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '1px' },
  },
  error: { fontSize: '13px', lineHeight: '19px', color: v('alertText') },
  // ── a page of its own: being written, handed in, gone ──
  end: { padding: '28px', display: 'flex', flexDirection: 'column', rowGap: '8px' },
  endTitle: { margin: 0, fontSize: '24px', lineHeight: '30px', fontWeight: 600, outlineStyle: 'none' },
  text: { fontSize: '14px', lineHeight: '21px', color: v('text2') },
  busyLine: { display: 'flex', alignItems: 'center', columnGap: '10px' },
  gap: { marginTop: '10px' },
  mark: { fontSize: '40px', lineHeight: '46px', fontWeight: 600, fontVariantNumeric: 'tabular-nums', margin: 0, outlineStyle: 'none' },
  h2: { margin: '6px 0 0', fontSize: '18px', fontWeight: 600 },
  bars: { margin: '14px 0 0', padding: 0, listStyleType: 'none', display: 'flex', flexDirection: 'column', rowGap: '12px' },
  barHead: { display: 'flex', justifyContent: 'space-between', columnGap: '12px', fontSize: '13px' },
  barName: { minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  barNote: { flex: 'none', color: v('text3'), fontVariantNumeric: 'tabular-nums' },
  track: { marginTop: '6px', height: '6px', borderRadius: '4px', backgroundColor: v('track'), overflow: 'hidden' },
  fill: { display: 'block', height: '100%', borderRadius: '4px', backgroundColor: v('brand') },
  list: { margin: '8px 0 0', padding: 0, listStyleType: 'none' },
  row: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', columnGap: '12px', padding: '10px 0', borderTop: `1px solid ${v('rule')}`, ':first-child': { borderTop: 0 } },
  rowText: { minWidth: 0, display: 'flex', flexDirection: 'column', rowGap: '2px' },
  rowName: { fontSize: '14px', fontWeight: 600, overflowWrap: 'anywhere' },
  rowNote: { fontSize: '12px', color: v('text3') },
  verdict: { marginTop: '14px', fontSize: '14px', fontWeight: 600, overflowWrap: 'anywhere' },
  good: { color: v('brandText') },
  bad: { color: v('alertText') },
  quote: { margin: '8px 0 0', padding: '0 0 0 12px', borderLeft: `3px solid ${v('brandLine')}`, fontSize: '14px', lineHeight: '21px', color: v('text2'), overflowWrap: 'anywhere' },
  // ── on the course page ──
  lbl: { fontSize: '11px', letterSpacing: '.08em', textTransform: 'uppercase', color: v('text3'), fontWeight: 600 },
  aside: { backgroundColor: v('homeCard'), border: `1px solid ${v('homeBorder')}`, borderRadius: '16px', padding: '22px', display: 'flex', flexDirection: 'column', rowGap: '12px' },
  pickRow: { display: 'flex', flexWrap: 'wrap', columnGap: '6px', rowGap: '6px', border: 0, margin: 0, padding: 0 },
  legend: { padding: 0, marginBottom: '6px', fontSize: '13px', color: v('text2') },
  pick: {
    height: '32px', padding: '0 12px', borderRadius: '99px', border: `1px solid ${v('line')}`, backgroundColor: 'transparent', color: v('text2'),
    fontFamily: STUDY_FONT, fontSize: '13px', fontWeight: 600, cursor: 'pointer',
    ':hover': { border: `1px solid ${v('nodeLine')}` },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '2px' },
  },
  pickOn: { backgroundColor: v('brandChip'), border: `1px solid ${v('brand')}`, color: v('brandText'), ':hover': { border: `1px solid ${v('brand')}` } },
});

/* "4:05", and "1:02:30" for a long one. */
export function clock(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  const two = (n: number) => String(n).padStart(2, '0');
  return s >= 3600 ? `${Math.floor(s / 3600)}:${two(Math.floor(s / 60) % 60)}:${two(s % 60)}` : `${Math.floor(s / 60)}:${two(s % 60)}`;
}

const many = (n: number, what: string) => `${n} ${what}${n === 1 ? '' : 's'}`;

export function StudyExam({ examId, courseName, onDone, onLearn, onOpenPage, onAnother }: {
  examId: string;
  courseName: string;
  /* Back to the course. */
  onDone: () => void;
  /* The lesson on a topic that was missed: open it, or have it written. */
  onLearn: (topic: { ask: string; lesson_id: string | null }) => void;
  onOpenPage: (assetId: string, name: string) => void;
  /* Write a new one like it. */
  onAnother: (exam: ExamSummary) => void;
}) {
  const s = useStyles();
  const [exam, setExam] = useState<Exam | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [round, setRound] = useState(0);
  const [begun, setBegun] = useState(false);

  useEffect(() => {
    let live = true;
    api.exam(examId)
      .then((e) => { if (live) { setError(null); setExam(e); if (e.answered > 0) setBegun(true); } })
      .catch((e) => { if (live) setError(errorText(e, 'This exam couldn’t be loaded. Try again.')); });
    return () => { live = false; };
  }, [examId, round]);
  const writing = exam?.status === 'writing';
  useEffect(() => {
    if (!writing) return;
    // A missed look is made up for by the next one.
    const timer = window.setInterval(() => { api.exam(examId).then(setExam).catch(() => undefined); }, POLL_MS);
    return () => window.clearInterval(timer);
  }, [examId, writing]);

  const page = (children: ReactNode) => <div className={s.main} data-study-exam=""><div className={s.col}>{children}</div></div>;
  const back = <button type="button" className={s.btn} onClick={onDone}>Back to {courseName}</button>;

  if (!exam) {
    return page(error ? (
      <Panel title="This exam couldn’t be loaded" text={error}>
        <button type="button" className={mergeClasses(s.btn, s.primary)} onClick={() => { setError(null); setRound((n) => n + 1); }}>Try again</button>
        {back}
      </Panel>
    ) : <section className={mergeClasses(s.card, s.end)}><CardLinesSkeleton label="Loading your exam…" lines={4} /></section>);
  }
  if (exam.status === 'failed') {
    return page(
      <Panel title="This exam couldn’t be written" text={exam.reason ?? 'Something went wrong writing it.'}>
        <button type="button" className={mergeClasses(s.btn, s.primary)} onClick={() => onAnother(exam)}>Try again</button>
        {back}
      </Panel>,
    );
  }
  if (exam.status === 'writing') {
    const early = () => api.startExam(examId).then((e) => { setExam(e); setBegun(true); })
      .catch((e) => setError(errorText(e, 'The exam couldn’t be started. Try again.')));
    return page(
      <Panel title="Writing your exam" busy
        text={`Your model writes each question from a page of ${courseName}, then Primnox checks it. You can leave; it carries on.`}
        line={exam.total ? `${exam.total} of ${exam.planned} questions ready` : 'Reading your material'}>
        {exam.total > 0 && <button type="button" className={mergeClasses(s.btn, s.primary)} onClick={() => void early()}>Start with {exam.total === 1 ? 'this one' : `these ${exam.total}`}</button>}
        {back}
        {error && <div className={s.error} role="alert">{error}</div>}
      </Panel>,
    );
  }
  if (exam.status === 'ready' && !begun) {
    return page(
      <Panel title="Your exam is ready"
        text={`${many(exam.total, 'question')}, about ${many(exam.minutes, 'minute')}. You get your marks at the end, with the page behind each answer. You can go back and change an answer until you hand it in.${exam.reason ? ` ${exam.reason}` : ''}`}>
        <button type="button" className={mergeClasses(s.btn, s.primary)} onClick={() => setBegun(true)}>Start</button>
        {back}
      </Panel>,
    );
  }
  if (exam.status === 'ready') return page(<Taking key={exam.id} exam={exam} onLeave={onDone} onFinished={setExam} />);
  return page(<Marked exam={exam} onLearn={onLearn} onOpenPage={onOpenPage} onAnother={() => onAnother(exam)} back={back} />);
}

function Panel({ title, text, line, busy = false, children }: { title: string; text: string; line?: string; busy?: boolean; children: ReactNode }) {
  const s = useStyles();
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => { heading.current?.focus(); }, [title]);
  return (
    <section className={mergeClasses(s.card, s.end)} aria-busy={busy}>
      <h1 ref={heading} tabIndex={-1} className={s.endTitle}>{title}</h1>
      <div className={s.text}>{text}</div>
      {line && <div className={mergeClasses(s.text, s.busyLine)} role="status">{busy && <GooSpinner size="extra-tiny" />}{line}</div>}
      <div className={mergeClasses(s.actions, s.gap)}>{children}</div>
    </section>
  );
}

// ── taking it ────────────────────────────────────────────────────────────────
function Taking({ exam, onLeave, onFinished }: { exam: Exam; onLeave: () => void; onFinished: (exam: Exam) => void }) {
  const s = useStyles();
  const [answers, setAnswers] = useState<Record<number, number>>(exam.answers);
  const [at, setAt] = useState(() => Math.max(0, exam.questions.findIndex((_, i) => exam.answers[i] === undefined)));
  const [seconds, setSeconds] = useState(exam.seconds);
  const [handing, setHanding] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const now = useRef(seconds);
  now.current = seconds;

  // It stands still while the window is out of sight: a call taken in the
  // middle isn't part of the exam.
  useEffect(() => {
    const timer = window.setInterval(() => { if (!document.hidden) setSeconds((n) => n + 1); }, 1000);
    return () => window.clearInterval(timer);
  }, []);

  const last = exam.questions.length - 1;
  const q = exam.questions[at];
  const left = exam.questions.map((_, i) => i).filter((i) => answers[i] === undefined);

  const pick = (choice: number) => {
    const before = answers[at];
    // Picked again, it is taken back: leaving one empty is allowed.
    const next = before === choice ? null : choice;
    const put = (value: number | null | undefined) => setAnswers((a) => {
      const { [at]: _gone, ...rest } = a;
      return value === null || value === undefined ? rest : { ...rest, [at]: value };
    });
    put(next);
    setError(null);
    api.answerExam(exam.id, at, next, now.current).catch((e) => {
      put(before);
      setError(errorText(e, 'That answer couldn’t be saved. Pick it again.'));
    });
  };

  const go = useCallback((to: number) => { setHanding(false); setAt(Math.min(last, Math.max(0, to))); }, [last]);
  const heading = useRef<HTMLHeadingElement>(null);
  const first = useRef(true);
  useEffect(() => { if (first.current) first.current = false; else heading.current?.focus(); }, [at]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey || (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft')) return;
      e.preventDefault();
      go(at + (e.key === 'ArrowRight' ? 1 : -1));
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [at, go]);

  const finish = async () => {
    setBusy(true);
    setError(null);
    try { onFinished(await api.finishExam(exam.id, now.current)); } catch (e) {
      setError(errorText(e, 'Your exam couldn’t be marked. Your answers are saved; try again.'));
      setBusy(false);
    }
  };

  const remaining = exam.minutes * 60 - seconds;
  return (
    <>
      <div className={s.top}>
        <span className={mergeClasses(s.time, remaining < 0 && s.over)} role="timer" aria-label={remaining < 0 ? 'Time over' : 'Time left'}>
          {remaining < 0 ? `${clock(-remaining)} over` : `${clock(remaining)} left`}
        </span>
        <button type="button" className={s.quiet} onClick={onLeave}>Finish later</button>
      </div>
      <ol className={s.numbers} aria-label="Questions">
        {exam.questions.map((_, i) => (
          <li key={i}>
            <button type="button" className={mergeClasses(s.number, answers[i] !== undefined && s.numberDone, i === at && !handing && s.numberNow)}
              aria-label={`Question ${i + 1}${answers[i] !== undefined ? ', answered' : ''}`} aria-current={i === at && !handing ? 'step' : undefined}
              onClick={() => go(i)}>{i + 1}</button>
          </li>
        ))}
      </ol>
      {handing ? (
        <Panel title="Hand it in?" text={left.length
          ? `${left.length === 1 ? `Question ${left[0] + 1} has` : `${left.length} questions have`} no answer. An empty one counts as wrong, so a guess costs nothing.`
          : 'Every question has an answer. Once it’s marked you can’t change them.'}>
          <button type="button" className={mergeClasses(s.btn, s.primary)} disabled={busy} onClick={() => void finish()}>{busy ? 'Marking…' : 'Hand it in'}</button>
          <button type="button" className={s.btn} disabled={busy} onClick={() => go(left[0] ?? at)}>{left.length ? 'Go to the empty one' : 'Look again'}</button>
          {error && <div className={s.error} role="alert">{error}</div>}
        </Panel>
      ) : (
        <section className={s.card} aria-label={`Question ${at + 1}`}>
          {!!q.frame?.objects.length && (
            <div className={s.figure}><StudyFigure frame={q.frame} height={figureHeight(q.frame)} label={`The drawing question ${at + 1} is about`} /></div>
          )}
          <div className={s.body}>
            <div className={s.of}>Question {at + 1} of {exam.questions.length}</div>
            <h2 ref={heading} tabIndex={-1} className={s.question}>{q.question}</h2>
            <StudyChoices key={at} choices={q.choices} picked={answers[at]} onPick={pick} />
            {error && <div className={mergeClasses(s.error, s.gap)} role="alert">{error}</div>}
            <div className={mergeClasses(s.actions, s.gap)}>
              <button type="button" className={s.btn} disabled={at === 0} onClick={() => go(at - 1)}>Back</button>
              {at < last && <button type="button" className={mergeClasses(s.btn, left.length > 0 && s.primary)} onClick={() => go(at + 1)}>Next</button>}
              {(at === last || left.length === 0) && (
                <button type="button" className={mergeClasses(s.btn, s.primary, s.push)} onClick={() => setHanding(true)}>Finish</button>
              )}
            </div>
          </div>
        </section>
      )}
    </>
  );
}

// ── marked ───────────────────────────────────────────────────────────────────
function Marked({ exam, onLearn, onOpenPage, onAnother, back }: {
  exam: Exam; back: ReactNode; onAnother: () => void;
  onLearn: (topic: { ask: string; lesson_id: string | null }) => void;
  onOpenPage: (assetId: string, name: string) => void;
}) {
  const s = useStyles();
  const right = exam.right ?? 0;
  const isRight = (q: ExamQuestion, i: number) => exam.answers[i] === q.answer;
  const wrong = exam.questions.map((q, i) => ({ q, i })).filter(({ q, i }) => !isRight(q, i));
  const [all, setAll] = useState(wrong.length === 0);
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => { heading.current?.focus(); }, []);

  const groups = [...new Set(exam.questions.map((q) => q.group ?? ''))].map((name) => {
    const its = exam.questions.map((q, i) => ({ q, i })).filter(({ q }) => (q.group ?? '') === name);
    return { name, of: its.length, right: its.filter(({ q, i }) => isRight(q, i)).length };
  });
  const topics = [...new Map(wrong.map(({ q }) => [q.topic, q])).values()];
  const before = exam.before && exam.before.total ? exam.before : null;
  const change = before ? right / exam.total - (before.right ?? 0) / before.total : 0;
  const shown = exam.questions.map((q, i) => ({ q, i })).filter(({ q, i }) => all || !isRight(q, i));

  return (
    <>
      <section className={mergeClasses(s.card, s.end)} aria-label="Your mark">
        <h1 ref={heading} tabIndex={-1} className={s.mark}>{right} of {exam.total}</h1>
        <div className={s.text}>
          {[wrong.length === 0 ? 'Every one right.' : null, `It took you ${clock(exam.seconds)} of ${exam.minutes}:00.`,
            before ? `Last time you got ${before.right} of ${before.total}${change > 0.04 ? ', so you’re getting better' : ''}.` : null].filter(Boolean).join(' ')}
        </div>
        {groups.length > 1 && (
          <ul className={s.bars} aria-label="By chapter">
            {groups.map((g) => (
              <li key={g.name}>
                <div className={s.barHead}><span className={s.barName} title={g.name}>{g.name}</span><span className={s.barNote}>{g.right} of {g.of}</span></div>
                <div className={s.track} aria-hidden="true"><i className={s.fill} style={{ width: `${(g.right / g.of) * 100}%` }} /></div>
              </li>
            ))}
          </ul>
        )}
        <div className={mergeClasses(s.actions, s.gap)}>
          {back}
          <button type="button" className={s.btn} onClick={onAnother}>Another exam</button>
        </div>
      </section>

      {topics.length > 0 && (
        <section className={mergeClasses(s.card, s.end)} aria-label="Go over these">
          <h2 className={s.h2} style={{ margin: 0 }}>Go over these</h2>
          <ul className={s.list}>
            {topics.map((q) => (
              <li key={q.topic} className={s.row}>
                <span className={s.rowText}>
                  <span className={s.rowName}>{q.title}</span>
                  {!!q.group && groups.length > 1 && <span className={s.rowNote}>{q.group}</span>}
                </span>
                <button type="button" className={mergeClasses(s.btn, s.small)} aria-label={`${q.lesson_id ? 'Open the lesson on' : 'Learn'} ${q.title}`}
                  onClick={() => onLearn({ ask: q.ask ?? q.title ?? '', lesson_id: q.lesson_id ?? null })}>{q.lesson_id ? 'Open the lesson' : 'Learn this'}</button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <div className={s.top}>
        <h2 className={s.h2}>{all ? 'Every question' : 'What you missed'}</h2>
        {wrong.length > 0 && wrong.length < exam.total && (
          <button type="button" className={s.quiet} onClick={() => setAll(!all)}>{all ? 'Only what I missed' : `Show all ${exam.total}`}</button>
        )}
      </div>
      {shown.map(({ q, i }) => <Answered key={i} q={q} n={i} picked={exam.answers[i]} onOpenPage={onOpenPage} />)}
    </>
  );
}

function Answered({ q, n, picked, onOpenPage }: { q: ExamQuestion; n: number; picked?: number; onOpenPage: (assetId: string, name: string) => void }) {
  const s = useStyles();
  const right = picked === q.answer;
  const frame = q.frame?.objects.length ? q.frame : null;
  const where = q.where && 'asset_id' in q.where ? q.where : null;
  return (
    <section className={s.card} aria-label={`Question ${n + 1}`}>
      {frame && <div className={s.figure}><StudyFigure frame={frame} height={figureHeight(frame)} label={`The drawing question ${n + 1} is about`} /></div>}
      <div className={s.body}>
        <div className={s.of}>Question {n + 1}</div>
        <h3 className={s.question}>{q.question}</h3>
        <StudyChoices choices={q.choices} picked={picked} answer={q.answer} locked onPick={() => undefined} />
        <div className={mergeClasses(s.verdict, right ? s.good : s.bad)}>
          {right ? 'Right' : `${picked === undefined ? 'You left this empty.' : 'Not quite.'} The answer is “${q.choices[q.answer ?? 0]}”.`}
        </div>
        {q.kind === 'computed' ? <div className={mergeClasses(s.text, s.gap)}>{q.why}</div> : <blockquote className={s.quote}>{q.why}</blockquote>}
        {where && (
          <button type="button" className={s.quiet} style={{ marginTop: 8, marginLeft: -8 }} onClick={() => onOpenPage(where.asset_id, where.name)}>
            {where.unit.charAt(0).toUpperCase() + where.unit.slice(1)} {where.page} of {where.name}
          </button>
        )}
      </div>
    </section>
  );
}

// ── on the course page ───────────────────────────────────────────────────────
const day = (ts: number) => new Date(ts).toLocaleDateString(undefined, { day: 'numeric', month: 'short' });

export function StudyExamCard({ courseId, version = '', onOpen }: {
  courseId: string;
  /* Changes when what the student has covered does. */
  version?: string;
  onOpen: (examId: string) => void;
}) {
  const s = useStyles();
  const [seen, setSeen] = useState<CourseExams | null>(null);
  const [length, setLength] = useState(10);
  const [scope, setScope] = useState<ExamSummary['scope'] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => api.courseExams(courseId).then(setSeen).catch(() => undefined), [courseId]);
  useEffect(() => { void load(); }, [load, version]);
  const open = seen?.exams.find((e) => e.status === 'writing' || e.status === 'ready') ?? null;
  useEffect(() => {
    if (open?.status !== 'writing') return;
    const timer = window.setInterval(() => void load(), POLL_MS * 2);
    return () => window.clearInterval(timer);
  }, [open?.status, load]);

  if (!seen || !seen.all) return null;
  const past = seen.exams.filter((e) => e.status === 'finished');
  // What has been covered, once that is enough to ask about; it can always be the other.
  const on = scope ?? (seen.covered >= Math.min(3, seen.all) ? 'covered' : 'all');
  const write = async () => {
    setBusy(true);
    setError(null);
    try { onOpen((await api.createExam(courseId, length, on)).id); } catch (e) {
      setError(errorText(e, 'The exam couldn’t be started. Try again.'));
    } finally { setBusy(false); }
  };
  const drop = (id: string) => api.deleteExam(id).then(load).catch((e) => setError(errorText(e, 'That exam couldn’t be deleted. Try again.')));

  return (
    <section className={s.aside} aria-label="Practice exam">
      <div className={s.lbl}>Practice exam</div>
      {open ? (
        <>
          <div className={s.text} role={open.status === 'writing' ? 'status' : undefined}>
            {open.status === 'writing' ? `Being written: ${open.total} of ${open.planned} questions ready.`
              : open.answered ? `You’ve answered ${open.answered} of ${open.total}.` : `${many(open.total, 'question')}, about ${many(open.minutes, 'minute')}.`}
          </div>
          <div className={s.actions}>
            <button type="button" className={mergeClasses(s.btn, s.primary)} onClick={() => onOpen(open.id)}>
              {open.status === 'writing' ? 'Look in' : open.answered ? 'Carry on' : 'Take it'}
            </button>
            <button type="button" className={s.quiet} onClick={() => void drop(open.id)}>Drop it</button>
          </div>
        </>
      ) : (
        <>
          <div className={s.text}>Questions from your own material, marked at the end with the page behind each answer.</div>
          <fieldset className={s.pickRow}>
            <legend className={s.legend}>Questions</legend>
            {seen.lengths.map((n) => (
              <button key={n} type="button" aria-pressed={n === length} className={mergeClasses(s.pick, n === length && s.pickOn)} onClick={() => setLength(n)}>{n}</button>
            ))}
          </fieldset>
          {seen.covered > 0 && seen.covered < seen.all && (
            <fieldset className={s.pickRow}>
              <legend className={s.legend}>On</legend>
              <button type="button" aria-pressed={on === 'covered'} className={mergeClasses(s.pick, on === 'covered' && s.pickOn)} onClick={() => setScope('covered')}>What I’ve covered</button>
              <button type="button" aria-pressed={on === 'all'} className={mergeClasses(s.pick, on === 'all' && s.pickOn)} onClick={() => setScope('all')}>The whole course</button>
            </fieldset>
          )}
          <div className={s.actions}>
            <button type="button" className={s.btn} disabled={busy} onClick={() => void write()}>{busy ? 'Starting…' : 'Write my exam'}</button>
          </div>
        </>
      )}
      {error && <div className={s.error} role="alert">{error}</div>}
      {past.length > 0 && (
        <ul className={s.list} aria-label="Exams you have taken" style={{ marginTop: 0 }}>
          {past.slice(0, 4).map((e) => (
            <li key={e.id} className={s.row}>
              <span className={s.rowText}>
                <span className={s.rowName}>{e.right} of {e.total}</span>
                <span className={s.rowNote}>{day(e.finished_at ?? e.created_at)}</span>
              </span>
              <button type="button" className={mergeClasses(s.btn, s.small)} aria-label={`See the exam of ${day(e.finished_at ?? e.created_at)}, ${e.right} of ${e.total}`} onClick={() => onOpen(e.id)}>See it</button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
