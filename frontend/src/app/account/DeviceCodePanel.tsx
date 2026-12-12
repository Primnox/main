import { useState } from 'react';
import { Body1, Button, Caption1, Link, MessageBar, MessageBarBody, makeStyles, tokens } from '@fluentui/react-components';
import { GooSpinner } from '@primnox/ui';
import { CheckmarkRegular, OpenRegular } from '@fluentui/react-icons';
import { PnxCopy } from '@primnox/ui';
import { api, friendlyError, type Account } from '../../lib/crs';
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
      setError(friendlyError(e));
    }
  };

  const copy = async () => {
    setError(null);
    try {
      /* Not a given: a locked-down clipboard, a headless window or a denied
         permission all reject here, and a Copy button that quietly does
         nothing leaves someone pasting an empty clipboard into GitHub. */
      await navigator.clipboard.writeText(device.user_code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), COPY_FEEDBACK_MS);
    } catch {
      setError(`Primnox couldn't copy the code — type it in by hand: ${device.user_code}`);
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
        <Button icon={copied ? <CheckmarkRegular className="pnx-pop" /> : <PnxCopy />} onClick={copy}>
          {copied ? 'Copied' : 'Copy code'}
        </Button>
        <Button appearance="subtle" onClick={() => act(api.githubCancel)}>
          Cancel
        </Button>
      </div>
      {/* Where the code goes, written out: "Open GitHub" may have opened
          nothing at all, and a code with no address is a dead end. */}
      <Caption1>
        The page is{' '}
        <Link href={device.verification_uri} target="_blank" rel="noreferrer">
          {device.verification_uri.replace(/^https?:\/\//, '')}
        </Link>{' '}
        — open it on any device if it didn't open here.
      </Caption1>
      <div className={styles.waiting} role="status">
        <GooSpinner size="tiny" />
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
