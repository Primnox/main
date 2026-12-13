/* Primnox Web's way in: the cinematic conversation.
 *
 * No card. One question fills the screen at a time, in huge type, and
 * Primnox speaks in one quiet line above it:
 *
 *   01 IDENTITY  WHO ARE YOU?        email
 *   02 SECRET    A LITTLE SECRET?    password
 *   03 READY     SHALL WE?           sign in
 *                FINALLY. WELCOME BACK.   (holds while the account opens)
 *
 * On Continue the question's words lift away, the next ones rise in with a
 * slight blur, and the underline draws in again. Back keeps what was typed.
 * The password is never shown back (only on the eye, by choice), and nothing
 * here says whether an account exists. Styles: stage.css.
 *
 * A new account is set up with no passphrase (engine/session.ts, "standard");
 * a returning one opens from this browser with no screen at all. The unlock
 * question appears only for someone who turned on their own passphrase. */
import { useEffect, useRef, useState, useSyncExternalStore, type FormEvent, type ReactNode } from 'react';
import { PnxEye20, PnxEyeOff20 } from '@primnox/ui';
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

const LEAVE_MS = 480;
/** The welcome's words take ~1.4 s to rise; then it sits long enough to read. */
const WELCOME_HOLD_MS = 2200;
const looksLikeEmail = (s: string) => /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(s.trim());
const reducedMotion = () => typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches;

/** The question, a word at a time. The last character takes the accent. */
function Q({ text, hello = false }: { text: string; hello?: boolean }) {
  const words = text.split(' ');
  return (
    <h1 className={`pnx-q${hello ? ' hello' : ''}`} aria-label={text}>
      {words.map((w, i) => {
        const last = i === words.length - 1 && /[?.!]$/.test(w);
        return (
          <span className="w" key={`${w}-${i}`} aria-hidden="true">
            <span style={{ ['--i' as string]: i }}>
              {last ? w.slice(0, -1) : w}
              {last && <span className="acc">{w.slice(-1)}</span>}
            </span>
          </span>
        );
      })}
    </h1>
  );
}

/** Primnox's one line. Re-keyed so each new line animates in. */
function Voice({ line }: { line: string }) {
  return (
    <p className="pnx-voice" aria-live="polite">
      <span key={line}>{line}</span>
    </p>
  );
}

function Stage({ step, children, leaving = false }: { step?: string; children: ReactNode; leaving?: boolean }) {
  return (
    <div className={`pnx-stage${leaving ? ' leaving' : ''}`}>
      <div className="pnx-stage-bg" />
      <div className="pnx-stage-grain" />
      <div className="pnx-corner left pnx-brand" aria-hidden="true">
        <b>PRIMNOX</b>
        <span>PERSONAL AI</span>
      </div>
      {step && (
        <div className="pnx-corner right" aria-label={`Step ${step}`}>
          <span className="now">{step.split(' / ')[0]}</span>&nbsp;/&nbsp;{step.split(' / ')[1]}
        </div>
      )}
      {children}
    </div>
  );
}

/** The line you type on, with the eye for secrets. */
function Line(props: {
  id: string;
  label: string;
  value: string;
  onChange: (v: string) => void;
  type: 'email' | 'password';
  placeholder: string;
  autoComplete: string;
  bad: boolean;
  disabled: boolean;
  onCaps?: (on: boolean) => void;
}) {
  const [shown, setShown] = useState(false);
  const ref = useRef<HTMLInputElement>(null);
  useEffect(() => {
    // After the question has risen, not before: focus would scroll mid-animation.
    const t = setTimeout(() => ref.current?.focus(), reducedMotion() ? 0 : 350);
    return () => clearTimeout(t);
  }, []);
  const secret = props.type === 'password';
  return (
    <div className={`pnx-line${props.bad ? ' bad' : ''}`}>
      <label htmlFor={props.id} className="pnx-sr">
        {props.label}
      </label>
      <input
        ref={ref}
        id={props.id}
        type={secret && !shown ? 'password' : props.type === 'email' ? 'email' : 'text'}
        value={props.value}
        placeholder={props.placeholder}
        autoComplete={props.autoComplete}
        spellCheck={false}
        disabled={props.disabled}
        onChange={(e) => props.onChange(e.target.value)}
        onKeyDown={(e) => props.onCaps?.(e.getModifierState?.('CapsLock') ?? false)}
      />
      {secret && (
        <button type="button" className="pnx-eye" aria-label={shown ? 'Hide' : 'Show'} aria-pressed={shown} onClick={() => setShown((s) => !s)}>
          {shown ? <PnxEyeOff20 /> : <PnxEye20 />}
        </button>
      )}
    </div>
  );
}

type Step = 'email' | 'secret' | 'ready';

function SignIn({ client, onDone }: { client: Session; onDone: (fresh: boolean) => void }) {
  const [mode, setMode] = useState<'signin' | 'signup'>('signin');
  const [step, setStep] = useState<Step>('email');
  const [out, setOut] = useState(false);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [bad, setBad] = useState(false);
  const [caps, setCaps] = useState(false);
  const [voice, setVoice] = useState('Everything begins somewhere. Let’s begin with you.');
  const [note, setNote] = useState<{ kind: 'err' | 'ok'; text: string } | null>(null);
  const firstVoice = useRef(true);

  /** Lift the question away, then bring the next one in. */
  const go = (next: Step, line: string) => {
    setNote(null);
    setBad(false);
    if (reducedMotion()) {
      setStep(next);
      setVoice(line);
      return;
    }
    setOut(true);
    setTimeout(() => {
      setStep(next);
      setVoice(line);
      setOut(false);
    }, LEAVE_MS);
  };

  const flinch = (line: string, text?: string) => {
    setBad(true);
    setVoice(line);
    if (text) setNote({ kind: 'err', text });
    setTimeout(() => setBad(false), 450);
  };

  // Primnox answers as you type, not after.
  useEffect(() => {
    if (step === 'email' && !firstVoice.current) {
      setVoice(looksLikeEmail(email) ? 'That looks right.' : 'Let’s start with your email.');
    }
    if (email) firstVoice.current = false;
  }, [email, step]);
  // Once something is typed (or pasted), not on every key.
  const hadPassword = useRef(false);
  useEffect(() => {
    const has = password.length > 0;
    if (step === 'secret' && has && !hadPassword.current)
      setVoice(mode === 'signin' ? 'Take your time.' : 'At least 8 characters. Something only you would pick.');
    hadPassword.current = has;
  }, [password, step, mode]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (busy || out) return;
    if (step === 'email') {
      if (!looksLikeEmail(email)) return flinch('Hmm. That doesn’t look like an email yet.');
      return go('secret', mode === 'signin' ? 'A little secret, then.' : 'Now pick a secret.');
    }
    if (step === 'secret') {
      if (!password) return flinch('Take your time.');
      if (mode === 'signup' && password.length < 8) return flinch('A little longer: at least 8 characters.');
      return go('ready', mode === 'signin' ? 'Everything’s ready.' : 'One account, for the web and the desktop app.');
    }
    setBusy(true);
    setNote(null);
    try {
      if (mode === 'signin') await client.auth.signInWithPassword(email.trim(), password);
      else await client.auth.signUpWithPassword(email.trim(), password);
      setOut(true);
      setTimeout(() => onDone(mode === 'signup'), reducedMotion() ? 0 : LEAVE_MS);
    } catch (err) {
      setBusy(false);
      const m = err instanceof Error ? err.message : '';
      if (mode === 'signup' && /check your email/i.test(m)) {
        setMode('signin');
        setNote({ kind: 'ok', text: `Account made. Open the link we sent to ${email.trim()}, then come back and sign in.` });
        setVoice('Almost there.');
        return;
      }
      // Wrong email or wrong password read the same: nothing here says which accounts exist.
      if (/invalid login credentials/i.test(m)) {
        setPassword('');
        go('secret', 'That’s not quite right.');
        setTimeout(() => setNote({ kind: 'err', text: 'That email and secret don’t match. Try again, or go back to change the email.' }), reducedMotion() ? 0 : LEAVE_MS + 20);
        return;
      }
      flinch('That didn’t go through.', signInError(err));
    }
  };

  const back = () => go(step === 'ready' ? 'secret' : 'email', step === 'ready' ? 'Changed your mind?' : 'Let’s start with your email.');
  const total = '03';
  const meta: Record<Step, { n: string; kicker: string; q: string }> = {
    email: { n: '01', kicker: 'IDENTITY', q: 'Who are you?' },
    secret: { n: '02', kicker: 'SECRET', q: mode === 'signin' ? 'A little secret?' : 'Pick a secret.' },
    ready: { n: '03', kicker: 'READY', q: 'Shall we?' },
  };
  const m = meta[step];

  return (
    <Stage step={`${m.n} / ${total}`}>
      <form className={`pnx-flow${out ? ' out' : ''}`} onSubmit={submit} noValidate>
        <Voice line={voice} />
        <div className="pnx-kicker" key={`k-${step}`}>
          {m.n} — {m.kicker}
        </div>
        <Q key={`q-${step}-${mode}`} text={m.q} />

        {step === 'email' && (
          <Line
            key="email"
            id="pnx-email"
            label="Email"
            type="email"
            value={email}
            onChange={setEmail}
            placeholder="Enter your email address"
            autoComplete="email"
            bad={bad}
            disabled={busy}
          />
        )}
        {step === 'secret' && (
          <Line
            key="secret"
            id="pnx-password"
            label="Password"
            type="password"
            value={password}
            onChange={setPassword}
            placeholder={mode === 'signin' ? 'Your password' : 'Choose a password'}
            autoComplete={mode === 'signin' ? 'current-password' : 'new-password'}
            bad={bad}
            disabled={busy}
            onCaps={setCaps}
          />
        )}
        {step === 'ready' && (
          <dl className="pnx-recap" key="recap">
            <dt>EMAIL</dt>
            <dd>{email.trim()}</dd>
            <dt>SECRET</dt>
            <dd aria-label="Password entered">{'•'.repeat(Math.min(password.length, 12))}</dd>
          </dl>
        )}

        <div className="pnx-under" key={`u-${step}`}>
          <span>
            {note ? (
              <span className={note.kind}>{note.text}</span>
            ) : step === 'secret' && caps ? (
              <span className="warn">Caps Lock is on.</span>
            ) : step !== 'ready' ? (
              <>
                Press <kbd>Enter</kbd> to continue
              </>
            ) : null}
          </span>
          <span className="pnx-links">
            {step !== 'email' && (
              <button type="button" className="pnx-link" onClick={back} disabled={busy}>
                ← Back
              </button>
            )}
            {step === 'email' && (
              <button
                type="button"
                className="pnx-link"
                onClick={() => {
                  setMode(mode === 'signin' ? 'signup' : 'signin');
                  setNote(null);
                  setVoice(mode === 'signin' ? 'New here. Good.' : 'Welcome back, then.');
                }}
              >
                {mode === 'signin' ? 'New here? Make an account' : 'Have an account? Sign in'}
              </button>
            )}
          </span>
        </div>

        <div className="pnx-actions" key={`a-${step}`}>
          <span />
          <button
            type="submit"
            // Step 03 has no field: Enter must still mean "sign in".
            autoFocus={step === 'ready'}
            className={`pnx-cta${step === 'ready' ? ' big' : ''}`}
            disabled={busy || (step === 'email' && !email.trim()) || (step === 'secret' && !password)}
          >
            {busy ? (
              <>
                <span className="spin" aria-hidden="true" /> {mode === 'signin' ? 'SIGNING IN' : 'CREATING'}
              </>
            ) : step === 'ready' ? (
              <>
                {mode === 'signin' ? 'SIGN IN' : 'CREATE ACCOUNT'} <span className="arr">↗</span>
              </>
            ) : (
              <>
                CONTINUE <span className="arr">↗</span>
              </>
            )}
          </button>
        </div>
      </form>
    </Stage>
  );
}

/** Only for someone who turned on their own passphrase. */
function Unlock({ client }: { client: Session }) {
  const [mode, setMode] = useState<'passphrase' | 'words'>('passphrase');
  const [value, setValue] = useState('');
  const [busy, setBusy] = useState(false);
  const [bad, setBad] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [voice, setVoice] = useState('You turned on your own passphrase. It never leaves this browser.');

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!value.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      if (mode === 'passphrase') await client.unlock(value);
      else await client.unlockWithMnemonic(value.trim().toLowerCase().replace(/\s+/g, ' '));
    } catch (err) {
      setError(vaultError(err));
      setVoice('That’s not quite right.');
      setBad(true);
      setTimeout(() => setBad(false), 450);
      setBusy(false);
    }
  };

  return (
    <Stage>
      <form className="pnx-flow" onSubmit={submit} noValidate>
        <Voice line={voice} />
        <div className="pnx-kicker">KEY</div>
        <Q key={mode} text={mode === 'passphrase' ? 'One more key.' : 'Your 24 words.'} />
        {mode === 'passphrase' ? (
          <Line
            key="pass"
            id="pnx-pass"
            label="Passphrase"
            type="password"
            value={value}
            onChange={setValue}
            placeholder="Your passphrase"
            autoComplete="current-password"
            bad={bad}
            disabled={busy}
          />
        ) : (
          <div className={`pnx-line${bad ? ' bad' : ''}`} key="words">
            <label htmlFor="pnx-words" className="pnx-sr">
              Recovery phrase
            </label>
            <textarea id="pnx-words" value={value} onChange={(e) => setValue(e.target.value)} disabled={busy} spellCheck={false} placeholder="word word word…" autoFocus />
          </div>
        )}
        <div className="pnx-under">
          <span>{error ? <span className="err">{error}</span> : null}</span>
          <span className="pnx-links">
            <button
              type="button"
              className="pnx-link"
              disabled={busy}
              onClick={() => {
                setMode(mode === 'passphrase' ? 'words' : 'passphrase');
                setValue('');
                setError(null);
              }}
            >
              {mode === 'passphrase' ? 'Use your recovery words' : 'Use your passphrase'}
            </button>
            <button type="button" className="pnx-link" disabled={busy} onClick={() => void client.signOut()}>
              Sign out
            </button>
          </span>
        </div>
        <div className="pnx-actions">
          <span />
          <button type="submit" className="pnx-cta" disabled={busy || !value.trim()} aria-label="Unlock">
            {busy ? <span className="spin" aria-hidden="true" /> : null} UNLOCK <span className="arr">↗</span>
          </button>
        </div>
      </form>
    </Stage>
  );
}

export function WebGate({
  client,
  onUnlocked,
  children,
}: {
  client: Session;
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
  const [leaving, setLeaving] = useState(false);
  const [ready, setReady] = useState(false);
  /** Signed in on this screen: its own exit plays before the welcome. */
  const [form, setForm] = useState<'none' | 'open' | 'done'>('none');
  const [fresh, setFresh] = useState(false);
  const started = useRef(false);
  const welcomedAt = useRef(0);

  if (auth.status !== 'loading' && auth.status !== 'authenticated' && form === 'none') setForm('open');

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

  const signingIn = form === 'open';
  useEffect(() => {
    if (vault.vault !== 'unlocked' || vault.pendingRecovery || signingIn || started.current) return;
    started.current = true;
    void onUnlocked().finally(() => {
      // A returning visit that never showed a screen goes straight in.
      if (reducedMotion() || form === 'none') return setReady(true);
      // Let WELCOME BACK be read before it spreads and fades into the app.
      const shown = welcomedAt.current ? performance.now() - welcomedAt.current : 0;
      setTimeout(() => {
        setLeaving(true);
        setTimeout(() => setReady(true), 700);
      }, Math.max(0, WELCOME_HOLD_MS - shown));
    });
  }, [vault.vault, vault.pendingRecovery, signingIn, form, onUnlocked]);

  if (ready) return <>{children}</>;
  if (auth.status === 'loading') return <Stage>{null}</Stage>;
  if (signingIn)
    return (
      <SignIn
        client={client}
        onDone={(isNew) => {
          setFresh(isNew);
          welcomedAt.current = performance.now();
          setForm('done');
        }}
      />
    );
  if (loadError)
    return (
      <Stage>
        <form
          className="pnx-flow"
          onSubmit={(e) => {
            e.preventDefault();
            setVaultFor(null);
          }}
        >
          <Voice line="Something got in the way." />
          <Q text="Not quite yet." />
          <div className="pnx-under">
            <span className="err">{loadError}</span>
          </div>
          <div className="pnx-actions">
            <span />
            <button type="submit" className="pnx-cta">
              TRY AGAIN <span className="arr">↗</span>
            </button>
          </div>
        </form>
      </Stage>
    );
  if (vault.vault === 'locked' && askPassphrase) return <Unlock client={client} />;
  // Signed in, the account opening: the welcome holds until the app is ready.
  if (form === 'done' && !welcomedAt.current) welcomedAt.current = performance.now();
  return (
    <Stage leaving={leaving}>
      <div className="pnx-flow">
        <Q hello text={fresh ? 'Welcome to Primnox.' : 'Finally. Welcome back.'} />
        <p className="pnx-sub">{fresh ? 'Your account is ready.' : 'Opening your chats…'}</p>
      </div>
    </Stage>
  );
}
