/* Primnox Web's sign-in, laid out as the desktop app's (app/account/SignInScreen.tsx): the drop
 * and a word of welcome on one side, email and password together on the other. It used to be
 * a two-card film, email then password, unlike the desktop people also use (2026-12-20). The
 * desktop's "Continue with GitHub" isn't here: GitHub sign-in isn't set up for the account
 * service yet, and a button that can only fail is worse than none.
 *
 * Nothing here says whether an account exists: a wrong email and a wrong password read the
 * same, and "Forgot your password?" says the same thing either way. */
import { useRef, useState, type FormEvent } from 'react';
import {
  Body1,
  Button,
  Caption1,
  Field,
  Input,
  Link,
  MessageBar,
  MessageBarBody,
  Title2,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import '@fontsource/instrument-serif/latin-400.css';
import '@fontsource/instrument-serif/latin-400-italic.css';
import type { Session } from './engine/session';
import { signInError } from './account';
import { Drop } from '../app/Drop';
import { happened, homeMood } from '../app/dropMood';
import { useSignInStyles } from '../app/account/SignInScreen';

const useFrame = makeStyles({
  /* The desktop's sign-in frame (AccountGate.tsx), without its title bar. */
  frame: {
    display: 'flex',
    minHeight: ['100vh', '100dvh'],
    width: '100%',
    backgroundColor: tokens.colorNeutralBackground3,
    color: tokens.colorNeutralForeground1,
    padding: `${tokens.spacingVerticalXXXL} ${tokens.spacingHorizontalXXL}`,
    boxSizing: 'border-box',
  },
  // The links in it were 16 px tall: hard to hit with a thumb. The padding is taken back outside, so nothing moves.
  quiet: {
    display: 'flex', flexWrap: 'wrap', gap: tokens.spacingHorizontalL,
    '& button': { paddingBlock: '12px', marginBlock: '-12px' },
  },
});

export const MIN_SECRET = 8;
const looksLikeEmail = (s: string) => /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(s.trim());

export function WebSignIn({
  client,
  onDone,
  note,
  resetRedirect,
}: {
  client: Session;
  /** Signed in; true when the account was just made. */
  onDone: (isNew: boolean) => void;
  /** Something to say first, such as a reset link that expired. */
  note?: string;
  resetRedirect: () => string;
}) {
  const styles = useSignInStyles();
  const frame = useFrame();
  const panelRef = useRef<HTMLDivElement>(null);
  const [mode, setMode] = useState<'signin' | 'signup'>('signin');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [shown, setShown] = useState(false);
  const [busy, setBusy] = useState<'password' | 'reset' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(note ?? null);
  /** The email a reset link went to, for "Send it again". */
  const [sentTo, setSentTo] = useState<string | null>(null);

  const fail = (text: string) => {
    setError(text);
    happened('error', 1800);
  };

  const forgot = async () => {
    if (busy) return;
    if (!looksLikeEmail(email)) return fail('Type your email above first, then press Forgot your password? again.');
    setBusy('reset');
    setError(null);
    try {
      await client.auth.requestPasswordReset(email.trim(), resetRedirect());
      setNotice(
        sentTo === email.trim()
          ? 'Sent again.'
          : `If there\u2019s a Primnox account for ${email.trim()}, a link to choose a new password is on its way. It can take a minute, and it may be in spam.`,
      );
      setSentTo(email.trim());
    } catch (err) {
      const m = err instanceof Error ? err.message : '';
      if (/after \d+ seconds|rate limit|too many/i.test(m)) setNotice('A link was sent a moment ago. Wait a minute before asking for another.');
      else fail('That didn\u2019t go through. Check your connection, then try again.');
    } finally {
      setBusy(null);
    }
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    if (!looksLikeEmail(email)) return fail('That doesn\u2019t look like an email address.');
    if (!password) return fail('Type your password.');
    if (mode === 'signup' && password.length < MIN_SECRET) return fail('That\u2019s a little short. Use at least 8 characters.');
    setBusy('password');
    setError(null);
    setNotice(null);
    try {
      if (mode === 'signin') await client.auth.signInWithPassword(email.trim(), password);
      else await client.auth.signUpWithPassword(email.trim(), password);
      onDone(mode === 'signup');
    } catch (err) {
      const m = err instanceof Error ? err.message : '';
      if (mode === 'signup' && /check your email/i.test(m)) {
        setMode('signin');
        setNotice(`Check ${email.trim()}. The link in that email signs you in.`);
        return;
      }
      // Wrong email or wrong password read the same: nothing here says which accounts exist.
      fail(/invalid login credentials/i.test(m) ? 'That email and password don\u2019t match. Try again.' : signInError(err));
    } finally {
      setBusy(null);
      setPassword('');
      setShown(false);
    }
  };

  const signup = mode === 'signup';
  return (
    <main className={mergeClasses('pnx-aurora', frame.frame)}>
      <div className={styles.panel} ref={panelRef}>
        <div className={styles.hello}>
          <Drop root={panelRef} mood={busy === 'password' ? 'thinking' : homeMood()} className={styles.drop} />
          <p className={styles.greeting} aria-hidden="true">
            {signup ? <>Nice to <em>meet</em> you.</> : <>Who are <em>you</em>?</>}
          </p>
          <Body1 className={styles.motto}>Think. Create. Explore.</Body1>
        </div>
        <div className={styles.side}>
          <div className={styles.head}>
            <Title2 as="h1" className={styles.title}>
              {signup ? 'Create your Primnox account' : 'Sign in to Primnox'}
            </Title2>
            <Body1 className={styles.lead}>
              One account for Primnox here and in the desktop app. Your chats follow you to any browser you sign in on.
            </Body1>
          </div>

          <form className={styles.form} onSubmit={submit} noValidate>
            <Field label="Email">
              <Input
                size="large"
                required
                type="email"
                name="email"
                value={email}
                autoComplete="username"
                autoFocus
                onChange={(_, d) => {
                  setEmail(d.value);
                  setError(null);
                }}
                disabled={busy !== null}
              />
            </Field>
            <Field label="Password" hint={signup ? 'At least 8 characters. You\u2019ll use it in the desktop app too.' : undefined}>
              <Input
                size="large"
                required
                type={shown ? 'text' : 'password'}
                name="password"
                value={password}
                autoComplete={signup ? 'new-password' : 'current-password'}
                contentAfter={
                  password ? (
                    <Button size="small" appearance="transparent" className={styles.peek} aria-label={shown ? 'Hide password' : 'Show password'} aria-pressed={shown} onClick={() => setShown(!shown)}>
                      {shown ? 'Hide' : 'Show'}
                    </Button>
                  ) : undefined
                }
                onChange={(_, d) => {
                  setPassword(d.value);
                  setError(null);
                }}
                disabled={busy !== null}
              />
            </Field>
            {error && (
              <MessageBar intent="error" layout="multiline">
                <MessageBarBody>{error}</MessageBarBody>
              </MessageBar>
            )}
            <Button appearance="primary" size="large" type="submit" disabled={busy !== null || !email.trim() || !password}>
              {busy === 'password' ? (signup ? 'Creating account\u2026' : 'Signing in\u2026') : signup ? 'Create account' : 'Sign in'}
            </Button>
          </form>

          <div className={frame.quiet}>
            <Caption1>
              {signup ? 'Have an account? ' : 'New here? '}
              <Link
                as="button"
                inline
                disabled={busy !== null}
                onClick={() => {
                  setMode(signup ? 'signin' : 'signup');
                  setError(null);
                  setNotice(null);
                }}
              >
                {signup ? 'Sign in' : 'Create an account'}
              </Link>
            </Caption1>
            {!signup && (
              <Caption1>
                <Link as="button" inline disabled={busy !== null} onClick={() => void forgot()}>
                  {busy === 'reset' ? 'Sending\u2026' : sentTo ? 'Send the link again' : 'Forgot your password?'}
                </Link>
              </Caption1>
            )}
          </div>

          {notice && (
            <MessageBar intent="info" layout="multiline">
              <MessageBarBody>{notice}</MessageBarBody>
            </MessageBar>
          )}
          <Caption1 className={styles.fine}>
            Your chats are encrypted before they{'\u2019'}re saved. For a passphrase only you know, turn one on in Settings.
          </Caption1>
        </div>
      </div>
    </main>
  );
}
