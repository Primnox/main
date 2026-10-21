import { useState } from 'react';
import { makeStyles, mergeClasses } from '@fluentui/react-components';
import {
  STUDY_FONT,
  STUDY_MONO,
  StudyLinkLine,
  StudyShape,
  engineTitle,
  studyVar as v,
  type StudyLesson,
} from '@primnox/ui';
import type { LessonDetail, LessonSummary } from '../../../lib/crs';
import { startedLabel } from './StudyCards';

/* The Study home, as the design board's Home screen draws it, from what
 * Primnox actually knows: your lessons, how far along each is, and how your
 * predictions went. Where the board shows things the app doesn't have yet
 * (courses, exams, review cards), the same places show their real
 * counterparts: lessons instead of courses, your predictions instead of a
 * midterm, your answers instead of review cards. */

const DISPLAY = "'Segoe UI Variable Display', 'Segoe UI', Geist, sans-serif";
const WEEK = 7;
const UP_NEXT = 4;
const GRID = 6;
const MINI_W = 190;
const MINI_H = 150;
const MINI_PAD = 24;
const MINI_MAX_SCALE = 0.7;

const useStyles = makeStyles({
  main: {
    flex: 1,
    minWidth: 0,
    minHeight: 0,
    overflowY: 'auto',
    backgroundColor: v('canvas'),
    borderTopLeftRadius: '16px',
    padding: '36px 40px 40px',
    boxSizing: 'border-box',
    display: 'flex',
    flexWrap: 'wrap',
    gap: '28px',
    alignContent: 'flex-start',
    fontFamily: STUDY_FONT,
    color: v('text'),
    // The board's sizes are in the browser's defaults, not the app's 20px
    // line and border-box: its 40px buttons are 42 tall with their border.
    lineHeight: 'normal',
  },
  col: { flex: '999 1 640px', minWidth: 0, display: 'flex', flexDirection: 'column', rowGap: '28px' },
  aside: { flex: '1 1 320px', minWidth: 0, display: 'flex', flexDirection: 'column', rowGap: '16px' },
  date: { fontSize: '13px', color: v('text3') },
  h1: { margin: '6px 0 0', font: `600 40px/46px ${DISPLAY}`, letterSpacing: '-0.01em' },
  card: { backgroundColor: v('homeCard'), border: `1px solid ${v('homeBorder')}`, borderRadius: '16px' },
  lbl: { fontSize: '11px', letterSpacing: '.08em', textTransform: 'uppercase', color: v('text3'), fontWeight: 600 },
  btn: {
    display: 'inline-flex', alignItems: 'center', columnGap: '8px', height: '40px', padding: '0 16px', borderRadius: '10px',
    border: `1px solid ${v('line')}`, backgroundColor: v('raised'), color: v('text'), fontSize: '14px', fontWeight: 600,
    fontFamily: STUDY_FONT, cursor: 'pointer', boxSizing: 'content-box',
    ':hover': { border: `1px solid ${v('nodeLine')}` },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '2px' },
  },
  primary: { backgroundColor: v('brand'), border: `1px solid ${v('brand')}`, color: v('onBrand'), ':hover': { border: `1px solid ${v('brand')}`, opacity: 0.92 } },
  small: { height: '32px', padding: '0 12px', fontSize: '13px' },
  // ── continue ──
  cont: { display: 'flex', flexWrap: 'wrap', overflow: 'hidden', border: `1px solid ${v('continueBorder')}` },
  mini: {
    flex: '1 1 360px', minHeight: '250px', position: 'relative', backgroundColor: v('miniCanvas'),
    backgroundImage: `radial-gradient(${v('miniDot')} 1px, transparent 1px)`, backgroundSize: '16px 16px',
  },
  miniPaper: {
    position: 'absolute', left: '28px', top: '34px', width: '92px', height: '104px', borderRadius: '4px',
    backgroundColor: v('paper'), transform: 'rotate(-2deg)', boxShadow: '0 10px 24px rgba(0,0,0,.5)', padding: '12px', boxSizing: 'border-box',
  },
  paperLine: { display: 'block', height: '4px', borderRadius: '2px', backgroundColor: '#DAD6CC', marginBottom: '6px' },
  miniCard: {
    position: 'absolute', left: '140px', top: '26px', width: '190px', height: '150px', borderRadius: '10px',
    backgroundColor: v('card'), border: `1px solid ${v('focusBorder')}`, boxShadow: '0 14px 30px rgba(0,0,0,.5)', overflow: 'hidden',
  },
  miniPredict: {
    position: 'absolute', left: '156px', top: '190px', width: '160px', height: '38px', borderRadius: '8px',
    backgroundColor: v('card'), border: `1px solid ${v('line')}`,
  },
  miniSticky: { position: 'absolute', right: '22px', top: '40px', width: '64px', height: '56px', backgroundColor: v('sticky'), borderRadius: '3px', transform: 'rotate(3deg)' },
  contBody: { flex: '1 1 300px', boxSizing: 'content-box', padding: '28px', display: 'flex', flexDirection: 'column', rowGap: '14px', justifyContent: 'center' },
  contLbl: { color: v('brandText') },
  contTitle: { font: `600 24px/30px ${DISPLAY}` },
  contText: { fontSize: '14px', lineHeight: '21px', color: v('text2') },
  bars: { display: 'flex', columnGap: '3px' },
  bar: { flex: 1, height: '4px', borderRadius: '2px', backgroundColor: v('line') },
  barOn: { backgroundColor: v('brand') },
  actions: { display: 'flex', columnGap: '10px', rowGap: '10px', flexWrap: 'wrap', marginTop: '4px' },
  // ── up next ──
  secHead: { display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', columnGap: '12px', flexWrap: 'wrap' },
  h2: { margin: 0, fontSize: '18px', fontWeight: 600 },
  secNote: { fontSize: '13px', color: v('text3') },
  next: { marginTop: '14px', display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(200px, 1fr))', gap: '10px' },
  nextCard: {
    padding: '14px', borderRadius: '12px', textAlign: 'left', cursor: 'pointer', fontFamily: STUDY_FONT, color: v('text'),
    backgroundColor: v('homeCard'), border: `1px solid ${v('homeBorder')}`,
    ':hover': { border: `1px solid ${v('nodeLine')}` },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '2px' },
  },
  nextOn: { border: `1px solid ${v('brand')}`, backgroundColor: v('brandChip'), ':hover': { border: `1px solid ${v('brand')}` } },
  mins: { fontFamily: STUDY_MONO, fontWeight: 600, fontSize: '12px', color: v('text3') },
  minsOn: { color: v('brandText') },
  nextTitle: { marginTop: '8px', fontSize: '14px', fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  nextSub: { marginTop: '4px', fontSize: '12px', color: v('text3') },
  nextSubOn: { color: v('brandText') },
  // ── lessons grid ──
  grid: { marginTop: '14px', display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))', gap: '14px' },
  more: { marginTop: '12px' },
  notice: {
    padding: '14px 16px', borderRadius: '12px', backgroundColor: v('alertSoft'), color: v('alertText'),
    fontSize: '14px', lineHeight: '20px', display: 'flex', alignItems: 'center', columnGap: '14px', rowGap: '10px', flexWrap: 'wrap',
  },
  lessonCard: {
    overflow: 'hidden', textAlign: 'left', padding: 0, cursor: 'pointer', fontFamily: STUDY_FONT, color: v('text'),
    ':hover': { border: `1px solid ${v('nodeLine')}` },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '2px' },
  },
  art: { height: '96px', display: 'block' },
  lessonBody: { padding: '14px 16px 16px' },
  kicker: { fontSize: '12px', color: v('text3') },
  lessonTitle: { marginTop: '2px', fontSize: '15px', fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  track: { marginTop: '12px', height: '6px', borderRadius: '3px', backgroundColor: v('track'), display: 'flex', overflow: 'hidden' },
  fillBrand: { backgroundColor: v('brand') },
  fillAmber: { backgroundColor: v('amber') },
  foot: { marginTop: '8px', display: 'flex', justifyContent: 'space-between', columnGap: '8px', fontSize: '12px', color: v('text3') },
  // ── aside ──
  pad: { padding: '22px' },
  ringRow: { marginTop: '14px', display: 'flex', alignItems: 'center', columnGap: '20px' },
  big: { font: `600 36px/40px ${DISPLAY}`, fontVariantNumeric: 'tabular-nums' },
  bigSub: { marginTop: '6px', fontSize: '13px', lineHeight: '19px', color: v('text2') },
  legend: { marginTop: '16px', display: 'flex', columnGap: '14px', rowGap: '6px', flexWrap: 'wrap', fontSize: '12px', color: v('text2') },
  key: { display: 'flex', alignItems: 'center', columnGap: '6px' },
  keyDot: { width: '8px', height: '8px', borderRadius: '50%' },
  spots: { marginTop: '12px', display: 'flex', flexDirection: 'column', rowGap: '4px' },
  spot: { display: 'flex', alignItems: 'center', columnGap: '12px', padding: '10px 0', borderBottom: `1px solid ${v('rule')}`, ':last-child': { borderBottom: 0 } },
  spotDot: { width: '8px', height: '8px', borderRadius: '50%', flex: 'none' },
  spotText: { flex: 1, minWidth: 0 },
  spotTitle: { fontSize: '14px', fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  spotSub: { fontSize: '12px', color: v('text3') },
  empty: { marginTop: '12px', fontSize: '13px', lineHeight: '19px', color: v('text3') },
  week: { marginTop: '16px', height: '84px', display: 'flex', alignItems: 'flex-end', columnGap: '10px' },
  day: { flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', rowGap: '6px', height: '100%', justifyContent: 'flex-end' },
  dayBar: { width: '100%', borderRadius: '4px', backgroundColor: v('barRest'), minHeight: '3px' },
  dayBarNow: { backgroundColor: v('brand') },
  dayLbl: { fontSize: '11px', color: v('text3') },
  dayLblNow: { color: v('text2') },
});

/* ── card art, one per engine, in the board's style ─────────────────────── */
function Art({ engine }: { engine: string | null }) {
  const s = useStyles();
  const tone = engine === 'sorting' ? 'amber' : engine === 'search' || engine === 'linear' ? 'teal' : 'brand';
  const bg = tone === 'amber' ? v('artAmber') : tone === 'teal' ? v('artTeal') : v('artBrand');
  const ink = tone === 'amber' ? v('artAmberInk') : tone === 'teal' ? v('artTealInk') : v('artBrandInk');
  let glyph;
  switch (engine) {
    case 'avl':
      glyph = (
        <>
          <g stroke={ink} strokeWidth="1.5" fill="none"><path d="M120 18 L80 48 L56 78 M80 48 L104 78 M120 18 L160 48 L184 78 M160 48 L140 78" /></g>
          <g fill={v('brand')}><circle cx="120" cy="18" r="6" /><circle cx="80" cy="48" r="5" /><circle cx="160" cy="48" r="5" /><circle cx="56" cy="78" r="4" /><circle cx="104" cy="78" r="4" /><circle cx="140" cy="78" r="4" /><circle cx="184" cy="78" r="4" /></g>
        </>
      );
      break;
    case 'sorting':
      glyph = <g fill="none" stroke={ink} strokeWidth="1.5">{[18, 30, 42, 54, 66].map((h, i) => <rect key={i} x={72 + i * 22} y={80 - h} width="14" height={h} rx="2" />)}</g>;
      break;
    case 'search':
      glyph = (
        <g fill="none" stroke={ink} strokeWidth="1.5">
          {[0, 1, 2, 3, 4, 5].map((i) => <rect key={i} x={54 + i * 22} y="30" width="18" height="18" rx="3" />)}
          <path d="M129 62 l6 -8 l6 8 z" fill={ink} />
        </g>
      );
      break;
    case 'linear':
      glyph = <g fill="none" stroke={ink} strokeWidth="1.5"><rect x="90" y="22" width="60" height="14" rx="3" /><rect x="90" y="42" width="60" height="14" rx="3" /><rect x="90" y="62" width="60" height="14" rx="3" /></g>;
      break;
    case 'graph':
      glyph = (
        <>
          <g stroke={ink} strokeWidth="1.5" fill="none"><path d="M70 30 L120 22 L170 36 M70 30 L96 70 L150 74 L170 36 M120 22 L150 74" /></g>
          <g fill={v('brand')}>{[[70, 30], [120, 22], [170, 36], [96, 70], [150, 74]].map(([x, y]) => <circle key={`${x}${y}`} cx={x} cy={y} r="5" />)}</g>
        </>
      );
      break;
    default:
      glyph = <g fill="none" stroke={ink} strokeWidth="1.5"><circle cx="100" cy="48" r="28" /><circle cx="140" cy="48" r="28" /></g>;
  }
  return (
    <svg className={s.art} width="100%" height="96" viewBox="0 0 240 96" preserveAspectRatio="xMidYMid slice" aria-hidden="true" style={{ backgroundColor: bg }}>
      {glyph}
    </svg>
  );
}

/* ── the live miniature of where the learner stopped ─────────────────────── */
function Miniature({ detail }: { detail: LessonDetail | null }) {
  const s = useStyles();
  const beats = [...(detail?.lesson?.beats ?? [])].sort((a, b) => a.index - b.index);
  const beat = beats[Math.min(detail?.current_step ?? 0, Math.max(beats.length - 1, 0))];
  const frame = beat?.frames[beat.frames.length - 1];
  // The lesson's own drawing; its notes and callouts don't fit a miniature.
  const objs = (frame?.objects ?? []).filter((o) => o.kind !== 'library');
  const hasSource = beats.some((b) => (b.beat.sources ?? []).length);
  const hasNote = (detail?.objects ?? []).length > 0;
  let svg = null;
  if (frame && objs.length) {
    const x0 = Math.min(...objs.map((o) => o.x));
    const y0 = Math.min(...objs.map((o) => o.y));
    const x1 = Math.max(...objs.map((o) => o.x + o.w));
    const y1 = Math.max(...objs.map((o) => o.y + o.h));
    // Never larger than the board's miniature draws a node, so a one-node
    // drawing doesn't fill the card.
    const vw = Math.max(x1 - x0 + 2 * MINI_PAD, MINI_W / MINI_MAX_SCALE);
    const vh = Math.max(y1 - y0 + 2 * MINI_PAD, MINI_H / MINI_MAX_SCALE);
    const cx = (x0 + x1) / 2;
    const cy = (y0 + y1) / 2;
    const byId = new Map(objs.map((o) => [o.id, o]));
    const hl = new Set(frame.highlight);
    svg = (
      <svg width={MINI_W} height={MINI_H} viewBox={`${cx - vw / 2} ${cy - vh / 2} ${vw} ${vh}`} preserveAspectRatio="xMidYMid meet" aria-hidden="true">
        {frame.links.map((l) => {
          const a = byId.get(l.src);
          const b = byId.get(l.dst);
          return a && b ? <StudyLinkLine key={`${l.src}>${l.dst}`} link={l} from={a} to={b} style="clean" /> : null;
        })}
        {objs.map((o) => (
          <StudyShape key={o.id} obj={{ ...o, badge: undefined }} style="clean" highlighted={hl.has(o.id)} appearing={false} reduced />
        ))}
      </svg>
    );
  }
  return (
    <div className={s.mini} aria-hidden="true">
      {hasSource && (
        <div className={s.miniPaper}>
          <i className={s.paperLine} style={{ width: 50, height: 6, backgroundColor: '#C9C5BA' }} />
          <i className={s.paperLine} />
          <i className={s.paperLine} style={{ backgroundColor: '#C8C9EE' }} />
          <i className={s.paperLine} style={{ width: 46 }} />
        </div>
      )}
      <div className={s.miniCard} style={hasSource ? undefined : { left: 90 }}>{svg}</div>
      {beat?.beat.predict && <div className={s.miniPredict} style={hasSource ? undefined : { left: 106 }} />}
      {hasNote && <div className={s.miniSticky} />}
    </div>
  );
}

/* ── helpers ─────────────────────────────────────────────────────────────── */
const unfinished = (r: LessonSummary) =>
  r.beats > 0 && r.status !== 'generating' && r.status !== 'failed' && (r.current_step < r.beats - 1 || r.waiting_at_prediction);

/* The lesson the home offers to resume: the latest one you haven't finished. */
export const lessonToContinue = (rows: LessonSummary[]): LessonSummary | null => rows.find(unfinished) ?? null;

function titleFor(r: LessonSummary): string {
  return r.engine ? engineTitle({ title: r.title, level: 'beginner', engine: { name: r.engine }, beats: [] } as StudyLesson) : 'Lesson';
}

/* Right out of what was answered, and what's still to answer: an unanswered
   prediction isn't a wrong one. */
function predictionLine(r: LessonSummary): string {
  if (!r.predictions) return '';
  const left = r.predictions - r.answered;
  const toGo = `${left} prediction${left === 1 ? '' : 's'} to make`;
  if (!r.answered) return toGo;
  return `${r.right} of ${r.answered} right${left ? ` · ${left} to go` : ''}`;
}

function weekOf(answers: number[]): { label: string; count: number; today: boolean }[] {
  const days: { label: string; count: number; today: boolean }[] = [];
  const fmt = new Intl.DateTimeFormat(undefined, { weekday: 'short' });
  const start = new Date();
  start.setHours(0, 0, 0, 0);
  for (let i = WEEK - 1; i >= 0; i--) {
    const d = new Date(start);
    d.setDate(start.getDate() - i);
    const next = new Date(d);
    next.setDate(d.getDate() + 1);
    days.push({ label: fmt.format(d), count: answers.filter((t) => t >= d.getTime() && t < next.getTime()).length, today: i === 0 });
  }
  return days;
}

export function StudyHome({
  rows, recentAnswers, continueDetail, onOpen, onNew, needsLocalModel = false, onManageModels,
}: {
  /* The active model runs in the cloud; lessons are written only on this PC. */
  needsLocalModel?: boolean;
  onManageModels?: () => void;
  rows: LessonSummary[];
  recentAnswers: number[];
  continueDetail: LessonDetail | null;
  onOpen: (id: string, step?: number) => void;
  onNew: () => void;
}) {
  const s = useStyles();
  const [all, setAll] = useState(false);
  const open = rows.filter(unfinished);
  const cont = lessonToContinue(rows);
  const date = new Intl.DateTimeFormat(undefined, { weekday: 'long', day: 'numeric', month: 'long' }).format(new Date());

  const nextUp = open.slice(0, UP_NEXT);
  const missed = rows.filter((r) => r.missed_steps.length > 0);
  const minutes = nextUp.reduce((n, r) => n + r.minutes_left, 0);

  const total = rows.reduce((n, r) => n + r.predictions, 0);
  const right = rows.reduce((n, r) => n + r.right, 0);
  const wrong = rows.reduce((n, r) => n + (r.answered - r.right), 0);
  const finished = rows.filter((r) => r.beats > 0 && !unfinished(r) && r.status !== 'generating' && r.status !== 'failed').length;
  const answered = right + wrong;
  const pct = answered ? Math.round((right / answered) * 100) : 0;
  const C = 2 * Math.PI * 46;
  const rightLen = total ? (right / total) * C : 0;
  const wrongLen = total ? (wrong / total) * C : 0;

  const week = weekOf(recentAnswers);
  const maxDay = Math.max(1, ...week.map((d) => d.count));
  const weekTotal = week.reduce((n, d) => n + d.count, 0);

  return (
    <div className={s.main} data-study-home="">
      <div className={s.col}>
        <div>
          <div className={s.date}>{date}</div>
          <h1 className={s.h1}>{cont ? 'Pick up where you left off' : 'What do you want to learn?'}</h1>
        </div>

        {needsLocalModel && (
          <div className={s.notice} role="note">
            <span>New lessons are written by a model on this PC, and the one selected runs in the cloud. Lessons you have keep working.</span>
            {onManageModels && <button type="button" className={mergeClasses(s.btn, s.small)} onClick={onManageModels}>Choose a local model</button>}
          </div>
        )}

        {cont ? (
          <section className={mergeClasses(s.card, s.cont)} aria-label="Continue">
            <Miniature detail={continueDetail?.id === cont.id ? continueDetail : null} />
            <div className={s.contBody}>
              <div className={mergeClasses(s.lbl, s.contLbl)}>Lesson · {titleFor(cont)}</div>
              <div className={s.contTitle}>{cont.title}</div>
              <div className={s.contText}>
                You stopped at step {Math.min(cont.current_step + 1, cont.beats)} of {cont.beats}
                {cont.waiting_at_prediction ? ', just before a prediction.' : '.'}
              </div>
              <div className={s.bars} aria-hidden="true">
                {Array.from({ length: cont.beats }, (_, i) => (
                  <i key={i} className={mergeClasses(s.bar, i <= cont.current_step && s.barOn)} />
                ))}
              </div>
              <div className={s.actions}>
                <button type="button" className={mergeClasses(s.btn, s.primary)} onClick={() => onOpen(cont.id)}>Resume lesson</button>
                <button type="button" className={s.btn} onClick={onNew}>Start a new lesson</button>
              </div>
            </div>
          </section>
        ) : (
          <section className={mergeClasses(s.card, s.cont)} aria-label="Start">
            <div className={s.contBody}>
              <div className={s.contText}>Type a topic and your local model plans a lesson; Primnox computes every step of the drawing.</div>
              <div className={s.actions}>
                <button type="button" className={mergeClasses(s.btn, s.primary)} onClick={onNew}>Start a lesson</button>
              </div>
            </div>
          </section>
        )}

        {nextUp.length > 0 && (
          <section aria-label="Up next">
            <div className={s.secHead}>
              <h2 className={s.h2}>Up next</h2>
              <span className={s.secNote}>{minutes} min · from your unfinished lessons</span>
            </div>
            <div className={s.next}>
              {nextUp.map((r, i) => (
                <button key={r.id} type="button" className={mergeClasses(s.nextCard, i === 0 && s.nextOn)} onClick={() => onOpen(r.id)}>
                  <div className={mergeClasses(s.mins, i === 0 && s.minsOn)}>{Math.max(r.minutes_left, 1)} MIN</div>
                  <div className={s.nextTitle}>Finish {r.title}</div>
                  <div className={mergeClasses(s.nextSub, i === 0 && s.nextSubOn)}>
                    Lesson, {r.beats - r.current_step} step{r.beats - r.current_step === 1 ? '' : 's'} left
                  </div>
                </button>
              ))}
            </div>
          </section>
        )}

        {rows.length > 0 && (
          <section aria-label="Your lessons">
            <h2 className={s.h2}>Your lessons</h2>
            <div className={s.grid}>
              {(all ? rows : rows.slice(0, GRID)).map((r) => {
                const through = r.beats ? Math.round(((Math.min(r.current_step + 1, r.beats)) / r.beats) * 100) : 0;
                const missedShare = r.predictions ? ((r.answered - r.right) / r.predictions) * 100 : 0;
                return (
                  <button key={r.id} type="button" className={mergeClasses(s.card, s.lessonCard)} onClick={() => onOpen(r.id)}>
                    <Art engine={r.engine} />
                    <div className={s.lessonBody}>
                      <div className={s.kicker}>{titleFor(r)} · {startedLabel(r, rows)}</div>
                      <div className={s.lessonTitle}>{r.title}</div>
                      <div className={s.track} aria-hidden="true">
                        <i className={s.fillBrand} style={{ width: `${through}%` }} />
                        <i className={s.fillAmber} style={{ width: `${Math.min(missedShare, 100 - through)}%` }} />
                      </div>
                      <div className={s.foot}>
                        <span>{r.status === 'generating' ? 'Being written' : r.status === 'failed' ? 'Couldn’t be written' : `${through}% through`}</span>
                        <span>{predictionLine(r)}</span>
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
            {rows.length > GRID && (
              <button type="button" className={mergeClasses(s.btn, s.small, s.more)} aria-expanded={all} onClick={() => setAll(!all)}>
                {all ? 'Show fewer' : `Show all ${rows.length} lessons`}
              </button>
            )}
          </section>
        )}
      </div>

      <aside className={s.aside}>
        <section className={mergeClasses(s.card, s.pad)} aria-label="Your predictions">
          <div className={s.lbl}>Your predictions</div>
          <div className={s.ringRow}>
            <svg width="112" height="112" viewBox="0 0 112 112" role="img"
              aria-label={answered ? `${pct} percent of your answers right` : 'No predictions answered yet'}>
              <circle cx="56" cy="56" r="46" fill="none" stroke={v('track')} strokeWidth="10" />
              {rightLen > 0 && (
                <circle cx="56" cy="56" r="46" fill="none" stroke={v('brand')} strokeWidth="10" strokeLinecap="round"
                  strokeDasharray={`${rightLen} ${C}`} transform="rotate(-90 56 56)" />
              )}
              {wrongLen > 0 && (
                <circle cx="56" cy="56" r="46" fill="none" stroke={v('amber')} strokeWidth="10"
                  strokeDasharray={`${wrongLen} ${C}`} strokeDashoffset={-(rightLen + 4)} transform="rotate(-90 56 56)" />
              )}
              <text x="56" y="54" textAnchor="middle" fill={v('text')} style={{ font: `600 24px ${STUDY_FONT}` }}>{answered ? `${pct}%` : '–'}</text>
              <text x="56" y="73" textAnchor="middle" fill={v('text3')} style={{ font: `11px ${STUDY_FONT}` }}>{answered ? 'right' : 'no answers'}</text>
            </svg>
            <div>
              <div className={s.big}>{finished} lesson{finished === 1 ? '' : 's'}</div>
              <div className={s.bigSub}>
                finished · {answered ? `${right} of ${answered} answers right first time` : 'no predictions answered yet'}
                {total > answered ? `, ${total - answered} still to make` : ''}
              </div>
            </div>
          </div>
          <div className={s.legend}>
            <span className={s.key}><i className={s.keyDot} style={{ backgroundColor: v('brand') }} />Right</span>
            <span className={s.key}><i className={s.keyDot} style={{ backgroundColor: v('amber') }} />Missed</span>
            <span className={s.key}><i className={s.keyDot} style={{ backgroundColor: v('nodeLine') }} />Not yet</span>
          </div>
        </section>

        <section className={mergeClasses(s.card, s.pad)} aria-label="Weak spots">
          <div className={s.lbl}>Weak spots</div>
          {missed.length ? (
            <div className={s.spots}>
              {missed.slice(0, 3).map((r) => (
                <div key={r.id} className={s.spot}>
                  <span className={s.spotDot} style={{ backgroundColor: r.right * 2 < r.answered ? v('alert') : v('amber') }} />
                  <div className={s.spotText}>
                    <div className={s.spotTitle}>{r.title}</div>
                    <div className={s.spotSub}>{r.right} of {r.answered} predictions right</div>
                  </div>
                  <button type="button" className={mergeClasses(s.btn, s.small)} aria-label={`Fix ${r.title}`} onClick={() => onOpen(r.id, r.missed_steps[0])}>Fix</button>
                </div>
              ))}
            </div>
          ) : (
            <div className={s.empty}>Nothing yet. A prediction you get wrong shows up here, with a way back to that step.</div>
          )}
        </section>

        <section className={mergeClasses(s.card, s.pad)} aria-label="Answers this week">
          <div className={s.secHead}>
            <div className={s.lbl}>Answers this week</div>
            <span className={s.secNote} style={{ fontSize: 12 }}>{weekTotal} answer{weekTotal === 1 ? '' : 's'}</span>
          </div>
          <div className={s.week} aria-hidden="true">
            {week.map((d) => (
              <div key={d.label} className={s.day}>
                <i className={mergeClasses(s.dayBar, d.today && s.dayBarNow)} style={{ height: `${Math.round((d.count / maxDay) * 64)}px` }} />
                <span className={mergeClasses(s.dayLbl, d.today && s.dayLblNow)}>{d.label}</span>
              </div>
            ))}
          </div>
        </section>
      </aside>
    </div>
  );
}
