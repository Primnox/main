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
  Title2,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import '@fontsource/instrument-serif/latin-400.css';
import '@fontsource/instrument-serif/latin-400-italic.css';
import { PrimnoxMark, GooSpinner } from '@primnox/ui';
import { api, friendlyError, type Account } from '../../lib/crs';
import { useAccount } from './context';
import { homeMood } from '../face/faceMood';
import { IS_WEB } from '../../lib/platform';
import { Face } from '../face/Face';
import { face, happened } from '../face/engine';

const useStyles = makeStyles({
  /* Two halves with no box round them: its face and a word of welcome, and the form beside
     it. One above the other where there isn't the width. */
  panel: {
    margin: 'auto',
    display: 'grid',
    gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 392px)',
    alignItems: 'center',
    gap: 'clamp(32px, 6vw, 96px)',
    width: 'min(1080px, 100%)',
    '@media (max-width: 900px)': { gridTemplateColumns: 'minmax(0, 420px)', justifyContent: 'center', gap: tokens.spacingVerticalXL },
  },
  hello: { display: 'flex', flexDirection: 'column', alignItems: 'center', textAlign: 'center', minWidth: 0 },
  face: {
    width: 'min(560px, 100%)',
    height: 'clamp(150px, 46vh, 380px)',
    '@media (max-width: 900px)': { height: 'clamp(120px, 26vh, 210px)' },
    '@media (max-width: 900px) and (max-height: 620px)': { display: 'none' },
  },
  mark: { display: 'grid', placeItems: 'center', height: '100%' },
  greeting: {
    margin: 0,
    fontFamily: "'Instrument Serif', Georgia, serif",
    fontWeight: 400,
    fontSize: 'clamp(40px, 5vw, 68px)',
    lineHeight: 1.05,
    letterSpacing: '-0.005em',
    color: tokens.colorNeutralForeground1,
    '@media (max-width: 900px)': { display: 'none' },
  },
  motto: { marginTop: tokens.spacingVerticalS, color: tokens.colorNeutralForeground3, '@media (max-width: 900px)': { display: 'none' } },
  side: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalL, minWidth: 0 },
  head: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS },
  title: { margin: 0 },
  lead: { color: tokens.colorNeutralForeground2 },
  peek: { minWidth: 0 },
  form: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM },
  actions: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: tokens.spacingHorizontalS },
  waiting: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, color: tokens.colorNeutralForeground2 },
  fine: { color: tokens.colorNeutralForeground3 },
  link: { wordBreak: 'break-all' },
});

type Mode = 'signin' | 'signup';

/* GitHub's own mark, from primer/octicons (mark-github-16.svg). Fluent ships
   no brand icons, and a "Continue with GitHub" button without the mark looked
   unfinished beside every other sign-in page people know. */
function GitHubMark() {
  return (
    <svg width="20" height="20" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
      <path d="M6.766 11.328c-2.063-.25-3.516-1.734-3.516-3.656 0-.781.281-1.625.75-2.188-.203-.515-.172-1.609.063-2.062.625-.078 1.468.25 1.968.703.594-.187 1.219-.281 1.985-.281.765 0 1.39.094 1.953.265.484-.437 1.344-.765 1.969-.687.218.422.25 1.515.046 2.047.5.593.766 1.39.766 2.203 0 1.922-1.453 3.375-3.547 3.64.531.344.89 1.094.89 1.954v1.625c0 .468.391.734.86.547C13.781 14.359 16 11.53 16 8.03 16 3.61 12.406 0 7.984 0 3.563 0 0 3.61 0 8.031a7.88 7.88 0 0 0 5.172 7.422c.422.156.828-.125.828-.547v-1.25c-.219.094-.5.156-.75.156-1.031 0-1.64-.562-2.078-1.609-.172-.422-.36-.672-.719-.719-.187-.015-.25-.093-.25-.187 0-.188.313-.328.625-.328.453 0 .844.281 1.25.86.313.452.64.655 1.031.655s.641-.14 1-.5c.266-.265.47-.5.657-.656" />
    </svg>
  );
}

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
  const [shown, setShown] = useState(false);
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

  const typed = () => {
    movedOn();
    setError(null); // it was about what stood there before
    face.poke(0.25);
    happened('listening', 1400);
  };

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
      happened('error', 1800);
    } finally {
      setBusy(null);
      if (kind === 'password') {
        setPassword('');
        setShown(false);
      }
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
      <div className={styles.hello}>
        <div className={styles.face} onPointerDown={() => face.poke()}>
          <Face
            mood={githubWaiting ? 'waiting' : busy ? 'thinking' : homeMood()}
            width="100%"
            height="100%"
            zoom={1.3}
            rank={5}
            fallback={<span className={styles.mark} aria-hidden="true"><PrimnoxMark size={96} intro /></span>}
          />
        </div>
        <p className={styles.greeting} aria-hidden="true">
          {mode === 'signup' ? <>Nice to <em>meet</em> you.</> : <>Who are <em>you</em>?</>}
        </p>
        <Body1 className={styles.motto}>Think. Create. Explore.</Body1>
      </div>
      <div className={styles.side}>
      <div className={styles.head}>
        <Title2 as="h1" className={styles.title}>
          {mode === 'signup' ? 'Create your Primnox account' : 'Sign in to Primnox'}
        </Title2>
        <Body1 className={styles.lead}>
          {IS_WEB
            ? 'One account for Primnox here and in the desktop app. Your chats follow you to any browser you sign in on.'
            : 'One account for Primnox here and on the web. Sign in once and Primnox opens straight into your chats, even offline.'}
        </Body1>
      </div>

      {githubWaiting ? (
        <>
          {error && (
            <MessageBar intent="error" layout="multiline">
              <MessageBarBody>{error}</MessageBarBody>
            </MessageBar>
          )}
          <div className={styles.waiting} role="status">
            <GooSpinner size="tiny" />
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
            {/* Both fields are plainly needed, so no asterisks: two red marks on
                a two-field form were noise. `required` stays on the inputs for
                assistive tech; the button stays off until both are filled. */}
            <Field label="Email">
              <Input
                size="large"
                required
                type="email"
                name="email"
                value={email}
                autoComplete="email"
                /* The first thing anyone does here is type an address. */
                autoFocus
                onChange={(_, d) => {
                  setEmail(d.value);
                  typed();
                }}
                disabled={busy !== null}
              />
            </Field>
            <Field
              label="Password"
              hint={mode === 'signup' ? 'At least 6 characters. You’ll use it on the web too.' : undefined}
            >
              <Input
                size="large"
                required
                type={shown ? 'text' : 'password'}
                contentAfter={
                  password ? (
                    <Button size="small" appearance="transparent" className={styles.peek} aria-label={shown ? 'Hide password' : 'Show password'} aria-pressed={shown} onClick={() => setShown(!shown)}>
                      {shown ? 'Hide' : 'Show'}
                    </Button>
                  ) : undefined
                }
                name="password"
                value={password}
                autoComplete={mode === 'signup' ? 'new-password' : 'current-password'}
                onChange={(_, d) => {
                  setPassword(d.value);
                  typed();
                }}
                disabled={busy !== null}
              />
            </Field>
            {/* Above the button, beside what it is about: under "Continue with GitHub" it was off the screen. */}
            {error && (
              <MessageBar intent="error" layout="multiline">
                <MessageBarBody>{error}</MessageBarBody>
              </MessageBar>
            )}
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

          {/* Primnox Web signs in with email only: GitHub sign-in isn't set up
              for its Supabase project (web/client never offered it). */}
          {!IS_WEB && (
            <>
              {/* strong: the default stroke is invisible on the dark card, leaving "or" floating. */}
              <Divider appearance="strong">or</Divider>

              <Button size="large" icon={<GitHubMark />} disabled={busy !== null} onClick={() => act('github', api.signinGithub)}>
                {busy === 'github' ? 'Opening your browser…' : 'Continue with GitHub'}
              </Button>
            </>
          )}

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
      {/* This used to say "signing in doesn't upload anything", which the beta
          check-in made untrue. What it sends is in Settings › Account, where
          it can also be switched off. */}
      <Caption1 className={styles.fine}>
        {IS_WEB
          ? 'Your chats are encrypted before they\u2019re saved. For a passphrase only you know, turn one on in Settings.'
          : 'Your chats are kept on this computer. They leave it only when you pick a cloud model or turn on backup. While Primnox is in beta it also records that this build is in use.'}
      </Caption1>
      </div>
    </div>
  );
}
