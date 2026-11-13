import { useEffect, useState } from 'react';
import { Caption1, Text, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { AlertRegular, CalendarLtrRegular, TaskListLtrRegular } from '@fluentui/react-icons';
import { api, type Today } from '../lib/crs';
import { useOpenItem } from './data/openItem';

const REFRESH_MS = 60_000;
const MAX_ROWS = 6;

const useStyles = makeStyles({
  root: {
    width: '100%',
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalXS,
    padding: `${tokens.spacingVerticalM} ${tokens.spacingHorizontalL}`,
    boxSizing: 'border-box',
    borderRadius: tokens.borderRadiusXLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground1,
  },
  head: { display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', marginBottom: tokens.spacingVerticalXXS },
  muted: { color: tokens.colorNeutralForeground3 },
  row: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalS}`,
    border: 'none',
    borderRadius: tokens.borderRadiusMedium,
    background: 'none',
    color: tokens.colorNeutralForeground1,
    font: 'inherit',
    textAlign: 'left',
    cursor: 'pointer',
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
  },
  icon: { display: 'flex', flex: 'none', fontSize: '16px', color: tokens.colorNeutralForeground2 },
  when: { flex: 'none', width: '64px', color: tokens.colorNeutralForeground3, fontVariantNumeric: 'tabular-nums' },
  title: { flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  overdue: { color: tokens.colorPaletteRedForeground1 },
});

type Row = { key: string; kind: 'event' | 'task' | 'reminder'; id: string; title: string; when: string; sort: number; start?: string; late?: boolean };

const timeFormat = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' });

function rows(today: Today): Row[] {
  const out: Row[] = [];
  for (const e of today.events ?? []) {
    const at = new Date(e.start);
    out.push({ key: e.id, kind: 'event', id: e.id, title: e.title, start: e.start,
      when: e.all_day ? 'All day' : timeFormat.format(at), sort: e.all_day ? 0 : at.getTime() });
  }
  for (const t of today.tasks ?? []) {
    const timed = t.due && !t.due_all_day;
    out.push({ key: t.id, kind: 'task', id: t.id, title: t.title, late: !!t.overdue,
      when: t.overdue ? 'Overdue' : timed ? timeFormat.format(new Date(t.due as string)) : 'Today',
      sort: t.overdue ? 1 : timed ? new Date(t.due as string).getTime() : Number.MAX_SAFE_INTEGER - 1 });
  }
  /* An event's own reminder is already shown by the event. */
  for (const r of (today.reminders ?? []).filter((x) => !x.event_id)) {
    out.push({ key: r.id, kind: 'reminder', id: r.task_id ?? r.id, title: r.text, when: timeFormat.format(new Date(r.fire_at)), sort: r.fire_at });
  }
  return out.sort((a, b) => a.sort - b.sort);
}

const ICON = { event: <CalendarLtrRegular />, task: <TaskListLtrRegular />, reminder: <AlertRegular /> };
const KIND_WORD = { event: 'Event', task: 'Task', reminder: 'Reminder' };

/* What today holds — calendar, tasks due and reminders still to go off — on
 * the home screen, each row opening the item where it lives. Hidden when the
 * day is empty or the backend cannot be reached, rather than a blank card. */
export function TodayPanel() {
  const styles = useStyles();
  const open = useOpenItem();
  const [today, setToday] = useState<Today | null>(null);

  useEffect(() => {
    let live = true;
    const load = () =>
      api.today()
        .then((d) => live && setToday(d))
        .catch(() => live && setToday(null));
    load();
    const t = setInterval(load, REFRESH_MS);
    return () => {
      live = false;
      clearInterval(t);
    };
  }, []);

  const list = today ? rows(today) : [];
  if (list.length === 0) return null;
  return (
    <section className={styles.root} aria-label="Today">
      <div className={styles.head}>
        <Text weight="semibold">Today</Text>
        {list.length > MAX_ROWS && <Caption1 className={styles.muted}>{list.length - MAX_ROWS} more</Caption1>}
      </div>
      {list.slice(0, MAX_ROWS).map((r) => (
        <button
          key={r.key}
          type="button"
          className={styles.row}
          aria-label={`${KIND_WORD[r.kind]}: ${r.title}, ${r.when}`}
          onClick={() => open({ kind: r.kind === 'reminder' && r.id.startsWith('task_') ? 'task' : r.kind, id: r.id, start: r.start })}
        >
          <span className={styles.icon}>{ICON[r.kind]}</span>
          <Caption1 className={mergeClasses(styles.when, r.late && styles.overdue)}>{r.when}</Caption1>
          <span className={styles.title}>{r.title}</span>
        </button>
      ))}
    </section>
  );
}
