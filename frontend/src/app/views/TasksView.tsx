import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Badge,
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
  MessageBar,
  MessageBarBody,
  Select,
  Spinner,
  Tab,
  TabList,
  Text,
  Textarea,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { AddRegular, ClockAlarmRegular, DeleteRegular, DismissRegular } from '@fluentui/react-icons';
import { api, type Reminder, type Todo, type TodoView } from '../../lib/crs';
import { onReminderFired } from '../data/reminderEvents';
import { LinkedItems } from '../LinkedItems';
import { MicButton, useVoiceInput } from '../VoiceInput';
import { AnimatePresence, motion } from 'motion/react';
import { GLIDE, listItem, swap } from '../motionKit';
import { usePageFrame } from '../PageFrame';

const REFRESH_MS = 60_000;

const useStyles = makeStyles({
  spacer: { flex: 1 },
  notice: { marginBottom: tokens.spacingVerticalM },
  hint: { color: tokens.colorNeutralForeground3, display: 'block', marginBottom: tokens.spacingVerticalM },
  tabs: { marginBottom: tokens.spacingVerticalS },
  lists: { display: 'flex', flexWrap: 'wrap', gap: tokens.spacingHorizontalXS, marginBottom: tokens.spacingVerticalM },
  /* One line, like the composer: no field labels stacked over the inputs
     (they made adding a task look like filling in a form). */
  quick: {
    display: 'flex',
    flexWrap: 'wrap',
    gap: tokens.spacingHorizontalS,
    alignItems: 'center',
    marginBottom: tokens.spacingVerticalL,
  },
  quickTitle: { flex: '1 1 260px', minWidth: 0 },
  quickDue: { width: '150px' },
  // A tab's page; positioned so its rows' layout motion is measured from it.
  page: { position: 'relative' },
  group: { marginBottom: tokens.spacingVerticalL },
  groupHead: {
    display: 'block',
    fontWeight: tokens.fontWeightSemibold,
    color: tokens.colorNeutralForeground3,
    marginBottom: tokens.spacingVerticalXS,
  },
  groupLate: { color: tokens.colorPaletteRedForeground1 },
  row: {
    display: 'flex',
    alignItems: 'flex-start',
    gap: tokens.spacingHorizontalXS,
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalXS}`,
    borderRadius: tokens.borderRadiusMedium,
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
    /* Remind and Delete wait until the row is pointed at or focused, as the
       sidebar's row menus do: a column of alarm and bin icons down every row
       outweighed the tasks. On a touch screen there is no hover, so they stay. */
    '& .row-act': { opacity: 0, transitionProperty: 'opacity', transitionDuration: tokens.durationFaster },
    ':hover .row-act': { opacity: 1 },
    ':focus-within .row-act': { opacity: 1 },
    '@media (hover: none)': { '& .row-act': { opacity: 1 } },
  },
  rowBody: {
    flex: 1,
    minWidth: 0,
    display: 'flex',
    flexDirection: 'column',
    gap: '2px',
    textAlign: 'left',
    padding: `${tokens.spacingVerticalXXS} 0`,
    border: 'none',
    background: 'none',
    color: tokens.colorNeutralForeground1,
    cursor: 'pointer',
    font: 'inherit',
  },
  title: { overflowWrap: 'anywhere' },
  done: { textDecorationLine: 'line-through', color: tokens.colorNeutralForeground3 },
  meta: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: tokens.spacingHorizontalS, color: tokens.colorNeutralForeground3 },
  late: { color: tokens.colorPaletteRedForeground1 },
  empty: { color: tokens.colorNeutralForeground3 },
  reminder: {
    display: 'flex',
    alignItems: 'flex-start',
    gap: tokens.spacingHorizontalS,
    padding: tokens.spacingHorizontalS,
    borderRadius: tokens.borderRadiusMedium,
    borderLeft: `3px solid ${tokens.colorBrandStroke1}`,
    backgroundColor: tokens.colorNeutralBackground1,
  },
  reminderAlert: { borderLeftColor: tokens.colorPaletteMarigoldBorderActive },
  reminderBody: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: '2px' },
  reminderActions: { display: 'flex', gap: tokens.spacingHorizontalXS, marginTop: tokens.spacingVerticalXXS },
  /* A subtask sits under its parent, indented past the parent's checkbox. */
  child: { marginLeft: '28px' },
  board: { display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: tokens.spacingHorizontalM, alignItems: 'start' },
  column: {
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalS,
    minHeight: '240px',
    padding: tokens.spacingHorizontalS,
    borderRadius: tokens.borderRadiusLarge,
    backgroundColor: tokens.colorNeutralBackground2,
    border: `${tokens.strokeWidthThin} dashed transparent`,
  },
  columnOver: { border: `${tokens.strokeWidthThin} dashed ${tokens.colorBrandStroke1}` },
  columnHead: { display: 'flex', justifyContent: 'space-between', fontWeight: tokens.fontWeightSemibold, color: tokens.colorNeutralForeground2 },
  card: {
    display: 'flex',
    flexDirection: 'column',
    gap: '2px',
    padding: tokens.spacingHorizontalS,
    borderRadius: tokens.borderRadiusMedium,
    backgroundColor: tokens.colorNeutralBackground1,
    boxShadow: tokens.shadow2,
    cursor: 'grab',
  },
  cardActions: { display: 'flex', flexWrap: 'wrap', gap: tokens.spacingHorizontalXXS, marginTop: tokens.spacingVerticalXXS },
  subList: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXXS },
  subAdd: { display: 'flex', gap: tokens.spacingHorizontalS },
  form: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM },
  pair: { display: 'grid', gridTemplateColumns: '1fr 1fr', gap: tokens.spacingHorizontalM },
  presets: { display: 'flex', flexWrap: 'wrap', gap: tokens.spacingHorizontalXS },
});

/* ── dates ─────────────────────────────────────────────────────────────── */
const pad = (n: number) => String(n).padStart(2, '0');
const dateKey = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const timeKey = (d: Date) => `${pad(d.getHours())}:${pad(d.getMinutes())}`;
const localInput = (d: Date) => `${dateKey(d)}T${timeKey(d)}`;
const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
const addDays = (d: Date, n: number) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);

/** A date-only string is a local calendar day, not UTC midnight. */
export function parseDue(value: string): Date {
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) {
    const [y, m, d] = value.split('-').map(Number);
    return new Date(y, m - 1, d);
  }
  return new Date(value);
}

const timeFmt = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' });
const dayFmt = new Intl.DateTimeFormat(undefined, { weekday: 'short', day: 'numeric', month: 'short' });

export function describeDue(t: Todo, now = new Date()): string {
  if (!t.due) return '';
  const due = parseDue(t.due);
  const today = startOfDay(now);
  const day = startOfDay(due);
  const diff = Math.round((day.getTime() - today.getTime()) / 86_400_000);
  const name = diff === 0 ? 'Today' : diff === 1 ? 'Tomorrow' : diff === -1 ? 'Yesterday' : dayFmt.format(due);
  return t.due_all_day ? name : `${name} ${timeFmt.format(due)}`;
}

export function describeReminder(r: Reminder, now = new Date()): string {
  const at = new Date(r.fire_at);
  const today = startOfDay(now);
  const diff = Math.round((startOfDay(at).getTime() - today.getTime()) / 86_400_000);
  const day = diff === 0 ? 'Today' : diff === 1 ? 'Tomorrow' : dayFmt.format(at);
  return `${day} ${timeFmt.format(at)}`;
}

/** Which heading an open task sits under. */
export function bucketOf(t: Todo, now = new Date()): 'Overdue' | 'Today' | 'Next 7 days' | 'Later' | 'No date' {
  if (!t.due) return 'No date';
  if (t.overdue) return 'Overdue';
  const due = parseDue(t.due);
  const today = startOfDay(now);
  if (due < addDays(today, 1)) return 'Today';
  if (due < addDays(today, 7)) return 'Next 7 days';
  return 'Later';
}
const BUCKETS = ['Overdue', 'Today', 'Next 7 days', 'Later', 'No date'] as const;

const REPEAT_LABEL: Record<string, string> = { daily: 'Every day', weekdays: 'Weekdays', weekly: 'Every week', monthly: 'Every month' };

const errorText = (e: unknown) => (e instanceof Error ? e.message : String(e));

/* Tasks and reminders: the same stores the model writes through task_add and
 * reminder_add, so something asked for in a chat is here the next time this
 * loads (and it re-reads every minute, on focus, and when a reminder fires).
 * Done tasks stay under "Done"; a deleted one can be brought back from the
 * bar that appears, because a model can delete too. */
type Column = 'todo' | 'doing' | 'done';
const COLUMNS: { id: Column; label: string }[] = [
  { id: 'todo', label: 'To do' },
  { id: 'doing', label: 'Doing' },
  { id: 'done', label: 'Done' },
];
const DONE_SHOWN = 20;
export const columnOf = (t: Todo): Column => (t.done ? 'done' : t.doing ? 'doing' : 'todo');

/** Top-level tasks with their listed subtasks right after them. A subtask
 *  whose parent is not in the list stands on its own. */
export function nest(list: Todo[]): { task: Todo; child: boolean }[] {
  const ids = new Set(list.map((t) => t.id));
  const out: { task: Todo; child: boolean }[] = [];
  for (const t of list) {
    if (t.parent_id && ids.has(t.parent_id)) continue;
    out.push({ task: t, child: false });
    for (const c of list) if (c.parent_id === t.id) out.push({ task: c, child: true });
  }
  return out;
}

export function TasksView({ focus }: { focus?: { id: string; n: number } | null } = {}) {
  const styles = useStyles();
  const frame = usePageFrame();
  const [view, setView] = useState<TodoView | 'board'>('open');
  const [dragging, setDragging] = useState<string | null>(null);
  const [over, setOver] = useState<Column | null>(null);
  const [list, setList] = useState<string | null>(null);
  const [tasks, setTasks] = useState<Todo[] | null>(null);
  const [lists, setLists] = useState<{ name: string; open: number }[]>([]);
  const [reminders, setReminders] = useState<Reminder[]>([]);
  const [alerts, setAlerts] = useState<Reminder[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [deleted, setDeleted] = useState<Todo | null>(null);
  const [editing, setEditing] = useState<Todo | null>(null);
  const [reminderFor, setReminderFor] = useState<Todo | 'new' | null>(null);
  const [now, setNow] = useState(() => new Date());

  // Quick add, typed or spoken
  const [title, setTitle] = useState('');
  const [due, setDue] = useState('');
  const [adding, setAdding] = useState(false);
  const voice = useVoiceInput(useCallback((text: string) => setTitle(text), []));

  /* Opened from a link elsewhere: show that task. */
  useEffect(() => {
    if (!focus?.id.startsWith('task_')) return;
    api.todos('all').then((d) => {
      const t = (d.tasks ?? []).find((x) => x.id === focus.id);
      if (t) setEditing(t);
    }).catch(() => undefined);
  }, [focus]);

  const load = useCallback(async () => {
    try {
      const [t, pending, fired] = await Promise.all([
        api.todos(view === 'board' ? 'all' : view, list),
        api.reminders('pending'),
        api.reminders('alerts'),
      ]);
      setTasks(t.tasks ?? []);
      setLists(t.lists ?? []);
      setReminders(pending.reminders ?? []);
      setAlerts(fired.reminders ?? []);
      setLoadError(null);
      setNow(new Date());
    } catch (e) {
      setTasks((prev) => prev ?? []);
      setLoadError(errorText(e));
    }
  }, [view, list]);

  useEffect(() => {
    load();
    const timer = window.setInterval(load, REFRESH_MS);
    const onFocus = () => document.visibilityState === 'visible' && load();
    window.addEventListener('focus', onFocus);
    const off = onReminderFired(() => load());
    return () => {
      window.clearInterval(timer);
      window.removeEventListener('focus', onFocus);
      off();
    };
  }, [load]);

  const act = async (fn: () => Promise<unknown>) => {
    try {
      setActionError(null);
      await fn();
    } catch (e) {
      setActionError(errorText(e));
    }
    await load();
  };

  const add = async () => {
    if (!title.trim() || adding) return;
    setAdding(true);
    try {
      setActionError(null);
      await api.createTodo({ title: title.trim(), due: due || null, list: list && list !== 'Inbox' ? list : null });
      setTitle('');
      setDue('');
    } catch (e) {
      setActionError(errorText(e));
    } finally {
      setAdding(false);
    }
    await load();
  };

  const remove = (t: Todo) =>
    act(async () => {
      await api.deleteTodo(t.id);
      setDeleted(t);
    });

  const groups = useMemo(() => {
    if (view !== 'open') return null;
    const map = new Map<string, { task: Todo; child: boolean }[]>();
    let bucket = '';
    for (const item of nest(tasks ?? [])) {
      // A subtask follows its parent into the parent's group.
      if (!item.child) bucket = bucketOf(item.task, now);
      map.set(bucket, [...(map.get(bucket) ?? []), item]);
    }
    return BUCKETS.filter((b) => map.has(b)).map((b) => ({ name: b, items: map.get(b)! }));
  }, [tasks, view, now]);

  const moveTo = (t: Todo, column: Column) => {
    if (columnOf(t) === column) return Promise.resolve();
    if (column === 'done') return act(() => api.updateTodo(t.id, { done: true }));
    if (column === 'doing') return act(() => api.updateTodo(t.id, { doing: true }));
    return act(() => api.updateTodo(t.id, { doing: false, done: false }));
  };

  const board = () => {
    const top = (tasks ?? []).filter((t) => !t.parent_id);
    const cards = (c: Column) => {
      const list = top.filter((t) => columnOf(t) === c);
      return c === 'done' ? [...list].sort((a, b) => (b.completed_at ?? 0) - (a.completed_at ?? 0)).slice(0, DONE_SHOWN) : list;
    };
    return (
      <div className={styles.board}>
        {COLUMNS.map((col) => (
          <section
            key={col.id}
            aria-label={col.label}
            className={mergeClasses(styles.column, over === col.id && styles.columnOver)}
            onDragOver={(e) => {
              e.preventDefault();
              setOver(col.id);
            }}
            onDragLeave={() => setOver((o) => (o === col.id ? null : o))}
            onDrop={(e) => {
              e.preventDefault();
              setOver(null);
              const t = top.find((x) => x.id === (e.dataTransfer.getData('text/plain') || dragging));
              setDragging(null);
              if (t) moveTo(t, col.id);
            }}
          >
            <div className={styles.columnHead}>
              <span>{col.label}</span>
              <span>{cards(col.id).length}</span>
            </div>
            <AnimatePresence initial={false}>
            {cards(col.id).map((t) => (
              <motion.div key={t.id} layoutId={`card-${t.id}`} layout="position" transition={GLIDE}
                initial={{ opacity: 0, scale: 0.98 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.98 }}>
              <div
                className={styles.card}
                draggable
                onDragStart={(e) => {
                  e.dataTransfer.setData('text/plain', t.id);
                  setDragging(t.id);
                }}
                onDragEnd={() => setDragging(null)}
              >
                <Body1 className={mergeClasses(styles.title, t.done && styles.done)}>{t.title}</Body1>
                <Caption1 className={styles.meta}>
                  {t.due && <span className={t.overdue ? styles.late : undefined}>{describeDue(t, now)}</span>}
                  {t.subtasks && t.subtasks[1] > 0 && <span>{t.subtasks[0]}/{t.subtasks[1]} steps</span>}
                  {t.list && <span>{t.list}</span>}
                </Caption1>
                {/* The same moves without a mouse. */}
                <div className={styles.cardActions}>
                  {COLUMNS.filter((c) => c.id !== col.id).map((c) => (
                    <Button key={c.id} size="small" appearance="subtle" onClick={() => moveTo(t, c.id)}>
                      {c.id === 'todo' ? 'To do' : c.id === 'doing' ? 'Start' : 'Done'}
                    </Button>
                  ))}
                  <Button size="small" appearance="subtle" onClick={() => setEditing(t)}>
                    Edit
                  </Button>
                </div>
              </div>
              </motion.div>
            ))}
            </AnimatePresence>
          </section>
        ))}
      </div>
    );
  };

  const row = (t: Todo, child = false) => (
    <motion.div key={t.id} {...listItem} className={mergeClasses(styles.row, child && styles.child)}>
      <Checkbox
        checked={t.done}
        aria-label={t.done ? `Mark ${t.title} not done` : `Mark ${t.title} done`}
        onChange={(_, d) => act(() => api.updateTodo(t.id, { done: !!d.checked }))}
      />
      <button type="button" className={styles.rowBody} onClick={() => setEditing(t)}>
        <Body1 className={mergeClasses(styles.title, t.done && styles.done)}>{t.title}</Body1>
        {(t.due || (t.list && !child) || t.priority !== 'normal' || t.doing || (t.subtasks && t.subtasks[1] > 0)) && (
          <Caption1 className={styles.meta}>
            {t.doing && <Badge appearance="tint" color="brand" size="small">Doing</Badge>}
            {t.due && <span className={t.overdue ? styles.late : undefined}>{describeDue(t, now)}</span>}
            {t.priority === 'high' && <Badge appearance="tint" color="danger" size="small">High</Badge>}
            {t.priority === 'low' && <Badge appearance="tint" color="subtle" size="small">Low</Badge>}
            {t.subtasks && t.subtasks[1] > 0 && <span>{t.subtasks[0]}/{t.subtasks[1]} steps</span>}
            {t.list && !child && <span>{t.list}</span>}
          </Caption1>
        )}
      </button>
      <Tooltip content="Remind me" relationship="label">
        <Button className="row-act" appearance="subtle" size="small" icon={<ClockAlarmRegular />} onClick={() => setReminderFor(t)} />
      </Tooltip>
      <Tooltip content="Delete" relationship="label">
        <Button className="row-act" appearance="subtle" size="small" icon={<DeleteRegular />} onClick={() => remove(t)} />
      </Tooltip>
    </motion.div>
  );

  return (
    <div className={frame.split}>
      <div className={frame.scroller}>
      <div className={mergeClasses(frame.column, frame.narrowColumn)}>
        <div className={frame.header}>
          <h1 className={frame.title}>Tasks</h1>
          {tasks === null && <Spinner size="tiny" />}
        </div>
        <Caption1 className={frame.intro}>
          Ask Primnox in a chat ("add finish the essay for Friday", "remind me at 6 to call mum") or add them here.
        </Caption1>

        <TabList className={styles.tabs} selectedValue={view} onTabSelect={(_, d) => setView(d.value as TodoView | 'board')}>
          <Tab value="open">All open</Tab>
          <Tab value="today">Today</Tab>
          <Tab value="upcoming">Next 7 days</Tab>
          <Tab value="done">Done</Tab>
          <Tab value="board">Board</Tab>
        </TabList>

        {lists.length > 1 && (
          <div className={styles.lists} role="group" aria-label="Lists">
            <Button size="small" appearance={list === null ? 'primary' : 'outline'} onClick={() => setList(null)}>
              All lists
            </Button>
            {lists.map((l) => (
              <Button key={l.name} size="small" appearance={list === l.name ? 'primary' : 'outline'} onClick={() => setList(l.name)}>
                {l.name} {l.open > 0 && `(${l.open})`}
              </Button>
            ))}
          </div>
        )}

        {loadError && (
          <MessageBar intent="error" className={styles.notice}>
            <MessageBarBody>Couldn't load tasks: {loadError}</MessageBarBody>
          </MessageBar>
        )}
        {actionError && (
          <MessageBar intent="error" className={styles.notice}>
            <MessageBarBody>{actionError}</MessageBarBody>
          </MessageBar>
        )}
        {deleted && (
          <MessageBar intent="info" className={styles.notice}>
            <MessageBarBody>
              Deleted “{deleted.title}”.{' '}
              <Link
                onClick={() =>
                  act(async () => {
                    await api.restoreTodo(deleted.id);
                    setDeleted(null);
                  })
                }
              >
                Undo
              </Link>
            </MessageBarBody>
          </MessageBar>
        )}

        {view !== 'done' && (
          <form
            className={styles.quick}
            onSubmit={(e) => {
              e.preventDefault();
              add();
            }}
          >
            <Input
              className={styles.quickTitle}
              aria-label="New task"
              contentBefore={<AddRegular />}
              value={title}
              onChange={(_, d) => setTitle(d.value)}
              placeholder="e.g. Finish DBMS assignment"
            />
            <MicButton phase={voice.phase} onClick={voice.toggle} />
            <Tooltip content="Due date (optional)" relationship="description">
              <Input className={styles.quickDue} aria-label="Due" type="date" value={due} onChange={(_, d) => setDue(d.value)} />
            </Tooltip>
            <Button type="submit" appearance="primary" icon={<AddRegular />} disabled={!title.trim() || adding}>
              Add
            </Button>
          </form>
        )}

        {tasks && tasks.length === 0 && !loadError && view !== 'board' && (
          <Body1 className={styles.empty}>
            {view === 'done' ? 'Nothing finished yet.' : view === 'open' ? 'No open tasks.' : 'Nothing due.'}
          </Body1>
        )}
        {/* Each tab's page cross-fades in; within a page, a task that is
            finished or deleted fades out while the rest glide into its place. */}
        <motion.div key={view} {...swap} className={styles.page}>
        {view === 'board'
          ? board()
          : groups
            ? groups.map((g) => (
                <section key={g.name} className={styles.group} aria-label={g.name}>
                  <Caption1 className={mergeClasses(styles.groupHead, g.name === 'Overdue' && styles.groupLate)}>
                    {g.name} · {g.items.filter((i) => !i.child).length}
                  </Caption1>
                  <AnimatePresence initial={false}>{g.items.map((i) => row(i.task, i.child))}</AnimatePresence>
                </section>
              ))
            : <AnimatePresence initial={false}>{nest(tasks ?? []).map((i) => row(i.task, i.child))}</AnimatePresence>}
        </motion.div>
      </div>
      </div>

      <aside className={frame.side} aria-label="Reminders">
        <div className={frame.sideHeader}>
          <h2 className={frame.sideTitle}>Reminders</h2>
          <Tooltip content="New reminder" relationship="label">
            <Button appearance="subtle" icon={<AddRegular />} onClick={() => setReminderFor('new')} />
          </Tooltip>
        </div>
        <AnimatePresence initial={false}>
        {alerts.map((r) => (
          <motion.div key={`a-${r.id}`} {...listItem} className={mergeClasses(styles.reminder, styles.reminderAlert)}>
            <div className={styles.reminderBody}>
              <Text weight="semibold">{r.text}</Text>
              <Caption1 className={styles.meta}>Went off {r.fired_at ? timeFmt.format(new Date(r.fired_at)) : ''}</Caption1>
              <div className={styles.reminderActions}>
                <Button size="small" onClick={() => act(() => api.dismissReminder(r.id))}>
                  Dismiss
                </Button>
                <Button size="small" appearance="subtle" onClick={() => act(() => api.snoozeReminder(r.id, 10))}>
                  Snooze 10 min
                </Button>
              </div>
            </div>
          </motion.div>
        ))}
        </AnimatePresence>
        {reminders.length === 0 && alerts.length === 0 && <Body1 className={styles.empty}>No reminders set.</Body1>}
        <AnimatePresence initial={false}>
        {reminders.map((r) => (
          <motion.div key={r.id} {...listItem} className={styles.reminder}>
            <div className={styles.reminderBody}>
              <Text weight="semibold">{r.text}</Text>
              <Caption1 className={styles.meta}>
                {describeReminder(r, now)}
                {r.repeat && <Badge appearance="tint" size="small">{REPEAT_LABEL[r.repeat]}</Badge>}
              </Caption1>
              {r.task_title && <Caption1 className={styles.meta}>Task: {r.task_title}</Caption1>}
            </div>
            <Tooltip content="Cancel reminder" relationship="label">
              <Button appearance="subtle" size="small" icon={<DismissRegular />} onClick={() => act(() => api.cancelReminder(r.id))} />
            </Tooltip>
          </motion.div>
        ))}
        </AnimatePresence>
      </aside>

      {editing && (
        <TaskDialog
          task={editing}
          lists={lists.map((l) => l.name).filter((n) => n !== 'Inbox')}
          onClose={() => setEditing(null)}
          onSaved={async () => {
            setEditing(null);
            await load();
          }}
          onDelete={async () => {
            const t = editing;
            setEditing(null);
            await remove(t);
          }}
        />
      )}
      {reminderFor && (
        <ReminderDialog
          task={reminderFor === 'new' ? null : reminderFor}
          onClose={() => setReminderFor(null)}
          onSaved={async () => {
            setReminderFor(null);
            await load();
          }}
        />
      )}
    </div>
  );
}

function TaskDialog({
  task,
  lists,
  onClose,
  onSaved,
  onDelete,
}: {
  task: Todo;
  lists: string[];
  onClose: () => void;
  onSaved: () => void;
  onDelete: () => void;
}) {
  const styles = useStyles();
  const initial = task.due ? parseDue(task.due) : null;
  const [title, setTitle] = useState(task.title);
  const [notes, setNotes] = useState(task.notes ?? '');
  const [dueDate, setDueDate] = useState(initial ? dateKey(initial) : '');
  const [dueTime, setDueTime] = useState(initial && !task.due_all_day ? timeKey(initial) : '');
  const [priority, setPriority] = useState(task.priority);
  const [list, setList] = useState(task.list ?? '');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [steps, setSteps] = useState<Todo[]>([]);
  const [step, setStep] = useState('');

  const loadSteps = useCallback(async () => {
    if (task.parent_id) return;            // one level deep: a subtask has no steps
    try {
      setSteps((await api.subtasks(task.id)).tasks ?? []);
    } catch {
      setSteps([]);
    }
  }, [task.id, task.parent_id]);
  useEffect(() => {
    loadSteps();
  }, [loadSteps]);

  const stepAct = async (fn: () => Promise<unknown>) => {
    try {
      setError(null);
      await fn();
    } catch (e) {
      setError(errorText(e));
    }
    await loadSteps();
  };

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.updateTodo(task.id, {
        title,
        notes,
        priority,
        list: list.trim() || null,
        due: dueDate ? (dueTime ? `${dueDate}T${dueTime}` : dueDate) : null,
      });
      onSaved();
    } catch (e) {
      setError(errorText(e));
      setBusy(false);
    }
  };

  return (
    <Dialog open onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface>
        <DialogBody>
          <DialogTitle>Edit task</DialogTitle>
          <DialogContent>
            <form
              className={styles.form}
              onSubmit={(e) => {
                e.preventDefault();
                save();
              }}
            >
              {error && (
                <MessageBar intent="error">
                  <MessageBarBody>{error}</MessageBarBody>
                </MessageBar>
              )}
              <Field label="Title" required>
                <Input value={title} onChange={(_, d) => setTitle(d.value)} />
              </Field>
              <div className={styles.pair}>
                <Field label="Due date">
                  <Input type="date" value={dueDate} onChange={(_, d) => setDueDate(d.value)} />
                </Field>
                <Field label="Time (optional)">
                  <Input type="time" value={dueTime} disabled={!dueDate} onChange={(_, d) => setDueTime(d.value)} />
                </Field>
              </div>
              <div className={styles.pair}>
                <Field label="Priority">
                  <Select value={priority} onChange={(_, d) => setPriority(d.value as Todo['priority'])}>
                    <option value="high">High</option>
                    <option value="normal">Normal</option>
                    <option value="low">Low</option>
                  </Select>
                </Field>
                <Field label="List">
                  <Input value={list} placeholder="Inbox" list="primnox-task-lists" onChange={(_, d) => setList(d.value)} />
                  <datalist id="primnox-task-lists">
                    {lists.map((l) => (
                      <option key={l} value={l} />
                    ))}
                  </datalist>
                </Field>
              </div>
              <Field label="Notes">
                <Textarea value={notes} resize="vertical" onChange={(_, d) => setNotes(d.value)} />
              </Field>
              <button type="submit" hidden />
            </form>
            <LinkedItems id={task.id} />
            {!task.parent_id && (
              <Field label="Steps">
                <div className={styles.subList}>
                  {steps.map((st) => (
                    <div key={st.id} className={styles.row}>
                      <Checkbox
                        checked={st.done}
                        aria-label={st.done ? `Mark ${st.title} not done` : `Mark ${st.title} done`}
                        onChange={(_, d) => stepAct(() => api.updateTodo(st.id, { done: !!d.checked }))}
                      />
                      <Body1 className={mergeClasses(styles.title, st.done && styles.done)}>{st.title}</Body1>
                      <div className={styles.spacer} />
                      <Tooltip content="Remove step" relationship="label">
                        <Button appearance="subtle" size="small" icon={<DismissRegular />} onClick={() => stepAct(() => api.deleteTodo(st.id))} />
                      </Tooltip>
                    </div>
                  ))}
                  <form
                    className={styles.subAdd}
                    onSubmit={(e) => {
                      e.preventDefault();
                      if (!step.trim()) return;
                      const title = step.trim();
                      setStep('');
                      stepAct(() => api.createTodo({ title, parent_id: task.id }));
                    }}
                  >
                    <Input value={step} placeholder="Add a step" aria-label="New step" onChange={(_, d) => setStep(d.value)} />
                    <Button type="submit" icon={<AddRegular />} disabled={!step.trim()}>
                      Add step
                    </Button>
                  </form>
                </div>
              </Field>
            )}
          </DialogContent>
          <DialogActions>
            <Button appearance="subtle" icon={<DeleteRegular />} onClick={onDelete} disabled={busy}>
              Delete
            </Button>
            <Button onClick={onClose}>Cancel</Button>
            <Button appearance="primary" onClick={save} disabled={busy || !title.trim()}>
              Save
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}

function ReminderDialog({ task, onClose, onSaved }: { task: Todo | null; onClose: () => void; onSaved: () => void }) {
  const styles = useStyles();
  const defaultAt = () => {
    const d = new Date(Date.now() + 3_600_000);
    d.setMinutes(0, 0, 0);
    return localInput(d);
  };
  const [text, setText] = useState(task?.title ?? '');
  const [at, setAt] = useState(defaultAt);
  const [repeat, setRepeat] = useState('none');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const presets: { label: string; at: () => Date }[] = [
    { label: 'In 10 min', at: () => new Date(Date.now() + 10 * 60_000) },
    { label: 'In 1 hour', at: () => new Date(Date.now() + 3_600_000) },
    { label: 'This evening', at: () => { const d = new Date(); d.setHours(18, 0, 0, 0); return d; } },
    { label: 'Tomorrow 9:00', at: () => { const d = addDays(new Date(), 1); d.setHours(9, 0, 0, 0); return d; } },
  ];

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.createReminder({
        text: text.trim(),
        at,
        repeat: repeat === 'none' ? null : (repeat as Reminder['repeat']),
        task_id: task?.id ?? null,
      });
      onSaved();
    } catch (e) {
      setError(errorText(e));
      setBusy(false);
    }
  };

  return (
    <Dialog open onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface>
        <DialogBody>
          <DialogTitle>{task ? 'Remind me about this task' : 'New reminder'}</DialogTitle>
          <DialogContent>
            <form
              className={styles.form}
              onSubmit={(e) => {
                e.preventDefault();
                save();
              }}
            >
              {error && (
                <MessageBar intent="error">
                  <MessageBarBody>{error}</MessageBarBody>
                </MessageBar>
              )}
              <Field label="Reminder" required>
                <Input value={text} onChange={(_, d) => setText(d.value)} placeholder="e.g. Call mum" />
              </Field>
              <Field label="When" required>
                <Input type="datetime-local" value={at} onChange={(_, d) => setAt(d.value)} />
              </Field>
              <div className={styles.presets}>
                {presets.map((p) => (
                  <Button key={p.label} size="small" appearance="outline" onClick={() => setAt(localInput(p.at()))}>
                    {p.label}
                  </Button>
                ))}
              </div>
              <Field label="Repeat">
                <Select value={repeat} onChange={(_, d) => setRepeat(d.value)}>
                  <option value="none">Once</option>
                  <option value="daily">Every day</option>
                  <option value="weekdays">Weekdays</option>
                  <option value="weekly">Every week</option>
                  <option value="monthly">Every month</option>
                </Select>
              </Field>
              <button type="submit" hidden />
            </form>
          </DialogContent>
          <DialogActions>
            <Button onClick={onClose}>Cancel</Button>
            <Button appearance="primary" onClick={save} disabled={busy || !text.trim() || !at}>
              Set reminder
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
