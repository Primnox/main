import { useContext } from 'react';
import type { CSSProperties, ReactNode } from 'react';
import { makeStyles, mergeClasses } from '@fluentui/react-components';
import { STUDY_FONT, STUDY_MONO, StudyLinkLine, StudyShape, ThemeModeContext, studyVar as v, useStudyVars } from '@primnox/ui';
import type { QuestionSource, StudyQuestion } from '../../../lib/crs';

/* What the Practice, Review and Exam screens share: the board's few colours
 * beyond the lesson canvas's palette, its header and buttons, the drawing a
 * prediction was asked over, and the paper card a source is quoted on.
 *
 * The extra colours are the boards' own values for dark (Practice.dc.html,
 * Review.dc.html, Exam.dc.html); light keeps their roles, as the canvas
 * palette's light does. They sit beside `--st-…` as `--st-x-…`. */

export const DISPLAY = "'Segoe UI Variable Display', 'Segoe UI', Geist, sans-serif";
const SERIF = "Charter, 'Iowan Old Style', Georgia, serif";

const DARK = {
  top: '#0B0B0D',
  topLine: '#1A1A1F',
  examBg: '#09090B',
  well: '#141418',
  wellLine: '#2A2A32',
  well2Line: '#1E1E24',
  flash: '#1A1A20',
  margin: '#131317',
  examChip: '#1A1A1F',
  navLine: '#1D1D23',
  pillLine: '#23232A',
  okMark: 'rgba(142,149,225,.10)',
  noMark: 'rgba(229,115,107,.14)',
  noInk: '#1A0D0C',
  noNote: '#F2D6D3',
  amberLine: '#4A3A18',
  amberBg: '#1A1610',
  amberText: '#D8CDB4',
  amberChip: '#221C12',
  amberNow: '#3A2E14',
  amberNowText: '#F2E3BE',
  ring: 'rgba(142,149,225,.12)',
  lift: '0 24px 60px rgba(0,0,0,.45)',
} as const;

const LIGHT: { [K in keyof typeof DARK]: string } = {
  top: '#FBFBFD',
  topLine: '#E6E6EC',
  examBg: '#F7F7FA',
  well: '#FFFFFF',
  wellLine: '#DCDCE4',
  well2Line: '#E6E6EC',
  flash: '#FFFFFF',
  margin: '#F7F7FA',
  examChip: '#ECECF1',
  navLine: '#E2E2E8',
  pillLine: '#E2E2E8',
  okMark: 'rgba(91,98,196,.12)',
  noMark: 'rgba(194,69,63,.12)',
  noInk: '#FFFFFF',
  noNote: '#7A2420',
  amberLine: '#E6CF9C',
  amberBg: '#FBF5E8',
  amberText: '#5C4A22',
  amberChip: '#F4E8CC',
  amberNow: '#EBD39C',
  amberNowText: '#3B2C0B',
  ring: 'rgba(91,98,196,.14)',
  lift: '0 16px 40px rgba(20,20,40,.12)',
};

const name = (key: string) => `--st-x-${key.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)}`;
export const x = (key: keyof typeof DARK) => `var(${name(key)})`;

/* The canvas palette and these extras, for the screen's root. */
export function usePracticeVars(): CSSProperties {
  const base = useStudyVars();
  const dark = (useContext(ThemeModeContext)?.effectiveMode ?? 'dark') !== 'light';
  const extra: Record<string, string> = {};
  for (const [k, value] of Object.entries(dark ? DARK : LIGHT)) extra[name(k)] = value;
  return { ...base, ...extra } as CSSProperties;
}

export const useKit = makeStyles({
  page: {
    flex: 1, minWidth: 0, minHeight: 0, display: 'flex', flexDirection: 'column', overflowY: 'auto',
    backgroundColor: x('top'), color: v('text'), fontFamily: STUDY_FONT, lineHeight: 'normal',
    borderTopLeftRadius: '16px',
  },
  header: {
    height: '64px', flex: 'none', display: 'flex', alignItems: 'center', columnGap: '16px', padding: '0 28px',
    borderBottom: `1px solid ${x('topLine')}`, boxSizing: 'border-box',
  },
  kicker: { fontSize: '12px', color: v('text3') },
  headTitle: { fontSize: '16px', fontWeight: 600 },
  bars: { flex: 1, display: 'flex', justifyContent: 'center', columnGap: '6px', minWidth: 0 },
  barSeg: { width: '40px', height: '6px', borderRadius: '3px', backgroundColor: v('track'), flexShrink: 1, minWidth: '6px' },
  main: { flex: 1, display: 'flex', flexWrap: 'wrap', gap: '28px', padding: '32px 40px', backgroundColor: v('canvas'), alignContent: 'flex-start' },
  card: { backgroundColor: v('card'), border: `1px solid ${v('homeBorder')}`, borderRadius: '16px' },
  lbl: { fontSize: '11px', letterSpacing: '.08em', textTransform: 'uppercase', color: v('text3'), fontWeight: 600 },
  chip: {
    display: 'inline-flex', alignItems: 'center', columnGap: '6px', height: '24px', padding: '0 10px', borderRadius: '12px',
    fontSize: '12px', backgroundColor: v('chip'), color: v('text2'), whiteSpace: 'nowrap',
  },
  chipBrand: { backgroundColor: v('brandChip'), color: v('brandText') },
  btn: {
    display: 'inline-flex', alignItems: 'center', justifyContent: 'center', columnGap: '8px', height: '40px', padding: '0 16px',
    borderRadius: '10px', border: `1px solid ${v('line')}`, backgroundColor: v('raised'), color: v('text'), fontSize: '14px',
    fontWeight: 600, fontFamily: STUDY_FONT, cursor: 'pointer', boxSizing: 'border-box', textDecoration: 'none', whiteSpace: 'nowrap',
    ':hover': { border: `1px solid ${v('nodeLine')}` },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '2px' },
    ':disabled': { opacity: 0.5, cursor: 'default' },
  },
  primary: {
    backgroundColor: v('brand'), border: `1px solid ${v('brand')}`, color: v('onBrand'),
    ':hover': { border: `1px solid ${v('brand')}`, opacity: 0.92 },
  },
  back: { height: '34px', padding: '0 12px', fontSize: '13px' },
  small: { height: '32px', padding: '0 12px', fontSize: '13px' },
  link: {
    border: 0, padding: 0, background: 'transparent', color: v('brandText'), font: 'inherit', cursor: 'pointer', textDecoration: 'underline',
    ':hover': { color: v('brandText2') },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '2px' },
  },
  // ── a source on paper ──
  paper: { padding: '18px', borderRadius: '6px', backgroundColor: v('paper'), color: v('paperInk') },
  paperHead: {
    display: 'flex', justifyContent: 'space-between', columnGap: '12px', font: `600 10px ${STUDY_FONT}`, letterSpacing: '.08em',
    textTransform: 'uppercase', color: v('paperMeta'),
  },
  paperName: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', minWidth: 0 },
  paperText: { margin: '8px 0 0', font: `14px/22px ${SERIF}` },
  paperMark: { backgroundColor: v('paperMark'), boxShadow: `inset 0 -2px ${v('paperMarkLine')}`, color: 'inherit' },
  // ── a prediction's drawing ──
  figure: {
    display: 'block', maxWidth: '100%', borderRadius: '12px', backgroundColor: v('miniCanvas'),
    backgroundImage: `radial-gradient(${v('miniDot')} 1px, transparent 1px)`, backgroundSize: '16px 16px',
  },
  empty: { fontSize: '14px', lineHeight: '21px', color: v('text2') },
  mono: { fontFamily: STUDY_MONO },
});

/* The bars across a header: one per question, coloured by how it went. */
export type BarState = 'right' | 'partly' | 'wrong' | 'now' | 'todo';
export function ProgressBars({ states, label, width = 40, gap = 6 }: { states: BarState[]; label: string; width?: number; gap?: number }) {
  const k = useKit();
  const colour: Record<BarState, string> = {
    right: v('brand'), partly: v('amber'), wrong: v('alert'), now: v('text'), todo: v('track'),
  };
  return (
    <div className={k.bars} style={{ columnGap: gap }} role="img" aria-label={label}>
      {states.map((st, i) => <span key={i} className={k.barSeg} style={{ width, backgroundColor: colour[st] }} />)}
    </div>
  );
}

/* The drawing as it stood when the lesson asked its prediction. */
export function BoardFigure({ frame, width = 360, height = 200, label }: {
  frame: StudyQuestion['figure']; width?: number; height?: number; label?: string;
}) {
  const k = useKit();
  const objs = (frame?.objects ?? []).filter((o) => o.kind !== 'library');
  if (!frame || !objs.length) return null;
  const pad = 24;
  const x0 = Math.min(...objs.map((o) => o.x));
  const y0 = Math.min(...objs.map((o) => o.y));
  const x1 = Math.max(...objs.map((o) => o.x + o.w));
  const y1 = Math.max(...objs.map((o) => o.y + o.h));
  // Never larger than the canvas draws it, so a small tree doesn't fill the box.
  const vw = Math.max(x1 - x0 + 2 * pad, width);
  const vh = Math.max(y1 - y0 + 2 * pad, height);
  const cx = (x0 + x1) / 2;
  const cy = (y0 + y1) / 2;
  const byId = new Map(objs.map((o) => [o.id, o]));
  const hl = new Set(frame.highlight);
  return (
    <svg className={k.figure} width={width} height={height} viewBox={`${cx - vw / 2} ${cy - vh / 2} ${vw} ${vh}`}
      preserveAspectRatio="xMidYMid meet" role="img" aria-label={label ?? 'The drawing at this step'} data-figure="">
      {frame.links.map((l) => {
        const a = byId.get(l.src);
        const b = byId.get(l.dst);
        return a && b ? <StudyLinkLine key={`${l.src}>${l.dst}`} link={l} from={a} to={b} style="clean" /> : null;
      })}
      {objs.map((o) => <StudyShape key={o.id} obj={{ ...o, badge: undefined }} style="clean" highlighted={hl.has(o.id)} appearing={false} reduced />)}
    </svg>
  );
}

/* Where a question's evidence came from: the course page, or the lesson's own words. */
export function SourcePaper({ source }: { source: QuestionSource }) {
  const k = useKit();
  const page = source.type === 'page';
  const unit = source.unit === 'slide' ? 'slide' : source.unit === 'part' ? 'part' : 'p.';
  const where = page ? (unit === 'p.' ? `p.${source.page}` : `${unit} ${source.page}`) : `Step ${(source.step ?? 0) + 1}`;
  const title = page ? (source.name || 'Course material') : `Lesson · ${source.title ?? ''}`;
  return (
    <section className={k.paper} aria-label="Source">
      <div className={k.paperHead}><span className={k.paperName} title={title}>{title}</span><span>{where}</span></div>
      <p className={k.paperText}>{source.before}<mark className={k.paperMark}>{source.marked}</mark>{source.after}</p>
    </section>
  );
}

/* Text split around the quotes in it, in reading order, each found
   case- and space-insensitively; overlapping quotes keep the first. */
export type Span = { quote: string; tone: 'ok' | 'no'; note: string };
export type Piece = { text: string; span?: Span & { pin: number } };
export function splitByQuotes(text: string, spans: Span[]): Piece[] {
  const hits: { start: number; end: number; span: Span }[] = [];
  for (const sp of spans) {
    const words = sp.quote.toLowerCase().match(/[\p{L}\p{N}]+/gu);
    if (!words?.length) continue;
    const re = new RegExp(words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('[^\\p{L}\\p{N}]+'), 'iu');
    const m = re.exec(text);
    if (!m) continue;
    const start = m.index;
    const end = start + m[0].length;
    if (hits.some((h) => start < h.end && end > h.start)) continue;
    hits.push({ start, end, span: sp });
  }
  hits.sort((a, b) => a.start - b.start);
  const out: Piece[] = [];
  let at = 0;
  hits.forEach((h, i) => {
    if (h.start > at) out.push({ text: text.slice(at, h.start) });
    out.push({ text: text.slice(h.start, h.end), span: { ...h.span, pin: i + 1 } });
    at = h.end;
  });
  if (at < text.length) out.push({ text: text.slice(at) });
  return out;
}

/* The local day the learner is in, for "due today". */
export function localDay(now = Date.now()): { day_start: number; day_end: number } {
  const d = new Date(now);
  const start = new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const end = new Date(d.getFullYear(), d.getMonth(), d.getDate() + 1).getTime();
  return { day_start: start, day_end: end };
}

/* "THU" for a day this week, "NOW" for just now. */
export function dayStamp(at: number, now = Date.now()): string {
  if (now - at < 10 * 60_000) return 'NOW';
  const { day_start } = localDay(now);
  if (at >= day_start) return 'TODAY';
  return new Intl.DateTimeFormat(undefined, { weekday: 'short' }).format(new Date(at)).toUpperCase();
}

/* When something comes back, said the way a person would. */
export function untilLabel(at: number, now = Date.now()): string {
  const mins = Math.round((at - now) / 60_000);
  if (mins <= 1) return 'in a minute';
  if (mins < 60) return `in ${mins} min`;
  const hours = Math.round(mins / 60);
  if (hours < 20) return `in ${hours} hour${hours === 1 ? '' : 's'}`;
  const { day_end } = localDay(now);
  if (at < day_end + 86_400_000) return 'tomorrow';
  return `in ${Math.round((at - now) / 86_400_000)} days`;
}

export function kindLabel(q: StudyQuestion): string {
  return q.kind === 'choice' ? 'Prediction' : q.kind === 'short' ? 'Short answer' : 'Flashcard';
}

/* How a question gets its mark, for lists of what's coming. */
export function markedBy(q: StudyQuestion): string {
  if (q.kind === 'choice') return q.engine ? `Prediction · checked by the ${q.engine === 'avl' ? 'AVL' : q.engine} engine` : 'Prediction · checked by the lesson';
  return 'Short answer · marked on this PC';
}

export function Chip({ children, brand = false }: { children: ReactNode; brand?: boolean }) {
  const k = useKit();
  return <span className={mergeClasses(k.chip, brand && k.chipBrand)}>{children}</span>;
}
