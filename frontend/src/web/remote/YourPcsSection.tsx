/* Settings › Account on Primnox Web: this account's PCs that are online, and
 * a button to use one. Using a PC reloads the tab into the desktop's own
 * interface, answered by that PC (web/remote/backend.ts). */
import { useEffect, useState } from 'react';
import { Button, Caption1, Text, makeStyles, tokens } from '@fluentui/react-components';
import { Section, StatusDot } from '../../app/settings/shared';
import { relay, remoteUid } from './hub';
import { switchTo } from './using';

const useStyles = makeStyles({
  list: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS, marginTop: tokens.spacingVerticalM },
  row: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`,
    borderRadius: tokens.borderRadiusLarge,
    backgroundColor: tokens.colorNeutralBackground1,
    border: '1px solid var(--pnx-edge, rgba(255,255,255,.07))',
  },
  text: { display: 'flex', flexDirection: 'column', flexGrow: 1, minWidth: 0 },
  dim: { color: tokens.colorNeutralForeground3 },
});

/** "since 9:40", or the date when it isn't today. */
function since(ms: number): string {
  const d = new Date(ms);
  const today = new Date().toDateString() === d.toDateString();
  return today
    ? d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
    : d.toLocaleDateString([], { day: 'numeric', month: 'short' });
}

export function YourPcsSection() {
  const styles = useStyles();
  const client = relay();
  const uid = remoteUid();
  const [, bump] = useState(0);
  useEffect(() => {
    if (!client) return;
    const off = client.subscribe(() => bump((n) => n + 1));
    void client.start();
    return () => {
      off();
    };
  }, [client]);
  if (!client || !uid) return null;
  const desks = client.desks;
  return (
    <Section
      boxed
      title="Your PCs"
      lead="Use a PC that runs Primnox, from this browser: its chats, Code sessions and models, all running on it. It shows here while it’s on, Primnox is open, and remote control is on in its Settings › Account."
    >
      <div className={styles.list} role="status">
        {!client.connected && !client.error && <Caption1 className={styles.dim}>Looking for your PCs…</Caption1>}
        {client.error && <Caption1>{client.error}</Caption1>}
        {client.connected && desks.length === 0 && (
          <Caption1 className={styles.dim}>
            None of your PCs are online. On the PC, open Primnox, sign in with this same account, and turn on remote control in
            Settings › Account.
          </Caption1>
        )}
        {desks.map((d) => (
          <div key={d.device} className={styles.row}>
            <StatusDot tone="ok" />
            <div className={styles.text}>
              <Text weight="semibold" truncate wrap={false}>
                {d.name}
              </Text>
              <Caption1 className={styles.dim}>Online since {since(d.since)}</Caption1>
            </div>
            <Button appearance="primary" onClick={() => switchTo({ uid, device: d.device, name: d.name })}>
              Use this PC
            </Button>
          </div>
        ))}
      </div>
    </Section>
  );
}
