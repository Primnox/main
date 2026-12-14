/* Primnox Web's way in, as a film title sequence.
 *
 *   Who are you?      your email, typed into the frame
 *   Your secret?      your password
 *   Welcome back.     holds while the account opens, then the camera pushes
 *                     in through it and the letterbox opens onto the app
 *
 * Black, moving grain, a vignette and letterbox bars (stage.css). The bars
 * open once and stay for the whole sequence; cards fade up out of black and
 * leave by a hard cut. No labels, counters or hints in the frame: the little
 * there is to click (Continue, Back, Make an account) sits in the bottom bar
 * like a credit. Messages are subtitles. Nothing says whether an account
 * exists. A returning visitor never sees any of it.
 *
 * A new account is set up with no passphrase (engine/session.ts, "standard");
 * "One more key." only appears for someone who turned on their own. */
import { useEffect, useRef, useState, useSyncExternalStore, type FormEvent, type ReactNode } from 'react';
import '@fontsource/instrument-serif/latin-400.css';
import '@fontsource/instrument-serif/latin-400-italic.css';
import type { Session } from './engine/session';
import { signInError } from './account';
import './stage.css';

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
/** "Welcome back." fades up over ~1.6 s, then is held long enough to read. */
const WELCOME_HOLD_MS = 2400;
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
const EXPIRED_LINK = 'That link has expired or was already used. Ask for a new one on the next card.';

const looksLikeEmail = (s: string) => /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(s.trim());
const reducedMotion = () => typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches;
const later = (ms: number, fn: () => void) => setTimeout(fn, reducedMotion() ? 0 : ms);

/** The screening room: grain, vignette, flicker, and the two bars. */
function Film({ push = false, children }: { push?: boolean; children: ReactNode }) {
  return (
    <div className={`cine${push ? ' push' : ''}`}>
      <div className="cine-grain" aria-hidden="true" />
      <div className="cine-vignette" aria-hidden="true" />
      <div className="cine-flicker" aria-hidden="true" />
      <div className="cine-bar top" aria-hidden="true">
        <span className="studio">Primnox</span>
        <span />
      </div>
      <div className="cine-bar bottom" />
      {children}
    </div>
  );
}

/** One title card. `actions` go in the bottom bar, like a credit. */
function Card({
  title,
  plain,
  children,
  sub,
  actions,
  delay,
}: {
  title: ReactNode;
  plain: string;
  children?: ReactNode;
  sub?: { kind: 'err' | 'note'; text: string } | null;
  actions?: ReactNode;
  delay?: number;
}) {
  return (
    <>
      <div className="cine-frame">
        <div className="cine-card">
          <h1 className="cine-title" aria-label={plain} style={delay !== undefined ? ({ ['--delay' as string]: `${delay}s` } as React.CSSProperties) : undefined}>
            <span aria-hidden="true">{title}</span>
          </h1>
          {children}
        </div>
        {sub && (
          <p className={`cine-sub${sub.kind === 'err' ? ' err' : ''}`} role={sub.kind === 'err' ? 'alert' : 'status'} key={sub.text}>
            {sub.text}
          </p>
        )}
      </div>
      {actions && (
        <div className="cine-bar bottom cine-acts">
          <span />
          <span className="acts">{actions}</span>
        </div>
      )}
    </>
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
}) {
  const ref = useRef<HTMLInputElement>(null);
  useEffect(() => {
    // Once the title has started to show: focus would otherwise scroll mid-fade.
    // preventScroll: focusing scrolled the whole film up and cut off the top bar.
    const t = later(600, () => ref.current?.focus({ preventScroll: true }));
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
        type={props.type}
        value={props.value}
        placeholder={props.placeholder}
        autoComplete={props.autoComplete}
        spellCheck={false}
        readOnly={props.busy}
        onChange={(e) => props.onChange(e.target.value)}
      />
      <div className="cine-rule" />
    </div>
  );
}

type Step = 'email' | 'secret';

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
      setSub({ kind: 'note', text: `If there\u2019s a Primnox account for ${email.trim()}, a link to choose a new secret is on its way.` });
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
    setBad(true);
    setTimeout(() => setBad(false), 460);
  };

  const submit = async (e?: FormEvent) => {
    e?.preventDefault();
    if (busy || cut) return;
    if (step === 'email') {
      if (!looksLikeEmail(email)) return nudge('That doesn’t look like an email address.');
      return cutTo('secret');
    }
    if (!password) return nudge('Type your password.');
    if (mode === 'signup' && password.length < 8) return nudge('Use at least 8 characters.');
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
      nudge(/invalid login credentials/i.test(m) ? 'That isn’t right. Try again.' : signInError(err));
    }
  };

  const title =
    step === 'email' ? (
      <>
        Who are <em>you</em>?
      </>
    ) : mode === 'signin' ? (
      <>
        Your <em>secret</em>?
      </>
    ) : (
      <>
        Choose a <em>secret</em>.
      </>
    );
  const plain = step === 'email' ? 'Who are you?' : mode === 'signin' ? 'Your secret?' : 'Choose a secret.';

  if (cut) return null;
  return (
    <form onSubmit={submit} noValidate>
      <Card
        key={`${step}-${mode}`}
        title={title}
        plain={plain}
        sub={sub}
        delay={step === 'email' ? 1.0 : 0.15}
        actions={
          <>
            {step === 'email' ? (
              <button
                type="button"
                onClick={() => {
                  setMode(mode === 'signin' ? 'signup' : 'signin');
                  setSub(null);
                }}
              >
                {mode === 'signin' ? 'Make an account' : 'I have an account'}
              </button>
            ) : (
              <>
                {mode === 'signin' && (
                  <button type="button" disabled={busy} onClick={() => void forgot()}>
                    Forgot your secret?
                  </button>
                )}
                <button type="button" disabled={busy} onClick={() => cutTo('email')}>
                  Back
                </button>
              </>
            )}
            <button type="submit" disabled={busy}>
              {busy ? 'One moment' : step === 'secret' && mode === 'signup' ? 'Create account' : 'Continue'}
            </button>
          </>
        }
      >
        {step === 'email' ? (
          <Typed
            key="email"
            id="cine-email"
            label="Email"
            type="email"
            value={email}
            onChange={setEmail}
            placeholder="email address"
            autoComplete="email"
            bad={bad}
            busy={busy}
          />
        ) : (
          <Typed
            key="secret"
            id="cine-password"
            label="Password"
            type="password"
            value={password}
            onChange={setPassword}
            placeholder=""
            autoComplete={mode === 'signin' ? 'current-password' : 'new-password'}
            bad={bad}
            busy={busy}
          />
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
    setBad(true);
    setTimeout(() => setBad(false), 460);
  };

  const submit = async (e?: FormEvent) => {
    e?.preventDefault();
    if (busy) return;
    if (password.length < 8) return nudge('Use at least 8 characters.');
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
          ? 'That\u2019s your current secret. Choose a different one.'
          : /weak|at least|characters/i.test(m)
            ? 'Choose a longer secret, at least 8 characters.'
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
        sub={sub ?? (invite ? { kind: 'note', text: 'You were invited to Primnox. Pick a secret for signing in next time.' } : null)}
        actions={
          <button type="submit" disabled={busy}>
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
          placeholder=""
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
            <button type="submit" disabled={busy || !value.trim()}>
              Unlock
            </button>
          </>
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
          sub={{ kind: 'err', text: loadError }}
          actions={<button type="submit">Try again</button>}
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
      <Film push={push}>{scene}</Film>
    </>
  );
}
