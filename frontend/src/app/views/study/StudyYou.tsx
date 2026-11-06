import { useEffect, useMemo, useState } from 'react';
import { Spinner, makeStyles, mergeClasses } from '@fluentui/react-components';
import { STUDY_FONT, STUDY_MONO, studyVar as v } from '@primnox/ui';
import type { ConceptState, StudyYou as YouData } from '../../../lib/crs';
import { STATE_LABEL, groupLabel } from './StudyAtlas';
import {
  PART_LABEL,
  accuracyTrend,
  byPartOfDay,
  minutesStudied,
  sessions,
  streak,
  typicalSessionMinutes,
  weeklyAccuracy,
} from './habits';

/* You: the design board's "You" screen. What the learner has shown they know,
 * one square per concept from graded answers only; how they study, worked
 * out from when they did; and what Primnox's memory holds about their
 * studying, read-only. Where there isn't enough to say something, it says
 * so instead of guessing. */

const DISPLAY = "'Segoe UI Variable Display', 'Segoe UI', Geist, sans-serif";

const useStyles = makeStyles({
  root: {
    flex: 1, minWidth: 0, minHeight: 0, height: '100%', display: 'flex', flexDirection: 'column',
    backgroundColor: v('page'), color: v('text'), fontFamily: STUDY_FONT, lineHeight: 'normal',
    borderTopLeftRadius: '16px', overflow: 'hidden',
  },
  header: {
    height: '64px', flex: 'none', display: 'flex', alignItems: 'center', columnGap: '16px', padding: '0 28px',
    borderBottom: `1px solid ${v('headRule')}`, boxSizing: 'border-box',
  },
  kicker: { fontSize: '12px', color: v('text3') },
  title: { fontSize: '16px', fontWeight: 600 },
  chip: {
    display: 'inline-flex', alignItems: 'center', columnGap: '6px', height: '24px', padding: '0 10px', borderRadius: '12px',
    fontSize: '12px', whiteSpace: 'nowrap', backgroundColor: v('chip'), color: v('text2'),
  },
  main: {
    flex: 1, minHeight: 0, overflowY: 'auto', display: 'flex', flexWrap: 'wrap', gap: '24px', padding: '32px 40px',
    backgroundColor: v('canvas'), alignContent: 'flex-start', boxSizing: 'border-box',
  },
  card: { backgroundColor: v('homeCard'), border: `1px solid ${v('homeBorder')}`, borderRadius: '16px', padding: '26px 28px', boxSizing: 'border-box' },
  known: { flex: '999 1 640px', minWidth: 0 },
  learn: { flex: '1 1 400px', maxWidth: '480px', minWidth: 0 },
  headRow: { display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', columnGap: '16px', rowGap: '12px', flexWrap: 'wrap' },
  h2: { margin: 0, font: `600 22px/28px ${DISPLAY}` },
  sub: { marginTop: '4px', fontSize: '13px', lineHeight: '19px', color: v('text3') },
  legend: { display: 'flex', columnGap: '12px', rowGap: '6px', flexWrap: 'wrap', fontSize: '12px', color: v('text2') },
  key: { display: 'flex', columnGap: '6px', alignItems: 'center' },
  keySq: { width: '12px', height: '12px', borderRadius: '3px', boxSizing: 'border-box' },
  rows: { marginTop: '22px', display: 'flex', flexDirection: 'column', rowGap: '14px' },
  course: { marginTop: '8px', fontSize: '11px', letterSpacing: '.08em', textTransform: 'uppercase', color: v('text3'), fontWeight: 600 },
  row: { display: 'grid', gridTemplateColumns: '150px minmax(0, 1fr) 56px', columnGap: '14px', alignItems: 'center', fontSize: '13px' },
  rowLabel: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  cells: { display: 'flex', gap: '5px', flexWrap: 'wrap' },
  c: { width: '26px', height: '26px', borderRadius: '6px', boxSizing: 'border-box' },
  count: { textAlign: 'right', font: `500 12px ${STUDY_MONO}`, color: v('text2') },
  tiles: { marginTop: '26px', display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: '12px' },
  tile: { padding: '14px 16px', borderRadius: '12px', backgroundColor: v('raised') },
  tileBig: { font: `600 26px/30px ${DISPLAY}`, fontVariantNumeric: 'tabular-nums' },
  tileSub: { marginTop: '2px', fontSize: '12px', color: v('text3') },
  empty: { marginTop: '22px', fontSize: '14px', lineHeight: '21px', color: v('text2') },
  lbl: { marginTop: '22px', fontSize: '11px', letterSpacing: '.08em', textTransform: 'uppercase', color: v('text3'), fontWeight: 600 },
  mem: {
    display: 'grid', gridTemplateColumns: '14px minmax(0, 1fr)', columnGap: '14px', alignItems: 'start', padding: '14px 0',
    borderBottom: `1px solid ${v('rule')}`, ':last-child': { borderBottom: 0 },
  },
  memDot: { width: '10px', height: '10px', borderRadius: '50%', marginTop: '5px', boxSizing: 'border-box' },
  memText: { fontSize: '14px', fontWeight: 600, overflowWrap: 'anywhere' },
  memSub: { marginTop: '3px', fontSize: '12px', lineHeight: '17px', color: v('text3') },
  memOld: { opacity: 0.62 },
  strike: { textDecoration: 'line-through' },
  bars: { marginTop: '8px', height: '28px', display: 'flex', alignItems: 'flex-end', columnGap: '4px' },
  bar: { flex: 1, maxWidth: '22px', borderRadius: '3px', backgroundColor: v('barRest'), minHeight: '2px' },
  barNow: { backgroundColor: v('brand') },
  barNone: { backgroundColor: v('track') },
  foot: { marginTop: '16px', padding: '12px 14px', borderRadius: '12px', backgroundColor: v('well'), fontSize: '12px', lineHeight: '18px', color: v('text3') },
  center: { display: 'grid', placeItems: 'center', flex: 1, minHeight: '240px' },
});

const CELL: Record<ConceptState, { backgroundColor: string; border?: string }> = {
  mastered: { backgroundColor: v('brand') },
  learning: { backgroundColor: v('learnFill'), border: `2px solid ${v('brand')}` },
  shaky: { backgroundColor: v('amberSoft'), border: `2px solid ${v('amber')}` },
  gap: { backgroundColor: v('alertSoft'), border: `2px solid ${v('alert')}` },
  not_started: { backgroundColor: v('chip') },
};
const ORDER: ConceptState[] = ['mastered', 'learning', 'shaky', 'gap', 'not_started'];
const KEY_LABEL: Record<ConceptState, string> = { ...STATE_LABEL, gap: 'Gap', not_started: 'Not yet' };

const dayFmt = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' });
const weekdayFmt = new Intl.DateTimeFormat(undefined, { weekday: 'long' });

function hours(minutes: number): string {
  if (minutes < 60) return `${minutes} min`;
  const h = minutes / 60;
  return `${h < 10 ? h.toFixed(1).replace(/\.0$/, '') : Math.round(h)} h`;
}

function provenance(p: string, at: number): string {
  const when = dayFmt.format(new Date(at));
  if (p === 'explicit') return `You said so · ${when}`;
  if (p === 'imported') return `Imported · ${when}`;
  return `Picked up in a chat · ${when}`;
}

type Habit = { title: string; sub: string; tone: 'brand' | 'amber' | 'thin'; bars?: { pct: number | null; now: boolean }[] };

/* The four things the board's "How you learn" says, each from timestamps,
   each saying so plainly when there isn't enough yet. */
export function habitsOf(data: YouData, now = Date.now()): Habit[] {
  const out: Habit[] = [];
  const firsts = data.answers.filter((a) => a.first);

  const weeks = weeklyAccuracy(data.answers, now);
  const trend = accuracyTrend(weeks);
  const bars = weeks.map((w, i) => ({ pct: w.total ? Math.round((w.right / w.total) * 100) : null, now: i === weeks.length - 1 }));
  if (trend) {
    const change = trend.before === null ? '' : trend.now > trend.before ? `, up from ${trend.before}%` : trend.now < trend.before ? `, down from ${trend.before}%` : ', the same as before';
    out.push({
      title: `${trend.now}% right first time this week${change}`,
      sub: `${trend.answers} first answers this week · bars are the last 8 weeks`,
      tone: trend.before !== null && trend.now < trend.before ? 'amber' : 'brand', bars,
    });
  } else {
    out.push({
      title: 'Not enough answers yet to see a trend',
      sub: `${firsts.length} first answer${firsts.length === 1 ? '' : 's'} so far; it needs 3 in a week`,
      tone: 'thin', bars: firsts.length ? bars : undefined,
    });
  }

  const parts = byPartOfDay(data.answers);
  if (parts.length >= 2) {
    const [best, ...rest] = parts;
    const worst = rest[rest.length - 1];
    out.push({
      title: `You answer best ${PART_LABEL[best.part]}`,
      sub: `${best.pct}% right first time ${PART_LABEL[best.part]}, ${worst.pct}% ${PART_LABEL[worst.part]} · ${best.total + rest.reduce((n, p) => n + p.total, 0)} answers`,
      tone: 'brand',
    });
  } else {
    out.push({
      title: 'No best time of day yet',
      sub: parts.length === 1
        ? `So far you've mostly answered ${PART_LABEL[parts[0].part]}; it needs 4 answers in another part of the day`
        : 'It needs at least 4 first answers in two parts of the day',
      tone: 'thin',
    });
  }

  const st = streak(data.activity, now);
  if (st.current > 1) {
    const since = new Date(now);
    since.setDate(since.getDate() - (st.current - 1));
    out.push({ title: `${st.current}-day streak`, sub: `Studied every day since ${weekdayFmt.format(since)} · longest run ${st.longest} days`, tone: 'brand' });
  } else if (st.lastDay !== null) {
    const ago = Math.round((new Date(now).setHours(0, 0, 0, 0) - st.lastDay) / 86400000);
    out.push({
      title: ago === 0 ? 'Studied today' : ago === 1 ? 'Last studied yesterday' : `Last studied ${ago} days ago`,
      sub: `Longest run of days in a row: ${st.longest}`,
      tone: ago > 2 ? 'amber' : 'brand',
    });
  } else {
    out.push({ title: 'No study days yet', sub: 'Days you start a lesson or answer a question count', tone: 'thin' });
  }

  const typical = typicalSessionMinutes(sessions(data.activity));
  out.push(typical
    ? { title: `Sessions usually last ${typical.minutes} min`, sub: `Middle of ${typical.counted} sessions · 30 minutes away starts a new one`, tone: 'brand' }
    : { title: 'Too few sessions to say how long you study', sub: 'It needs 3 sessions with more than one thing done', tone: 'thin' });
  return out;
}

export function StudyYou({ load }: { load: () => Promise<YouData> }) {
  const s = useStyles();
  const [data, setData] = useState<YouData | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    load().then((d) => { if (live) setData(d); }).catch((e) => { if (live) setError(e instanceof Error ? e.message : 'Couldn’t load this.'); });
    return () => { live = false; };
  }, [load]);

  const habits = useMemo(() => (data ? habitsOf(data) : []), [data]);
  const mastered = data?.courses.reduce((n, c) => n + c.mastered, 0) ?? 0;
  const total = data?.courses.reduce((n, c) => n + c.total, 0) ?? 0;
  const answered = data?.answers.length ?? 0;
  const spent = data ? minutesStudied(sessions(data.activity)) : 0;
  const withConcepts = (data?.courses ?? []).filter((c) => c.total > 0);
  const many = withConcepts.length > 1;

  const header = (
    <header className={s.header}>
      <div>
        <div className={s.kicker}>Study</div>
        <div className={s.title}>You</div>
      </div>
      <div style={{ flex: 1 }} />
      <span className={s.chip}>Nothing sent to any server</span>
    </header>
  );

  if (!data) {
    return (
      <div className={s.root} data-study-you="">
        {header}
        <div className={s.main}>
          <div className={s.center}>{error ? <div role="alert" className={s.empty}>{error}</div> : <Spinner size="small" label="Loading…" />}</div>
        </div>
      </div>
    );
  }

  return (
    <div className={s.root} data-study-you="">
      {header}
      <main className={s.main}>
        <section className={mergeClasses(s.card, s.known)} aria-label="Mastery by chapter">
          <div className={s.headRow}>
            <div>
              <h2 className={s.h2}>What you&apos;ve shown you know</h2>
              <div className={s.sub}>One square per concept, from graded answers only. Reading and watching don&apos;t count.</div>
            </div>
            <div className={s.legend}>
              {ORDER.map((st) => (
                <span key={st} className={s.key}><i className={s.keySq} style={CELL[st]} />{KEY_LABEL[st]}</span>
              ))}
            </div>
          </div>
          {withConcepts.length ? (
            <div className={s.rows}>
              {withConcepts.map((course) => (
                <div key={course.id ?? 'none'} style={{ display: 'contents' }}>
                  {many && <div className={s.course}>{[course.code, course.name].filter(Boolean).join(' · ')}</div>}
                  {course.chapters.map((ch, i) => {
                    const got = ch.concepts.filter((x) => x.state === 'mastered').length;
                    const label = groupLabel(ch);
                    return (
                      <div key={`${course.id}:${i}`} className={s.row}>
                        <span className={s.rowLabel} title={label}>{label}</span>
                        <div className={s.cells} role="list" aria-label={`${label}: ${got} of ${ch.concepts.length} mastered`}>
                          {ch.concepts.map((x) => (
                            <i key={x.key} role="listitem" className={s.c} style={CELL[x.state]} title={`${x.name} · ${STATE_LABEL[x.state]}`}
                              aria-label={`${x.name}, ${STATE_LABEL[x.state].toLowerCase()}`} />
                          ))}
                        </div>
                        <span className={s.count}>{got}/{ch.concepts.length}</span>
                      </div>
                    );
                  })}
                </div>
              ))}
            </div>
          ) : (
            <div className={s.empty}>
              Nothing to show yet. Start a lesson and answer its predictions, and the concepts it teaches fill in here.
            </div>
          )}
          <div className={s.tiles}>
            <div className={s.tile}><div className={s.tileBig}>{mastered} / {total}</div><div className={s.tileSub}>concepts mastered</div></div>
            <div className={s.tile}><div className={s.tileBig}>{answered}</div><div className={s.tileSub}>questions answered</div></div>
            <div className={s.tile}>
              <div className={s.tileBig} style={{ color: v('text3') }}>{hours(spent)}</div>
              <div className={s.tileSub}>time spent · for reference only</div>
            </div>
          </div>
        </section>

        <section className={mergeClasses(s.card, s.learn)} aria-label="How you learn">
          <h2 className={s.h2}>How you learn</h2>
          <div className={s.sub}>Worked out from when you studied and how your first answers went. Where there isn&apos;t enough yet, it says so.</div>
          <div style={{ marginTop: 12 }}>
            {habits.map((h) => (
              <div key={h.title} className={s.mem}>
                <i className={s.memDot} aria-hidden="true"
                  style={h.tone === 'thin' ? { border: `1.5px solid ${v('text3')}` } : { backgroundColor: h.tone === 'amber' ? v('amber') : v('brand') }} />
                <div>
                  <div className={s.memText} style={h.tone === 'thin' ? { color: v('text2') } : undefined}>{h.title}</div>
                  <div className={s.memSub}>{h.sub}</div>
                  {h.bars && (
                    <div className={s.bars} aria-hidden="true">
                      {h.bars.map((b, i) => (
                        <i key={i} className={mergeClasses(s.bar, b.now && s.barNow, b.pct === null && s.barNone)}
                          style={{ height: b.pct === null ? 2 : Math.max(3, Math.round((b.pct / 100) * 28)) }} />
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>

          <div className={s.lbl} id="study-you-memories">What Primnox remembers</div>
          <div role="list" aria-labelledby="study-you-memories">
            {data.memories.length ? data.memories.map((m) => (
              <div key={m.id} role="listitem" className={mergeClasses(s.mem, m.replaced_by && s.memOld)}>
                <i className={s.memDot} aria-hidden="true"
                  style={m.replaced_by ? { border: `1.5px solid ${v('text3')}` } : { backgroundColor: v('brand') }} />
                <div>
                  <div className={mergeClasses(s.memText, m.replaced_by && s.strike)}>{m.text}</div>
                  <div className={s.memSub} style={m.replaced_by ? { color: v('text2') } : undefined}>
                    {m.replaced_by
                      ? `Replaced ${dayFmt.format(new Date(m.replaced_by.at))} by “${m.replaced_by.text}”`
                      : provenance(m.provenance, m.created_at)}
                  </div>
                </div>
              </div>
            )) : (
              <div className={s.memSub} style={{ marginTop: 10, fontSize: 13, lineHeight: '19px' }}>
                Nothing about your studying yet. Tell Primnox in a chat, like “I learn faster from examples”, and it shows here.
              </div>
            )}
          </div>
          <div className={s.foot}>
            These are the memories from your chats that mention studying. When a newer one contradicts an older one, Primnox
            replaces the old one and keeps it here crossed out. Edit or forget them in Memory.
          </div>
        </section>
      </main>
    </div>
  );
}
