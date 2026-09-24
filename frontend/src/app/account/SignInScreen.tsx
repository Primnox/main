import { useState, type FormEvent } from 'react';
import {
  Body1,
  Button,
  Caption1,
  Divider,
  Field,
  Input,
  Link,
  MessageBar,
  MessageBarBody,
  Spinner,
  Title2,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { PrimnoxMark } from '@primnox/ui';
import { api, friendlyError, type Account } from '../../lib/crs';
import { useAccount } from './context';

const useStyles = makeStyles({
  panel: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'stretch',
    gap: tokens.spacingVerticalL,
    width: 'min(400px, 100%)',
    marginInline: 'auto',
  },
  head: { display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: tokens.spacingVerticalS },
  lead: { color: tokens.colorNeutralForeground2 },
  form: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM },
  actions: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: tokens.spacingHorizontalS },
  waiting: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, color: tokens.colorNeutralForeground2 },
  fine: { color: tokens.colorNeutralForeground3 },
  link: { wordBreak: 'break-all' },
});

type Mode = 'signin' | 'signup';

/* The whole window, until someone has signed in once — the same account as
 * Primnox on the web, the same two ways in: email and password (or create an
 * account), and Continue with GitHub. After the first sign-in the app opens
 * straight into chats, online or not; this screen never comes back unless
 * they sign out.
 *
 * The password leaves this component exactly once, in the request to the
 * local backend. It is cleared as soon as that request settles. */
export function SignInScreen() {
  const styles = useStyles();
  const { account, setAccount } = useAccount();
  const [mode, setMode] = useState<Mode>('signin');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState<'password' | 'github' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  /* A browser sign-in that failed is still in the account when this screen
     re-renders. Once someone has moved on to the password form it is history,
     not news — but a *new* failure (or the same one from a fresh attempt)
     must still be shown, so what's dismissed is the message, not the idea. */
  const [dismissed, setDismissed] = useState<string | null>(null);

  const githubWaiting = account.pending?.status === 'pending';
  const githubFailed = account.pending?.status === 'failed' ? account.pending.error : null;
  const movedOn = () => githubFailed && setDismissed(githubFailed);

  const act = async (kind: 'password' | 'github', fn: () => Promise<Account>) => {
    setBusy(kind);
    setError(null);
    setNotice(null);
    if (kind === 'github') setDismissed(null);   // this attempt's ending is news again
    try {
      const next = await fn();
      if (next.notice) {
        setNotice(next.notice);
        setMode('signin');
      }
      setAccount(next);
    } catch (e) {
      setError(friendlyError(e));
    } finally {
      setBusy(null);
      if (kind === 'password') setPassword('');
    }
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!email.trim() || !password || busy) return;
    void act('password', () =>
      mode === 'signup' ? api.signupPassword(email.trim(), password) : api.signinPassword(email.trim(), password),
    );
  };

  return (
    <div className={styles.panel}>
      <div className={styles.head}>
        <PrimnoxMark size={40} />
        <Title2 as="h1">{mode === 'signup' ? 'Create your Primnox account' : 'Sign in to Primnox'}</Title2>
        <Body1 className={styles.lead}>
          One account for Primnox here and on the web. You sign in once — after that Primnox opens straight into your
          chats, even offline.
        </Body1>
      </div>

      {githubWaiting ? (
        <>
          <div className={styles.waiting} role="status">
            <Spinner size="tiny" />
            <Body1>Finish signing in with GitHub in your browser…</Body1>
          </div>
          {/* The backend reports the address when it could not open a browser
              itself — on a machine with no default browser the spinner above
              would otherwise be the whole story, for ever. */}
          {account.pending?.url && (
            <MessageBar intent="info" layout="multiline">
              <MessageBarBody>
                Primnox couldn't open your browser. Open this address yourself:{' '}
                <Link className={styles.link} href={account.pending.url} target="_blank" rel="noreferrer">
                  {account.pending.url}
                </Link>
              </MessageBarBody>
            </MessageBar>
          )}
          <div className={styles.actions}>
            <Button onClick={() => act('github', api.signinGithub)} disabled={busy !== null}>
              Open the browser again
            </Button>
            <Button appearance="subtle" onClick={() => act('github', api.signinCancel)} disabled={busy !== null}>
              Cancel
            </Button>
          </div>
        </>
      ) : (
        <>
          <form className={styles.form} onSubmit={submit} noValidate>
            <Field label="Email" required>
              <Input
                type="email"
                name="email"
                value={email}
                autoComplete="email"
                /* The first thing anyone does here is type an address. */
                autoFocus
                onChange={(_, d) => {
                  setEmail(d.value);
                  movedOn();
                }}
                disabled={busy !== null}
              />
            </Field>
            <Field
              label="Password"
              required
              hint={mode === 'signup' ? 'At least 6 characters. You’ll use it on the web too.' : undefined}
            >
              <Input
                type="password"
                name="password"
                value={password}
                autoComplete={mode === 'signup' ? 'new-password' : 'current-password'}
                onChange={(_, d) => {
                  setPassword(d.value);
                  movedOn();
                }}
                disabled={busy !== null}
              />
            </Field>
            <Button
              appearance="primary"
              size="large"
              type="submit"
              disabled={busy !== null || !email.trim() || !password}
            >
              {busy === 'password'
                ? mode === 'signup'
                  ? 'Creating account…'
                  : 'Signing in…'
                : mode === 'signup'
                  ? 'Create account'
                  : 'Sign in'}
            </Button>
          </form>

          <Divider>or</Divider>

          <Button size="large" disabled={busy !== null} onClick={() => act('github', api.signinGithub)}>
            {busy === 'github' ? 'Opening your browser…' : 'Continue with GitHub'}
          </Button>

          <Caption1>
            {mode === 'signup' ? 'Have an account? ' : 'New here? '}
            <Link
              as="button"
              inline
              /* Switching mid-request would relabel the button under a request
                 already on its way, and the answer would land on the wrong screen. */
              disabled={busy !== null}
              onClick={() => {
                setMode(mode === 'signup' ? 'signin' : 'signup');
                setError(null);
                setNotice(null);
              }}
            >
              {mode === 'signup' ? 'Sign in' : 'Create an account'}
            </Link>
          </Caption1>
        </>
      )}

      {githubFailed && githubFailed !== dismissed && !githubWaiting && (
        <MessageBar intent="warning" layout="multiline">
          <MessageBarBody>{githubFailed}</MessageBarBody>
        </MessageBar>
      )}
      {notice && (
        <MessageBar intent="info" layout="multiline">
          <MessageBarBody>{notice}</MessageBarBody>
        </MessageBar>
      )}
      {error && (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}

      {/* This used to say "signing in doesn't upload anything", which the beta
          check-in made untrue. What it sends is in Settings › Account, where
          it can also be switched off. */}
      <Caption1 className={styles.fine}>
        Your chats stay on this computer. While Primnox is in beta it records that this build is in use — nothing else
        leaves this machine.
      </Caption1>
    </div>
  );
}
