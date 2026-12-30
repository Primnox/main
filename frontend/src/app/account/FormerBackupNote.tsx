import { useState } from 'react';
import { Body1, Button, Caption1, MessageBar, MessageBarBody, Title2, makeStyles, tokens } from '@fluentui/react-components';
import { PnxOpen } from '@primnox/ui';
import { api, friendlyError, type FormerBackup } from '../../lib/crs';
import { useAccount } from './context';

const useStyles = makeStyles({
  panel: { display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: tokens.spacingVerticalL },
  lead: { color: tokens.colorNeutralForeground2 },
  fine: { color: tokens.colorNeutralForeground3 },
  actions: { display: 'flex', flexWrap: 'wrap', gap: tokens.spacingHorizontalS },
});

const day = (iso: string) => {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? null : new Intl.DateTimeFormat(undefined, { dateStyle: 'long' }).format(d);
};

/* The backup to GitHub was taken out (2026-12-30). Somebody who had one believes that they still do, so it is said once,
 * with the two things that only they can do on GitHub. Nothing of theirs there was touched. */
export function FormerBackupNote({ was }: { was: FormerBackup }) {
  const styles = useStyles();
  const { setAccount } = useAccount();
  const [error, setError] = useState<string | null>(null);
  const last = day(was.last_pushed_at);
  const run = async (what: () => ReturnType<typeof api.account>) => {
    setError(null);
    try {
      setAccount(await what());
    } catch (e) {
      setError(friendlyError(e));
    }
  };
  return (
    <div className={styles.panel}>
      <Title2 as="h1">Backup to GitHub has ended</Title2>
      <Body1 className={styles.lead}>
        Primnox no longer copies your data anywhere. Everything is on this computer, as before, and nothing here was lost.
      </Body1>
      <Body1 className={styles.lead}>
        Your last copy{last && <>, from {last},</>} is still in {was.repo_full_name}, encrypted. It stays there until you
        delete it, and your 12 words still open it: keep them for as long as you keep the copy.
      </Body1>
      <div className={styles.actions}>
        <Button icon={<PnxOpen />} iconPosition="after" onClick={() => void run(() => api.openFormerBackup('repo'))}>
          See the copy
        </Button>
        <Button icon={<PnxOpen />} iconPosition="after" onClick={() => void run(() => api.openFormerBackup('revoke'))}>
          Take away Primnox’s access
        </Button>
      </div>
      <Caption1 className={styles.fine}>
        Primnox has thrown away its key to that repository. To keep a copy of your chats from now on, export them in Settings,
        under Privacy & Security.
      </Caption1>
      {error && (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}
      <Button appearance="primary" onClick={() => void run(api.dismissFormerBackup)}>
        Continue
      </Button>
    </div>
  );
}
