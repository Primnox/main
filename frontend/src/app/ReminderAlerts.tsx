import { useCallback, useEffect, useRef, useState } from 'react';
import { Button, Caption1, Text, makeStyles, tokens } from '@fluentui/react-components';
import { ClockAlarmRegular } from '@fluentui/react-icons';
import { api, type Reminder, type ReminderFired } from '../lib/crs';
import { onReminderFired } from './data/reminderEvents';

const MAX_SHOWN = 3;
/* A replayed event older than this is history, not news: no system notification. */
const FRESH_MS = 2 * 60_000;

const useStyles = makeStyles({
  stack: {
    position: 'fixed',
    right: tokens.spacingHorizontalL,
    bottom: tokens.spacingVerticalL,
    zIndex: 1000,
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalS,
    width: 'min(360px, calc(100vw - 32px))',
  },
  card: {
    display: 'flex',
    gap: tokens.spacingHorizontalM,
    padding: tokens.spacingHorizontalM,
    borderRadius: tokens.borderRadiusLarge,
    backgroundColor: tokens.colorNeutralBackground1,
    boxShadow: tokens.shadow16,
    borderLeft: `4px solid ${tokens.colorPaletteMarigoldBorderActive}`,
  },
  icon: { color: tokens.colorPaletteMarigoldForeground1, fontSize: '20px', flex: 'none', marginTop: '2px' },
  body: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXXS },
  text: { overflowWrap: 'anywhere' },
  meta: { color: tokens.colorNeutralForeground3 },
  actions: { display: 'flex', flexWrap: 'wrap', gap: tokens.spacingHorizontalXS, marginTop: tokens.spacingVerticalXS },
  more: { alignSelf: 'flex-end', color: tokens.colorNeutralForeground3 },
});

const timeFmt = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' });

/** The operating system's own notification, when this webview has one and may use it. */
function notifySystem(fired: ReminderFired) {
  try {
    if (typeof Notification === 'undefined') return;
    const show = () => new Notification('Primnox reminder', { body: fired.text, tag: `${fired.reminder_id}:${fired.fired_at}` });
    if (Notification.permission === 'granted') show();
    else if (Notification.permission === 'default') {
      Notification.requestPermission().then((p) => p === 'granted' && show()).catch(() => undefined);
    }
  } catch {
    /* no system notifications here; the in-app card still shows */
  }
}

/* Reminders that went off and have not been dismissed, over whatever screen is
 * open. The list is always read back from the backend — the durable state —
 * so a `reminder.fired` replayed after a reconnect cannot show a reminder
 * twice, or show one that was dismissed in another window. */
export function ReminderAlerts({ onOpenTasks }: { onOpenTasks?: () => void }) {
  const styles = useStyles();
  const [alerts, setAlerts] = useState<Reminder[]>([]);
  const notified = useRef(new Set<string>());

  const load = useCallback(async () => {
    try {
      setAlerts((await api.reminders('alerts')).reminders ?? []);
    } catch {
      /* the backend is not up yet; the next event or focus tries again */
    }
  }, []);

  useEffect(() => {
    load();
    const off = onReminderFired((fired) => {
      const key = `${fired.reminder_id}:${fired.fired_at}`;
      if (!notified.current.has(key) && Date.now() - fired.fired_at < FRESH_MS) {
        notified.current.add(key);
        notifySystem(fired);
      }
      load();
    });
    const onFocus = () => document.visibilityState === 'visible' && load();
    window.addEventListener('focus', onFocus);
    return () => {
      off();
      window.removeEventListener('focus', onFocus);
    };
  }, [load]);

  const act = async (fn: () => Promise<unknown>) => {
    try {
      await fn();
    } catch {
      /* shown again on the next load if it did not take */
    }
    await load();
  };

  if (alerts.length === 0) return null;
  return (
    <div className={styles.stack} role="region" aria-label="Reminders" aria-live="assertive">
      {alerts.slice(0, MAX_SHOWN).map((r) => (
        <div key={r.id} className={styles.card} role="alert">
          <ClockAlarmRegular className={styles.icon} aria-hidden="true" />
          <div className={styles.body}>
            <Text weight="semibold" className={styles.text}>
              {r.text}
            </Text>
            <Caption1 className={styles.meta}>
              Reminder · {r.fired_at ? timeFmt.format(new Date(r.fired_at)) : ''}
              {r.task_title && r.task_title !== r.text ? ` · ${r.task_title}` : ''}
            </Caption1>
            <div className={styles.actions}>
              <Button size="small" appearance="primary" onClick={() => act(() => api.dismissReminder(r.id))}>
                Dismiss
              </Button>
              <Button size="small" onClick={() => act(() => api.snoozeReminder(r.id, 10))}>
                Snooze 10 min
              </Button>
              {r.task_id && (
                <Button
                  size="small"
                  appearance="subtle"
                  onClick={() =>
                    act(async () => {
                      await api.updateTodo(r.task_id!, { done: true });
                      await api.dismissReminder(r.id);
                    })
                  }
                >
                  Mark task done
                </Button>
              )}
            </div>
          </div>
        </div>
      ))}
      {alerts.length > MAX_SHOWN && (
        <Button className={styles.more} size="small" appearance="transparent" onClick={onOpenTasks}>
          +{alerts.length - MAX_SHOWN} more in Tasks
        </Button>
      )}
    </div>
  );
}
