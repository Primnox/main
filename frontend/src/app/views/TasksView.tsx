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
  Title2,
  Title3,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { AddRegular, ClockAlarmRegular, DeleteRegular, DismissRegular } from '@fluentui/react-icons';
import { api, type Reminder, type Todo, type TodoView } from '../../lib/crs';
import { onReminderFired } from '../data/reminderEvents';

const REFRESH_MS = 60_000;

const useStyles = makeStyles({
  root: { display: 'flex', height: '100%', minHeight: 0 },
  main: { flex: 1, minWidth: 0, padding: tokens.spacingHorizontalXXL, overflowY: 'auto' },
  header: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, marginBottom: tokens.spacingVerticalS },
  spacer: { flex: 1 },
  notice: { marginBottom: tokens.spacingVerticalM },
  hint: { color: tokens.colorNeutralForeground3, display: 'block', marginBottom: tokens.spacingVerticalM },
  tabs: { marginBottom: tokens.spacingVerticalS },
  lists: { display: 'flex', flexWrap: 'wrap', gap: tokens.spacingHorizontalXS, marginBottom: tokens.spacingVerticalM },
  quick: {
    display: 'flex',
    flexWrap: 'wrap',
    gap: tokens.spacingHorizontalS,
    alignItems: 'flex-end',
    marginBottom: tokens.spacingVerticalL,
  },
  quickTitle: { flex: '1 1 260px', minWidth: 0 },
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
export function TasksView() {
  const styles = useStyles();
  const [view, setView] = useState<TodoView>('open');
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

  // Quick add
  const [title, setTitle] = useState('');
  const [due, setDue] = useState('');
  const [adding, setAdding] = useState(false);

  const load = useCallback(async () => {
    try {
      const [t, pending, fired] = await Promise.all([api.todos(view, list), api.reminders('pending'), api.reminders('alerts')]);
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
    const map = new Map<string, Todo[]>();
    for (const t of tasks ?? []) {
      const b = bucketOf(t, now);
      map.set(b, [...(map.get(b) ?? []), t]);
    }
    return BUCKETS.filter((b) => map.has(b)).map((b) => ({ name: b, tasks: map.get(b)! }));
  }, [tasks, view, now]);

  const row = (t: Todo) => (
    <div key={t.id} className={styles.row}>
      <Checkbox
        checked={t.done}
        aria-label={t.done ? `Mark ${t.title} not done` : `Mark ${t.title} done`}
        onChange={(_, d) => act(() => api.updateTodo(t.id, { done: !!d.checked }))}
      />
      <button type="button" className={styles.rowBody} onClick={() => setEditing(t)}>
        <Body1 className={mergeClasses(styles.title, t.done && styles.done)}>{t.title}</Body1>
        {(t.due || t.list || t.priority !== 'normal') && (
          <Caption1 className={styles.meta}>
            {t.due && <span className={t.overdue ? styles.late : undefined}>{describeDue(t, now)}</span>}
            {t.priority === 'high' && <Badge appearance="tint" color="danger" size="small">High</Badge>}
            {t.priority === 'low' && <Badge appearance="tint" color="subtle" size="small">Low</Badge>}
            {t.list && <span>{t.list}</span>}
          </Caption1>
        )}
      </button>
      <Tooltip content="Remind me" relationship="label">
        <Button appearance="subtle" size="small" icon={<ClockAlarmRegular />} onClick={() => setReminderFor(t)} />
      </Tooltip>
      <Tooltip content="Delete" relationship="label">
        <Button appearance="subtle" size="small" icon={<DeleteRegular />} onClick={() => remove(t)} />
      </Tooltip>
    </div>
  );

  return (
    <div className={styles.root}>
      <div className={styles.main}>
        <div className={styles.header}>
          <Title2>Tasks</Title2>
          {tasks === null && <Spinner size="tiny" />}
          <div className={styles.spacer} />
        </div>
        <Caption1 className={styles.hint}>
          Ask Primnox in a chat ("add finish the essay for Friday", "remind me at 6 to call mum") or add them here.
        </Caption1>

        <TabList className={styles.tabs} selectedValue={view} onTabSelect={(_, d) => setView(d.value as TodoView)}>
          <Tab value="open">All open</Tab>
          <Tab value="today">Today</Tab>
          <Tab value="upcoming">Next 7 days</Tab>
          <Tab value="done">Done</Tab>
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
            <Field label="New task" className={styles.quickTitle}>
              <Input value={title} onChange={(_, d) => setTitle(d.value)} placeholder="e.g. Finish DBMS assignment" />
            </Field>
            <Field label="Due">
              <Input type="date" value={due} onChange={(_, d) => setDue(d.value)} />
            </Field>
            <Button type="submit" appearance="primary" icon={<AddRegular />} disabled={!title.trim() || adding}>
              Add
            </Button>
          </form>
        )}

        {tasks && tasks.length === 0 && !loadError && (
          <Body1 className={styles.empty}>
            {view === 'done' ? 'Nothing finished yet.' : view === 'open' ? 'No open tasks.' : 'Nothing due.'}
          </Body1>
        )}
        {groups
          ? groups.map((g) => (
              <section key={g.name} className={styles.group} aria-label={g.name}>
                <Caption1 className={mergeClasses(styles.groupHead, g.name === 'Overdue' && styles.groupLate)}>
                  {g.name} · {g.tasks.length}
                </Caption1>
                {g.tasks.map(row)}
              </section>
            ))
          : (tasks ?? []).map(row)}
      </div>

      <aside className={styles.side} aria-label="Reminders">
        <div className={styles.header}>
          <Title3>Reminders</Title3>
          <div className={styles.spacer} />
          <Tooltip content="New reminder" relationship="label">
            <Button appearance="subtle" icon={<AddRegular />} onClick={() => setReminderFor('new')} />
          </Tooltip>
        </div>
        {alerts.map((r) => (
          <div key={`a-${r.id}`} className={mergeClasses(styles.reminder, styles.reminderAlert)}>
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
          </div>
        ))}
        {reminders.length === 0 && alerts.length === 0 && <Body1 className={styles.empty}>No reminders set.</Body1>}
        {reminders.map((r) => (
          <div key={r.id} className={styles.reminder}>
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
          </div>
        ))}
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
