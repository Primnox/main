import { useState } from 'react';
import {
  Body1,
  Button,
  Caption1,
  MessageBar,
  MessageBarBody,
  Spinner,
  Title2,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { CheckmarkRegular, CopyRegular, OpenRegular } from '@fluentui/react-icons';
import { PrimnoxMark } from '@primnox/ui';
import { ApiError, api, type Account } from '../../lib/crs';
import { COPY_FEEDBACK_MS, useAccount } from './context';

const useStyles = makeStyles({
  panel: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'flex-start',
    gap: tokens.spacingVerticalL,
    width: 'min(440px, 100%)',
  },
  lead: { color: tokens.colorNeutralForeground2 },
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
  fine: { color: tokens.colorNeutralForeground3 },
});

/* What each way a sign-in can end without a sign-in looks like, and what to
   do about it. `disabled` is Primnox's own misconfiguration, so it says so
   rather than implying the user did something wrong. */
const ENDINGS: Record<string, { text: string; retry: string | null }> = {
  expired: { text: 'That code expired before it was approved.', retry: 'Get a new code' },
  denied: { text: 'You cancelled on GitHub.', retry: 'Try again' },
  disabled: {
    text: "Sign-in isn't switched on for this build of Primnox. This is a setup problem on Primnox's side, not something you did.",
    // Still retryable: the fix is a setting on GitHub, and it takes effect
    // without a new build.
    retry: 'Try again',
  },
  failed: { text: 'Signing in didn\'t finish.', retry: 'Try again' },
};

const errorText = (e: unknown) => {
  if (e instanceof ApiError && e.code === 'github_unreachable') {
    return "Can't reach GitHub. Primnox needs the internet once, to sign you in — check your connection and try again.";
  }
  return e instanceof Error ? e.message : 'Something went wrong. Try again.';
};

/* The code and the two things to do with it. Shared by the sign-in screen and
 * Settings › Account (signing in again after GitHub dropped the session). */
export function DeviceCodePanel({ account, onChange }: { account: Account; onChange: (a: Account) => void }) {
  const styles = useStyles();
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const device = account.device;
  if (!device || device.status !== 'pending') return null;

  const act = async (fn: () => Promise<Account>) => {
    setError(null);
    try {
      onChange(await fn());
    } catch (e) {
      setError(errorText(e));
    }
  };

  return (
    <>
      <Body1>
        Open GitHub and enter this code. Primnox gets your name and avatar — nothing is posted, and no repository is
        touched unless you turn on backup.
      </Body1>
      <div className={styles.code} aria-label={`Sign-in code ${device.user_code.split('').join(' ')}`}>
        {device.user_code}
      </div>
      <div className={styles.actions}>
        <Button appearance="primary" icon={<OpenRegular />} onClick={() => act(api.signinOpen)}>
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
        <Button appearance="subtle" onClick={() => act(api.signinCancel)}>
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

/* The whole window, until someone has signed in once. After that the app
 * opens straight into chats, online or not — this screen never comes back
 * unless they sign out. */
export function SignInScreen() {
  const styles = useStyles();
  const { account, setAccount } = useAccount();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const start = async () => {
    setBusy(true);
    setError(null);
    try {
      setAccount(await api.signinStart());
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  const pending = account.device?.status === 'pending';
  const ending = !pending && account.device ? ENDINGS[account.device.status] : null;

  return (
    <div className={styles.panel}>
      <PrimnoxMark size={40} />
      <Title2 as="h1">Sign in to Primnox</Title2>
      {pending ? (
        <DeviceCodePanel account={account} onChange={setAccount} />
      ) : (
        <>
          <Body1 className={styles.lead}>
            Primnox uses your GitHub account to know it's you. You sign in once — after that it opens straight into your
            chats, even offline.
          </Body1>
          {ending && (
            <MessageBar intent={account.device?.status === 'disabled' ? 'error' : 'warning'} layout="multiline">
              <MessageBarBody>{ending.text}</MessageBarBody>
            </MessageBar>
          )}
          {error && (
            <MessageBar intent="error" layout="multiline">
              <MessageBarBody>{error}</MessageBarBody>
            </MessageBar>
          )}
          {(!ending || ending.retry) && (
            <Button appearance="primary" size="large" disabled={busy} onClick={start}>
              {busy ? 'Contacting GitHub…' : ending?.retry ?? (error ? 'Retry' : 'Sign in with GitHub')}
            </Button>
          )}
          <Caption1 className={styles.fine}>Your chats stay on this computer. Signing in doesn't upload anything.</Caption1>
        </>
      )}
    </div>
  );
}
