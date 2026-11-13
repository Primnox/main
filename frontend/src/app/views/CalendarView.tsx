import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Body1,
  Button,
  Caption1,
  Checkbox,
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Field,
  Input,
  Link,
  Select,
  MessageBar,
  MessageBarBody,
  Spinner,
  Switch,
  Text,
  Textarea,
  Title2,
  Title3,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import {
  AddRegular,
  CalendarLtrRegular,
  ChevronLeftRegular,
  ChevronRightRegular,
  LocationRegular,
  OpenRegular,
} from '@fluentui/react-icons';
import { api, type CalendarEvent, type CalendarEventInput, type Todo } from '../../lib/crs';
import { LinkedItems } from '../LinkedItems';

/* "Remind me" choices for an event, in minutes before it starts. */
const REMIND_OPTIONS: [string, string][] = [
  ['', 'No reminder'], ['0', 'When it starts'], ['5', '5 minutes before'], ['10', '10 minutes before'],
  ['15', '15 minutes before'], ['30', '30 minutes before'], ['60', '1 hour before'], ['1440', '1 day before'],
];

const MAX_CHIPS = 3;
const DAY_MS = 86_400_000;

const useStyles = makeStyles({
  root: { display: 'flex', height: '100%', minHeight: 0 },
  main: { flex: 1, minWidth: 0, padding: tokens.spacingHorizontalXXL, overflowY: 'auto' },
  header: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, marginBottom: tokens.spacingVerticalM },
  label: { minWidth: '11ch' },
  spacer: { flex: 1 },
  notice: { marginBottom: tokens.spacingVerticalM },
  hint: { color: tokens.colorNeutralForeground3, display: 'block', marginBottom: tokens.spacingVerticalM },
  grid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(7, minmax(0, 1fr))',
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    borderRadius: tokens.borderRadiusMedium,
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
  selected: { boxShadow: `inset 0 0 0 2px ${tokens.colorBrandStroke1}` },
  dropTarget: { backgroundColor: tokens.colorBrandBackground2 },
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
    fontSize: tokens.fontSizeBase100,
    lineHeight: tokens.lineHeightBase200,
    padding: `1px ${tokens.spacingHorizontalXS}`,
    borderRadius: tokens.borderRadiusSmall,
    borderLeft: `3px solid ${tokens.colorBrandStroke1}`,
    backgroundColor: tokens.colorBrandBackground2,
    color: tokens.colorNeutralForeground1,
    textAlign: 'left',
    cursor: 'pointer',
    ':hover': { backgroundColor: tokens.colorBrandBackground2Hover },
  },
  chipGoogle: { backgroundColor: tokens.colorNeutralBackground3, ':hover': { backgroundColor: tokens.colorNeutralBackground3Hover } },
  more: { fontSize: tokens.fontSizeBase100, color: tokens.colorNeutralForeground3, paddingLeft: tokens.spacingHorizontalXS },
  /* A task is not a block of time: no fill, just its title after a box. */
  taskChip: {
    display: 'block',
    width: '100%',
    minWidth: 0,
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
    fontSize: tokens.fontSizeBase100,
    lineHeight: tokens.lineHeightBase200,
    padding: `1px ${tokens.spacingHorizontalXS}`,
    color: tokens.colorNeutralForeground2,
    cursor: 'grab',
  },
  sideSection: { marginTop: tokens.spacingVerticalM, color: tokens.colorNeutralForeground3, fontWeight: tokens.fontWeightSemibold },
  taskItem: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXS },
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
  sideHead: { display: 'flex', alignItems: 'center', justifyContent: 'space-between' },
  item: {
    display: 'flex',
    flexDirection: 'column',
    gap: '2px',
    width: '100%',
    padding: tokens.spacingHorizontalS,
    borderRadius: tokens.borderRadiusMedium,
    borderLeft: `3px solid ${tokens.colorBrandStroke1}`,
    backgroundColor: tokens.colorNeutralBackground1,
    textAlign: 'left',
    cursor: 'pointer',
    color: tokens.colorNeutralForeground1,
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
  },
  itemMeta: { color: tokens.colorNeutralForeground3, display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXXS },
  empty: { color: tokens.colorNeutralForeground3 },
  form: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM },
  pair: { display: 'grid', gridTemplateColumns: '1fr 1fr', gap: tokens.spacingHorizontalM },
  readOnly: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS },
  notes: { whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' },
});

/* ── dates ─────────────────────────────────────────────────────────────── */
const pad = (n: number) => String(n).padStart(2, '0');
const dateKey = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const timeKey = (d: Date) => `${pad(d.getHours())}:${pad(d.getMinutes())}`;
const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
const addDays = (d: Date, n: number) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);

/** A date-only string is a local calendar day, not UTC midnight. */
function parseWhen(value: string): Date {
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) {
    const [y, m, d] = value.split('-').map(Number);
    return new Date(y, m - 1, d);
  }
  return new Date(value);
}

/** [start, end) in real time — an all-day event runs to the midnight after its last day. */
function span(e: CalendarEvent): [number, number] {
  const start = parseWhen(e.start).getTime();
  const end = e.all_day ? addDays(parseWhen(e.end), 1).getTime() : parseWhen(e.end).getTime();
  return [start, Math.max(end, start + 1)];
}

const timeFmt = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' });
const dayFmt = new Intl.DateTimeFormat(undefined, { weekday: 'long', day: 'numeric', month: 'long' });
const shortDayFmt = new Intl.DateTimeFormat(undefined, { weekday: 'short', day: 'numeric', month: 'short' });

function describeWhen(e: CalendarEvent): string {
  const start = parseWhen(e.start);
  const end = parseWhen(e.end);
  if (e.all_day) {
    return dateKey(start) === dateKey(end) ? 'All day' : `${shortDayFmt.format(start)} – ${shortDayFmt.format(end)}`;
  }
  return dateKey(start) === dateKey(end)
    ? `${timeFmt.format(start)} – ${timeFmt.format(end)}`
    : `${shortDayFmt.format(start)} ${timeFmt.format(start)} – ${shortDayFmt.format(end)} ${timeFmt.format(end)}`;
}

/** An event moved by whole days, keeping its times and length. Dragged from
 *  any day of a multi-day event, the whole event moves by the same amount. */
export function shiftEvent(e: CalendarEvent, days: number): { start: string; end: string; all_day: boolean } {
  if (e.all_day) {
    return { start: dateKey(addDays(parseWhen(e.start), days)), end: dateKey(addDays(parseWhen(e.end), days)), all_day: true };
  }
  const move = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + days, d.getHours(), d.getMinutes());
  const start = move(parseWhen(e.start));
  const end = move(parseWhen(e.end));
  return { start: `${dateKey(start)}T${timeKey(start)}`, end: `${dateKey(end)}T${timeKey(end)}`, all_day: false };
}

/** A task's due date moved to `day`, keeping its time if it has one. */
export function dueOn(t: Todo, day: Date): string {
  return t.due_all_day || !t.due ? dateKey(day) : `${dateKey(day)}T${timeKey(parseWhen(t.due))}`;
}

const daysBetween = (from: Date, to: Date) => Math.round((startOfDay(to).getTime() - startOfDay(from).getTime()) / DAY_MS);

/* The calendar: Primnox's own events, and Google Calendar's beside them when
 * Google is connected.
 *
 * Primnox events are the user's to edit here and the model's to add through
 * the calendar tools — the same store, so something scheduled in a chat is on
 * this grid the next time it loads. Google events are shown read-only with a
 * link back to Google, because Primnox's Google connection cannot write, and
 * an edit field that silently does nothing is worse than no field.
 */
export function CalendarView({ onConnectGoogle, focus }: {
  onConnectGoogle?: () => void;
  /** Opened from a link: show this date (an event's start). */
  focus?: { date: string; n: number } | null;
}) {
  const styles = useStyles();
  const today = startOfDay(new Date());
  const [cursor, setCursor] = useState(() => new Date(today.getFullYear(), today.getMonth(), 1));
  const [selected, setSelected] = useState<Date>(today);
  const [events, setEvents] = useState<CalendarEvent[] | null>(null);
  const [google, setGoogle] = useState<{ connected: boolean; error?: string } | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [editing, setEditing] = useState<{ event: CalendarEvent | null; day: Date } | null>(null);
  const [dueTasks, setDueTasks] = useState<Todo[]>([]);
  const [dropDay, setDropDay] = useState<string | null>(null);
  useEffect(() => {
    if (!focus?.date) return;
    const day = startOfDay(parseWhen(focus.date));
    setCursor(new Date(day.getFullYear(), day.getMonth(), 1));
    setSelected(day);
  }, [focus]);
  const [moveError, setMoveError] = useState<string | null>(null);

  /* Six rows from the Sunday on or before the 1st: every month fits, and the
     grid doesn't jump in height as the arrows move. */
  const gridStart = useMemo(() => addDays(cursor, -cursor.getDay()), [cursor]);
  const days = useMemo(() => Array.from({ length: 42 }, (_, i) => addDays(gridStart, i)), [gridStart]);

  const load = useCallback(async () => {
    try {
      const d = await api.calendarEvents(gridStart, addDays(gridStart, 42));
      setEvents(d.events ?? []);
      setGoogle(d.google ?? null);
      setLoadError(null);
    } catch (e) {
      setEvents((prev) => prev ?? []);
      setLoadError(e instanceof Error ? e.message : String(e));
    }
    /* Separately: tasks failing to load must not take the events with them. */
    try {
      setDueTasks((await api.todosDue(gridStart, addDays(gridStart, 42))).tasks ?? []);
    } catch {
      setDueTasks([]);
    }
  }, [gridStart]);

  useEffect(() => {
    load();
  }, [load]);

  const byDay = useMemo(() => {
    const map = new Map<string, CalendarEvent[]>();
    for (const e of events ?? []) {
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
  }, [events]);

  const tasksByDay = useMemo(() => {
    const map = new Map<string, Todo[]>();
    for (const t of dueTasks) {
      if (!t.due) continue;
      const key = dateKey(parseWhen(t.due));
      map.set(key, [...(map.get(key) ?? []), t]);
    }
    return map;
  }, [dueTasks]);
  /* Drag data: "event|<id>|<day it was dragged from>" or "task|<id>". */
  const drop = async (data: string, day: Date) => {
    const [kind, id, from] = data.split('|');
    try {
      setMoveError(null);
      if (kind === 'event') {
        const e = (events ?? []).find((x) => x.id === id);
        const delta = from ? daysBetween(parseWhen(from), day) : 0;
        if (!e || e.source !== 'local' || delta === 0) return;
        await api.updateEvent(e.id, shiftEvent(e, delta));
      } else if (kind === 'task') {
        const t = dueTasks.find((x) => x.id === id);
        if (!t || (t.due && dateKey(parseWhen(t.due)) === dateKey(day))) return;
        await api.updateTodo(t.id, { due: dueOn(t, day) });
      } else {
        return;
      }
    } catch (err) {
      setMoveError(err instanceof Error ? err.message : String(err));
    }
    await load();
  };

  const finishTask = async (t: Todo) => {
    try {
      await api.updateTodo(t.id, { done: true });
    } catch {
      /* the reload below shows it still open */
    }
    await load();
  };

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
  const selectedEvents = byDay.get(dateKey(selected)) ?? [];
  const selectedTasks = tasksByDay.get(dateKey(selected)) ?? [];

  return (
    <div className={styles.root}>
      <div className={styles.main}>
        <div className={styles.header}>
          <Tooltip content="Previous month" relationship="label">
            <Button appearance="subtle" icon={<ChevronLeftRegular />} onClick={() => move(-1)} />
          </Tooltip>
          <Tooltip content="Next month" relationship="label">
            <Button appearance="subtle" icon={<ChevronRightRegular />} onClick={() => move(1)} />
          </Tooltip>
          <Title2 className={styles.label}>{label}</Title2>
          {events === null && <Spinner size="tiny" />}
          <div className={styles.spacer} />
          <Button appearance="outline" onClick={goToday}>
            Today
          </Button>
          <Button appearance="primary" icon={<AddRegular />} onClick={() => setEditing({ event: null, day: selected })}>
            New event
          </Button>
        </div>

        {loadError && (
          <MessageBar intent="error" className={styles.notice}>
            <MessageBarBody>Couldn't load the calendar: {loadError}</MessageBarBody>
          </MessageBar>
        )}
        {moveError && (
          <MessageBar intent="error" className={styles.notice}>
            <MessageBarBody>Couldn't move it: {moveError}</MessageBarBody>
          </MessageBar>
        )}
        {google?.error && (
          <MessageBar intent="warning" layout="multiline" className={styles.notice}>
            <MessageBarBody>Google Calendar couldn't be read, so only Primnox events are shown. {google.error}</MessageBarBody>
          </MessageBar>
        )}
        {google && !google.connected && (
          <Caption1 className={styles.hint}>
            Showing Primnox's calendar. Events you or Primnox add in a chat appear here.{' '}
            {onConnectGoogle && <Link onClick={onConnectGoogle}>Connect Google Calendar</Link>}
          </Caption1>
        )}

        <div className={styles.grid}>
          {dow.map((d) => (
            <div key={d} className={styles.dow}>
              {d}
            </div>
          ))}
          {days.map((day) => {
            const key = dateKey(day);
            const list = byDay.get(key) ?? [];
            const due = tasksByDay.get(key) ?? [];
            const taskRoom = Math.max(0, MAX_CHIPS - list.length);
            const hidden = Math.max(0, list.length - MAX_CHIPS) + Math.max(0, due.length - taskRoom);
            const inMonth = day.getMonth() === cursor.getMonth();
            return (
              <div
                key={key}
                role="button"
                tabIndex={0}
                aria-label={`${dayFmt.format(day)}, ${list.length} ${list.length === 1 ? 'event' : 'events'}`
                  + (due.length ? `, ${due.length} ${due.length === 1 ? 'task' : 'tasks'} due` : '')}
                className={mergeClasses(
                  styles.day,
                  !inMonth && styles.outside,
                  key === dateKey(selected) && styles.selected,
                  dropDay === key && styles.dropTarget,
                )}
                onDragOver={(ev) => {
                  ev.preventDefault();
                  setDropDay(key);
                }}
                onDragLeave={() => setDropDay((d) => (d === key ? null : d))}
                onDrop={(ev) => {
                  ev.preventDefault();
                  setDropDay(null);
                  drop(ev.dataTransfer.getData('text/plain'), day);
                }}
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
                    className={mergeClasses(styles.chip, e.source === 'google' && styles.chipGoogle)}
                    style={e.source === 'google' && e.color ? { borderLeftColor: e.color } : undefined}
                    title={`${e.title} · ${describeWhen(e)}${e.source === 'local' ? ' · drag to another day to move it' : ''}`}
                    draggable={e.source === 'local'}
                    onDragStart={(ev) => ev.dataTransfer.setData('text/plain', `event|${e.id}|${key}`)}
                    onClick={(ev) => {
                      ev.stopPropagation();
                      setSelected(day);
                      setEditing({ event: e, day });
                    }}
                  >
                    {e.all_day ? '' : `${timeFmt.format(parseWhen(e.start))} `}
                    {e.title}
                  </button>
                ))}
                {due.slice(0, taskRoom).map((t) => (
                  <span
                    key={t.id}
                    className={styles.taskChip}
                    title={`Task due: ${t.title} · drag to another day to move it`}
                    draggable
                    onDragStart={(ev) => ev.dataTransfer.setData('text/plain', `task|${t.id}`)}
                  >
                    ☐ {t.due_all_day ? '' : `${timeFmt.format(parseWhen(t.due!))} `}
                    {t.title}
                  </span>
                ))}
                {hidden > 0 && <span className={styles.more}>+{hidden} more</span>}
              </div>
            );
          })}
        </div>
      </div>

      <aside className={styles.side} aria-label="Selected day">
        <div className={styles.sideHead}>
          <Title3>{dayFmt.format(selected)}</Title3>
          <Tooltip content="Add an event on this day" relationship="label">
            <Button appearance="subtle" icon={<AddRegular />} onClick={() => setEditing({ event: null, day: selected })} />
          </Tooltip>
        </div>
        {selectedEvents.length === 0 && selectedTasks.length === 0 && <Body1 className={styles.empty}>Nothing scheduled.</Body1>}
        {selectedEvents.map((e) => (
          <button
            key={e.id}
            type="button"
            className={styles.item}
            style={e.source === 'google' && e.color ? { borderLeftColor: e.color } : undefined}
            onClick={() => setEditing({ event: e, day: selected })}
          >
            <Text weight="semibold">{e.title}</Text>
            <Caption1 className={styles.itemMeta}>
              {describeWhen(e)} · {e.source === 'google' ? `Google · ${e.calendar}` : 'Primnox'}
            </Caption1>
            {e.location && (
              <Caption1 className={styles.itemMeta}>
                <LocationRegular fontSize={12} /> {e.location}
              </Caption1>
            )}
          </button>
        ))}
        {selectedTasks.length > 0 && (
          <>
            <Caption1 className={styles.sideSection}>Tasks due</Caption1>
            {selectedTasks.map((t) => (
              <div key={t.id} className={styles.taskItem}>
                <Checkbox aria-label={`Mark ${t.title} done`} checked={false} onChange={() => finishTask(t)} />
                <Text>{t.title}</Text>
                {!t.due_all_day && t.due && <Caption1 className={styles.itemMeta}>{timeFmt.format(parseWhen(t.due))}</Caption1>}
              </div>
            ))}
          </>
        )}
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
  const [remind, setRemind] = useState(event?.remind_minutes_before != null ? String(event.remind_minutes_before) : '');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);

  if (event?.source === 'google') {
    return (
      <Dialog open onOpenChange={(_, d) => !d.open && onClose()}>
        <DialogSurface>
          <DialogBody>
            <DialogTitle>{event.title}</DialogTitle>
            <DialogContent className={styles.readOnly}>
              <Body1>{describeWhen(event)}{event.all_day ? '' : ` · ${shortDayFmt.format(parseWhen(event.start))}`}</Body1>
              <Caption1 className={styles.itemMeta}>
                <CalendarLtrRegular fontSize={14} /> Google Calendar · {event.calendar}
              </Caption1>
              {event.location && (
                <Caption1 className={styles.itemMeta}>
                  <LocationRegular fontSize={14} /> {event.location}
                </Caption1>
              )}
              {event.notes && <Body1 className={styles.notes}>{event.notes}</Body1>}
              <Caption1 className={styles.empty}>Primnox can read Google Calendar but not change it.</Caption1>
            </DialogContent>
            <DialogActions>
              {event.url && (
                <Link href={event.url} target="_blank" rel="noreferrer">
                  <OpenRegular fontSize={14} /> Open in Google Calendar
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

  const save = async () => {
    setBusy(true);
    setError(null);
    const input: CalendarEventInput = {
      title,
      all_day: allDay,
      start: allDay ? startDate : `${startDate}T${startTime}`,
      end: allDay ? endDate : `${endDate}T${endTime}`,
      location,
      notes,
      // Sent on an edit even when cleared: null removes the reminder.
      ...(event || remind ? { remind_minutes_before: remind === '' ? null : Number(remind) } : {}),
    };
    try {
      if (event) await api.updateEvent(event.id, input);
      else await api.createEvent(input);
      onSaved();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setBusy(false);
    }
  };

  const remove = async () => {
    if (!event) return;
    setBusy(true);
    try {
      await api.deleteEvent(event.id);
      onSaved();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setBusy(false);
    }
  };

  /* Moving the start date carries the end with it, so a one-hour event stays
     one hour instead of quietly becoming three days long. */
  const changeStartDate = (value: string) => {
    if (!value) return;
    const shift = parseWhen(value).getTime() - parseWhen(startDate).getTime();
    setStartDate(value);
    setEndDate((end) => dateKey(new Date(parseWhen(end).getTime() + Math.round(shift / DAY_MS) * DAY_MS)));
  };

  return (
    <Dialog open onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface>
        <DialogBody>
          <DialogTitle>{event ? 'Edit event' : 'New event'}</DialogTitle>
          <DialogContent>
            <form
              className={styles.form}
              onSubmit={(e) => {
                e.preventDefault();
                if (title.trim() && !busy) save();
              }}
              onKeyDown={(e) => {
                // A form with date and time fields never submits on Enter by
                // itself, so Enter in any single-line field saves explicitly.
                if (e.key === 'Enter' && (e.target as HTMLElement).tagName === 'INPUT') {
                  e.preventDefault();
                  if (title.trim() && !busy) save();
                }
              }}
            >
              <Field label="Title" required>
                <Input value={title} onChange={(_, d) => setTitle(d.value)} autoFocus />
              </Field>
              <Switch checked={allDay} onChange={(_, d) => setAllDay(d.checked)} label="All day" />
              <div className={styles.pair}>
                <Field label={allDay ? 'First day' : 'Starts'}>
                  <Input type="date" value={startDate} onChange={(_, d) => changeStartDate(d.value)} />
                </Field>
                {!allDay && (
                  <Field label="at">
                    <Input type="time" value={startTime} onChange={(_, d) => setStartTime(d.value)} />
                  </Field>
                )}
                <Field label={allDay ? 'Last day' : 'Ends'}>
                  <Input type="date" value={endDate} onChange={(_, d) => setEndDate(d.value)} />
                </Field>
                {!allDay && (
                  <Field label="at">
                    <Input type="time" value={endTime} onChange={(_, d) => setEndTime(d.value)} />
                  </Field>
                )}
              </div>
              <Field label="Location">
                <Input value={location} onChange={(_, d) => setLocation(d.value)} />
              </Field>
              <Field label="Notes">
                <Textarea value={notes} onChange={(_, d) => setNotes(d.value)} resize="vertical" />
              </Field>
              <Field label="Remind me">
                <Select value={remind} onChange={(_, d) => setRemind(d.value)}>
                  {REMIND_OPTIONS.map(([v, label]) => (
                    <option key={v} value={v}>{label}</option>
                  ))}
                </Select>
              </Field>
              {/* Its own reminder is the "Remind me" field above, not a chip. */}
              {event && event.source === 'local' && <LinkedItems id={event.id} only={['linked', 'made_in']} />}
              {error && (
                <MessageBar intent="error">
                  <MessageBarBody>{error}</MessageBarBody>
                </MessageBar>
              )}
            </form>
          </DialogContent>
          <DialogActions fluid>
            {event &&
              (confirmDelete ? (
                <Button appearance="primary" disabled={busy} onClick={remove}>
                  Confirm delete
                </Button>
              ) : (
                <Button appearance="subtle" disabled={busy} onClick={() => setConfirmDelete(true)}>
                  Delete
                </Button>
              ))}
            <div className={styles.spacer} />
            <Button appearance="secondary" onClick={onClose}>
              Cancel
            </Button>
            <Button appearance="primary" disabled={!title.trim() || busy} onClick={save}>
              {busy ? 'Saving…' : 'Save'}
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
