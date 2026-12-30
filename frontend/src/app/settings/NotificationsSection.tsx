import { useEffect, useState } from 'react';
import { Switch } from '@fluentui/react-components';
import { Section } from './shared';
import { readNotifyWhenReady, setNotifyWhenReady } from '../notifyPref';
import { api, errorText } from '../../lib/crs';
import { IS_WEB } from '../../lib/platform';
import { notice } from '../../lib/notice';

/* Finished replies, failures and approval requests, said while Primnox is not in front; and what the calendar says. */
export function NotificationsSection() {
  const [on, setOn] = useState(readNotifyWhenReady);
  return (
    <>
      <Section
        title="Notifications"
        lead="Get a notification when a reply is ready, fails or needs your approval while Primnox is in the background. Only the chat's title is shown, never the reply."
        control={
          <Switch
            checked={on}
            aria-label="Notify me when a reply is ready"
            onChange={(_, d) => {
              setNotifyWhenReady(d.checked);
              setOn(d.checked);
            }}
          />
        }
      />
      {/* Primnox Web has no calendar. */}
      {!IS_WEB && <CalendarReminders />}
    </>
  );
}

/* Kept by the service, not by this window: a reply that adds an event has to know whether anything will be said. */
function CalendarReminders() {
  const [on, setOn] = useState(true);
  useEffect(() => {
    api.tunables().then((d) => setOn(Number(d.tunables.find((t) => t.key === 'calendar.reminders')?.value ?? 1) === 1), () => undefined);
  }, []);
  return (
    <Section
      title="Calendar reminders"
      lead="Pop up before something in your calendar starts, while Primnox is open. Missed one while it was closed? It shows when you open it."
      control={
        <Switch
          checked={on}
          aria-label="Remind me of what is in my calendar"
          onChange={(_, d) => {
            const next = d.checked;
            setOn(next);
            api.setTunables({ 'calendar.reminders': next ? 1 : 0 }).catch((e) => {
              setOn(!next);
              notice(errorText(e, 'Could not change that.'));
            });
          }}
        />
      }
    />
  );
}
