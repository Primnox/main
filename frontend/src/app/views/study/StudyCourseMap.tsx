import { useState } from 'react';
import { makeStyles, mergeClasses } from '@fluentui/react-components';
import { CardLinesSkeleton, PnxCheck12, PnxChevronRight16, STUDY_FONT, studyVar as v } from '@primnox/ui';
import type { CourseMap, CoursePace, CourseTopic } from '../../../lib/crs';

/* A course laid out from its own material: what there is to learn, chapter by
 * chapter, how far the student is, and the one thing to do next.
 *
 * It is filled in by Primnox, never by hand (study/course_map.py). The two
 * things a student can say are the two a document can't know: "I know this",
 * and "Not in my course".
 */

const useStyles = makeStyles({
  root: { display: 'flex', flexDirection: 'column', rowGap: '14px' },
  head: { display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', columnGap: '12px', flexWrap: 'wrap' },
  h2: { margin: 0, fontSize: '18px', fontWeight: 600 },
  note: { fontSize: '13px', color: v('text3') },
  track: { height: '6px', borderRadius: '99px', backgroundColor: v('track'), overflow: 'hidden' },
  fill: { display: 'block', height: '100%', borderRadius: '99px', backgroundColor: v('brand') },
  card: { backgroundColor: v('homeCard'), border: `1px solid ${v('homeBorder')}`, borderRadius: '16px', overflow: 'hidden' },
  // ── next ──
  next: { padding: '22px', border: `1px solid ${v('continueBorder')}`, display: 'flex', flexDirection: 'column', rowGap: '6px' },
  lbl: { fontSize: '11px', letterSpacing: '.08em', textTransform: 'uppercase', color: v('brandText'), fontWeight: 600 },
  nextTitle: { fontSize: '24px', lineHeight: '30px', fontWeight: 600, overflowWrap: 'anywhere' },
  where: { fontSize: '14px', lineHeight: '21px', color: v('text2') },
  actions: { display: 'flex', columnGap: '10px', rowGap: '10px', flexWrap: 'wrap', marginTop: '10px' },
  btn: {
    display: 'inline-flex', alignItems: 'center', height: '40px', padding: '0 18px', borderRadius: '99px', boxSizing: 'border-box',
    border: `1px solid ${v('line')}`, backgroundColor: v('raised'), color: v('text'), fontSize: '14px', fontWeight: 600,
    fontFamily: STUDY_FONT, cursor: 'pointer',
    ':hover': { border: `1px solid ${v('nodeLine')}` },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '2px' },
    ':disabled': { opacity: 0.55, cursor: 'default' },
  },
  primary: { backgroundColor: v('brand'), border: `1px solid ${v('brand')}`, color: v('onBrand'), ':hover': { border: `1px solid ${v('brand')}`, opacity: 0.92 } },
  // ── chapters ──
  chapter: { borderBottom: `1px solid ${v('rule')}`, ':last-child': { borderBottom: 0 } },
  chapterHead: {
    display: 'flex', alignItems: 'center', columnGap: '10px', width: '100%', minHeight: '52px', padding: '8px 18px 8px 14px', border: 0,
    backgroundColor: 'transparent', color: v('text'), fontFamily: STUDY_FONT, fontSize: '15px', fontWeight: 600, textAlign: 'left',
    cursor: 'pointer', boxSizing: 'border-box',
    ':hover': { backgroundColor: v('raised') },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '-2px' },
  },
  chevron: { display: 'flex', color: v('text3'), transitionProperty: 'transform', transitionDuration: '160ms', '@media (prefers-reduced-motion: reduce)': { transitionDuration: '0ms' } },
  open: { transform: 'rotate(90deg)' },
  chapterName: { flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  count: { flex: 'none', fontSize: '13px', fontWeight: 400, color: v('text3'), fontVariantNumeric: 'tabular-nums' },
  chapterActions: { display: 'flex', columnGap: '16px', padding: '0 18px 8px 44px' },
  list: { margin: 0, padding: '0 8px 10px', listStyleType: 'none' },
  row: {
    display: 'flex', alignItems: 'center', columnGap: '4px', borderRadius: '12px', paddingRight: '10px',
    ':hover': { backgroundColor: v('raised') },
    // Its two small buttons keep out of the way until the row is looked at.
    '@media (hover: hover)': { '& [data-says]': { opacity: 0 }, ':hover [data-says]': { opacity: 1 }, ':focus-within [data-says]': { opacity: 1 } },
    // Nor take room from a long title where there is little.
    '@media (hover: hover) and (max-width: 640px)': { '& [data-says]': { display: 'none' }, ':hover [data-says]': { display: 'block' }, ':focus-within [data-says]': { display: 'block' } },
  },
  rowNext: { backgroundColor: v('brandChip'), ':hover': { backgroundColor: v('brandChip') } },
  topic: {
    flex: 1, minWidth: 0, display: 'flex', alignItems: 'center', columnGap: '12px', minHeight: '44px', padding: '6px 10px', border: 0,
    borderRadius: '12px', backgroundColor: 'transparent', color: v('text'), fontFamily: STUDY_FONT, textAlign: 'left', cursor: 'pointer',
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '-2px' },
    ':disabled': { cursor: 'default' },
  },
  words: { minWidth: 0, display: 'flex', flexDirection: 'column', rowGap: '1px' },
  title: { fontSize: '14px', lineHeight: '19px', overflowWrap: 'anywhere' },
  sub: { fontSize: '12px', lineHeight: '16px', color: v('text3') },
  faded: { color: v('text3') },
  dot: { flex: 'none', width: '18px', height: '18px', borderRadius: '50%', border: `2px solid ${v('nodeLine')}`, boxSizing: 'border-box', display: 'flex', alignItems: 'center', justifyContent: 'center' },
  dotStarted: { border: `2px solid ${v('brand')}` },
  dotDone: { backgroundColor: v('brand'), border: `2px solid ${v('brand')}`, color: v('onBrand') },
  dotKnown: { border: `2px solid ${v('brand')}`, color: v('brandText') },
  dotSkipped: { border: `2px dashed ${v('line')}` },
  says: {
    flex: 'none', border: 0, padding: '6px 8px', borderRadius: '8px', backgroundColor: 'transparent', color: v('text2'), fontFamily: STUDY_FONT,
    fontSize: '12px', fontWeight: 600, cursor: 'pointer',
    ':hover': { color: v('text') },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '-1px' },
  },
  flush: { paddingLeft: 0 },
  // ── quiet states ──
  pad: { padding: '22px' },
  quiet: { fontSize: '14px', lineHeight: '21px', color: v('text2') },
});

/* "pages 42–46", "slide 7": how the document itself counts. */
export function whereLabel(t: CourseTopic): string {
  const p = t.places[0];
  if (!p) return '';
  return p.first === p.last ? `${p.unit} ${p.first}` : `${p.unit}s ${p.first}–${p.last}`;
}

/* What it takes to be through by the exam, in the unit a person plans in. */
export function paceLabel(pace: CoursePace | null): string | null {
  if (!pace) return null;
  // On the day, and the day before, a number of lessons a day helps nobody.
  if (pace.days <= 1) return null;
  const [n, unit] = pace.a_day > 1 ? [Math.ceil(pace.a_day), 'day'] : [Math.ceil(pace.a_day * 7), 'week'];
  return `about ${n} lesson${n === 1 ? '' : 's'} a ${unit} until the exam`;
}

const STATE: Record<CourseTopic['state'], string> = {
  new: 'Not started', writing: 'Being written', started: 'Started', done: 'Finished', failed: 'Couldn’t be written',
  known: 'You know this', skipped: 'Not in your course',
};

const AHEAD = { writing: 'Getting it ready for you', ready: 'Ready to read' };

const isDone = (t: CourseTopic) => t.state === 'done' || t.state === 'known';

function Dot({ state }: { state: CourseTopic['state'] }) {
  const s = useStyles();
  return (
    <span aria-hidden="true" className={mergeClasses(s.dot, (state === 'started' || state === 'writing') && s.dotStarted, state === 'done' && s.dotDone,
      state === 'known' && s.dotKnown, state === 'skipped' && s.dotSkipped)}>
      {isDone({ state } as CourseTopic) && <PnxCheck12 />}
    </span>
  );
}

export function nextAction(t: CourseTopic): string {
  if (t.state === 'started') return 'Carry on';
  if (t.state === 'writing') return 'Watch it being written';
  return t.state === 'failed' ? 'Try this lesson again' : 'Start this lesson';
}

export function StudyCourseMap({ map, courseName, busy = false, onTopic, onMark }: {
  /* Null while it loads. */
  map: CourseMap | null;
  courseName: string;
  busy?: boolean;
  /* Open the topic's lesson, or have it written. */
  onTopic: (topic: CourseTopic) => void;
  onMark: (keys: string[], mark: 'known' | 'skipped' | null) => void;
}) {
  const s = useStyles();
  // Chapters opened or closed by hand; the one with what's next is open anyway.
  const [touched, setTouched] = useState<Record<string, boolean>>({});
  const [extras, setExtras] = useState(false);

  if (map === null) return <section aria-label="Course map" className={mergeClasses(s.card, s.pad)}><CardLinesSkeleton label="Loading the course map…" lines={4} /></section>;
  if (!map.topics.length) {
    if (map.reading) {
      return (
        <section aria-label="Course map" className={mergeClasses(s.card, s.pad)} role="status">
          <h2 className={s.h2}>Laying out your course</h2>
          <p className={s.quiet}>Primnox is reading what {courseName} covers and putting it in order. A textbook takes a minute or so.</p>
        </section>
      );
    }
    if (!map.asks_model) return null;
    return (
      <section aria-label="Course map" className={mergeClasses(s.card, s.pad)}>
        <h2 className={s.h2}>No topics found yet</h2>
        <p className={s.quiet}>This material has no headings to go by, so a model has to read it, and none answered. Primnox asks again when you come back to this page. You can start a lesson on anything meanwhile.</p>
      </section>
    );
  }

  const next = map.topics.find((t) => t.key === map.next) ?? null;
  const main = map.topics.filter((t) => !t.extra);
  const extra = map.topics.filter((t) => t.extra);
  const pct = map.total ? (map.done / map.total) * 100 : 0;

  const chapters = (topics: CourseTopic[]) => {
    const names = [...new Set(topics.map((t) => t.group))];
    return names.map((name) => {
      const mine = topics.filter((t) => t.group === name);
      const inCourse = mine.filter((t) => t.state !== 'skipped');
      const id = `${mine[0].extra ? 'extra' : 'main'}:${name}`;
      const open = touched[id] ?? (names.length === 1 || mine.some((t) => t.key === map.next));
      const untaken = mine.filter((t) => t.state === 'new' || t.state === 'failed');
      const marked = mine.filter((t) => t.state === 'known' || t.state === 'skipped');
      return (
        <div key={id} className={s.chapter}>
          <button type="button" className={s.chapterHead} aria-expanded={open} onClick={() => setTouched((x) => ({ ...x, [id]: !open }))}>
            <span className={mergeClasses(s.chevron, open && s.open)} aria-hidden="true"><PnxChevronRight16 /></span>
            <span className={s.chapterName} title={name}>{name}</span>
            <span className={s.count}>{inCourse.length ? `${inCourse.filter(isDone).length} of ${inCourse.length}` : 'Not in your course'}</span>
          </button>
          {open && (
            <>
              {mine.length > 1 && (untaken.length > 1 || marked.length > 1) && (
                <div className={s.chapterActions}>
                  {untaken.length > 1 ? (
                    <>
                      <button type="button" className={mergeClasses(s.says, s.flush)} onClick={() => onMark(untaken.map((t) => t.key), 'known')}>I know all of this</button>
                      <button type="button" className={s.says} onClick={() => onMark(untaken.map((t) => t.key), 'skipped')}>Not in my course</button>
                    </>
                  ) : (
                    <button type="button" className={mergeClasses(s.says, s.flush)} onClick={() => onMark(marked.map((t) => t.key), null)}>Put these back</button>
                  )}
                </div>
              )}
              <ul className={s.list}>
                {mine.map((t) => (
                  <li key={t.key} className={mergeClasses(s.row, t.key === map.next && s.rowNext)}>
                    <button type="button" className={s.topic} disabled={busy} onClick={() => onTopic(t)}>
                      <Dot state={t.state} />
                      <span className={s.words}>
                        <span className={mergeClasses(s.title, t.state === 'skipped' && s.faded)}>{t.title}</span>
                        <span className={s.sub}>
                          {[t.state === 'new' ? (t.ahead ? AHEAD[t.ahead] : null) : STATE[t.state], t.exam_missed ? 'Missed in your last exam' : null, t.missed ? `${t.missed} to put right` : null, whereLabel(t)].filter(Boolean).join(' · ')}
                        </span>
                      </span>
                    </button>
                    {(t.state === 'new' || t.state === 'failed') && (
                      <>
                        <button type="button" data-says="" className={s.says} aria-label={`I know ${t.title}`} onClick={() => onMark([t.key], 'known')}>I know this</button>
                        <button type="button" data-says="" className={s.says} aria-label={`${t.title} is not in my course`} onClick={() => onMark([t.key], 'skipped')}>Skip</button>
                      </>
                    )}
                    {(t.state === 'known' || t.state === 'skipped') && (
                      <button type="button" data-says="" className={s.says} aria-label={`Put ${t.title} back`} onClick={() => onMark([t.key], null)}>Put back</button>
                    )}
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      );
    });
  };

  return (
    <section aria-label="Course map" className={s.root}>
      <div className={s.head}>
        <h2 className={s.h2}>Course map</h2>
        <span className={s.note}>
          {[`${map.done} of ${map.total} done`, paceLabel(map.pace)].filter(Boolean).join(' · ')}
        </span>
      </div>
      <div className={s.track} role="progressbar" aria-label="Through the course" aria-valuemin={0} aria-valuemax={map.total} aria-valuenow={map.done}>
        <i className={s.fill} style={{ width: `${pct}%` }} />
      </div>

      {next ? (
        <div className={mergeClasses(s.card, s.next)}>
          <div className={s.lbl}>{next.state === 'started' ? 'Carry on with' : 'Up next'}</div>
          <div className={s.nextTitle}>{next.title}</div>
          <div className={s.where}>{next.group} · {whereLabel(next)} of {next.places[0]?.name}{next.state === 'new' && next.ahead ? ` · ${AHEAD[next.ahead]}` : ''}</div>
          <div className={s.actions}>
            <button type="button" className={mergeClasses(s.btn, s.primary)} disabled={busy} onClick={() => onTopic(next)}>{nextAction(next)}</button>
            {(next.state === 'new' || next.state === 'failed') && (
              <button type="button" className={s.btn} onClick={() => onMark([next.key], 'known')}>I know this already</button>
            )}
          </div>
        </div>
      ) : (
        <div className={mergeClasses(s.card, s.next)}>
          <div className={s.nextTitle}>You’ve been through all of it</div>
          <div className={s.where}>Reviews keep it from fading. Practise the course whenever you like.</div>
        </div>
      )}

      <div className={s.card}>{chapters(main)}</div>
      {map.reading > 0 && <div className={s.note} role="status">Still reading {map.reading} document{map.reading === 1 ? '' : 's'}; more topics may join.</div>}

      {extra.length > 0 && (
        <>
          <button type="button" className={mergeClasses(s.says, s.flush)} style={{ alignSelf: 'flex-start', fontSize: 14 }} aria-expanded={extras} onClick={() => setExtras(!extras)}>
            {extras ? 'Hide what only the textbook covers' : `${extra.length} more topics in the textbook`}
          </button>
          {extras && <div className={s.card}>{chapters(extra)}</div>}
        </>
      )}
    </section>
  );
}
