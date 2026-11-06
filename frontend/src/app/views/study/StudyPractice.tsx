import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Spinner, Textarea, makeStyles, mergeClasses } from '@fluentui/react-components';
import { STUDY_MONO, studyVar as v } from '@primnox/ui';
import { api, type BankLesson, type PracticeSession, type StudyAnswer, type StudyPattern, type StudyQuestion } from '../../../lib/crs';
import {
  BoardFigure, Chip, DISPLAY, ProgressBars, SourcePaper, dayStamp, markedBy, splitByQuotes, useKit, usePracticeVars, x,
  type BarState, type Span,
} from './practiceKit';

/* Practice, as the design board's Practice screen draws it: a question, your
 * answer, then its mark, point by point, with the words that earned or lost
 * each mark picked out in your answer and the reasons in the margin. Beside
 * it, a mistake you keep making, what comes next, and where the model answer
 * comes from.
 *
 * A prediction is marked by the lesson's engine. A written answer is marked on
 * this PC by the local model against a rubric, and only a marking that passed
 * the checks is shown as one; otherwise you see the model answer and mark
 * yourself. */

const POLL_MS = 3000;

const useStyles = makeStyles({
  col: { flex: '999 1 640px', minWidth: 0, display: 'flex', flexDirection: 'column', rowGap: '20px' },
  aside: { flex: '1 1 320px', maxWidth: '380px', minWidth: 0, display: 'flex', flexDirection: 'column', rowGap: '16px' },
  chips: { display: 'flex', columnGap: '8px', alignItems: 'center', flexWrap: 'wrap', rowGap: '8px' },
  h1: { margin: '14px 0 0', font: `600 24px/34px ${DISPLAY}`, maxWidth: '34em', textWrap: 'balance' },
  // ── answering ──
  answerCard: { padding: '24px 28px', display: 'flex', flexDirection: 'column', rowGap: '14px' },
  textarea: {
    width: '100%',
    '& textarea': { fontSize: '16px', lineHeight: '26px', minHeight: '150px', fontFamily: 'inherit' },
  },
  row: { display: 'flex', columnGap: '10px', rowGap: '10px', flexWrap: 'wrap', alignItems: 'center' },
  hint: { fontSize: '12px', color: v('text3') },
  busy: { display: 'flex', alignItems: 'center', columnGap: '10px', fontSize: '14px', color: v('text2') },
  context: { display: 'flex', flexWrap: 'wrap', gap: '20px', padding: '20px', alignItems: 'center' },
  contextText: { flex: '1 1 220px', fontSize: '15px', lineHeight: '23px', color: v('text2') },
  opts: { display: 'flex', flexDirection: 'column', rowGap: '10px' },
  opt: {
    display: 'flex', alignItems: 'center', columnGap: '14px', width: '100%', padding: '14px 18px', borderRadius: '12px',
    border: `1px solid ${x('wellLine')}`, backgroundColor: x('well'), color: v('text'), fontSize: '15px', fontFamily: 'inherit',
    textAlign: 'left', cursor: 'pointer', boxSizing: 'border-box',
    ':hover': { border: `1px solid ${v('nodeLine')}` },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '2px' },
  },
  optOn: { border: `1px solid ${v('brand')}`, backgroundColor: v('brandChip'), boxShadow: `0 0 0 4px ${x('ring')}`, ':hover': { border: `1px solid ${v('brand')}` } },
  key: {
    width: '28px', height: '28px', borderRadius: '8px', display: 'grid', placeItems: 'center', flex: 'none',
    backgroundColor: v('chip'), color: v('text2'), font: `600 13px ${STUDY_MONO}`,
  },
  keyOn: { backgroundColor: v('brand'), color: v('onBrand') },
  // ── the marked answer ──
  marked: { display: 'flex', flexWrap: 'wrap', overflow: 'hidden' },
  markedMain: { flex: '999 1 420px', minWidth: 0, padding: '24px 28px' },
  markedHead: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', columnGap: '12px' },
  score: { display: 'flex', alignItems: 'baseline', columnGap: '6px' },
  scoreBig: { font: `600 34px/36px ${DISPLAY}` },
  scoreOf: { fontSize: '14px', color: v('text3') },
  answer: { margin: '16px 0 0', fontSize: '17px', lineHeight: '30px', color: v('text'), whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' },
  ok: { boxShadow: `inset 0 -2px ${v('brand')}`, backgroundColor: x('okMark') },
  no: { boxShadow: `inset 0 -2px ${v('alert')}`, backgroundColor: x('noMark') },
  pin: {
    display: 'inline-grid', placeItems: 'center', width: '18px', height: '18px', borderRadius: '50%', font: `700 10px ${STUDY_MONO}`,
    verticalAlign: '2px', marginLeft: '3px', lineHeight: 1,
  },
  pinOk: { backgroundColor: v('brand'), color: v('onBrand') },
  pinNo: { backgroundColor: v('alert'), color: x('noInk') },
  rubric: { marginTop: '22px', display: 'flex', flexDirection: 'column', rowGap: '10px', fontSize: '14px' },
  rubricRow: { display: 'flex', columnGap: '12px', alignItems: 'flex-start', lineHeight: '20px' },
  rubricToggle: {
    border: `1px dashed ${v('line')}`, borderRadius: '8px', padding: '6px 8px', margin: '-7px -9px', background: 'transparent',
    color: 'inherit', font: 'inherit', textAlign: 'left', cursor: 'pointer',
    ':focus-visible': { outline: `2px solid ${v('brand')}` },
  },
  tick: { color: v('brand'), fontWeight: 700, width: '16px', flex: 'none' },
  cross: { color: v('alert'), fontWeight: 700, width: '16px', flex: 'none' },
  rubricText: { flex: 1, minWidth: 0 },
  rubricMissed: { color: v('text2') },
  rubricScore: { font: `500 12px ${STUDY_MONO}`, color: v('text3'), lineHeight: '20px' },
  margin: {
    flex: '1 1 260px', minWidth: 0, backgroundColor: x('margin'), borderLeft: `1px solid ${v('rule')}`, padding: '24px',
    display: 'flex', flexDirection: 'column', rowGap: '14px', boxSizing: 'border-box',
  },
  note: { display: 'flex', columnGap: '10px' },
  noteText: { fontSize: '13px', lineHeight: '19px', color: v('text2') },
  noteNo: { padding: '12px', borderRadius: '10px', backgroundColor: v('alertSoft') },
  noteNoText: { color: x('noNote') },
  notePin: { margin: '2px 0 0', flex: 'none' },
  footNote: { marginTop: 'auto', fontSize: '12px', lineHeight: '18px', color: v('text3') },
  model: { padding: '20px 24px' },
  modelText: { marginTop: '8px', fontSize: '15px', lineHeight: '24px' },
  notice: { padding: '12px 14px', borderRadius: '10px', backgroundColor: v('alertSoft'), color: v('alertText'), fontSize: '14px', lineHeight: '20px', marginTop: '16px' },
  // ── the aside ──
  pattern: { padding: '20px', border: `1px solid ${x('amberLine')}`, backgroundColor: x('amberBg'), borderRadius: '16px' },
  patternLbl: { color: v('amber') },
  patternTitle: { marginTop: '10px', fontSize: '18px', fontWeight: 600, lineHeight: '24px' },
  patternText: { margin: '8px 0 0', fontSize: '13px', lineHeight: '20px', color: x('amberText') },
  patternDays: { marginTop: '14px', display: 'flex', columnGap: '8px' },
  patternDay: { flex: 1, minWidth: 0, padding: '10px', borderRadius: '8px', backgroundColor: x('amberChip'), fontSize: '12px', color: x('amberText') },
  patternNow: { backgroundColor: x('amberNow'), color: x('amberNowText') },
  dayStamp: { font: `600 11px ${STUDY_MONO}`, color: v('text3') },
  dayNow: { color: v('amber') },
  calm: { padding: '20px' },
  calmText: { margin: '10px 0 0', fontSize: '13px', lineHeight: '20px', color: v('text2') },
  nextList: { marginTop: '12px', display: 'flex', flexDirection: 'column', rowGap: '10px' },
  nextItem: { padding: '12px 14px', borderRadius: '10px', backgroundColor: v('raised'), fontSize: '14px', lineHeight: '20px' },
  nextSub: { marginTop: '6px', fontSize: '12px', color: v('text3') },
  // ── waiting and done ──
  center: { flex: 1, display: 'flex', justifyContent: 'center', padding: '56px 40px', backgroundColor: v('canvas') },
  centerCol: { width: '100%', maxWidth: '720px', display: 'flex', flexDirection: 'column', rowGap: '20px' },
  bankRow: { display: 'flex', alignItems: 'center', columnGap: '12px', padding: '10px 0', borderBottom: `1px solid ${v('rule')}`, ':last-child': { borderBottom: 0 } },
  bankTitle: { flex: 1, minWidth: 0, fontSize: '14px', fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  bankState: { fontSize: '12px', color: v('text3') },
  doneScore: { font: `600 40px/46px ${DISPLAY}` },
  doneRow: { display: 'flex', alignItems: 'center', columnGap: '12px', padding: '12px 0', borderBottom: `1px solid ${v('rule')}`, ':last-child': { borderBottom: 0 } },
  dot: { width: '8px', height: '8px', borderRadius: '50%', flex: 'none' },
  doneQ: { flex: 1, minWidth: 0, fontSize: '14px', lineHeight: '20px' },
});

const HABIT = new Set(['treats', 'thinks', 'confuses', 'mixes', 'assumes', 'believes', 'forgets', 'misses', 'uses', 'expects',
  'reads', 'mistakes', 'sees', 'counts', 'swaps', 'ignores', 'drops', 'puts', 'calls', 'takes', 'applies']);

/* "treats balancing as sorting" -> "You treat balancing as sorting". */
export function habitTitle(label: string): string {
  const [first, ...rest] = label.trim().split(/\s+/);
  if (first && HABIT.has(first.toLowerCase())) {
    const w = first.toLowerCase();
    const base = /(x|ch|sh|ss|z)es$/.test(w) ? w.slice(0, -2) : w === 'applies' ? 'apply' : w.slice(0, -1);
    return ['You', base, ...rest].join(' ');
  }
  return label.charAt(0).toUpperCase() + label.slice(1);
}

const ORDINAL = ['', 'first', 'second', 'third', 'fourth', 'fifth'];

function verdictBar(a: StudyAnswer | undefined): BarState | null {
  if (!a) return null;
  if (a.verdict === 'right') return 'right';
  if (a.verdict === 'wrong') return 'wrong';
  return 'partly';
}

/* A prediction marked: each choice, the one picked and the right one, and
   the lesson's own caption for why. */
function MarkedChoice({ q, a }: { q: StudyQuestion; a: StudyAnswer }) {
  const s = useStyles();
  const k = useKit();
  return (
    <section className={mergeClasses(k.card, s.marked)} aria-label="Your answer, checked">
      <div className={s.markedMain}>
        <div className={s.markedHead}>
          <div className={k.lbl}>Your answer, checked</div>
          <div className={s.score}><span className={s.scoreBig}>{a.score}</span><span className={s.scoreOf}>/ {a.out_of}</span></div>
        </div>
        <div className={s.rubric}>
          {q.choices.map((c, i) => {
            const right = i === q.correct;
            const picked = i === a.choice;
            if (!right && !picked) {
              return <div key={i} className={s.rubricRow}><span className={s.tick} aria-hidden="true" /><span className={mergeClasses(s.rubricText, s.rubricMissed)}>{c}</span></div>;
            }
            return (
              <div key={i} className={s.rubricRow}>
                <span className={right ? s.tick : s.cross} aria-hidden="true">{right ? '✓' : '✗'}</span>
                <span className={mergeClasses(s.rubricText, !right && s.rubricMissed)}>{c}</span>
                <span className={s.rubricScore}>{picked ? (right ? 'your answer' : 'your answer') : 'the answer'}</span>
              </div>
            );
          })}
        </div>
      </div>
      <div className={s.margin}>
        <div className={k.lbl}>From the lesson</div>
        <div className={s.noteText}>{q.explain || q.context}</div>
        <div className={s.footNote}>Checked against the lesson’s own drawing{q.engine ? `, computed by its ${q.engine === 'avl' ? 'AVL' : q.engine} engine` : ''}.</div>
      </div>
    </section>
  );
}

/* A written answer marked: what earned and lost marks picked out in it, the
   rubric with a mark per point, and the reasons in the margin. */
function MarkedShort({ q, a, onCorrect }: {
  q: StudyQuestion; a: StudyAnswer; onCorrect: (body: { awarded?: boolean[]; verdict?: 'right' | 'partly' | 'wrong' }) => Promise<void>;
}) {
  const s = useStyles();
  const k = useKit();
  const [editing, setEditing] = useState<boolean[] | null>(null);
  const [saving, setSaving] = useState(false);
  const spans: Span[] = [
    ...a.marks.filter((m) => m.awarded && m.quote).map((m) => ({ quote: m.quote, tone: 'ok' as const, note: m.note })),
    ...a.wrong.map((w) => ({ quote: w.quote, tone: 'no' as const, note: w.note })),
  ];
  const pieces = splitByQuotes(a.answer, spans);
  const pinned = pieces.filter((p) => p.span);
  const save = async (body: { awarded?: boolean[]; verdict?: 'right' | 'partly' | 'wrong' }) => {
    setSaving(true);
    try { await onCorrect(body); setEditing(null); } finally { setSaving(false); }
  };

  if (a.verdict === 'unmarked') {
    return (
      <section className={mergeClasses(k.card, s.marked)} aria-label="Your answer">
        <div className={s.markedMain}>
          <div className={k.lbl}>Your answer</div>
          <p className={s.answer}>{a.answer}</p>
          <div className={s.notice} role="note">Not marked. {a.reason}</div>
          <div className={s.row} style={{ marginTop: 16 }}>
            <span className={s.hint}>Compare with the model answer, then mark it yourself:</span>
            <button type="button" className={mergeClasses(k.btn, k.small)} disabled={saving} onClick={() => void save({ verdict: 'right' })}>I had it all</button>
            <button type="button" className={mergeClasses(k.btn, k.small)} disabled={saving} onClick={() => void save({ verdict: 'partly' })}>Partly</button>
            <button type="button" className={mergeClasses(k.btn, k.small)} disabled={saving} onClick={() => void save({ verdict: 'wrong' })}>I missed it</button>
          </div>
        </div>
        <div className={s.margin}>
          <div className={k.lbl}>Model answer</div>
          <div className={s.noteText}>{q.answer}</div>
          <div className={k.lbl} style={{ marginTop: 6 }}>A full answer says</div>
          {(q.points ?? []).map((p, i) => <div key={i} className={s.noteText}>{i + 1}. {p}</div>)}
        </div>
      </section>
    );
  }

  const marks = editing ?? a.marks.map((m) => m.awarded);
  const score = editing ? editing.filter(Boolean).length : a.score;
  return (
    <section className={mergeClasses(k.card, s.marked)} aria-label="Your answer, marked">
      <div className={s.markedMain}>
        <div className={s.markedHead}>
          <div className={k.lbl}>Your answer, marked{a.marked_by === 'you' ? ' by you' : ''}</div>
          <div className={s.score} aria-label={`${score} out of ${a.out_of}`}>
            <span className={s.scoreBig}>{Number.isInteger(score) ? score : score.toFixed(1)}</span><span className={s.scoreOf}>/ {a.out_of}</span>
          </div>
        </div>
        {a.answer ? (
          <p className={s.answer}>
            {pieces.map((p, i) => (p.span ? (
              <span key={i}>
                <span className={p.span.tone === 'ok' ? s.ok : s.no}>{p.text}</span>
                <span className={mergeClasses(s.pin, p.span.tone === 'ok' ? s.pinOk : s.pinNo)} aria-label={`note ${p.span.pin}`}>{p.span.pin}</span>
              </span>
            ) : <span key={i}>{p.text}</span>))}
          </p>
        ) : <p className={s.answer} style={{ color: v('text3') }}>You didn’t write an answer.</p>}
        <div className={s.rubric} role="list" aria-label="Rubric">
          {a.marks.map((m, i) => {
            const got = marks[i];
            const body = (
              <>
                <span className={got ? s.tick : s.cross} aria-hidden="true">{got ? '✓' : '✗'}</span>
                <span className={mergeClasses(s.rubricText, !got && s.rubricMissed)}>{m.text}</span>
                <span className={s.rubricScore}>{got ? 1 : 0}/1</span>
              </>
            );
            return editing ? (
              <button key={i} type="button" role="listitem" className={mergeClasses(s.rubricRow, s.rubricToggle)} aria-pressed={got}
                onClick={() => setEditing(marks.map((g, j) => (j === i ? !g : g)))}>{body}</button>
            ) : <div key={i} role="listitem" className={s.rubricRow}>{body}</div>;
          })}
        </div>
        {editing && (
          <div className={s.row} style={{ marginTop: 18 }}>
            <button type="button" className={mergeClasses(k.btn, k.primary, k.small)} disabled={saving} onClick={() => void save({ awarded: editing })}>Save my marks</button>
            <button type="button" className={mergeClasses(k.btn, k.small)} onClick={() => setEditing(null)}>Cancel</button>
            <span className={s.hint}>Click a point to give or take its mark.</span>
          </div>
        )}
      </div>
      <div className={s.margin}>
        <div className={k.lbl}>Margin notes</div>
        {pinned.map((p) => (
          <div key={p.span?.pin} className={mergeClasses(s.note, p.span?.tone === 'no' && s.noteNo)}>
            <span className={mergeClasses(s.pin, s.notePin, p.span?.tone === 'ok' ? s.pinOk : s.pinNo)} aria-hidden="true">{p.span?.pin}</span>
            <span className={mergeClasses(s.noteText, p.span?.tone === 'no' && s.noteNoText)}>{p.span?.note}</span>
          </div>
        ))}
        {a.marks.filter((m) => !m.awarded && m.note).slice(0, 3).map((m) => (
          <div key={`missed-${m.point}`} className={s.note}>
            <span className={mergeClasses(s.pin, s.notePin)} style={{ border: `1px solid ${v('line')}`, color: v('text3') }} aria-hidden="true">–</span>
            <span className={s.noteText}>{m.note}</span>
          </div>
        ))}
        {!pinned.length && !a.marks.some((m) => !m.awarded && m.note) && <div className={s.noteText}>{a.reason ?? 'Nothing to add.'}</div>}
        <div className={s.footNote}>
          Marks are a suggestion against the rubric.{' '}
          {!editing && <button type="button" className={k.link} onClick={() => setEditing(a.marks.map((m) => m.awarded))}>Dispute a mark</button>}
        </div>
      </div>
    </section>
  );
}

function PatternCard({ pattern, now }: { pattern: StudyPattern | null; now: number }) {
  const s = useStyles();
  const k = useKit();
  if (!pattern) {
    return (
      <section className={mergeClasses(k.card, s.calm)} aria-label="Pattern">
        <div className={k.lbl}>Pattern</div>
        <p className={s.calmText}>Nothing repeating yet. When the same mistake shows up in two answers, it’s named here and the next questions turn to it.</p>
      </section>
    );
  }
  const times = pattern.count < ORDINAL.length ? `${ORDINAL[pattern.count]} time` : `${pattern.count} times`;
  const before = pattern.occurrences.slice(0, -1).map((o) => `${o.where} (${dayStamp(o.at, now).toLowerCase()})`);
  return (
    <section className={s.pattern} aria-label="Pattern">
      <div className={mergeClasses(k.lbl, s.patternLbl)}>Same mistake, {times}</div>
      <div className={s.patternTitle}>{habitTitle(pattern.label)}</div>
      <p className={s.patternText}>
        {before.length ? `It showed up in ${before.join(' and ')}, and again in your latest answer.` : 'It showed up again in your latest answer.'}
        {' '}Questions left in this set turn to it, and the ones that lost marks come back in your reviews.
      </p>
      <div className={s.patternDays} aria-hidden="true">
        {pattern.occurrences.map((o, i) => {
          const last = i === pattern.occurrences.length - 1;
          return (
            <div key={o.answer_id} className={mergeClasses(s.patternDay, last && s.patternNow)}>
              <div className={mergeClasses(s.dayStamp, last && s.dayNow)}>{last ? 'NOW' : dayStamp(o.at, now)}</div>{o.where}
            </div>
          );
        })}
      </div>
    </section>
  );
}

export function StudyPractice({ scope, onEnd, onOpenLesson }: {
  /* A course's lessons, or particular lessons (an exam's weak spots). */
  scope: { course_id?: string | null; lesson_ids?: string[] };
  onEnd: () => void;
  onOpenLesson?: (lessonId: string, step?: number) => void;
}) {
  const s = useStyles();
  const k = useKit();
  const vars = usePracticeVars();
  const [session, setSession] = useState<PracticeSession | null>(null);
  const [bank, setBank] = useState<BankLesson[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [viewing, setViewing] = useState(0);
  const [finished, setFinished] = useState(false);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [picked, setPicked] = useState<Record<string, number>>({});
  const [marking, setMarking] = useState(false);
  const [showModel, setShowModel] = useState(false);
  const scopeKey = JSON.stringify(scope);
  const started = useRef(false);

  const start = useCallback(async () => {
    setError(null);
    try {
      const out = await api.startPractice({ ...scope });
      setBank(out.bank);
      if (out.session) {
        setSession(out.session);
        setViewing(out.session.current >= out.session.questions.length ? 0 : out.session.current);
        setFinished(false);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Practice couldn’t start.');
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scopeKey]);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    void start();
  }, [start]);

  /* No questions yet: the model is writing them. Watch the bank, and start
     as soon as there is something to ask. */
  const writing = !session && (bank ?? []).some((b) => b.status === 'writing');
  useEffect(() => {
    if (!writing) return;
    const timer = window.setInterval(async () => {
      try {
        const out = await api.questionBank(scope);
        setBank(out.lessons);
        if (out.lessons.some((b) => b.choice + b.short > 0)) void start();
      } catch {
        // Tried again next tick.
      }
    }, POLL_MS);
    return () => window.clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [writing, scopeKey, start]);

  const qs = session?.questions ?? [];
  const q: StudyQuestion | undefined = qs[viewing];
  const a = q ? session?.answers[q.id] : undefined;
  const now = Date.now();
  useEffect(() => { setShowModel(false); }, [viewing]);

  const states = useMemo<BarState[]>(() => qs.map((qq, i) => verdictBar(session?.answers[qq.id]) ?? (i === viewing ? 'now' : 'todo')), [qs, session, viewing]);
  const answeredCount = qs.filter((qq) => session?.answers[qq.id]).length;

  const submit = async (body: { answer?: string; choice?: number }) => {
    if (!session || !q) return;
    setMarking(true);
    setError(null);
    try {
      setSession(await api.answerPractice(session.id, { question_id: q.id, ...body }));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'That answer couldn’t be marked.');
    } finally {
      setMarking(false);
    }
  };

  const correct = async (body: { awarded?: boolean[]; verdict?: 'right' | 'partly' | 'wrong' }) => {
    if (!session || !a) return;
    const fixed = await api.correctMark(a.id, body);
    setSession({ ...session, answers: { ...session.answers, [fixed.question_id]: fixed } });
  };

  const next = () => {
    const after = qs.findIndex((qq, i) => i > viewing && !session?.answers[qq.id]);
    const any = qs.findIndex((qq) => !session?.answers[qq.id]);
    if (after >= 0) setViewing(after);
    else if (any >= 0) setViewing(any);
    else setFinished(true);
  };

  const upNext = qs.filter((qq, i) => i !== viewing && !session?.answers[qq.id]).slice(0, 2);
  const targets = !!session?.pattern && upNext.length > 0 && upNext.every((qq) => session.pattern?.lesson_ids.includes(qq.lesson_id));

  const header = (title: string) => (
    <header className={k.header}>
      <button type="button" className={mergeClasses(k.btn, k.back)} onClick={onEnd}>← End practice</button>
      <div>
        <div className={k.kicker}>{session?.title ?? 'Practice'}</div>
        <div className={k.headTitle}>{title}</div>
      </div>
      {qs.length > 0 && !finished
        ? <ProgressBars states={states} label={`Progress: ${answeredCount} of ${qs.length} answered, on question ${viewing + 1}`} />
        : <div style={{ flex: 1 }} />}
      <Chip>Graded on this PC</Chip>
    </header>
  );

  // ── no set yet ──
  if (!session) {
    const lessons = bank ?? [];
    const failed = lessons.length > 0 && lessons.every((b) => b.status === 'failed' || b.status === 'unfinished');
    return (
      <div className={k.page} style={vars} data-study-practice="">
        {header('Getting questions ready')}
        <div className={s.center}>
          <div className={s.centerCol}>
            {error && <div className={s.notice} role="alert">{error}</div>}
            {bank === null && !error && <Spinner size="small" label="Choosing questions…" />}
            {bank !== null && lessons.length === 0 && (
              <section className={mergeClasses(k.card, s.answerCard)}>
                <div className={k.lbl}>Nothing to practise yet</div>
                <div className={k.empty}>Practice asks about lessons you’ve made in this course. Start a lesson, and its predictions and your local model’s questions turn up here.</div>
                <div className={s.row}><button type="button" className={k.btn} onClick={onEnd}>Back</button></div>
              </section>
            )}
            {lessons.length > 0 && (
              <section className={mergeClasses(k.card, s.answerCard)} aria-label="Questions being written">
                <div className={k.lbl}>{failed ? 'No questions yet' : 'Writing questions'}</div>
                <div className={k.empty}>
                  {failed
                    ? 'Your local model couldn’t write questions for these lessons. Check that Ollama is running, then try again.'
                    : 'Your local model is writing questions for your lessons, and every one is checked against the lesson’s own words before it reaches you. Practice starts as soon as some are ready.'}
                </div>
                <div>
                  {lessons.map((b) => (
                    <div key={b.lesson_id} className={s.bankRow}>
                      {b.status === 'writing' ? <Spinner size="extra-tiny" aria-label="Being written" /> : <span className={s.dot} style={{ backgroundColor: b.status === 'ready' ? v('brand') : b.status === 'failed' ? v('alert') : v('nodeLine') }} />}
                      <span className={s.bankTitle}>{b.title}</span>
                      <span className={s.bankState}>
                        {b.status === 'writing' ? 'Writing…' : b.status === 'ready' ? `${b.choice + b.short} questions` : b.status === 'unfinished' ? 'Lesson not finished' : b.status === 'failed' ? 'Couldn’t write' : 'Waiting'}
                      </span>
                      {b.status === 'failed' && (
                        <button type="button" className={mergeClasses(k.btn, k.small)} onClick={async () => {
                          setBank((await api.rewriteQuestions(b.lesson_id)).lessons.length ? (await api.questionBank(scope)).lessons : lessons);
                        }}>Try again</button>
                      )}
                    </div>
                  ))}
                </div>
              </section>
            )}
          </div>
        </div>
      </div>
    );
  }

  // ── the set is done ──
  if (finished || !q) {
    const got = qs.reduce((n, qq) => n + (session.answers[qq.id]?.score ?? 0), 0);
    const of = qs.reduce((n, qq) => n + (session.answers[qq.id]?.out_of ?? qq.marks), 0);
    const lost = qs.filter((qq) => ['wrong', 'partly'].includes(session.answers[qq.id]?.verdict ?? '')).length;
    return (
      <div className={k.page} style={vars} data-study-practice="">
        {header('Practice done')}
        <div className={k.main}>
          <div className={s.col}>
            <section className={mergeClasses(k.card, s.answerCard)} aria-label="How it went">
              <div className={k.lbl}>How it went</div>
              <div className={s.doneScore}>{Number.isInteger(got) ? got : got.toFixed(1)} <span className={s.scoreOf}>/ {of} marks</span></div>
              <div className={k.empty}>
                {lost ? `${lost} question${lost === 1 ? '' : 's'} that lost marks ${lost === 1 ? 'is' : 'are'} now in your reviews, due today.` : 'Every answer earned full marks.'}
              </div>
              <div>
                {qs.map((qq, i) => {
                  const ans = session.answers[qq.id];
                  const tone = ans?.verdict === 'right' ? v('brand') : ans?.verdict === 'wrong' ? v('alert') : ans ? v('amber') : v('nodeLine');
                  return (
                    <div key={qq.id} className={s.doneRow}>
                      <span className={s.dot} style={{ backgroundColor: tone }} />
                      <button type="button" className={mergeClasses(k.link, s.doneQ)} style={{ textDecoration: 'none', color: v('text'), textAlign: 'left' }}
                        onClick={() => { setViewing(i); setFinished(false); }}>{qq.prompt}</button>
                      <span className={s.rubricScore}>{ans ? `${ans.score}/${ans.out_of}` : '–'}</span>
                    </div>
                  );
                })}
              </div>
              <div className={s.row}>
                <button type="button" className={mergeClasses(k.btn, k.primary)} onClick={() => { setSession(null); setBank(null); void start(); }}>Practise again</button>
                <button type="button" className={k.btn} onClick={onEnd}>Back</button>
              </div>
            </section>
          </div>
          <aside className={s.aside}><PatternCard pattern={session.pattern} now={now} /></aside>
        </div>
      </div>
    );
  }

  // ── a question ──
  const draft = drafts[q.id] ?? '';
  const choice = picked[q.id];
  return (
    <div className={k.page} style={vars} data-study-practice="">
      {header(`Question ${viewing + 1} of ${qs.length}`)}
      <main className={k.main}>
        <div className={s.col}>
          <section>
            <div className={s.chips}><Chip>{q.kind === 'choice' ? 'Prediction' : 'Short answer'}</Chip><Chip>{q.marks} mark{q.marks === 1 ? '' : 's'}</Chip></div>
            <h1 className={s.h1}>{q.prompt}</h1>
          </section>

          {q.kind === 'choice' && (q.context || q.figure) && (
            <section className={mergeClasses(k.card, s.context)} aria-label="Where the lesson was">
              <BoardFigure frame={q.figure} width={300} height={170} label={`The drawing in ${q.lesson_title} at this step`} />
              <div className={s.contextText}>{q.context}</div>
            </section>
          )}

          {error && <div className={s.notice} role="alert">{error}</div>}

          {!a && q.kind === 'choice' && (
            <>
              <div className={s.opts} role="radiogroup" aria-label="Choices">
                {q.choices.map((c, i) => (
                  <button key={i} type="button" role="radio" aria-checked={choice === i} className={mergeClasses(s.opt, choice === i && s.optOn)}
                    onClick={() => setPicked({ ...picked, [q.id]: i })}>
                    <span className={mergeClasses(s.key, choice === i && s.keyOn)}>{String.fromCharCode(65 + i)}</span>{c}
                  </button>
                ))}
              </div>
              <div className={s.row}>
                <button type="button" className={mergeClasses(k.btn, k.primary)} disabled={choice === undefined || marking} onClick={() => void submit({ choice })}>Check</button>
                {marking && <Spinner size="tiny" />}
              </div>
            </>
          )}

          {!a && q.kind === 'short' && (
            <section className={mergeClasses(k.card, s.answerCard)} aria-label="Your answer">
              <label className={k.lbl} htmlFor={`answer-${q.id}`}>Your answer</label>
              <Textarea id={`answer-${q.id}`} className={s.textarea} resize="vertical" value={draft} disabled={marking}
                placeholder="Explain it in your own words."
                onChange={(_, d) => setDrafts({ ...drafts, [q.id]: d.value })}
                onKeyDown={(e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && draft.trim()) void submit({ answer: draft }); }} />
              {marking ? (
                <div className={s.busy} role="status"><Spinner size="tiny" />Marking against the rubric, on this PC…</div>
              ) : (
                <div className={s.row}>
                  <button type="button" className={mergeClasses(k.btn, k.primary)} disabled={!draft.trim()} onClick={() => void submit({ answer: draft })}>Mark my answer</button>
                  <button type="button" className={k.btn} onClick={() => void submit({ answer: '' })}>I don’t know</button>
                  <span className={s.hint}>{q.marks} points, one mark each · Ctrl+Enter</span>
                </div>
              )}
            </section>
          )}

          {a && q.kind === 'choice' && <MarkedChoice q={q} a={a} />}
          {a && q.kind === 'short' && <MarkedShort key={a.id} q={q} a={a} onCorrect={correct} />}

          {a && showModel && q.kind === 'short' && (
            <section className={mergeClasses(k.card, s.model)} aria-label="Model answer">
              <div className={k.lbl}>Model answer</div>
              <div className={s.modelText}>{q.answer}</div>
            </section>
          )}

          {a && (
            <div className={s.row}>
              <button type="button" className={mergeClasses(k.btn, k.primary)} onClick={next}>{answeredCount === qs.length ? 'See how it went' : 'Next question'}</button>
              {q.kind === 'short' && a.verdict !== 'unmarked' && (
                <button type="button" className={k.btn} aria-expanded={showModel} onClick={() => setShowModel(!showModel)}>{showModel ? 'Hide model answer' : 'Show model answer'}</button>
              )}
              {onOpenLesson && (
                <button type="button" className={k.btn} onClick={() => onOpenLesson(q.lesson_id, q.step ?? undefined)}>Rewatch {q.lesson_title}</button>
              )}
            </div>
          )}
        </div>

        <aside className={s.aside}>
          <PatternCard pattern={session.pattern} now={now} />
          <section className={mergeClasses(k.card, s.calm)} aria-label="Up next">
            <div className={k.lbl}>{targets ? `Next ${upNext.length === 1 ? 'one targets' : 'two target'} this` : 'Up next'}</div>
            <div className={s.nextList}>
              {upNext.length ? upNext.map((qq) => (
                <div key={qq.id} className={s.nextItem}>{qq.prompt}<div className={s.nextSub}>{markedBy(qq)}</div></div>
              )) : <div className={s.calmText} style={{ margin: 0 }}>This is the last question in the set.</div>}
            </div>
          </section>
          {a && q.source && <SourcePaper source={q.source} />}
        </aside>
      </main>
    </div>
  );
}
