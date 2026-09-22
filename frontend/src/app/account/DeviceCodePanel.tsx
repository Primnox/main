import { useState } from 'react';
import { Body1, Button, Caption1, MessageBar, MessageBarBody, Spinner, makeStyles, tokens } from '@fluentui/react-components';
import { CheckmarkRegular, CopyRegular, OpenRegular } from '@fluentui/react-icons';
import { api, type Account } from '../../lib/crs';
import { COPY_FEEDBACK_MS } from './context';

const useStyles = makeStyles({
  code: {
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeHero800,
    lineHeight: tokens.lineHeightHero800,
    fontWeight: tokens.fontWeightSemibold,
    letterSpacing: '0.12em',
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalL}`,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    backgroundColor: tokens.colorNeutralBackground1,
    userSelect: 'all',
  },
  actions: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: tokens.spacingHorizontalS },
  waiting: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, color: tokens.colorNeutralForeground2 },
});

/* How each way connecting GitHub can end without a connection reads. The
   `disabled` one is Primnox's own misconfiguration, and says so. */
export const CONNECT_ENDINGS: Record<string, string> = {
  expired: 'That code expired before it was approved. Get a new one.',
  denied: 'You cancelled on GitHub.',
  disabled:
    "Connecting GitHub isn't switched on for this build of Primnox. This is a setup problem on Primnox's side, not something you did.",
  failed: "Connecting GitHub didn't finish. Try again.",
};

/* The code to type into GitHub, and the two things to do with it. Connecting
 * GitHub is for backup only — it never signs anyone in to Primnox. Used by
 * backup setup and Settings › Account. */
export function DeviceCodePanel({ account, onChange }: { account: Account; onChange: (a: Account) => void }) {
  const styles = useStyles();
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const device = account.github.device;
  if (!device || device.status !== 'pending') return null;

  const act = async (fn: () => Promise<Account>) => {
    setError(null);
    try {
      onChange(await fn());
    } catch (e) {
      setError(e instanceof Error ? e.message : 'That didn’t work. Try again.');
    }
  };

  return (
    <>
      <Body1>
        Open GitHub and enter this code. Primnox gets access to one private repository, primnox-data, and nothing else.
      </Body1>
      <div className={styles.code} aria-label={`GitHub code ${device.user_code.split('').join(' ')}`}>
        {device.user_code}
      </div>
      <div className={styles.actions}>
        <Button appearance="primary" icon={<OpenRegular />} onClick={() => act(api.githubOpen)}>
          Open GitHub
        </Button>
        <Button
          icon={copied ? <CheckmarkRegular /> : <CopyRegular />}
          onClick={async () => {
            await navigator.clipboard.writeText(device.user_code);
            setCopied(true);
            window.setTimeout(() => setCopied(false), COPY_FEEDBACK_MS);
          }}
        >
          {copied ? 'Copied' : 'Copy code'}
        </Button>
        <Button appearance="subtle" onClick={() => act(api.githubCancel)}>
          Cancel
        </Button>
      </div>
      <div className={styles.waiting} role="status">
        <Spinner size="tiny" />
        <Caption1>Waiting for you to approve on GitHub…</Caption1>
      </div>
      {error && (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}
    </>
  );
}
