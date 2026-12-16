import { useState } from 'react';
import { Switch } from '@fluentui/react-components';
import { Section } from './shared';
import { readNotifyWhenReady, setNotifyWhenReady } from '../notifyPref';

/* Finished replies, failures and approval requests, said while Primnox is not in front. */
export function NotificationsSection() {
  const [on, setOn] = useState(readNotifyWhenReady);
  return (
    <Section
      title="Notifications"
      lead="Say so when a reply is ready, fails or needs your approval while Primnox is in the background. Only the chat's title is shown, never the reply."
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
  );
}
