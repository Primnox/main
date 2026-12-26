import { useState } from 'react';
import { Body1, Button, MessageBar, MessageBarBody, Title2, makeStyles, tokens } from '@fluentui/react-components';
import { api, friendlyError } from '../../lib/crs';
import { useAccount } from './context';
import { CONNECT_ENDINGS, DeviceCodePanel } from './DeviceCodePanel';

const useStyles = makeStyles({
  lead: { color: tokens.colorNeutralForeground2 },
  actions: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: tokens.spacingHorizontalS },
});

/* Connecting GitHub on the way to something else: turning backup on, or bringing one back. The gate polls
 * while the code is pending, and whoever shows this goes on once the account arrives connected. */
export function ConnectGitHub({ title, lead, leave, onLeave }: { title: string; lead: string; leave: string; onLeave: () => void }) {
  const styles = useStyles();
  const { account, setAccount } = useAccount();
  const [error, setError] = useState<string | null>(null);
  const device = account.github.device;
  const ended = device && CONNECT_ENDINGS[device.status];

  const connect = async () => {
    setError(null);
    try {
      setAccount(await api.githubConnect());
    } catch (e) {
      setError(friendlyError(e, 'Could not start.'));
    }
  };

  return (
    <>
      <Title2 as="h1">{title}</Title2>
      <Body1 className={styles.lead}>{lead}</Body1>
      {device?.status === 'pending' ? (
        <DeviceCodePanel account={account} onChange={setAccount} />
      ) : (
        <>
          {ended && (
            <MessageBar intent="warning" layout="multiline">
              <MessageBarBody>{ended}</MessageBarBody>
            </MessageBar>
          )}
          <div className={styles.actions}>
            <Button appearance="primary" onClick={connect}>
              Connect GitHub
            </Button>
            <Button appearance="subtle" onClick={onLeave}>
              {leave}
            </Button>
          </div>
        </>
      )}
      {error && (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}
    </>
  );
}
