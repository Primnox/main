import { useCallback, useEffect, useMemo, useReducer, useRef, useState } from 'react';
import {
  Body1,
  Button,
  Caption1,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Dropdown,
  Field,
  Input,
  Option,
  Link,
  MessageBar,
  MessageBarActions,
  MessageBarBody,
  Switch,
  Tab,
  TabList,
  Text,
  Textarea,
  Title2,
  Title3,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { Dialog } from '../Dialog';
import { GooSpinner, PnxAdd, PnxCalendar, PnxCheck, PnxChevronLeft, PnxChevronRight, PnxLocation, PnxOpen } from '@primnox/ui';
import { useElementWidth } from '../useWidth';
import { INK } from '../desk/colours';
import { EmptyState } from '../PageChrome';
import { OtherCalendars } from '../OtherCalendars';
import { api, type CalendarEvent, type CalendarLink, type CalendarEventInput, type Repeat, errorText } from '../../lib/crs';
import { CouldntLoad } from '../CouldntLoad';
import { isComposing } from '../../lib/keys';
import { scrollBehavior } from '../../lib/motionPrefs';
import { useDressed } from '../liquid/Painted';
import { DAY_MS, addDays, dateKey, dayFmt, describeWhen, monthDayFmt, parseWhen, shortDayFmt, soon, span, startOfDay, timeFmt, timeKey, weekdayFmt } from '../calendar/dates';
import { weekLabel, weekSays, weekStart } from '../calendar/week';
import { WeekWave } from '../calendar/WeekWave';
import { EventSaid } from '../calendar/EventSaid';
import { dueAsEvents, isTodo, todoId } from '../calendar/due';
import { offerUndo } from '../undo';
import { isLate, dueSaid } from '../todo/due';
import { readSaid } from '../calendar/said';

export { soon };

const MAX_CHIPS = 3;

const useStyles = makeStyles({
  root: { display: 'flex', height: '100%', minHeight: 0 },
  /* Lined up with Library's tab labels and the other Library pages' titles. */
  main: { flex: 1, minWidth: 0, padding: `${tokens.spacingVerticalXXXL} ${tokens.spacingHorizontalXXL} ${tokens.spacingHorizontalXXL} 40px`, overflowY: 'auto' },
  header: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, marginBottom: tokens.spacingVerticalM },
  label: { minWidth: '11ch' },
  spacer: { flex: 1 },
  newOne: { flex: 'none', whiteSpace: 'nowrap' },
  notice: { marginBottom: tokens.spacingVerticalM },
  hint: { color: tokens.colorNeutralForeground3, display: 'block', marginBottom: tokens.spacingVerticalM },
  grid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(7, minmax(0, 1fr))',
    border: '1px solid var(--pnx-edge, rgba(255,255,255,.07))',
    borderRadius: tokens.borderRadiusXLarge,
    overflow: 'hidden',
  },
  dow: {
    padding: tokens.spacingVerticalXS,
    fontSize: tokens.fontSizeBase100,
    fontWeight: tokens.fontWeightSemibold,
    color: tokens.colorNeutralForeground3,
    textAlign: 'center',
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    backgroundColor: tokens.colorNeutralBackground2,
  },
  day: {
    minHeight: '104px',
    containerType: 'inline-size',
    containerName: 'pnx-day',
    padding: tokens.spacingHorizontalXS,
    borderRight: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    display: 'flex',
    flexDirection: 'column',
    gap: '2px',
    minWidth: 0,
    cursor: 'pointer',
    textAlign: 'left',
    backgroundColor: tokens.colorNeutralBackground1,
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
  },
  outside: { backgroundColor: tokens.colorNeutralBackground2, color: tokens.colorNeutralForeground4 },
  selected: { boxShadow: `inset 0 0 0 2px ${tokens.colorBrandStroke1}`, borderRadius: tokens.borderRadiusLarge },
  // The cell is a flex column, which would stretch the today badge across it.
  dayNum: { alignSelf: 'flex-start', fontSize: tokens.fontSizeBase200, color: tokens.colorNeutralForeground3, marginBottom: '2px' },
  today: {
    display: 'inline-grid',
    placeItems: 'center',
    minWidth: '22px',
    height: '22px',
    borderRadius: tokens.borderRadiusCircular,
    backgroundColor: tokens.colorBrandBackground,
    color: tokens.colorNeutralForegroundOnBrand,
    fontWeight: tokens.fontWeightSemibold,
  },
  chip: {
    display: 'block',
    width: '100%',
    minWidth: 0,
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
    // The name, which is what tells one from another: with the time before it, a day 85px wide said
    // "10:30 PM D…" and "11:00 PM Di…" of a dentist and a dinner. The time is beside, and where there is room.
    fontSize: '13px',
    lineHeight: '17px',
    padding: '2px 6px',
    borderRadius: '8px',
    // The colour events have on Home's desk.
    backgroundColor: '#E0A85C',
    color: INK,
    fontWeight: tokens.fontWeightSemibold,
    textAlign: 'left',
    cursor: 'pointer',
    ':hover': { backgroundColor: '#EBBB78' },
  },
  /* The only one that day has the room to be read whole. */
  chipAlone: { whiteSpace: 'normal', overflowWrap: 'anywhere', display: '-webkit-box', WebkitBoxOrient: 'vertical', WebkitLineClamp: 3 },
  chipTime: { display: 'none', '@container pnx-day (min-width: 150px)': { display: 'inline', fontWeight: tokens.fontWeightRegular, marginRight: '6px' } },
  /* Every day of the month says the same: one line, and quieter than what is on that day alone. */
  chipDaily: { backgroundColor: 'color-mix(in srgb, #E0A85C 26%, transparent)', color: tokens.colorNeutralForeground1, ':hover': { backgroundColor: 'color-mix(in srgb, #E0A85C 40%, transparent)' } },
  chipDailyAsk: { backgroundColor: 'color-mix(in srgb, #3FB8AE 26%, transparent)', ':hover': { backgroundColor: 'color-mix(in srgb, #3FB8AE 40%, transparent)' } },
  chipAsk: { backgroundColor: '#3FB8AE', ':hover': { backgroundColor: '#5CCBC1' } },
  chipTodo: { backgroundColor: 'transparent', color: 'inherit', boxShadow: `inset 0 0 0 1.5px ${tokens.colorNeutralForeground3}`, ':hover': { backgroundColor: 'var(--pnx-desk-up)' } },
  chipGoogle: { backgroundColor: '#8E95E1', ':hover': { backgroundColor: '#A5AAEA' } },
  more: { fontSize: '13px', color: tokens.colorNeutralForeground3, paddingLeft: tokens.spacingHorizontalXS },
  side: {
    width: '320px',
    flex: 'none',
    borderLeft: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    padding: tokens.spacingHorizontalL,
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalS,
    overflowY: 'auto',
    backgroundColor: tokens.colorNeutralBackground2,
  },
  /* Stacked: the month above, the selected day under it, one scroll. Side by
     side at phone width the 320px day panel left the month 135px, with the
     title cut to "Dece 202" and the weekday names on top of each other. */
  rootStacked: { flexDirection: 'column', overflowY: 'auto' },
  mainStacked: { flex: 'none', overflowY: 'visible', padding: tokens.spacingHorizontalL },
  // Today and New event go to their own line rather than off the edge.
  headerStacked: { flexWrap: 'wrap', rowGap: tokens.spacingVerticalS },
  // Shorter days, so the selected day's events are a short scroll away.
  dayStacked: { minHeight: '64px' },
  sideStacked: {
    width: 'auto',
    overflowY: 'visible',
    borderLeft: 'none',
    borderTop: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
  },
  /* The week (Poured and Liquid) is as wide as there is, and the day goes under it, side by side in it. */
  mainWeek: { flex: 'none', overflowY: 'visible' },
  sideWeek: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 250px), 1fr))',
    borderTop: 'none',
    backgroundColor: 'transparent',
    padding: `0 ${tokens.spacingHorizontalXXL} ${tokens.spacingHorizontalXXL} 40px`,
    outline: 'none',
    '& > :first-child': { gridColumn: '1 / -1' },
  },
  sideWeekStacked: { padding: `0 ${tokens.spacingHorizontalL} ${tokens.spacingHorizontalL}` },
  nothingWeek: { gridColumn: '1 / -1' },
  sideHead: { display: 'flex', alignItems: 'center', justifyContent: 'space-between' },
  sideDate: { display: 'flex', flexDirection: 'column', minWidth: 0 },
  sideWeekday: { color: tokens.colorNeutralForeground3 },
  item: {
    display: 'flex',
    flexDirection: 'column',
    gap: '4px',
    width: '100%',
    padding: '14px 18px',
    border: 'none',
    borderRadius: '16px',
    backgroundColor: 'var(--pnx-desk)',
    fontFamily: 'inherit',
    textAlign: 'left',
    cursor: 'pointer',
    color: tokens.colorNeutralForeground1,
    ':hover': { backgroundColor: 'var(--pnx-desk-up)' },
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}` },
  },
  /* What comes next today, as a tile off the desk: the one to see without looking for it. */
  itemNext: {
    padding: '18px 20px',
    borderRadius: '24px',
    backgroundColor: '#E0A85C',
    color: INK,
    ':hover': { backgroundColor: '#EBBB78' },
  },
  itemNextOther: { backgroundColor: '#8E95E1', ':hover': { backgroundColor: '#A5AAEA' } },
  itemNextAsk: { backgroundColor: '#3FB8AE', ':hover': { backgroundColor: '#5CCBC1' } },
  itemAsk: { fontSize: '15px', lineHeight: '20px', display: '-webkit-box', WebkitBoxOrient: 'vertical', WebkitLineClamp: 3, overflow: 'hidden', overflowWrap: 'anywhere' },
  itemOver: { opacity: 0.6 },
  itemTodo: { cursor: 'default', backgroundColor: 'transparent', boxShadow: `inset 0 0 0 2px ${tokens.colorNeutralStroke1}` },
  itemLate: { opacity: 1, color: tokens.colorPaletteRedForeground1, fontWeight: tokens.fontWeightSemibold },
  itemDone: { alignSelf: 'flex-start', marginTop: '6px' },
  itemTime: { fontSize: '24px', lineHeight: '28px', fontWeight: tokens.fontWeightBold, letterSpacing: '-0.035em', fontVariantNumeric: 'tabular-nums' },
  itemTimeNext: { fontSize: '40px', lineHeight: '42px' },
  itemName: { fontSize: '17px', lineHeight: '22px', fontWeight: tokens.fontWeightSemibold, overflowWrap: 'anywhere' },
  itemMeta: { fontSize: '14px', lineHeight: '19px', opacity: 0.8 },
  empty: { color: tokens.colorNeutralForeground3 },
  nothing: { display: 'block' },
  byHand: { alignSelf: 'flex-start' },
  form: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM },
  // Under each other where two don't fit: a date and a time beside it ran off a small phone.
  pair: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 142px), 1fr))', gap: tokens.spacingHorizontalM, '& .fui-Input': { minWidth: 0, width: '100%' } },
  readOnly: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS },
  notes: { whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' },
});

const REPEATS: [Repeat | 'never', string][] = [
  ['never', 'Never'], ['daily', 'Every day'], ['weekdays', 'Every weekday'], ['weekly', 'Every week'],
  ['fortnightly', 'Every two weeks'], ['monthly', 'Every month'], ['yearly', 'Every year'],
];
const NONE = -1;
const REMINDERS: [number, string][] = [[0, 'When it starts'], [5, '5 minutes before'], [10, '10 minutes before'], [30, '30 minutes before'], [60, '1 hour before'], [1440, 'The day before'], [NONE, 'No reminder']];
const REMINDERS_ALL_DAY: [number, string][] = [[0, 'That morning'], [1440, 'The morning before'], [10080, 'A week before'], [NONE, 'No reminder']];

/** The choices, with the one an event has among them: a model may have picked 45 minutes. */
export function reminderChoices(allDay: boolean, has: number): [number, string][] {
  const usual = allDay ? REMINDERS_ALL_DAY : REMINDERS;
  if (usual.some(([m]) => m === has)) return usual;
  const said = has % 1440 === 0 ? `${has / 1440} days before` : has % 60 === 0 ? `${has / 60} hours before` : `${has} minutes before`;
  return [...usual.slice(0, -1), [has, said] as [number, string], usual[usual.length - 1]].sort((a, b) => (a[0] === NONE ? 1 : b[0] === NONE ? -1 : a[0] - b[0]));
}

const daily = (e: CalendarEvent) => e.repeat === 'daily' || e.repeat === 'weekdays';

/* The calendar: Primnox's own events, and beside them the person's other calendars: by the link each gives out
 * (OtherCalendars.tsx), or Google's when it is connected.
 *
 * Primnox events are the user's to edit here and the model's to add through
 * the calendar tools — the same store, so something scheduled in a chat is on
 * this grid the next time it loads. Google events are shown read-only with a
 * link back to Google, because Primnox's Google connection cannot write, and
 * an edit field that silently does nothing is worse than no field.
 */
const CALENDAR_SIDE_MIN = 720;

/* The week or the month, as it was left. Only Poured and Liquid have the two. */
const VIEW_KEY = 'primnox.calendarView';
type View = 'week' | 'month';
const readView = (): View => {
  try { return localStorage.getItem(VIEW_KEY) === 'month' ? 'month' : 'week'; } catch { return 'week'; }
};

/** The time, asked for again each minute while `on`: left open over midnight the week went on calling yesterday today. */
function useNow(on: boolean): number {
  const [, again] = useReducer((n: number) => n + 1, 0);
  useEffect(() => {
    if (!on) return undefined;
    let t = 0;
    const wait = () => { t = window.setTimeout(() => { again(); wait(); }, 60_050 - (Date.now() % 60_000)); };
    wait();
    return () => window.clearTimeout(t);
  }, [on]);
  return Date.now();
}

export function CalendarView({ onConnectGoogle, openAt }: { onConnectGoogle?: () => void; /** The day to show, and `n` to show it again. */ openAt?: { start: string; n: number } | null }) {
  const styles = useStyles();
  const rootRef = useRef<HTMLDivElement>(null);
  // Under this the day panel goes below the month instead of beside it.
  const stacked = useElementWidth(rootRef) < CALENDAR_SIDE_MIN;
  const way = useDressed();
  const [view, setView] = useState<View>(readView);
  const inWeek = !!way && view === 'week';
  const now = useNow(inWeek);
  const today = startOfDay(new Date(now));
  const [cursor, setCursor] = useState(() => new Date(today.getFullYear(), today.getMonth(), 1));
  const [selected, setSelected] = useState<Date>(today);
  useEffect(() => {
    if (!openAt) return;
    const day = startOfDay(parseWhen(openAt.start));
    setCursor(new Date(day.getFullYear(), day.getMonth(), 1));
    setSelected(day);
  }, [openAt]);
  const [events, setEvents] = useState<CalendarEvent[] | null>(null);
  const [google, setGoogle] = useState<{ connected: boolean; error?: string } | null>(null);
  const [links, setLinks] = useState<CalendarLink[]>([]);
  const [adding, setAdding] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  /** The first of the 42 days `events` is about: until a week is among them, what is on it isn't known. */
  const [have, setHave] = useState<Date | null>(null);
  const [editing, setEditing] = useState<{ event: CalendarEvent | null; day: Date } | null>(null);

  /* Six rows from the Sunday on or before the 1st: every month fits, and the
     grid doesn't jump in height as the arrows move. */
  const gridStart = useMemo(() => addDays(cursor, -cursor.getDay()), [cursor]);
  const days = useMemo(() => Array.from({ length: 42 }, (_, i) => addDays(gridStart, i)), [gridStart]);

  /* An answer about days since left for others is let go: a slow one put December's events under January. */
  const wanted = useRef(gridStart);
  wanted.current = gridStart;
  const load = useCallback(async () => {
    try {
      const d = await api.calendarEvents(gridStart, addDays(gridStart, 42));
      if (wanted.current.getTime() !== gridStart.getTime()) return;
      setEvents(d.events ?? []);
      setHave(gridStart);
      setGoogle(d.google ?? null);
      setLinks(d.links ?? []);
      setLoadError(null);
    } catch (e) {
      if (wanted.current.getTime() !== gridStart.getTime()) return;
      setEvents((prev) => prev ?? []);
      setLoadError(errorText(e));
    }
  }, [gridStart]);

  useEffect(() => {
    load();
  }, [load]);

  /* What is due on the to-do list stands on its day too. It is asked for apart: a calendar without it is still one. */
  const [due, setDue] = useState<CalendarEvent[]>([]);
  useEffect(() => {
    let live = true;
    const look = () => void api.todos().then((t) => live && setDue(dueAsEvents(t.open)), () => undefined);
    look();
    window.addEventListener('focus', look);
    window.addEventListener('pnx:todos', look);
    return () => {
      live = false;
      window.removeEventListener('focus', look);
      window.removeEventListener('pnx:todos', look);
    };
  }, []);
  const did = async (e: CalendarEvent) => {
    setDue((was) => was.filter((x) => x.id !== e.id));
    try {
      await api.changeTodo(todoId(e), { state: 'done' });
      offerUndo(`Done: ${e.title}`, async () => {
        await api.changeTodo(todoId(e), { state: 'open' });
        window.dispatchEvent(new Event('pnx:todos'));
      });
    } catch (err) {
      setLoadError(errorText(err));
    }
    window.dispatchEvent(new Event('pnx:todos'));
  };

  const byDay = useMemo(() => {
    const map = new Map<string, CalendarEvent[]>();
    for (const e of [...(events ?? []), ...due]) {
      const [s, end] = span(e);
      for (let d = startOfDay(new Date(s)); d.getTime() < end; d = addDays(d, 1)) {
        const key = dateKey(d);
        map.set(key, [...(map.get(key) ?? []), e]);
      }
    }
    // All-day first, then by start time.
    for (const list of map.values()) {
      list.sort((a, b) => Number(b.all_day) - Number(a.all_day) || span(a)[0] - span(b)[0]);
    }
    return map;
  }, [events, due]);

  const label = new Intl.DateTimeFormat(undefined, { month: 'long', year: 'numeric' }).format(cursor);
  const dow = useMemo(() => {
    const fmt = new Intl.DateTimeFormat(undefined, { weekday: 'short' });
    return Array.from({ length: 7 }, (_, i) => fmt.format(new Date(2023, 0, 1 + i)));   // 2023-01-01 was a Sunday
  }, []);
  const move = (delta: number) => setCursor((c) => new Date(c.getFullYear(), c.getMonth() + delta, 1));
  const goToday = () => {
    setCursor(new Date(today.getFullYear(), today.getMonth(), 1));
    setSelected(today);
  };

  /* The week shown is the one the picked day is in, and the month goes along, since that is what is loaded. */
  const pick = (day: Date) => {
    setSelected(day);
    setCursor((c) => (c.getFullYear() === day.getFullYear() && c.getMonth() === day.getMonth() ? c : new Date(day.getFullYear(), day.getMonth(), 1)));
  };
  const from = weekStart(selected);
  const week = Array.from({ length: 7 }, (_, i) => { const date = addDays(from, i); return { date, events: byDay.get(dateKey(date)) ?? [] }; });
  const known = !!have && have <= from && addDays(from, 7) <= addDays(have, 42);
  const whole = !google?.error && !links.some((l) => l.error);
  const said = known ? weekSays(week, now, whole) : { head: 'Your week', rest: loadError ? 'It couldn’t be loaded.' : '' };
  /* This day of the week before or after, or today when that is the week today is in. */
  const moveWeek = (delta: number) => {
    const to = addDays(selected, delta * 7);
    pick(dateKey(weekStart(to)) === dateKey(weekStart(today)) ? today : to);
  };
  const show = (next: View) => {
    // Months away from the day that was picked: the week is one of the month being looked at.
    if (next === 'week' && (selected < gridStart || selected >= addDays(gridStart, 42))) pick(today.getMonth() === cursor.getMonth() && today.getFullYear() === cursor.getFullYear() ? today : cursor);
    if (next === 'month') pick(selected);
    setView(next);
    try { localStorage.setItem(VIEW_KEY, next); } catch { /* until the window closes */ }
  };
  /* Left open on today, it goes on being today after midnight. */
  const todayKey = dateKey(today);
  const wasToday = useRef(todayKey);
  useEffect(() => {
    const was = wasToday.current;
    wasToday.current = todayKey;
    if (inWeek && was !== todayKey && dateKey(selected) === was) pick(startOfDay(new Date()));
  }, [todayKey]); // eslint-disable-line react-hooks/exhaustive-deps -- only when the day turns
  const sideRef = useRef<HTMLElement>(null);
  const selectedEvents = byDay.get(dateKey(selected)) ?? [];
  /** Today's next thing with a time, or the one going on. */
  const upNext = dateKey(selected) === dateKey(today) ? selectedEvents.find((e) => !e.all_day && !isTodo(e) && span(e)[1] > now) : undefined;

  return (
    <div ref={rootRef} className={mergeClasses(styles.root, (stacked || inWeek) && styles.rootStacked)}>
      <div className={mergeClasses(styles.main, inWeek && styles.mainWeek, stacked && styles.mainStacked)}>
        <div className={mergeClasses(styles.header, stacked && styles.headerStacked)}>
          <Tooltip content={inWeek ? 'Previous week' : 'Previous month'} relationship="label">
            <Button appearance="subtle" icon={<PnxChevronLeft />} onClick={() => (inWeek ? moveWeek(-1) : move(-1))} />
          </Tooltip>
          <Tooltip content={inWeek ? 'Next week' : 'Next month'} relationship="label">
            <Button appearance="subtle" icon={<PnxChevronRight />} onClick={() => (inWeek ? moveWeek(1) : move(1))} />
          </Tooltip>
          <Title2 className={styles.label} aria-live={inWeek ? 'polite' : undefined}>{inWeek ? weekLabel(from) : label}</Title2>
          {(events === null || (inWeek && !known && !loadError)) && <GooSpinner size="tiny" />}
          <div className={styles.spacer} />
          {way && (
            <TabList size="small" className="pnx-week-switch" aria-label="Show the calendar by" selectedValue={view} onTabSelect={(_, d) => show(d.value as View)}>
              <Tab value="week">Week</Tab>
              <Tab value="month">Month</Tab>
            </TabList>
          )}
          <Button appearance="outline" onClick={goToday}>
            Today
          </Button>
          <Button className={mergeClasses('pnx-jelly pnx-drop', styles.newOne)} appearance="primary" icon={<PnxAdd />} onClick={() => setEditing({ event: null, day: selected })}>
            New event
          </Button>
        </div>

        {loadError && (
          <CouldntLoad what="your calendar" error={loadError} retry={() => void load()} className={styles.notice} />
        )}
        {google?.error && (
          <MessageBar intent="warning" layout="multiline" className={styles.notice}>
            <MessageBarBody>Google Calendar couldn't be read, so only Primnox events are shown. {google.error}</MessageBarBody>
          </MessageBar>
        )}
        {links.some((l) => l.error) && (
          <MessageBar intent="warning" layout="multiline" className={styles.notice}>
            <MessageBarBody>{links.filter((l) => l.error).map((l) => `${l.name} may be out of date. ${l.error}`).join(' ')}</MessageBarBody>
          </MessageBar>
        )}
        {google && (
          <Caption1 className={styles.hint}>
            {links.length === 0 && !google.connected ? 'Use Google, Outlook or Apple? ' : `Also showing ${[...(google.connected ? ['Google'] : []), ...links.map((l) => l.name)].join(', ')}. `}
            <Link onClick={() => setAdding(true)}>{links.length === 0 && !google.connected ? 'Show that calendar here' : 'Your other calendars'}</Link>
          </Caption1>
        )}
        {adding && <OtherCalendars links={links} onChanged={() => void load()} onClose={() => setAdding(false)} onConnectGoogle={google?.connected ? undefined : onConnectGoogle} />}

        {inWeek && way ? (
          <WeekWave
            week={week}
            way={way}
            known={known}
            said={said}
            today={todayKey}
            selected={dateKey(selected)}
            now={now}
            onDay={pick}
            onNew={(day) => setEditing({ event: null, day })}
            onEvent={(event, day) => {
              pick(day);
              // Below, with a way to tick it: there is nothing to open.
              if (!isTodo(event)) setEditing({ event, day });
            }}
            onMore={(day) => {
              pick(day);
              sideRef.current?.focus({ preventScroll: true });
              sideRef.current?.scrollIntoView({ block: 'start', behavior: scrollBehavior() });
            }}
          />
        ) : (
        <div className={styles.grid}>
          {dow.map((d) => (
            <div key={d} className={styles.dow}>
              {d}
            </div>
          ))}
          {days.map((day) => {
            const key = dateKey(day);
            const list = byDay.get(key) ?? [];
            const inMonth = day.getMonth() === cursor.getMonth();
            return (
              <div
                key={key}
                role="button"
                tabIndex={0}
                aria-label={`${dayFmt.format(day)}, ${list.length} ${list.length === 1 ? 'event' : 'events'}`}
                className={mergeClasses(styles.day, stacked && styles.dayStacked, !inMonth && styles.outside, key === dateKey(selected) && styles.selected)}
                onClick={() => setSelected(day)}
                onDoubleClick={() => setEditing({ event: null, day })}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') setSelected(day);
                }}
              >
                <Text className={mergeClasses(styles.dayNum, key === dateKey(today) && styles.today)}>{day.getDate()}</Text>
                {list.slice(0, MAX_CHIPS).map((e) => (
                  <button
                    key={e.id}
                    type="button"
                    className={mergeClasses(styles.chip, list.length === 1 && !stacked && !daily(e) && styles.chipAlone, isTodo(e) ? styles.chipTodo : e.source !== 'local' && styles.chipGoogle, !!e.ask && styles.chipAsk, daily(e) && styles.chipDaily, daily(e) && !!e.ask && styles.chipDailyAsk)}
                    title={isTodo(e) ? `To do: ${e.title}` : `${e.title} · ${describeWhen(e)}`}
                    onClick={(ev) => {
                      ev.stopPropagation();
                      setSelected(day);
                      if (!isTodo(e)) setEditing({ event: e, day });
                    }}
                  >
                    {!e.all_day && <span className={styles.chipTime}>{timeFmt.format(parseWhen(e.start))}</span>}
                    {e.title}
                  </button>
                ))}
                {list.length > MAX_CHIPS && <span className={styles.more}>+{list.length - MAX_CHIPS} more</span>}
              </div>
            );
          })}
        </div>
        )}
      </div>

      <aside ref={sideRef} tabIndex={inWeek ? -1 : undefined} className={mergeClasses('pnx-stagger', styles.side, (stacked || inWeek) && styles.sideStacked, inWeek && styles.sideWeek, inWeek && stacked && styles.sideWeekStacked)} aria-label="Selected day">
        <div className={styles.sideHead}>
          {/* Weekday above the date: "Saturday, December 5" in one title
              wrapped in the side panel and left the 5 alone on a line. */}
          <div className={styles.sideDate}>
            <Caption1 className={styles.sideWeekday}>{weekdayFmt.format(selected)}</Caption1>
            <Title3>{monthDayFmt.format(selected)}</Title3>
          </div>
          <Tooltip content="Add an event on this day" relationship="label">
            <Button appearance="subtle" icon={<PnxAdd />} onClick={() => setEditing({ event: null, day: selected })} />
          </Tooltip>
        </div>
        {selectedEvents.length === 0 && !loadError && (!inWeek || known) && (
          <div className={mergeClasses(styles.nothing, inWeek && styles.nothingWeek)}>
            <EmptyState scene="calendar" compact title="Nothing scheduled." action={<Button onClick={() => setEditing({ event: null, day: selected })}>Add an event</Button>} />
          </div>
        )}
        {selectedEvents.map((e) => {
          if (isTodo(e)) {
            const by = { due: parseWhen(e.start).getTime(), all_day: e.all_day };
            return (
              <div key={e.id} className={mergeClasses(styles.item, styles.itemTodo)}>
                {!e.all_day && <span className={styles.itemTime}>{timeFmt.format(by.due)}</span>}
                <span className={styles.itemName}>{e.title}</span>
                <span className={mergeClasses(styles.itemMeta, isLate(by, now) && styles.itemLate)}>{isLate(by, now) ? dueSaid(by, now) : 'To do'}</span>
                <Button className={styles.itemDone} icon={<PnxCheck />} aria-label={`Done: ${e.title}`} onClick={() => void did(e)}>Done</Button>
              </div>
            );
          }
          const next = e === upNext;
          const [start, end] = span(e);
          return (
            <button
              key={e.id}
              type="button"
              className={mergeClasses(styles.item, next && styles.itemNext, next && e.source !== 'local' && styles.itemNextOther, next && !!e.ask && styles.itemNextAsk, end <= now && styles.itemOver)}
              onClick={() => setEditing({ event: e, day: selected })}
            >
              <span className={mergeClasses(styles.itemTime, next && styles.itemTimeNext)}>{e.all_day ? 'All day' : timeFmt.format(parseWhen(e.start))}</span>
              <span className={styles.itemName}>{e.title}</span>
              {e.ask && <span className={styles.itemAsk}>Primnox does this: “{e.ask}”</span>}
              <span className={styles.itemMeta}>
                {[
                  end <= now ? 'Done' : next ? soon(start, now) : '',
                  end <= now && !e.all_day ? '' : e.all_day ? (dateKey(parseWhen(e.start)) === dateKey(parseWhen(e.end)) ? '' : describeWhen(e)) : e.ask ? '' : `Until ${timeFmt.format(parseWhen(e.end))}`,
                  e.source === 'google' ? `Google, ${e.calendar}` : e.source === 'link' ? e.calendar : '',
                  e.repeat ? REPEATS.find(([r]) => r === e.repeat)?.[1] : '',
                ].filter(Boolean).join(' · ')}
              </span>
              {e.location && (
                <span className={styles.itemMeta}>
                  <PnxLocation fontSize={14} /> {e.location}
                </span>
              )}
            </button>
          );
        })}
      </aside>

      {editing && (
        <EventDialog
          event={editing.event}
          day={editing.day}
          onClose={() => setEditing(null)}
          onSaved={async () => {
            setEditing(null);
            await load();
          }}
        />
      )}
    </div>
  );
}

function EventDialog({
  event,
  day,
  onClose,
  onSaved,
}: {
  event: CalendarEvent | null;
  day: Date;
  onClose: () => void;
  onSaved: () => void;
}) {
  const styles = useStyles();
  const initialStart = event ? parseWhen(event.start) : new Date(day.getFullYear(), day.getMonth(), day.getDate(), 9, 0);
  const initialEnd = event ? parseWhen(event.end) : new Date(initialStart.getTime() + 3_600_000);
  const [title, setTitle] = useState(event?.title ?? '');
  const [allDay, setAllDay] = useState(event?.all_day ?? false);
  const [startDate, setStartDate] = useState(dateKey(initialStart));
  const [startTime, setStartTime] = useState(timeKey(initialStart));
  const [endDate, setEndDate] = useState(dateKey(initialEnd));
  const [endTime, setEndTime] = useState(timeKey(initialEnd));
  const [location, setLocation] = useState(event?.location ?? '');
  const [notes, setNotes] = useState(event?.notes ?? '');
  const [repeat, setRepeat] = useState<Repeat | 'never'>(event?.repeat ?? 'never');
  const [until, setUntil] = useState(event?.repeat_until ?? '');
  const [ask, setAsk] = useState(event?.ask ?? '');
  const [remind, setRemind] = useState<number>(event ? event.remind_minutes ?? NONE : 10);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  /* One day of an event that repeats: is it this one, or all of them? Asked when it is saved or deleted, not before. */
  const series = !!event?.repeat && event.id.includes('@');
  const [which, setWhich] = useState<'save' | 'delete' | null>(null);
  /* Closing with edits not saved asks first, so a stray Esc or a click outside
     does not throw away a half-written event. */
  const fields = JSON.stringify([title, allDay, startDate, startTime, endDate, endTime, location, notes, repeat, until, remind, ask]);
  const initialFields = useRef(fields);
  const [discarding, setDiscarding] = useState(false);
  /* A new one is one line, read as it is typed (calendar/said.ts), and every box is filled in from it. A box that was
     changed by hand is the person's: what is typed after leaves it alone. */
  const [said, setSaid] = useState('');
  const [byHand, setByHand] = useState(!!event);
  const mine = useRef(new Set<'title' | 'when' | 'repeat' | 'remind' | 'location' | 'ask'>());
  const hand = (what: 'title' | 'when' | 'repeat' | 'remind' | 'location' | 'ask') => void mine.current.add(what);
  const say = (text: string) => {
    setSaid(text);
    const it = readSaid(text, new Date());
    const free = (what: 'title' | 'when' | 'repeat' | 'remind' | 'location' | 'ask') => !mine.current.has(what);
    // No time was said, so none is made up: it is on that day.
    const whole = it.from === null;
    if (free('title')) setTitle(it.title);
    if (free('when')) {
      const on = it.day ?? day;
      const clock = (m: number) => `${String(Math.floor(m / 60) % 24).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`;
      setAllDay(whole);
      setStartDate(dateKey(on));
      if (whole) setEndDate(dateKey(it.lastDay ?? on));
      else {
        const [from, to] = [it.from!, it.to ?? it.from! + 60];
        setStartTime(clock(from));
        setEndTime(clock(to));
        // Past midnight, it ends the day after.
        setEndDate(dateKey(it.lastDay ?? addDays(on, to >= 1440 || to <= from ? 1 : 0)));
      }
    }
    if (free('repeat')) { setRepeat(it.repeat ?? 'never'); setUntil(it.until ? dateKey(it.until) : ''); }
    if (free('remind')) setRemind(it.remind ?? (whole ? 0 : 10));
    if (free('location')) setLocation(it.location);
    if (free('ask')) setAsk(it.ask);
  };
  const requestClose = () => (fields !== initialFields.current && !busy ? setDiscarding(true) : onClose());

  if (event && event.source !== 'local') {
    const google = event.source === 'google';
    return (
      <Dialog open onOpenChange={(_, d) => !d.open && onClose()}>
        <DialogSurface>
          <DialogBody>
            <DialogTitle>{event.title}</DialogTitle>
            <DialogContent className={styles.readOnly}>
              <Body1>{describeWhen(event)}{event.all_day ? '' : ` · ${shortDayFmt.format(parseWhen(event.start))}`}</Body1>
              <Caption1 className={styles.itemMeta}>
                <PnxCalendar fontSize={14} /> {google ? `Google Calendar · ${event.calendar}` : event.calendar}
              </Caption1>
              {event.location && (
                <Caption1 className={styles.itemMeta}>
                  <PnxLocation fontSize={14} /> {event.location}
                </Caption1>
              )}
              {event.notes && <Body1 className={styles.notes}>{event.notes}</Body1>}
              <Caption1 className={styles.empty}>{google ? 'Primnox can read Google Calendar but not change it.' : 'Primnox only reads this calendar. Change the event where you keep it.'}</Caption1>
            </DialogContent>
            <DialogActions>
              {event.url && (
                <Link href={event.url} target="_blank" rel="noreferrer">
                  <PnxOpen fontSize={14} /> {google ? 'Open in Google Calendar' : 'Open its page'}
                </Link>
              )}
              <Button appearance="primary" onClick={onClose}>
                Close
              </Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
    );
  }

  /* ISO date-times compare as text. An event cannot end before it starts, so
     that is refused here, not left for the save to fail on. */
  const endsBeforeStart = allDay ? endDate < startDate : `${endDate}T${endTime}` < `${startDate}T${startTime}`;

  const repeatChanged = repeat !== (event?.repeat ?? 'never') || until !== (event?.repeat_until ?? '');
  const save = async (all?: boolean) => {
    if (endsBeforeStart) return;
    // How it repeats is the same for all of them, so there is nothing to ask.
    if (series && all === undefined && !repeatChanged) {
      if (fields === initialFields.current) return onClose();
      setConfirmDelete(false);
      setWhich('save');
      return;
    }
    setBusy(true);
    setError(null);
    const input: CalendarEventInput = {
      title,
      all_day: allDay,
      start: allDay ? startDate : `${startDate}T${startTime}`,
      end: allDay ? endDate : `${endDate}T${endTime}`,
      location,
      notes,
      // Something Primnox does says when it is ready; a reminder of it as well would be two pop-ups for one thing.
      remind_minutes: ask.trim() ? NONE : remind,
      ask: ask.trim(),
      repeat,
      repeat_until: repeat === 'never' ? '' : until,
      all: all || repeatChanged,
    };
    try {
      if (event) await api.updateEvent(event.id, input);
      else await api.createEvent(input);
      onSaved();
    } catch (e) {
      setError(errorText(e));
      setBusy(false);
    }
  };

  const remove = async (all?: boolean) => {
    if (!event) return;
    if (series && all === undefined) {
      setWhich('delete');
      return;
    }
    setBusy(true);
    try {
      await api.deleteEvent(event.id, all);
      onSaved();
    } catch (e) {
      setError(errorText(e));
      setBusy(false);
    }
  };

  /* Moving the start date carries the end with it, so a one-hour event stays
     one hour instead of quietly becoming three days long. */
  const changeStartDate = (value: string) => {
    if (!value) return;
    hand('when');
    const shift = parseWhen(value).getTime() - parseWhen(startDate).getTime();
    setStartDate(value);
    setEndDate((end) => dateKey(new Date(parseWhen(end).getTime() + Math.round(shift / DAY_MS) * DAY_MS)));
  };

  return (
    <Dialog open onOpenChange={(_, d) => !d.open && requestClose()}>
      <DialogSurface>
        <DialogBody>
          <DialogTitle>{event ? 'Edit event' : 'New event'}</DialogTitle>
          <DialogContent>
            <form
              className={styles.form}
              onSubmit={(e) => {
                e.preventDefault();
                if (title.trim() && !busy && !endsBeforeStart) void save();
              }}
              onKeyDown={(e) => {
                // A form with date and time fields never submits on Enter by
                // itself, so Enter in any single-line field saves explicitly.
                if (e.key === 'Enter' && !isComposing(e) && (e.target as HTMLElement).tagName === 'INPUT') {
                  e.preventDefault();
                  if (title.trim() && !busy && !endsBeforeStart) void save();
                }
              }}
            >
              {!event && (
                <EventSaid
                  text={said}
                  onText={say}
                  title={title}
                  when={(() => {
                    const e = { start: allDay ? startDate : `${startDate}T${startTime}`, end: allDay ? endDate : `${endDate}T${endTime}`, all_day: allDay } as CalendarEvent;
                    // Several days name themselves in describeWhen().
                    return startDate !== endDate && allDay ? describeWhen(e) : `${dayFmt.format(parseWhen(startDate))}, ${allDay ? 'all day' : ask.trim() ? timeFmt.format(parseWhen(e.start)) : describeWhen(e)}`;
                  })()}
                  location={location}
                  ask={!!ask.trim()}
                  small={byHand}
                  chips={[
                    ask.trim() ? `Primnox: ${ask.trim()}` : '',
                    repeat === 'never' ? '' : `${REPEATS.find(([r]) => r === repeat)?.[1]}${until ? ` until ${monthDayFmt.format(parseWhen(until))}` : ''}`,
                    ask.trim() || remind === NONE ? '' : `Reminder: ${reminderChoices(allDay, remind).find(([m]) => m === remind)?.[1].toLowerCase()}`,
                  ].filter(Boolean)}
                />
              )}
              {!event && (
                <Button appearance="subtle" className={styles.byHand} aria-expanded={byHand} onClick={() => setByHand((v) => !v)}>
                  {byHand ? 'Hide the details' : 'Change the details'}
                </Button>
              )}
              {byHand && (<>
              <Field label="Title" required>
                <Input value={title} onChange={(_, d) => { hand('title'); setTitle(d.value); }} autoFocus={!!event} />
              </Field>
              <Switch
                checked={allDay}
                onChange={(_, d) => {
                  hand('when');
                  setAllDay(d.checked);
                  // Ten minutes before a day means nothing, nor "that morning" before a call at three.
                  if (remind !== NONE) setRemind(d.checked ? 0 : 10);
                }}
                label="All day"
              />
              <div className={styles.pair}>
                <Field label={allDay ? 'First day' : 'Starts'}>
                  <Input type="date" value={startDate} onChange={(_, d) => changeStartDate(d.value)} />
                </Field>
                {!allDay && (
                  <Field label="at">
                    <Input type="time" value={startTime} onChange={(_, d) => { hand('when'); setStartTime(d.value); }} />
                  </Field>
                )}
                <Field
                  label={allDay ? 'Last day' : 'Ends'}
                  validationState={endsBeforeStart ? 'error' : 'none'}
                  validationMessage={endsBeforeStart ? 'This is before the start.' : undefined}
                >
                  <Input type="date" min={startDate} value={endDate} onChange={(_, d) => { hand('when'); setEndDate(d.value); }} />
                </Field>
                {!allDay && (
                  <Field label="at">
                    <Input type="time" value={endTime} onChange={(_, d) => { hand('when'); setEndTime(d.value); }} />
                  </Field>
                )}
              </div>
              <div className={styles.pair}>
                {!ask.trim() && <Field label="Remind me">
                  <Dropdown
                    value={reminderChoices(allDay, remind).find(([m]) => m === remind)?.[1]}
                    selectedOptions={[String(remind)]}
                    onOptionSelect={(_, d) => { if (d.optionValue === undefined) return; hand('remind'); setRemind(Number(d.optionValue)); }}
                  >
                    {reminderChoices(allDay, remind).map(([m, said]) => <Option key={m} value={String(m)}>{said}</Option>)}
                  </Dropdown>
                </Field>}
                <Field label="Repeats">
                  <Dropdown
                    value={REPEATS.find(([r]) => r === repeat)?.[1]}
                    selectedOptions={[repeat]}
                    onOptionSelect={(_, d) => { if (!d.optionValue) return; hand('repeat'); setRepeat(d.optionValue as Repeat | 'never'); }}
                  >
                    {REPEATS.map(([r, said]) => <Option key={r} value={r}>{said}</Option>)}
                  </Dropdown>
                </Field>
                {repeat !== 'never' && (
                  <Field label="Until" hint="Leave empty to repeat forever.">
                    <Input type="date" min={startDate} value={until} onChange={(_, d) => { hand('repeat'); setUntil(d.value); }} />
                  </Field>
                )}
              </div>
              <Field label="Have Primnox do something then" hint={ask.trim() ? 'It runs in a chat while Primnox is open, and uses your model each time.' : undefined}>
                <Textarea value={ask} onChange={(_, d) => { hand('ask'); setAsk(d.value); }} resize="vertical" rows={2} placeholder="What is in the news this morning? Five lines." />
              </Field>
              <Field label="Location">
                <Input value={location} onChange={(_, d) => { hand('location'); setLocation(d.value); }} />
              </Field>
              <Field label="Notes">
                <Textarea value={notes} onChange={(_, d) => setNotes(d.value)} resize="vertical" />
              </Field>
              </>)}
              {error && (
                <MessageBar intent="error">
                  <MessageBarBody>{error}</MessageBarBody>
                </MessageBar>
              )}
              {which && (
                <MessageBar intent="warning" role="alert" layout="multiline">
                  <MessageBarBody>
                    {which === 'save' ? 'This event repeats. Change only this one, or all of them?' : 'This event repeats. Delete only this one, or all of them?'}
                  </MessageBarBody>
                  <MessageBarActions>
                    <Button size="small" disabled={busy} onClick={() => void (which === 'save' ? save(false) : remove(false))}>Only this one</Button>
                    <Button size="small" disabled={busy} onClick={() => void (which === 'save' ? save(true) : remove(true))}>All of them</Button>
                  </MessageBarActions>
                </MessageBar>
              )}
              {discarding && (
                <MessageBar intent="warning" role="alert">
                  <MessageBarBody>Discard your changes to this event?</MessageBarBody>
                  <MessageBarActions>
                    <Button size="small" onClick={() => setDiscarding(false)}>Keep editing</Button>
                    <Button size="small" appearance="primary" onClick={onClose}>Discard</Button>
                  </MessageBarActions>
                </MessageBar>
              )}
            </form>
          </DialogContent>
          <DialogActions fluid>
            {event &&
              (confirmDelete ? (
                <Button appearance="primary" disabled={busy} onClick={() => void remove()}>
                  Confirm delete
                </Button>
              ) : (
                <Button appearance="subtle" disabled={busy} onClick={() => (series ? void remove() : setConfirmDelete(true))}>
                  Delete
                </Button>
              ))}
            <div className={styles.spacer} />
            <Button appearance="secondary" onClick={requestClose}>
              Cancel
            </Button>
            <Button appearance="primary" disabled={!title.trim() || busy || endsBeforeStart} onClick={() => void save()}>
              {busy ? 'Saving…' : 'Save'}
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
