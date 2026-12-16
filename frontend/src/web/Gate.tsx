/* Primnox Web's way in, as a film title sequence.
 *
 *   Who are you?      your email, typed into the frame
 *   Your secret?      your password
 *   Welcome back.     holds while the account opens, then the camera pushes
 *                     in through it and the letterbox opens onto the app
 *
 * Black, moving grain, a vignette and letterbox bars (stage.css). The bars
 * open once and stay for the whole sequence; cards fade up out of black and
 * leave by a hard cut. Under each title one plain line says what it is for, and
 * the way on is right below what you type: in the bottom bar, where it used to be,
 * people looked for it (2026-12-16). Primnox's face is above it all: it wakes with
 * the film, leans in while you type, glitches at a wrong password, and goes with
 * you into the app. Nothing says whether an account exists. A returning visitor
 * never sees any of it.
 *
 * A new account is set up with no passphrase (engine/session.ts, "standard");
 * "One more key." only appears for someone who turned on their own. */
import { useEffect, useRef, useState, useSyncExternalStore, type FormEvent, type ReactNode } from 'react';
import '@fontsource/instrument-serif/latin-400.css';
import '@fontsource/instrument-serif/latin-400-italic.css';
import type { Session } from './engine/session';
import { signInError } from './account';
import './stage.css';
import { PrimnoxMark } from '@primnox/ui';
import { Face } from '../app/face/Face';
import { face, happened } from '../app/face/engine';
import type { Mood } from '../app/face/faceMood';
import { wokeUp } from '../app/face/HomeFace';

/** What went wrong opening or saving the vault, as something to act on. */
export function vaultError(e: unknown): string {
  const m = e instanceof Error ? `${e.name} ${e.message}` : String(e);
  if (/failed to fetch|networkerror|load failed/i.test(m))
    return 'Primnox couldn’t reach its server. Check your connection, then try again. Nothing was changed.';
  if (/\b401\b|invalid token|expired|not authenticated/i.test(m)) return 'Your sign-in expired. Reload the page and sign in again.';
  if (/operationerror|decrypt|wrong|unwrap|invalid mnemonic|checksum/i.test(m))
    return 'That doesn’t unlock this account. Check it and try again, or use your recovery phrase.';
  if (/\b5\d\d\b|internal/i.test(m)) return 'Primnox’s server had a problem. Wait a moment, then try again.';
  return 'That didn’t work. Try again.';
}

/** A hard frame of black between two cards. */
const CUT_MS = 260;
/** "Welcome back." fades up over about a second, then is held long enough to read. */
const WELCOME_HOLD_MS = 1500;
/** The push-in and the bars opening. */
const PUSH_MS = 1400;
/** A reset link comes back to `/?reset=1`; Supabase adds the session (or an
 *  error) after a #. Read before supabase-js consumes the hash (start.ts). */
export type Recovery = { active: boolean; expired: boolean; invite?: boolean };
export function readRecovery(loc: Pick<Location, 'search' | 'hash'>): Recovery {
  const q = new URLSearchParams(loc.search);
  // An invitation (Admin › Invite) lands the same way: signed in, choosing a secret.
  const invite = q.get('invite') === '1';
  const active = q.get('reset') === '1' || invite;
  const expired = active && /(^|[#&])error(_code)?=/.test(loc.hash);
  return invite ? { active, expired, invite } : { active, expired };
}
const clearRecoveryUrl = () => {
  if (typeof window !== 'undefined') window.history.replaceState(null, '', window.location.pathname);
};
const resetRedirect = () => `${window.location.origin}/?reset=1`;
const EXPIRED_LINK = 'That link has expired or was already used. Type your email, then press Forgot your password? for a new one.';

const looksLikeEmail = (s: string) => /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(s.trim());
const reducedMotion = () => typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches;
const later = (ms: number, fn: () => void) => setTimeout(fn, reducedMotion() ? 0 : ms);

/** The screening room: grain, vignette, flicker, the two bars, and Primnox's face. */
function Film({ push = false, mood, children }: { push?: boolean; mood: Mood; children: ReactNode }) {
  return (
    <div className={`cine${push ? ' push' : ''}`}>
      <div className="cine-grain" aria-hidden="true" />
      <div className="cine-vignette" aria-hidden="true" />
      <div className="cine-flicker" aria-hidden="true" />
      <div className="cine-bar top" aria-hidden="true">
        <span className="studio">Primnox</span>
      </div>
      <div className="cine-bar bottom" aria-hidden="true" />
      <div className="cine-body">
        <div className="cine-face" onPointerDown={() => face.poke()} aria-hidden="true">
          <Face
            mood={mood}
            width="100%"
            height="100%"
            zoom={1.3}
            rank={5}
            dark
            fallback={<span className="cine-mark"><PrimnoxMark size={64} intro /></span>}
          />
        </div>
        {/* Holds its room through the cuts, or the face would jump. */}
        <div className="cine-scene">{children}</div>
      </div>
    </div>
  );
}

/** One title card: the title, what it is for, what you type, what happened, the way on. */
function Card({
  title,
  plain,
  lead,
  children,
  sub,
  next,
  actions,
  delay,
  alert = false,
}: {
  title: ReactNode;
  plain: string;
  /** One plain sentence. */
  lead?: ReactNode;
  children?: ReactNode;
  sub?: { kind: 'err' | 'note'; text: string } | null;
  /** The button that goes on. */
  next?: ReactNode;
  /** The quieter ways to go. */
  actions?: ReactNode;
  delay?: number;
  /** The plain sentence is what went wrong: read it out. */
  alert?: boolean;
}) {
  return (
    <div className="cine-card">
      <h1 className="cine-title" aria-label={plain} style={delay !== undefined ? ({ ['--delay' as string]: `${delay}s` } as React.CSSProperties) : undefined}>
        <span aria-hidden="true">{title}</span>
      </h1>
      {lead && (
        <p className="cine-lead" role={alert ? 'alert' : undefined}>
          {lead}
        </p>
      )}
      {children}
      {(children || sub) && (
        <div className="cine-says">
          {sub && (
            <p className={`cine-sub${sub.kind === 'err' ? ' err' : ''}`} role={sub.kind === 'err' ? 'alert' : 'status'} key={sub.text}>
              {sub.text}
            </p>
          )}
        </div>
      )}
      {(next || actions) && (
        <div className="cine-acts">
          {next}
          {actions && <span className="quiet">{actions}</span>}
        </div>
      )}
    </div>
  );
}

/** What you type, in the frame. */
function Typed(props: {
  id: string;
  label: string;
  value: string;
  onChange: (v: string) => void;
  type: 'email' | 'password';
  placeholder: string;
  autoComplete: string;
  bad: boolean;
  busy: boolean;
  /** A new password: say how far it has to go. */
  atLeast?: number;
}) {
  const ref = useRef<HTMLInputElement>(null);
  const [shown, setShown] = useState(false);
  const [caps, setCaps] = useState(false);
  const secret = props.type === 'password';
  const toGo = (props.atLeast ?? 0) - props.value.length;
  useEffect(() => {
    // Once the title has started to show: focus would otherwise scroll mid-fade.
    // preventScroll: focusing scrolled the whole film up and cut off the top bar.
    const t = later(250, () => ref.current?.focus({ preventScroll: true }));
    return () => clearTimeout(t);
  }, []);
  return (
    <div className={`cine-type${props.value ? ' has' : ''}${props.bad ? ' bad' : ''}${props.busy ? ' busy' : ''}`}>
      <label htmlFor={props.id} className="cine-sr">
        {props.label}
      </label>
      <input
        ref={ref}
        id={props.id}
        type={secret && shown ? 'text' : props.type}
        autoCapitalize="none"
        onKeyUp={(e) => secret && setCaps(e.getModifierState?.('CapsLock') ?? false)}
        value={props.value}
        placeholder={props.placeholder}
        autoComplete={props.autoComplete}
        spellCheck={false}
        readOnly={props.busy}
        onChange={(e) => {
          props.onChange(e.target.value);
          face.poke(0.25);
          happened('listening', 1400);
        }}
      />
      <div className="cine-rule" />
      {secret && (
        <div className="cine-peek">
          <span role="status" className={caps ? 'warn' : ''}>
            {caps ? 'Caps Lock is on' : props.atLeast ? (toGo > 0 ? (props.value ? `${toGo} more character${toGo === 1 ? '' : 's'}` : `At least ${props.atLeast} characters`) : 'Long enough') : ''}
          </span>
          {props.value && (
            <button type="button" aria-pressed={shown} onClick={() => setShown(!shown)}>
              {shown ? 'Hide' : 'Show'} password
            </button>
          )}
        </div>
      )}
    </div>
  );
}

type Step = 'email' | 'secret' | 'sent';
const MIN_SECRET = 8;

function SignIn({ client, onDone, note }: { client: Session; onDone: (isNew: boolean) => void; note?: string }) {
  const [mode, setMode] = useState<'signin' | 'signup'>('signin');
  const [step, setStep] = useState<Step>('email');
  const [cut, setCut] = useState(false);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [bad, setBad] = useState(false);
  const [sub, setSub] = useState<{ kind: 'err' | 'note'; text: string } | null>(note ? { kind: 'note', text: note } : null);

  // The same answer whether or not there's an account for that email.
  const forgot = async () => {
    if (busy) return;
    setBusy(true);
    setSub(null);
    try {
      await client.auth.requestPasswordReset(email.trim(), resetRedirect());
      if (step === 'sent') setSub({ kind: 'note', text: 'Sent again.' });
      else cutTo('sent');
    } catch (err) {
      const m = err instanceof Error ? err.message : '';
      setSub(
        /after \d+ seconds|rate limit|too many/i.test(m)
          ? { kind: 'note', text: 'A link was sent a moment ago. Wait a minute before asking for another.' }
          : { kind: 'err', text: 'That didn\u2019t go through. Check your connection, then try again.' },
      );
    } finally {
      setBusy(false);
    }
  };

  const cutTo = (next: Step | null, then?: () => void) => {
    setSub(null);
    setBad(false);
    setCut(true);
    later(CUT_MS, () => {
      if (next) setStep(next);
      setCut(false);
      then?.();
    });
  };
  const nudge = (text: string) => {
    setSub({ kind: 'err', text });
    happened('error', 1800);
    setBad(true);
    setTimeout(() => setBad(false), 460);
  };

  const submit = async (e?: FormEvent) => {
    e?.preventDefault();
    if (busy || cut) return;
    if (step === 'sent') return cutTo('secret');
    if (step === 'email') {
      if (!looksLikeEmail(email)) return nudge('That doesn’t look like an email address.');
      return cutTo('secret');
    }
    if (!password) return nudge('Type your password.');
    if (mode === 'signup' && password.length < MIN_SECRET) return nudge('That’s a little short. Use at least 8 characters.');
    setBusy(true);
    setSub(null);
    try {
      if (mode === 'signin') await client.auth.signInWithPassword(email.trim(), password);
      else await client.auth.signUpWithPassword(email.trim(), password);
      setCut(true);
      later(CUT_MS, () => onDone(mode === 'signup'));
    } catch (err) {
      setBusy(false);
      const m = err instanceof Error ? err.message : '';
      if (mode === 'signup' && /check your email/i.test(m)) {
        setMode('signin');
        setPassword('');
        cutTo('email', () => setSub({ kind: 'note', text: `Check ${email.trim()}. The link in that email signs you in.` }));
        return;
      }
      setPassword('');
      // Wrong email or wrong password read the same: nothing here says which accounts exist.
      nudge(/invalid login credentials/i.test(m) ? 'That email and password don’t match. Try again.' : signInError(err));
    }
  };

  const title =
    step === 'email' ? (
      mode === 'signin' ? (
        <>
          Who are <em>you</em>?
        </>
      ) : (
        <>
          Nice to <em>meet</em> you.
        </>
      )
    ) : mode === 'signin' ? (
      <>
        Your <em>secret</em>?
      </>
    ) : (
      <>
        Choose a <em>secret</em>.
      </>
    );
  const plain = step === 'email' ? (mode === 'signin' ? 'Who are you?' : 'Nice to meet you.') : mode === 'signin' ? 'Your secret?' : 'Choose a secret.';

  const lead =
    step === 'email' ? (
      mode === 'signin' ? 'Sign in to Primnox with your email.' : 'Make your Primnox account. Your email first.'
    ) : (
      <>
        {mode === 'signin' ? 'Password for ' : 'Pick a password for '}
        <b>{email.trim()}</b>.
      </>
    );

  if (cut) return null;
  if (step === 'sent')
    return (
      <form onSubmit={submit} noValidate>
        <Card
          key="sent"
          title={
            <>
              Check your <em>email</em>.
            </>
          }
          plain="Check your email."
          delay={0.15}
          lead={
            <>
              If there’s a Primnox account for <b>{email.trim()}</b>, a link to choose a new password is on its way. It can take a minute, and it may be in spam.
            </>
          }
          sub={sub}
          next={
            <button type="submit" className="go">
              Back to sign in
            </button>
          }
          actions={
            <>
              <button type="button" disabled={busy} onClick={() => void forgot()}>
                {busy ? 'One moment' : 'Send it again'}
              </button>
              <button type="button" onClick={() => cutTo('email')}>
                Use another email
              </button>
            </>
          }
        />
      </form>
    );
  return (
    <form onSubmit={submit} noValidate>
      <Card
        key={`${step}-${mode}`}
        lead={lead}
        title={title}
        plain={plain}
        sub={sub}
        delay={0.15}
        next={
          <button type="submit" className="go" disabled={busy}>
            {busy ? 'One moment' : step === 'email' ? 'Continue' : mode === 'signup' ? 'Create account' : 'Sign in'}
          </button>
        }
        actions={
          step === 'email' ? (
            <button
              type="button"
              onClick={() => {
                setMode(mode === 'signin' ? 'signup' : 'signin');
                setSub(null);
              }}
            >
              {mode === 'signin' ? 'New here? Make an account' : 'Have an account? Sign in'}
            </button>
          ) : (
            <>
              <button type="button" disabled={busy} onClick={() => cutTo('email')}>
                Use another email
              </button>
              {mode === 'signin' && (
                <button type="button" disabled={busy} onClick={() => void forgot()}>
                  Forgot your password?
                </button>
              )}
            </>
          )
        }
      >
        {step === 'email' ? (
          <Typed
            key="email"
            id="cine-email"
            label="Email"
            type="email"
            value={email}
            onChange={(v) => {
              setEmail(v);
              setSub(null);
            }}
            placeholder="email address"
            autoComplete="username"
            bad={bad}
            busy={busy}
          />
        ) : (
          <>
          {/* For the password manager: which account this password is for. */}
          <input className="cine-sr" type="email" name="username" autoComplete="username" value={email.trim()} readOnly tabIndex={-1} aria-hidden="true" />
          <Typed
            key="secret"
            id="cine-password"
            label="Password"
            type="password"
            value={password}
            onChange={(v) => {
              setPassword(v);
              // What was wrong was the one before.
              setSub((was) => (was?.kind === 'err' ? null : was));
            }}
            placeholder="password"
            autoComplete={mode === 'signin' ? 'current-password' : 'new-password'}
            atLeast={mode === 'signup' ? MIN_SECRET : undefined}
            bad={bad}
            busy={busy}
          />
          </>
        )}
      </Card>
    </form>
  );
}

/** Back from a reset email: signed in by the link, choosing the new secret. */
function Reset({ client, onDone, onExpired, invite = false }: { client: Session; onDone: () => void; onExpired: () => void; invite?: boolean }) {
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [bad, setBad] = useState(false);
  const [cut, setCut] = useState(false);
  const [sub, setSub] = useState<{ kind: 'err' | 'note'; text: string } | null>(null);
  const nudge = (text: string) => {
    setSub({ kind: 'err', text });
    happened('error', 1800);
    setBad(true);
    setTimeout(() => setBad(false), 460);
  };

  const submit = async (e?: FormEvent) => {
    e?.preventDefault();
    if (busy) return;
    if (password.length < MIN_SECRET) return nudge('That’s a little short. Use at least 8 characters.');
    setBusy(true);
    setSub(null);
    try {
      await client.auth.updatePassword(password);
      clearRecoveryUrl();
      setCut(true);
      later(CUT_MS, onDone);
    } catch (err) {
      setBusy(false);
      const m = err instanceof Error ? err.message : '';
      if (/session missing|not authenticated|expired|jwt/i.test(m)) return onExpired();
      setPassword('');
      nudge(
        /different from the old|same.*password/i.test(m)
          ? 'That\u2019s your current password. Choose a different one.'
          : /weak|at least|characters/i.test(m)
            ? 'Choose a longer password, at least 8 characters.'
            : signInError(err),
      );
    }
  };

  if (cut) return null;
  return (
    <form onSubmit={submit} noValidate>
      <Card
        title={
          invite ? (
            <>
              Choose a <em>secret</em>.
            </>
          ) : (
            <>
              Choose a new <em>secret</em>.
            </>
          )
        }
        plain={invite ? 'Choose a secret.' : 'Choose a new secret.'}
        sub={sub ?? (invite ? { kind: 'note', text: 'You were invited to Primnox. Pick a password for signing in next time.' } : null)}
        lead="You’ll sign in with it from now on."
        next={
          <button type="submit" className="go" disabled={busy}>
            {busy ? 'One moment' : 'Continue'}
          </button>
        }
      >
        <Typed
          id="cine-new-password"
          label="New password"
          type="password"
          value={password}
          onChange={setPassword}
          placeholder="new password"
          atLeast={MIN_SECRET}
          autoComplete="new-password"
          bad={bad}
          busy={busy}
        />
      </Card>
    </form>
  );
}

/** Only for someone who turned on their own passphrase. */
function Unlock({ client }: { client: Session }) {
  const [words, setWords] = useState(false);
  const [value, setValue] = useState('');
  const [busy, setBusy] = useState(false);
  const [bad, setBad] = useState(false);
  const [sub, setSub] = useState<{ kind: 'err' | 'note'; text: string } | null>(null);

  const submit = async (e?: FormEvent) => {
    e?.preventDefault();
    if (!value.trim() || busy) return;
    setBusy(true);
    setSub(null);
    try {
      if (!words) await client.unlock(value);
      else await client.unlockWithMnemonic(value.trim().toLowerCase().replace(/\s+/g, ' '));
    } catch (err) {
      setBusy(false);
      setValue('');
      setSub({ kind: 'err', text: vaultError(err) });
      happened('error', 1800);
      setBad(true);
      setTimeout(() => setBad(false), 460);
    }
  };

  return (
    <form onSubmit={submit} noValidate>
      <Card
        key={words ? 'words' : 'key'}
        title={
          words ? (
            <>
              Your <em>words</em>.
            </>
          ) : (
            <>
              One more <em>key</em>.
            </>
          )
        }
        plain={words ? 'Your words.' : 'One more key.'}
        sub={sub}
        actions={
          <>
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                setWords(!words);
                setValue('');
                setSub(null);
              }}
            >
              {words ? 'Use your passphrase' : 'Use your recovery words'}
            </button>
            <button type="button" disabled={busy} onClick={() => void client.signOut()}>
              Sign out
            </button>
          </>
        }
        lead={words ? 'The recovery words you wrote down when you turned on your passphrase.' : 'Your chats are locked with a passphrase only you know.'}
        next={
          <button type="submit" className="go" disabled={busy || !value.trim()}>
            {busy ? 'One moment' : 'Unlock'}
          </button>
        }
      >
        {words ? (
          <div className={`cine-type has${bad ? ' bad' : ''}`}>
            <label htmlFor="cine-words" className="cine-sr">
              Recovery phrase
            </label>
            <textarea
              id="cine-words"
              value={value}
              onChange={(e) => setValue(e.target.value)}
              spellCheck={false}
              ref={(el) => el?.focus({ preventScroll: true })}
              placeholder="the twenty-four words, in order"
            />
          </div>
        ) : (
          <Typed
            id="cine-pass"
            label="Passphrase"
            type="password"
            value={value}
            onChange={setValue}
            placeholder=""
            autoComplete="current-password"
            bad={bad}
            busy={busy}
          />
        )}
      </Card>
    </form>
  );
}

export function WebGate({
  client,
  onUnlocked,
  children,
  recovery,
}: {
  client: Session;
  /** Arrived from a password-reset email (readRecovery). */
  recovery?: Recovery;
  /** Runs once the vault is open; resolves when the app may render. */
  onUnlocked: () => Promise<void>;
  children: ReactNode;
}) {
  const auth = useSyncExternalStore(client.auth.subscribe, client.auth.getSnapshot);
  const vault = useSyncExternalStore(client.subscribe, client.getSnapshot);
  const userId = auth.session?.userId ?? null;
  const [vaultFor, setVaultFor] = useState<string | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [askPassphrase, setAskPassphrase] = useState(false);
  const [push, setPush] = useState(false);
  const [ready, setReady] = useState(false);
  /** Signed in on this screen: its own cut plays before the welcome. */
  const [form, setForm] = useState<'none' | 'open' | 'reset' | 'done'>(recovery?.active && !recovery.expired ? 'reset' : 'none');
  const [note, setNote] = useState<string | undefined>(recovery?.expired ? EXPIRED_LINK : undefined);
  if (recovery?.expired && form === 'none') clearRecoveryUrl();
  const [isNew, setIsNew] = useState(false);
  const [awake, setAwake] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => {
      setAwake(true);
      wokeUp();
    }, 4200);
    return () => clearTimeout(t);
  }, []);
  const started = useRef(false);
  const welcomedAt = useRef(0);

  const signedOut = auth.status !== 'loading' && auth.status !== 'authenticated';
  if (signedOut && form === 'none') setForm('open');
  // A reset link that didn't sign anyone in: it expired or was used.
  if (signedOut && form === 'reset') {
    clearRecoveryUrl();
    setNote(EXPIRED_LINK);
    setForm('open');
  }

  // Signed in: open from this browser if it can, and fetch the real vault.
  useEffect(() => {
    if (auth.status !== 'authenticated' || !userId || vaultFor === userId) return;
    let live = true;
    setLoadError(null);
    void (async () => {
      const quick = await client.quickUnlock().catch(() => false);
      try {
        await client.refreshVault();
        if (live) setVaultFor(userId);
      } catch (e) {
        if (live && !quick) setLoadError(vaultError(e));
      }
    })();
    return () => {
      live = false;
    };
  }, [auth.status, userId, vaultFor, client]);

  // No passphrase to ask for: set up a new account, or open one without one.
  useEffect(() => {
    if (vaultFor !== userId || !userId) return;
    let live = true;
    if (vault.vault === 'no-vault') client.createStandard().catch((e) => live && setLoadError(vaultError(e)));
    else if (vault.vault === 'locked') void client.autoUnlock().then((ok) => live && !ok && setAskPassphrase(true));
    return () => {
      live = false;
    };
  }, [vaultFor, userId, vault.vault, client]);

  const signingIn = form === 'open' || form === 'reset';
  useEffect(() => {
    if (vault.vault !== 'unlocked' || vault.pendingRecovery || signingIn || started.current) return;
    started.current = true;
    void onUnlocked().finally(() => {
      // A returning visit that never showed a card goes straight in.
      if (reducedMotion() || (form === 'none' && !askPassphrase)) return setReady(true);
      const shown = welcomedAt.current ? performance.now() - welcomedAt.current : 0;
      setTimeout(() => {
        setPush(true);
        setTimeout(() => setReady(true), PUSH_MS);
      }, Math.max(0, WELCOME_HOLD_MS - shown));
    });
  }, [vault.vault, vault.pendingRecovery, signingIn, form, askPassphrase, onUnlocked]);

  // Same tree shape throughout, so neither the app nor the film remounts: the
  // app is mounted under the film when the push starts, and the film (with its
  // title still in it) pushes in, opens its bars and lifts its black onto it.
  if (ready) return <>{children}</>;

  let scene: ReactNode = null;
  if (auth.status === 'loading') scene = null;
  else if (form === 'reset')
    scene = (
      <Reset
        client={client}
        invite={!!recovery?.invite}
        onDone={() => {
          if (recovery?.invite) setIsNew(true);
          welcomedAt.current = performance.now();
          setForm('done');
        }}
        onExpired={() => {
          clearRecoveryUrl();
          setNote(EXPIRED_LINK);
          void client.auth.signOut().finally(() => setForm('open'));
        }}
      />
    );
  else if (signingIn)
    scene = (
      <SignIn
        client={client}
        note={note}
        onDone={(created) => {
          setIsNew(created);
          welcomedAt.current = performance.now();
          setForm('done');
        }}
      />
    );
  else if (loadError)
    scene = (
      <form
        onSubmit={(e) => {
          e.preventDefault();
          setVaultFor(null);
        }}
      >
        <Card
          title={
            <>
              Not <em>yet</em>.
            </>
          }
          plain="Not yet."
          lead={loadError}
          alert
          next={<button type="submit" className="go">Try again</button>}
        />
      </form>
    );
  else if (vault.vault === 'locked' && askPassphrase) scene = <Unlock client={client} />;
  else if (form === 'done' || askPassphrase) {
    if (!welcomedAt.current) welcomedAt.current = performance.now();
    scene = (
      <Card
        key="welcome"
        delay={0.1}
        title={
          isNew ? (
            <>Welcome.</>
          ) : (
            <>
              Welcome <em>back</em>.
            </>
          )
        }
        plain={isNew ? 'Welcome.' : 'Welcome back.'}
      />
    );
  }

  return (
    <>
      {push ? children : null}
      <Film push={push} mood={loadError ? 'stopped' : form === 'done' ? 'proud' : awake ? 'home' : 'birth'}>{scene}</Film>
    </>
  );
}
