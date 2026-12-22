import { useCallback, useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { makeStyles, mergeClasses } from '@fluentui/react-components';
import { STUDY_FONT, STUDY_MONO, CardLinesSkeleton, StudyChoices, StudyFigure, figureHeight, studyVar as v } from '@primnox/ui';
import { api, errorText, type ReviewGrade, type ReviewQuestion, type ReviewResult, type ReviewReveal, type ReviewScope } from '../../../lib/crs';

/* One round of Review: a question at a time, what the answer was and why, and
 * when it comes back.
 *
 * A miss comes round again before the end, as a different example where
 * Primnox makes them, so nobody leaves on a wrong answer. Everything works from
 * the keyboard: a number picks, Enter goes on.
 */

/* How often one question comes back in a round before it waits for tomorrow. */
const TRIES = 3;
/* A miss waits for at least this many others, so it is remembered and not repeated. */
const APART = 3;
const WRITING_POLL_MS = 2500;

const useStyles = makeStyles({
  main: {
    flex: 1, minWidth: 0, minHeight: 0, overflowY: 'auto', boxSizing: 'border-box', padding: '28px 24px 40px',
    display: 'flex', flexDirection: 'column', alignItems: 'center',
    backgroundColor: v('canvas'), borderTopLeftRadius: '16px', fontFamily: STUDY_FONT, color: v('text'), lineHeight: 'normal',
  },
  col: { width: '100%', maxWidth: '600px', display: 'flex', flexDirection: 'column', rowGap: '18px' },
  top: { display: 'flex', alignItems: 'center', columnGap: '14px' },
  track: { flex: 1, height: '6px', borderRadius: '4px', backgroundColor: v('track'), overflow: 'hidden' },
  fill: {
    display: 'block', height: '100%', borderRadius: '4px', backgroundColor: v('brand'),
    transition: 'width 300ms cubic-bezier(0.2, 0.8, 0.2, 1)',
    '@media (prefers-reduced-motion: reduce)': { transition: 'none' },
  },
  count: { fontFamily: STUDY_MONO, fontWeight: 500, fontSize: '12px', color: v('text3'), whiteSpace: 'nowrap' },
  card: {
    backgroundColor: v('card'), border: `1px solid ${v('focusBorder')}`, borderRadius: '16px', boxShadow: v('cardShadow'), overflow: 'hidden',
  },
  head: {
    minHeight: '52px', boxSizing: 'border-box', padding: '10px 18px', display: 'flex', flexWrap: 'wrap', alignItems: 'center',
    justifyContent: 'space-between', columnGap: '12px', rowGap: '4px', borderBottom: `1px solid ${v('rule')}`,
  },
  about: { fontWeight: 600, fontSize: '14px' },
  chip: {
    display: 'inline-flex', alignItems: 'center', height: '24px', padding: '0 10px', borderRadius: '12px', fontSize: '12px',
    whiteSpace: 'nowrap', backgroundColor: v('brandChip'), color: v('brandText'),
  },
  figure: { borderBottom: `1px solid ${v('rule')}` },
  body: { padding: '18px' },
  question: { margin: 0, fontSize: '17px', lineHeight: '25px', fontWeight: 600, outlineStyle: 'none', overflowWrap: 'anywhere' },
  input: {
    marginTop: '14px', width: '100%', boxSizing: 'border-box', height: '46px', padding: '0 14px', borderRadius: '12px',
    border: `1px solid ${v('line')}`, backgroundColor: v('input'), color: v('text'), fontFamily: STUDY_FONT, fontSize: '15px',
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '1px' },
    '::placeholder': { color: v('text3') },
  },
  verdict: { fontSize: '15px', fontWeight: 600 },
  good: { color: v('brandText') },
  bad: { color: v('alertText') },
  why: { marginTop: '6px', fontSize: '14px', lineHeight: '21px', color: v('text2'), overflowWrap: 'anywhere' },
  answer: { marginTop: '14px', padding: '12px 14px', borderRadius: '12px', backgroundColor: v('brandChip'), border: `1px solid ${v('brandLine')}`, fontSize: '15px', fontWeight: 600, overflowWrap: 'anywhere' },
  typed: { marginTop: '12px', fontSize: '14px', lineHeight: '21px', color: v('text2'), overflowWrap: 'anywhere' },
  result: { marginTop: '16px', paddingTop: '16px', borderTop: `1px solid ${v('rule')}` },
  next: { marginTop: '10px', fontSize: '13px', color: v('text3') },
  actions: { marginTop: '16px', display: 'flex', flexWrap: 'wrap', alignItems: 'center', columnGap: '10px', rowGap: '10px' },
  btn: {
    display: 'inline-flex', alignItems: 'center', justifyContent: 'center', columnGap: '8px', height: '40px', padding: '0 18px',
    borderRadius: '99px', border: `1px solid ${v('line')}`, backgroundColor: v('raised'), color: v('text'), fontSize: '14px',
    fontWeight: 600, fontFamily: STUDY_FONT, cursor: 'pointer',
    ':hover': { border: `1px solid ${v('nodeLine')}` },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '2px' },
    ':disabled': { opacity: 0.55, cursor: 'default' },
  },
  primary: { backgroundColor: v('brand'), border: `1px solid ${v('brand')}`, color: v('onBrand'), ':hover': { border: `1px solid ${v('brand')}`, opacity: 0.92 } },
  quiet: {
    border: 0, backgroundColor: 'transparent', color: v('text3'), fontFamily: STUDY_FONT, fontSize: '13px', cursor: 'pointer',
    minHeight: '32px', padding: '4px 8px', borderRadius: '8px', whiteSpace: 'nowrap',
    ':hover': { color: v('text'), backgroundColor: v('raised') },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '1px' },
  },
  push: { marginLeft: 'auto' },
  foot: { display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', columnGap: '10px', rowGap: '4px' },
  error: { marginTop: '12px', fontSize: '13px', lineHeight: '19px', color: v('alert') },
  key: { fontFamily: STUDY_MONO, fontSize: '11px', fontWeight: 600, opacity: 0.75 },
  // ── the end, and nothing to ask ──
  end: { padding: '28px' },
  endTitle: { margin: 0, fontSize: '24px', lineHeight: '30px', fontWeight: 600, outlineStyle: 'none' },
  endText: { marginTop: '8px', fontSize: '14px', lineHeight: '21px', color: v('text2') },
  list: { margin: '18px 0 0', padding: 0, listStyleType: 'none' },
  row: {
    display: 'flex', alignItems: 'center', justifyContent: 'space-between', columnGap: '12px', padding: '10px 0', fontSize: '14px',
    borderTop: `1px solid ${v('rule')}`,
  },
  rowName: { minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', fontWeight: 600 },
  rowNote: { flex: 'none', fontSize: '13px', color: v('text3') },
});

/* "tomorrow", "in 3 days", "in 2 weeks": when a question comes back. */
export function inDays(days: number): string {
  if (days <= 0) return 'later today';
  if (days === 1) return 'tomorrow';
  if (days < 14) return `in ${days} days`;
  if (days < 60) return `in ${Math.round(days / 7)} weeks`;
  if (days < 360) return `in ${Math.round(days / 30)} months`;
  return 'in a year';
}

const comesBack = (next: ReviewGrade['next']): string =>
  `You’ll be asked again ${inDays(next.days)}${next.for_exam ? ', in time for the exam' : ''}.`;

/* What the learner did with each thing asked: the first answer counts. */
type Tally = { name: string; right: boolean; days: number };

export function StudyReview({ scope, title, onDone, onOpenLesson }: {
  scope: ReviewScope;
  /* What this round is on, for its heading: a course or a lesson, else everything. */
  title?: string | null;
  onDone: () => void;
  onOpenLesson: (lessonId: string, step?: number) => void;
}) {
  const s = useStyles();
  const [round, setRound] = useState(0);
  const [ahead, setAhead] = useState(!!scope.ahead);
  const [queue, setQueue] = useState<ReviewQuestion[] | null>(null);
  const [left, setLeft] = useState(0);
  const [writing, setWriting] = useState(0);
  const [at, setAt] = useState(0);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [tally, setTally] = useState<Map<string, Tally>>(new Map());
  const asked = useRef<Map<string, number>>(new Map());
  const { course_id, lesson_id } = scope;

  useEffect(() => {
    let live = true;
    let timer: number | undefined;
    const load = () => {
      api.reviewSession({ course_id, lesson_id, ahead }).then((r) => {
        if (!live) return;
        setLoadError(null);
        setWriting(r.writing);
        setLeft(r.left);
        setQueue(r.questions);
        // A lesson just finished: the model is still writing its questions.
        if (!r.questions.length && r.writing) timer = window.setTimeout(load, WRITING_POLL_MS);
      }).catch((e) => { if (live) setLoadError(errorText(e, 'Your questions couldn’t be loaded. Try again.')); });
    };
    setQueue(null);
    setAt(0);
    setTally(new Map());
    asked.current = new Map();
    load();
    return () => { live = false; window.clearTimeout(timer); };
  }, [course_id, lesson_id, ahead, round]);

  const current = queue?.[at];

  /* Kept with the answer, not with Continue: closing the round there loses nothing. */
  const graded = useCallback((q: ReviewQuestion, r: ReviewGrade, was: 'answer' | 'guess') => {
    setTally((t) => {
      const next = new Map(t);
      const before = next.get(q.card_id);
      next.set(q.card_id, {
        // Made fresh each time, it goes by its subject; one that is always the same goes by its words.
        name: q.kind === 'practice' ? q.about : q.question,
        right: (before && was === 'answer' ? before.right : true) && r.correct,
        days: r.next.days,
      });
      return next;
    });
    const times = asked.current.get(q.card_id) ?? 0;
    if (was === 'answer') asked.current.set(q.card_id, times + 1);
    if (r.again && times + (was === 'answer' ? 1 : 0) < TRIES) {
      const again = r.again;
      setQueue((list) => {
        if (!list) return list;
        const place = Math.min(list.indexOf(q) + 1 + APART, list.length);
        return [...list.slice(0, place), again, ...list.slice(place)];
      });
    }
  }, []);

  const frame = (children: ReactNode) => (
    <div className={s.main} data-study-review="">
      <div className={s.col}>{children}</div>
    </div>
  );
  const top = (done: number, of: number) => (
    <div className={s.top}>
      <div className={s.track} role="progressbar" aria-label="Review progress" aria-valuemin={0} aria-valuemax={of} aria-valuenow={done}>
        <i className={s.fill} style={{ width: `${of ? (done / of) * 100 : 0}%` }} />
      </div>
      <span className={s.count}>{Math.min(done + 1, of)} / {of}</span>
      <button type="button" className={s.quiet} onClick={onDone}>Stop here</button>
    </div>
  );

  if (loadError) {
    return frame(
      <Panel title="Your questions couldn’t be loaded" text={loadError}>
        <button type="button" className={mergeClasses(s.btn, s.primary)} onClick={() => { setLoadError(null); setRound((n) => n + 1); }}>Try again</button>
        <button type="button" className={s.btn} onClick={onDone}>Back to Study</button>
      </Panel>,
    );
  }
  if (!queue) return frame(<section className={mergeClasses(s.card, s.end)}><CardLinesSkeleton label="Loading your questions…" lines={4} /></section>);
  if (!queue.length) {
    return frame(writing ? (
      <Panel title="Writing your questions" text="Your model is reading the lesson and writing a few questions on it. They appear here in a moment." busy>
        <button type="button" className={s.btn} onClick={onDone}>Do it later</button>
      </Panel>
    ) : (
      <Panel
        title={ahead ? 'Nothing to ask yet' : 'Nothing is due today'}
        text={ahead ? 'Finish a lesson, and its questions come here by themselves.' : 'Every question you’ve seen is still fresh. You can practise anyway; it won’t change when they come back.'}
      >
        <button type="button" className={mergeClasses(s.btn, s.primary)} onClick={onDone}>Back to Study</button>
        {!ahead && <button type="button" className={s.btn} onClick={() => setAhead(true)}>Practise anyway</button>}
      </Panel>
    ));
  }
  if (!current) {
    const all = [...tally.values()];
    const right = all.filter((t) => t.right).length;
    return frame(
      <Panel
        title={!all.length ? 'That’s the round' : right === all.length ? 'Every one right' : `${right} of ${all.length} right first time`}
        text={!all.length ? 'You skipped every question, so they stay where they were.'
          : right === all.length ? 'Each comes back later than last time, just before you’d forget it.'
            : 'The ones you missed come back tomorrow. The rest wait longer.'}
      >
        {left > 0 && (
          <button type="button" className={mergeClasses(s.btn, s.primary)} onClick={() => setRound((n) => n + 1)}>
            Do {left} more
          </button>
        )}
        <button type="button" className={mergeClasses(s.btn, !left && s.primary)} onClick={onDone}>Back to Study</button>
        {all.length > 0 && (
          <ul className={s.list} style={{ width: '100%' }}>
            {all.map((t, i) => (
              <li key={i} className={s.row}>
                <span className={s.rowName} title={t.name}>{t.name}</span>
                <span className={s.rowNote}>{t.right ? 'Right' : 'Missed'} · back {inDays(t.days)}</span>
              </li>
            ))}
          </ul>
        )}
      </Panel>,
    );
  }
  return frame(
    <>
      {title && <div className={s.count}>{title}</div>}
      {top(at, queue.length)}
      <Asked
        key={`${round}:${at}`}
        q={current}
        again={(asked.current.get(current.card_id) ?? 0) > 0}
        onGraded={(r, was) => graded(current, r, was)}
        onNext={() => setAt((n) => n + 1)}
        onOpenLesson={onOpenLesson}
        onRemoved={(gone) => { if (gone) setQueue((list) => list && list.filter((x, i) => i <= at || x.card_id !== current.card_id)); }}
      />
    </>,
  );
}

function Panel({ title, text, busy = false, children }: { title: string; text: string; busy?: boolean; children: ReactNode }) {
  const s = useStyles();
  const heading = useRef<HTMLHeadingElement>(null);
  // A new screen in the same place: say so, rather than leave the focus on a button that is gone.
  useEffect(() => { heading.current?.focus(); }, [title]);
  return (
    <section className={mergeClasses(s.card, s.end)} aria-busy={busy}>
      <h1 ref={heading} tabIndex={-1} className={s.endTitle}>{title}</h1>
      <div className={s.endText} role={busy ? 'status' : undefined}>{text}</div>
      <div className={s.actions}>{children}</div>
    </section>
  );
}

const CHIP: Record<ReviewQuestion['kind'], string> = {
  practice: 'New example each time',
  predict: 'From your lesson',
  recall: 'From memory',
};

/* One question, from asking it to going on. Mounted afresh for each. */
function Asked({ q, again, onGraded, onNext, onOpenLesson, onRemoved }: {
  q: ReviewQuestion;
  again: boolean;
  onGraded: (r: ReviewGrade, was: 'answer' | 'guess') => void;
  onNext: () => void;
  onOpenLesson: (lessonId: string, step?: number) => void;
  onRemoved: (gone: boolean) => void;
}) {
  const s = useStyles();
  const [picked, setPicked] = useState<number | null | undefined>(undefined);   // null: "I don't know"
  const [result, setResult] = useState<ReviewResult | null>(null);
  const [guessed, setGuessed] = useState(false);
  const [typed, setTyped] = useState('');
  const [shown, setShown] = useState<ReviewReveal | null>(null);
  const [opinion, setOpinion] = useState<{ verdict: 'right' | 'partly' | 'wrong' | null; missing: string } | 'asking' | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [gone, setGone] = useState(false);
  const live = useRef(true);
  useEffect(() => { live.current = true; return () => { live.current = false; }; }, []);

  const heading = useRef<HTMLHeadingElement>(null);
  const field = useRef<HTMLInputElement>(null);
  const goOn = useRef<HTMLButtonElement>(null);
  useEffect(() => { (field.current ?? heading.current)?.focus(); }, []);
  // Enter goes on, once there is an answer to go on from.
  useEffect(() => { if (result || gone) goOn.current?.focus(); }, [result, gone]);

  const run = async (work: () => Promise<void>, what: string) => {
    if (busy) return;
    setBusy(true);
    setError(null);
    try { await work(); } catch (e) { if (live.current) setError(errorText(e, what)); } finally { if (live.current) setBusy(false); }
  };

  const answer = (choice: number | null) => {
    if (result || busy) return;
    setPicked(choice);
    void run(async () => {
      try {
        const r = await api.answerReview(q.card_id, q.seed, choice);
        onGraded(r, 'answer');
        if (live.current) setResult(r);
      } catch (e) {
        if (live.current) setPicked(undefined);
        throw e;
      }
    }, 'Your answer couldn’t be checked. Try again.');
  };

  const guess = () => run(async () => {
    if (!result) return;
    const r = await api.guessedReview(result.review_id);
    onGraded(r, 'guess');
    if (!live.current) return;
    setGuessed(true);
    setResult({ ...result, next: r.next });
  }, 'That couldn’t be saved. Try again.');

  const reveal = () => run(async () => {
    const mine = typed.trim();
    const r = await api.revealReview(q.card_id, mine);
    if (!live.current) return;
    setShown(r);
    if (!mine || r.matches) return;
    // The answer is on screen already; the model's reading of theirs can take its time.
    setOpinion('asking');
    api.judgeReview(q.card_id, mine)
      .then((o) => { if (live.current) setOpinion(o); })
      .catch(() => { if (live.current) setOpinion(null); });
  }, 'The answer couldn’t be shown. Try again.');

  const grade = (knew: boolean) => run(async () => {
    onGraded(await api.gradeReview(q.card_id, knew), 'answer');
    onNext();
  }, 'That couldn’t be saved. Try again.');

  const remove = () => run(async () => {
    await api.removeReview(q.card_id);
    onRemoved(true);
    if (live.current) setGone(true);
  }, 'That question couldn’t be put away. Try again.');
  const undo = () => run(async () => {
    await api.restoreReview(q.card_id);
    if (live.current) setGone(false);
  }, 'That question couldn’t be brought back. Try again.');

  // 1 and 2 say how it went, like the number keys on a choice.
  const gradeKey = useRef(grade);
  gradeKey.current = grade;
  const grading = !!shown && !gone;
  useEffect(() => {
    if (!grading) return;
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA')) return;
      if (e.ctrlKey || e.metaKey || e.altKey || e.repeat || (e.key !== '1' && e.key !== '2')) return;
      e.preventDefault();
      void gradeKey.current(e.key === '1');
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [grading]);
  useEffect(() => { if (shown) heading.current?.focus(); }, [shown]);

  // Told apart when it is asked: answering it is what makes it asked.
  const [repeat] = useState(again);
  const drawn = result?.after ?? shown?.after ?? q.frame;
  const figure = drawn?.objects.length ? drawn : null;
  // As tall as its first drawing needs, and kept there: the answers don't move
  // under the pointer when the next drawing is a different size.
  const tall = useRef(0);
  if (figure && !tall.current) tall.current = figureHeight(figure);
  const right = result ? result.correct && !guessed : false;
  const verdict = opinion && opinion !== 'asking' ? opinion : null;

  return (
    <section className={s.card} aria-label={`Question about ${q.about}`}>
      <div className={s.head}>
        <span className={s.about}>{q.about}</span>
        <span className={s.chip}>{repeat ? (q.kind === 'practice' ? 'Again, with a new example' : 'Again') : CHIP[q.kind]}</span>
      </div>
      {figure && (
        <div className={s.figure}>
          <StudyFigure frame={figure} height={tall.current} label={result ? `What happens: ${result.why}` : shown ? shown.why : `The drawing the question is about: ${q.about}`} />
        </div>
      )}
      <div className={s.body}>
        <h2 ref={heading} tabIndex={-1} className={s.question}>{q.question}</h2>

        {gone ? (
          <div className={s.result} role="status">
            <div className={s.verdict}>You won’t be asked this again.</div>
            <div className={s.actions}>
              <button ref={goOn} type="button" className={mergeClasses(s.btn, s.primary)} onClick={onNext}>Continue</button>
              <button type="button" className={s.btn} disabled={busy} onClick={() => void undo()}>Undo</button>
            </div>
          </div>
        ) : q.choices ? (
          <>
            <StudyChoices choices={q.choices} picked={picked ?? undefined} answer={result?.answer} locked={busy || !!result} onPick={answer} />
            {result && (
              <div className={s.result}>
                <div aria-live="polite">
                  <div className={mergeClasses(s.verdict, right ? s.good : s.bad)}>
                    {guessed ? 'Counted as a guess' : right ? 'Right' : picked === null ? `The answer is “${result.answer_text}”` : `Not quite. The answer is “${result.answer_text}”`}
                  </div>
                  <div className={s.why}>{result.why}</div>
                  <div className={s.next}>{comesBack(result.next)}</div>
                </div>
                <div className={s.actions}>
                  <button ref={goOn} type="button" className={mergeClasses(s.btn, s.primary)} onClick={onNext}>Continue</button>
                  {right && <button type="button" className={s.btn} disabled={busy} onClick={() => void guess()}>I guessed</button>}
                </div>
              </div>
            )}
          </>
        ) : !shown ? (
          <>
            <input
              ref={field} className={s.input} value={typed} maxLength={500} aria-label="Your answer"
              placeholder="Type your answer, or just think of it"
              onChange={(e) => setTyped(e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Enter' && !e.nativeEvent.isComposing) { e.preventDefault(); void reveal(); } }}
            />
            <div className={s.actions}>
              <button type="button" className={mergeClasses(s.btn, s.primary)} disabled={busy} onClick={() => void reveal()}>
                {typed.trim() ? 'Check' : 'Show the answer'}
              </button>
            </div>
          </>
        ) : (
          <div aria-live="polite">
            <div className={s.answer}>{shown.answer_text}</div>
            {typed.trim() && !shown.matches && <div className={s.typed}>You said: {typed.trim()}</div>}
            {shown.matches ? <div className={mergeClasses(s.typed, s.good)}>That’s what you said.</div>
              : opinion === 'asking' ? <div className={s.next}>Your model is comparing the two…</div>
                : verdict?.verdict ? (
                  <div className={s.typed}>
                    Your model says: {verdict.verdict === 'right' ? 'that’s right.' : verdict.verdict === 'partly' ? 'partly right.' : 'not quite.'} {verdict.missing}
                  </div>
                ) : null}
            <div className={s.why}>{shown.why}</div>
            <div className={s.actions}>
              <button type="button" disabled={busy} aria-keyshortcuts="1" onClick={() => void grade(true)}
                className={mergeClasses(s.btn, (shown.matches || verdict?.verdict === 'right' || !verdict?.verdict) && s.primary)}>
                <span className={s.key} aria-hidden="true">1</span>I knew it
              </button>
              <button type="button" disabled={busy} aria-keyshortcuts="2" onClick={() => void grade(false)}
                className={mergeClasses(s.btn, !!verdict?.verdict && verdict.verdict !== 'right' && s.primary)}>
                <span className={s.key} aria-hidden="true">2</span>I didn’t
              </button>
            </div>
          </div>
        )}
        {error && (
          <div className={s.error} role="alert">
            {error} <button type="button" className={s.quiet} onClick={onNext}>Skip it</button>
          </div>
        )}
        {!gone && (
          <div className={mergeClasses(s.foot, s.actions)}>
            {q.choices && !result
              ? <button type="button" className={s.quiet} disabled={busy} onClick={() => answer(null)}>I don’t know</button>
              : <button type="button" className={s.quiet} onClick={() => onOpenLesson(q.lesson_id, q.step ?? undefined)}>See the lesson</button>}
            <button type="button" className={s.quiet} disabled={busy} onClick={() => void remove()}>Never ask this again</button>
          </div>
        )}
      </div>
    </section>
  );
}
