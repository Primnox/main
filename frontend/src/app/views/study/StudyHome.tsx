import { useState } from 'react';
import { Button, makeStyles, mergeClasses } from '@fluentui/react-components';
import {
  STUDY_FONT,
  STUDY_MONO,
  CardLinesSkeleton,
  StudyLinkLine,
  StudyShape,
  engineTitle,
  studyVar as v,
  type StudyLesson,
} from '@primnox/ui';
import type { CourseMap, CourseSource, CourseTopic, LessonDetail, LessonSummary, ReviewCourse, ReviewOverview, StudyCourse } from '../../../lib/crs';
import { startedLabel } from './StudyCards';
import { StudyCourseMap, nextAction, whereLabel } from './StudyCourseMap';
import { StudyExamCard } from './StudyExam';
import { aboutLine } from '../../desk/things';
import { inDays } from './StudyReview';
import { EmptyState } from '../../PageChrome';

/* The Study home, as the design board's Home screen draws it, from what
 * Primnox actually knows: what is due for review, your lessons and courses,
 * how far along each is, and how your predictions went. */

const DISPLAY = 'var(--fontFamilyBase)';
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
    display: 'inline-flex', alignItems: 'center', columnGap: '8px', height: '40px', padding: '0 18px', borderRadius: '99px',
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
    position: 'absolute', left: '140px', top: '26px', width: '190px', height: '150px', borderRadius: '12px',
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
  // ── review ──
  review: { display: 'flex', alignItems: 'center', flexWrap: 'wrap', columnGap: '18px', rowGap: '14px', padding: '18px 22px' },
  reviewDue: { border: `1px solid ${v('brandLine')}`, backgroundColor: v('brandChip') },
  reviewText: { flex: '1 1 260px', minWidth: 0 },
  reviewTitle: { fontSize: '18px', lineHeight: '24px', fontWeight: 600 },
  reviewSub: { marginTop: '3px', fontSize: '13px', lineHeight: '19px', color: v('text2') },
  readyActions: { marginTop: '16px' },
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
  newCourse: {
    minHeight: '150px', padding: '20px', borderRadius: '24px', border: '1px solid transparent', backgroundColor: v('raised'),
    color: v('text2'), fontFamily: STUDY_FONT, fontSize: '14px', lineHeight: '20px', textAlign: 'left', cursor: 'pointer',
    display: 'flex', flexDirection: 'column', justifyContent: 'center', rowGap: '6px',
    ':hover': { color: v('text') },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '2px' },
  },
  newCourseTitle: { fontWeight: 700, fontSize: '20px', letterSpacing: '-0.03em', color: v('text') },
  pageHead: { display: 'flex', flexDirection: 'column', rowGap: '8px' },
  examLine: { fontSize: '14px', color: v('text2') },
  examSoon: { color: v('amber') },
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
  spotWarn: { color: v('amber') },
  docKind: {
    flex: 'none', minWidth: '40px', padding: '3px 6px', boxSizing: 'border-box', borderRadius: '8px', textAlign: 'center',
    border: `1px solid ${v('line')}`, fontFamily: STUDY_MONO, fontSize: '11px', fontWeight: 600, color: v('text2'),
  },
  addMaterial: { marginTop: '14px' },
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
  const tone = engine === 'sorting' || engine === 'sequence' ? 'amber'
    : engine === 'search' || engine === 'linear' || engine === 'diagram' ? 'teal' : 'brand';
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
    case 'diagram':
      glyph = (
        <g fill="none" stroke={ink} strokeWidth="1.5">
          <rect x="34" y="38" width="44" height="20" rx="4" /><rect x="98" y="22" width="44" height="20" rx="4" />
          <rect x="98" y="54" width="44" height="20" rx="4" /><rect x="162" y="38" width="44" height="20" rx="4" />
          <path d="M78 48h10l10-16M88 48l10 16M142 32l20 12M142 64l20-12" />
        </g>
      );
      break;
    case 'maths':
      glyph = (
        <>
          <g fill="none" stroke={ink} strokeWidth="1.5"><path d="M60 56H184M120 12V86" /><path d="M80 20Q120 116 160 20" /></g>
          <g fill={v('brand')}>{[[100, 56], [140, 56], [120, 68]].map(([x, y]) => <circle key={`${x}${y}`} cx={x} cy={y} r="4" />)}</g>
        </>
      );
      break;
    case 'sequence':
      glyph = (
        <g fill="none" stroke={ink} strokeWidth="1.5">
          <rect x="62" y="12" width="40" height="14" rx="3" /><rect x="138" y="12" width="40" height="14" rx="3" />
          <path d="M82 26v62M158 26v62" strokeDasharray="3 4" />
          <path d="M82 40h76M152 36l6 4-6 4M158 56H82M88 52l-6 4 6 4M82 72h76M152 68l6 4-6 4" />
        </g>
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

/* ── subject art for course cards ────────────────────────────────────────── */
function SubjectArt({ subject }: { subject: string }) {
  const s = useStyles();
  if (subject === 'computer_science') return <Art engine="avl" />;
  const amber = ['maths', 'economics', 'history'].includes(subject);
  const teal = ['physics', 'chemistry', 'biology'].includes(subject);
  const bg = amber ? v('artAmber') : teal ? v('artTeal') : v('artBrand');
  const ink = amber ? v('artAmberInk') : teal ? v('artTealInk') : v('artBrandInk');
  let glyph;
  switch (subject) {
    case 'maths': // the board's own course art for discrete maths
      glyph = <g stroke={ink} strokeWidth="1.5" fill="none"><circle cx="100" cy="48" r="28" /><circle cx="140" cy="48" r="28" /><path d="M40 20h20v20H40zM180 56h20v20h-20z" /></g>;
      break;
    case 'physics':
      glyph = <g stroke={ink} strokeWidth="1.5" fill="none"><path d="M30 48c15-30 30 30 45 0s30 30 45 0 30 30 45 0 30 30 45 0" /><circle cx="120" cy="48" r="4" fill={ink} /></g>;
      break;
    case 'chemistry':
      glyph = <g stroke={ink} strokeWidth="1.5" fill="none"><path d="M100 30l17-10 17 10v20l-17 10-17-10z" /><path d="M134 50l17 10v20M100 50l-17 10" /></g>;
      break;
    case 'biology':
      glyph = <g stroke={ink} strokeWidth="1.5" fill="none"><ellipse cx="120" cy="48" rx="46" ry="28" /><circle cx="108" cy="44" r="10" /><circle cx="140" cy="56" r="4" /><circle cx="134" cy="36" r="3" /></g>;
      break;
    case 'economics':
      glyph = <g stroke={ink} strokeWidth="1.5" fill="none"><path d="M50 80V20M50 80h140" /><path d="M60 70l30-20 25 10 30-28 30 12" /></g>;
      break;
    case 'history':
      glyph = <g stroke={ink} strokeWidth="1.5" fill="none"><path d="M40 48h160" />{[60, 100, 140, 180].map((x) => <circle key={x} cx={x} cy="48" r="5" fill={x === 140 ? ink : 'none'} />)}</g>;
      break;
    case 'languages':
      glyph = <g stroke={ink} strokeWidth="1.5" fill="none"><rect x="70" y="22" width="60" height="36" rx="8" /><path d="M86 58l-6 14 18-14" /><rect x="120" y="40" width="50" height="30" rx="8" /></g>;
      break;
    default:
      glyph = <g stroke={ink} strokeWidth="1.5" fill="none"><rect x="80" y="24" width="80" height="48" rx="6" /><path d="M92 40h56M92 52h40" /></g>;
  }
  return (
    <svg className={s.art} width="100%" height="96" viewBox="0 0 240 96" preserveAspectRatio="xMidYMid slice" aria-hidden="true" style={{ backgroundColor: bg }}>
      {glyph}
    </svg>
  );
}

/* "Exam in 12 days", with the number of whole days counted from today. */
export function examLabel(examAt: number | null, now = Date.now()): string {
  if (examAt === null) return '';
  const today = new Date(now);
  today.setHours(0, 0, 0, 0);
  const days = Math.round((new Date(examAt).setHours(0, 0, 0, 0) - today.getTime()) / 86400000);
  if (days > 1) return `Exam in ${days} days`;
  if (days === 1) return 'Exam tomorrow';
  if (days === 0) return 'Exam today';
  return `Exam was ${new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' }).format(new Date(examAt))}`;
}

const through = (r: LessonSummary) => (r.beats ? Math.round((Math.min(r.current_step + 1, r.beats) / r.beats) * 100) : 0);

function LessonCard({ r, rows, course, onOpen }: {
  r: LessonSummary; rows: LessonSummary[]; course?: StudyCourse; onOpen: (id: string) => void;
}) {
  const s = useStyles();
  const pct = through(r);
  const missedShare = r.predictions ? ((r.answered - r.right) / r.predictions) * 100 : 0;
  return (
    <button type="button" className={mergeClasses(s.card, s.lessonCard)} onClick={() => onOpen(r.id)}>
      <Art engine={r.engine} />
      <div className={s.lessonBody}>
        <div className={s.kicker}>
          {course ? `${course.code || course.name} · ` : ''}{titleFor(r)} · {startedLabel(r, rows)}
        </div>
        <div className={s.lessonTitle}>{r.title}</div>
        <div className={s.track} aria-hidden="true">
          <i className={s.fillBrand} style={{ width: `${pct}%` }} />
          <i className={s.fillAmber} style={{ width: `${Math.min(missedShare, 100 - pct)}%` }} />
        </div>
        <div className={s.foot}>
          <span>{r.status === 'generating' ? 'Being written' : r.status === 'failed' ? 'Couldn’t be written' : `${pct}% through`}</span>
          <span>{predictionLine(r)}</span>
        </div>
      </div>
    </button>
  );
}

function CourseCard({ course, lessons, ready, onOpen }: {
  course: StudyCourse; lessons: LessonSummary[]; ready?: ReviewCourse; onOpen: () => void;
}) {
  const s = useStyles();
  const made = lessons.filter((r) => r.beats > 0);
  // How much of the course, where its material says what that is: a course of
  // 47 topics with one lesson finished was "100% through".
  const map = course.map?.total ? course.map : null;
  const pct = map ? Math.round((map.done / map.total) * 100)
    : made.length ? Math.round(made.reduce((n, r) => n + through(r), 0) / made.length) : 0;
  const predictions = lessons.reduce((n, r) => n + r.predictions, 0);
  const missed = lessons.reduce((n, r) => n + (r.answered - r.right), 0);
  const missedShare = predictions ? (missed / predictions) * 100 : 0;
  const exam = examLabel(course.exam_at);
  return (
    <button type="button" className={mergeClasses(s.card, s.lessonCard)} onClick={onOpen}>
      <SubjectArt subject={course.subject} />
      <div className={s.lessonBody}>
        <div className={s.kicker}>{course.code || course.subject_label}</div>
        <div className={s.lessonTitle}>{course.name}</div>
        <div className={s.track} aria-hidden="true">
          <i className={s.fillBrand} style={{ width: `${pct}%` }} />
          <i className={s.fillAmber} style={{ width: `${Math.min(missedShare, 100 - pct)}%` }} />
        </div>
        <div className={s.foot}>
          <span>
            {map ? `${map.done} of ${map.total} done`
              : lessons.length ? `${lessons.length} lesson${lessons.length === 1 ? '' : 's'} · ${pct}% through` : 'No lessons yet'}
            {course.documents ? ` · ${course.documents} document${course.documents === 1 ? '' : 's'}` : ''}
          </span>
          <span>{exam}{ready?.exam_days && ready.asked > 0 && ready.ready !== null ? ` · ${Math.round(ready.ready * 100)}% ready` : ''}</span>
        </div>
      </div>
    </button>
  );
}

/* A ring with a number in it: how much is right, and how much was missed. */
function Ring({ good, bad = 0, text, note, label }: { good: number; bad?: number; text: string; note: string; label: string }) {
  const C = 2 * Math.PI * 46;
  return (
    <svg width="112" height="112" viewBox="0 0 112 112" role="img" aria-label={label} style={{ flex: 'none' }}>
      <circle cx="56" cy="56" r="46" fill="none" stroke={v('track')} strokeWidth="10" />
      {good > 0 && (
        <circle cx="56" cy="56" r="46" fill="none" stroke={v('brand')} strokeWidth="10" strokeLinecap="round"
          strokeDasharray={`${good * C} ${C}`} transform="rotate(-90 56 56)" />
      )}
      {bad > 0 && (
        <circle cx="56" cy="56" r="46" fill="none" stroke={v('amber')} strokeWidth="10"
          strokeDasharray={`${bad * C} ${C}`} strokeDashoffset={-(good * C + 4)} transform="rotate(-90 56 56)" />
      )}
      <text x="56" y="54" textAnchor="middle" fill={v('text')} style={{ font: `600 24px ${STUDY_FONT}` }}>{text}</text>
      <text x="56" y="73" textAnchor="middle" fill={v('text3')} style={{ font: `11px ${STUDY_FONT}` }}>{note}</text>
    </svg>
  );
}

/* ── review ──────────────────────────────────────────────────────────────── */
const SECONDS_EACH = 20;

/* What is due, first on the home because it is the one thing here that can't
   wait: everything else is as good tomorrow. Quiet once it is done, and absent
   until a lesson has been finished. */
function ReviewCard({ review, onReview }: { review: ReviewOverview; onReview: (ahead: boolean) => void }) {
  const s = useStyles();
  if (!review.total) {
    if (!review.writing) return null;
    return (
      <section className={mergeClasses(s.card, s.review)} aria-label="Review" role="status">
        <div className={s.reviewText}>
          <div className={s.reviewTitle}>Writing your first questions</div>
          <div className={s.reviewSub}>Your model is turning the lesson you finished into a few questions. They’re ready in a moment.</div>
        </div>
      </section>
    );
  }
  if (!review.due) {
    const today = review.answered_today ? `${review.right_today} of ${review.answered_today} right today. ` : '';
    return (
      <section className={mergeClasses(s.card, s.review)} aria-label="Review">
        <div className={s.reviewText}>
          <div className={s.reviewTitle}>Nothing left to review today</div>
          <div className={s.reviewSub}>{today}{review.next_days !== null ? `The next questions come ${inDays(review.next_days)}.` : ''}</div>
        </div>
        <button type="button" className={s.btn} onClick={() => onReview(true)}>Practise anyway</button>
      </section>
    );
  }
  const minutes = Math.max(1, Math.round((review.due * SECONDS_EACH) / 60));
  return (
    <section className={mergeClasses(s.card, s.review, s.reviewDue)} aria-label="Review">
      <div className={s.reviewText}>
        <div className={s.reviewTitle}>{review.due} question{review.due === 1 ? '' : 's'} to review</div>
        <div className={s.reviewSub}>About {minutes} min · {aboutLine(review.about)}</div>
      </div>
      <button type="button" className={mergeClasses(s.btn, s.primary)} onClick={() => onReview(false)}>Start review</button>
    </section>
  );
}

/* How much of a course would still be there on the exam day. */
function ReadyCard({ ready, onReview }: { ready: ReviewCourse | null; onReview: (ahead: boolean) => void }) {
  const s = useStyles();
  const exam = ready?.exam_days ?? null;
  const share = ready?.ready ?? null;
  const pct = share === null ? null : Math.round(share * 100);
  return (
    <section className={mergeClasses(s.card, s.pad)} aria-label={exam === null ? 'What has stuck' : 'Ready for the exam'}>
      <div className={s.lbl}>{exam === null ? 'What has stuck' : 'Ready for the exam'}</div>
      {ready === null || pct === null ? (
        <div className={s.empty}>Finish a lesson in this course, and this shows how much of it you’d remember{exam === null ? '' : ' on exam day'}.</div>
      ) : (
        <>
          <div className={s.ringRow}>
            <Ring good={share ?? 0} text={`${pct}%`} note={exam === null ? 'today' : 'on the day'}
              label={exam === null ? `You would remember about ${pct} percent today` : `You would remember about ${pct} percent on exam day`} />
            <div className={s.bigSub} style={{ marginTop: 0 }}>
              {ready.asked === 0 ? 'Nothing asked yet. The first review shows where you stand.'
                : exam === null ? `About what you’d get right today, from ${ready.cards} question${ready.cards === 1 ? '' : 's'}.`
                  : exam === 0 ? 'About what you’d get right today. Good luck!'
                    : `About what you’d get right on exam day if you stopped now. ${ready.asked < ready.cards ? `${ready.cards - ready.asked} of ${ready.cards} questions are still to come.` : 'Each review raises it.'}`}
            </div>
          </div>
          <button type="button" className={mergeClasses(s.btn, s.readyActions, ready.due > 0 && s.primary)} onClick={() => onReview(!ready.due)}>
            {ready.due ? `Review ${ready.due} due` : exam === null ? 'Practise this course' : 'Practise for the exam'}
          </button>
        </>
      )}
    </section>
  );
}

/* ── helpers ─────────────────────────────────────────────────────────────── */
const unfinished = (r: LessonSummary) =>
  r.beats > 0 && r.status !== 'generating' && r.status !== 'failed' && (r.current_step < r.beats - 1 || r.waiting_at_prediction);

/* The lesson the home offers to resume: the latest one you haven't finished. */
export const lessonToContinue = (rows: LessonSummary[]): LessonSummary | null => rows.find(unfinished) ?? null;

/* What kind of drawing a lesson is, for the small line above its title. */
function titleFor(r: LessonSummary): string {
  if (r.engine === 'diagram') return 'Diagram';
  if (r.engine === 'sequence') return 'Sequence';
  if (r.engine === 'maths') return 'Maths';
  if (r.engine === 'graph') return r.engine_kind === 'bfs' ? 'Breadth-first search' : r.engine_kind === 'dfs' ? 'Depth-first search' : 'Graph';
  if (r.engine === 'sorting' && !r.engine_kind) return 'Sorting';
  return r.engine ? engineTitle({
    title: r.title, level: 'beginner', beats: [],
    engine: { name: r.engine, params: { kind: r.engine_kind }, ops: [{ op: '', args: { algorithm: r.engine_kind } }] },
  } as unknown as StudyLesson) : 'Lesson';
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
  rows, recentAnswers, continueDetail, onOpen, onNew,
  courses = [], onOpenCourse, onNewCourse, review = null, onReview, onTopic, busy,
}: {
  /* Start the lesson a course's map has next. */
  onTopic?: (courseId: string, topic: CourseTopic) => void;
  busy?: boolean;
  /* What is due for review; null until it is known. */
  review?: ReviewOverview | null;
  onReview?: (ahead: boolean) => void;
  courses?: StudyCourse[];
  onOpenCourse?: (id: string) => void;
  onNewCourse?: () => void;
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
  // What each course has next, nearest exam first. One already begun is an
  // unfinished lesson, and in that list.
  const coming = (onTopic ? courses : [])
    .flatMap((c) => (c.map?.next && c.map.next.state !== 'started' ? [{ course: c, topic: c.map.next }] : []))
    .sort((a, b) => (a.course.map?.pace?.days ?? 1e6) - (b.course.map?.pace?.days ?? 1e6));
  const lead = cont ? null : coming[0] ?? null;
  const cards = lead ? coming.slice(1) : coming;

  const total = rows.reduce((n, r) => n + r.predictions, 0);
  const right = rows.reduce((n, r) => n + r.right, 0);
  const wrong = rows.reduce((n, r) => n + (r.answered - r.right), 0);
  const finished = rows.filter((r) => r.beats > 0 && !unfinished(r) && r.status !== 'generating' && r.status !== 'failed').length;
  const answered = right + wrong;
  const pct = answered ? Math.round((right / answered) * 100) : 0;

  const week = weekOf(recentAnswers);
  const maxDay = Math.max(1, ...week.map((d) => d.count));
  const weekTotal = week.reduce((n, d) => n + d.count, 0);

  return (
    <div className={s.main} data-study-home="">
      <div className={s.col}>
        <div>
          <div className={s.date}>{date}</div>
          <h1 className={s.h1}>{cont ? 'Pick up where you left off' : lead ? 'Ready for the next one?' : 'What do you want to learn?'}</h1>
        </div>

        {review && onReview && <ReviewCard review={review} onReview={onReview} />}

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
        ) : lead && onTopic ? (
          <section className={mergeClasses(s.card, s.cont)} aria-label="Next lesson">
            <div className={s.contBody}>
              <div className={mergeClasses(s.lbl, s.contLbl)}>Next in {lead.course.code || lead.course.name}</div>
              <div className={s.contTitle}>{lead.topic.title}</div>
              <div className={s.contText}>
                {lead.topic.group} · {whereLabel(lead.topic)} of {lead.topic.places[0]?.name}. {lead.course.map?.done ? `${lead.course.map.done} of ${lead.course.map.total} done so far.` : `The first of ${lead.course.map?.total}.`}
              </div>
              <div className={s.actions}>
                <button type="button" className={mergeClasses(s.btn, s.primary)} disabled={busy} onClick={() => onTopic(lead.course.id, lead.topic)}>{nextAction(lead.topic)}</button>
                <button type="button" className={s.btn} onClick={onNew}>Learn something else</button>
              </div>
            </div>
          </section>
        ) : (
          <section aria-label="Start">
            <EmptyState scene="lessons" title="Pick a topic. Watch it get drawn." action={<Button className="pnx-jelly" onClick={onNew}>Start a lesson</Button>}>
              Type a topic and the model plans a lesson; Primnox computes every step of the drawing.
            </EmptyState>
          </section>
        )}

        {(nextUp.length > 0 || cards.length > 0) && (
          <section aria-label="Up next">
            <div className={s.secHead}>
              <h2 className={s.h2}>Up next</h2>
              {nextUp.length > 0 && <span className={s.secNote}>{minutes} min · from your unfinished lessons</span>}
            </div>
            <div className={s.next}>
              {onTopic && cards.map(({ course, topic }) => (
                <button key={course.id} type="button" className={s.nextCard} disabled={busy} onClick={() => onTopic(course.id, topic)}>
                  <div className={s.mins}>{(course.code || course.name).toUpperCase()}</div>
                  <div className={s.nextTitle}>{topic.title}</div>
                  <div className={s.nextSub}>New lesson, {whereLabel(topic)}</div>
                </button>
              ))}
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

        {onNewCourse && (
          <section aria-label="Your courses">
            <div className={s.secHead}>
              <h2 className={s.h2}>Your courses</h2>
              {courses.length > 0 && <button type="button" className={mergeClasses(s.btn, s.small)} onClick={onNewCourse}>New course</button>}
            </div>
            <div className={mergeClasses(s.grid, 'pnx-stagger')}>
              {courses.map((c) => (
                <CourseCard key={c.id} course={c} lessons={rows.filter((r) => r.course_id === c.id)}
                  ready={review?.courses.find((x) => x.course_id === c.id)} onOpen={() => onOpenCourse?.(c.id)} />
              ))}
              {courses.length === 0 && (
                <button type="button" className={s.newCourse} onClick={onNewCourse}>
                  <span className={s.newCourseTitle}>Add a course</span>
                  <span>Group lessons by course: a name, a code like MA 204, its subject and the exam date. Lessons you start in it are planned for that subject.</span>
                </button>
              )}
            </div>
          </section>
        )}

        {rows.length > 0 && (
          <section aria-label="Your lessons">
            <h2 className={s.h2}>Your lessons</h2>
            <div className={mergeClasses(s.grid, 'pnx-stagger')}>
              {(all ? rows : rows.slice(0, GRID)).map((r) => (
                <LessonCard key={r.id} r={r} rows={rows} course={courses.find((c) => c.id === r.course_id)} onOpen={onOpen} />
              ))}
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
            <Ring good={total ? right / total : 0} bad={total ? wrong / total : 0} text={answered ? `${pct}%` : '–'}
              note={answered ? 'right' : 'no answers'} label={answered ? `${pct} percent of your answers right` : 'No predictions answered yet'} />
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

/* ── a course ────────────────────────────────────────────────────────────── */
const extensionOf = (m: CourseSource) =>
  (m.name.includes('.') ? m.name.slice(m.name.lastIndexOf('.') + 1) : m.kind).slice(0, 4).toUpperCase();

/* What a course's document is up to, in the words the card shows. */
function materialState(m: CourseSource): string {
  switch (m.state) {
    case 'waiting': return 'The Library is still reading it';
    case 'reading': return `Reading its ${m.unit}s…`;
    case 'ready': return `${m.pages} ${m.unit}${m.pages === 1 ? '' : 's'}`;
    case 'no_text': return 'No text to quote; it may be a scan';
    default: return 'The Library couldn’t read this file';
  }
}

export function StudyCoursePage({
  course, rows, onOpen, onNewLesson, onEdit, onDelete, material, onAddMaterial, onRemoveMaterial, ready = null, onReview,
  map = null, busy, onTopic, onMark, onExam,
}: {
  /* Open a practice exam on this course. */
  onExam?: (examId: string) => void;
  /* The course laid out from its material; null while it loads. */
  map?: CourseMap | null;
  busy?: boolean;
  onTopic?: (topic: CourseTopic) => void;
  onMark?: (keys: string[], mark: 'known' | 'skipped' | null) => void;
  /* How this course's review stands; null before any of its lessons is finished. */
  ready?: ReviewCourse | null;
  onReview?: (ahead: boolean) => void;
  course: StudyCourse;
  /* This course's lessons. */
  rows: LessonSummary[];
  onOpen: (id: string, step?: number) => void;
  onNewLesson: () => void;
  onEdit: () => void;
  onDelete: () => void;
  /* The course's documents; null while they load. */
  material: CourseSource[] | null;
  onAddMaterial: () => void;
  onRemoveMaterial: (assetId: string) => void;
}) {
  const s = useStyles();
  const [confirm, setConfirm] = useState(false);
  const quotes = (material ?? []).some((m) => m.state === 'ready');
  const exam = examLabel(course.exam_at);
  const soon = course.exam_at !== null && course.exam_at - Date.now() < 7 * 86400000 && course.exam_at > Date.now() - 86400000;
  const missed = rows.filter((r) => r.missed_steps.length > 0);
  // With a map, the lessons on it are in it; only the others are listed below.
  const mapped = !!onTopic && !!onMark && !!material?.length;
  const listed = mapped && map?.topics.length ? rows.filter((r) => map.other_lessons.includes(r.id)) : rows;
  const nextIsPrimary = mapped && !!map?.next;
  return (
    <div className={s.main} data-study-course={course.id}>
      <div className={s.col}>
        <div className={s.pageHead}>
          <div className={s.date}>{[course.code, course.subject_label].filter(Boolean).join(' · ')}</div>
          <h1 className={s.h1} style={{ margin: 0 }}>{course.name}</h1>
          {exam && <div className={mergeClasses(s.examLine, soon && s.examSoon)}>{exam}</div>}
          <div className={s.actions}>
            <button type="button" className={mergeClasses(s.btn, !nextIsPrimary && s.primary)} onClick={onNewLesson}>{nextIsPrimary ? 'A lesson on something else' : 'Start a lesson in this course'}</button>
            <button type="button" className={s.btn} onClick={onEdit}>Edit course</button>
            {confirm ? (
              <>
                <button type="button" className={s.btn} style={{ color: 'var(--st-alert)' }} onClick={onDelete}>Delete it; keep the lessons</button>
                <button type="button" className={s.btn} onClick={() => setConfirm(false)}>Cancel</button>
              </>
            ) : (
              <button type="button" className={s.btn} onClick={() => setConfirm(true)}>Delete course</button>
            )}
          </div>
        </div>

        {mapped && <StudyCourseMap map={map} courseName={course.code || course.name} busy={busy} onTopic={onTopic} onMark={onMark} />}

        {(listed.length > 0 || !(mapped && map?.topics.length)) && <section aria-label="Lessons in this course">
          <h2 className={s.h2}>{listed.length < rows.length ? 'Other lessons' : 'Lessons'}</h2>
          {listed.length ? (
            <div className={mergeClasses(s.grid, 'pnx-stagger')}>
              {listed.map((r) => <LessonCard key={r.id} r={r} rows={rows} onOpen={onOpen} />)}
            </div>
          ) : (
            <EmptyState scene="lessons" compact title="No lessons yet">
              Start one and the model plans it for {course.code || course.name}, with examples from {course.subject_label.toLowerCase()}{quotes ? ', quoting this course’s material' : ''}.
            </EmptyState>
          )}
        </section>}
      </div>

      <aside className={s.aside}>
        {onReview && <ReadyCard ready={ready} onReview={onReview} />}
        {onExam && <StudyExamCard courseId={course.id} version={`${map?.done}/${map?.total}/${rows.length}`} onOpen={onExam} />}

        <section className={mergeClasses(s.card, s.pad)} aria-label="Course material">
          <div className={s.lbl}>Course material</div>
          {material === null ? (
            <CardLinesSkeleton label="Loading course material…" lines={3} />
          ) : material.length ? (
            <div className={s.spots}>
              {material.map((m) => (
                <div key={m.asset_id} className={s.spot}>
                  <span className={s.docKind} aria-hidden="true">{extensionOf(m)}</span>
                  <div className={s.spotText}>
                    <div className={s.spotTitle} title={m.name}>{m.name}</div>
                    <div className={mergeClasses(s.spotSub, (m.state === 'no_text' || m.state === 'failed') && s.spotWarn)}>
                      <span>{materialState(m)}</span>
                    </div>
                  </div>
                  <button type="button" className={mergeClasses(s.btn, s.small)} aria-label={`Remove ${m.name} from this course`}
                    onClick={() => onRemoveMaterial(m.asset_id)}>Remove</button>
                </div>
              ))}
            </div>
          ) : (
            <div className={s.empty}>
              Add your syllabus, slides or textbook. Primnox lays the course out from them, lesson by lesson, and each lesson quotes the page it is from.
            </div>
          )}
          <button type="button" className={mergeClasses(s.btn, s.small, s.addMaterial)} onClick={onAddMaterial}>Add from Library</button>
        </section>

        <section className={mergeClasses(s.card, s.pad)} aria-label="Weak spots">
          <div className={s.lbl}>Weak spots in this course</div>
          {missed.length ? (
            <div className={s.spots}>
              {missed.slice(0, 5).map((r) => (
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
            <div className={s.empty}>Nothing yet. A prediction you get wrong in this course shows up here.</div>
          )}
        </section>
      </aside>
    </div>
  );
}
