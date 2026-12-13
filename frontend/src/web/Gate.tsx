/* Primnox Web's way in: sign in, then the app.
 *
 * One stage (stage.css): the aurora, a faint grain, the Primnox drop large in
 * the middle, and a glass card. The drop is alive: a keystroke stirs it,
 * working speeds it up, a wrong password makes it flinch, and on success the
 * card dissolves while the drop rises toward where the home screen draws it.
 *
 * A new account is set up with no passphrase (engine/session.ts, "standard");
 * a returning one opens from this browser with no network wait. The unlock
 * screen appears only for someone who turned on their own passphrase. */
import { useCallback, useEffect, useRef, useState, useSyncExternalStore, type FormEvent, type ReactNode } from 'react';
import { PnxCheckCircle16, PnxErrorCircle16, PnxEye20, PnxEyeOff20, PnxShield16, PnxWarning16 } from '@primnox/ui';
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

type OrbMood = 'rest' | 'stir' | 'busy' | 'flinch';

/** The home screen's drop (ChatHome.tsx), with moods. Decorative. */
function Orb({ mood }: { mood: OrbMood }) {
  return (
    <div className={`pnx-orb ${mood === 'rest' ? '' : mood}`} aria-hidden="true">
      <span className="pnx-pdrop-glow" />
      <div className="pnx-pdrop" style={{ filter: 'url(#pnx-stage-goo)' }}>
        <i className="sat a" />
        <i className="core" />
        <i className="sat b" />
      </div>
      <svg width="0" height="0" style={{ position: 'absolute' }} focusable="false">
        <defs>
          <filter id="pnx-stage-goo" x="-50%" y="-50%" width="200%" height="200%">
            <feGaussianBlur in="SourceGraphic" stdDeviation="8" result="b" />
            <feColorMatrix in="b" mode="matrix" values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 22 -9" result="m" />
            <feComposite in="SourceGraphic" in2="m" operator="atop" />
          </filter>
        </defs>
      </svg>
    </div>
  );
}

/** Brief moods return to rest on their own. */
function useMood(): [OrbMood, (m: OrbMood) => void] {
  const [mood, setMood] = useState<OrbMood>('rest');
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const set = useCallback((m: OrbMood) => {
    if (timer.current) clearTimeout(timer.current);
    setMood(m);
    if (m === 'stir' || m === 'flinch') timer.current = setTimeout(() => setMood('rest'), m === 'stir' ? 450 : 520);
  }, []);
  return [mood, set];
}

function Stage({ children, leaving = false }: { children: ReactNode; leaving?: boolean }) {
  return (
    <div className={`pnx-stage${leaving ? ' leaving' : ''}`}>
      <div className="pnx-stage-bg" />
      <div className="pnx-stage-grain" />
      <div className="pnx-stage-col">{children}</div>
    </div>
  );
}

function Say({ kind, children }: { kind: 'err' | 'ok'; children: ReactNode }) {
  return (
    <div className={`pnx-say ${kind}`} role={kind === 'err' ? 'alert' : 'status'}>
      {kind === 'err' ? <PnxErrorCircle16 /> : <PnxCheckCircle16 />}
      <span>{children}</span>
    </div>
  );
}

function Go({ busy, disabled, children }: { busy: boolean; disabled?: boolean; children: ReactNode }) {
  return (
    <button className="pnx-go" type="submit" disabled={busy || disabled} aria-busy={busy}>
      {busy ? (
        <span className="dots" aria-label="Working">
          <i />
          <i />
          <i />
        </span>
      ) : (
        children
      )}
    </button>
  );
}

/** A text field; a password one has a show/hide eye and a Caps Lock warning. */
function Field(props: {
  id: string;
  label: string;
  value: string;
  onChange: (v: string) => void;
  type?: 'email' | 'password' | 'text';
  autoComplete?: string;
  autoFocus?: boolean;
  disabled?: boolean;
  onKey?: () => void;
}) {
  const [shown, setShown] = useState(false);
  const [caps, setCaps] = useState(false);
  const secret = props.type === 'password';
  return (
    <div className="pnx-field">
      <label htmlFor={props.id}>{props.label}</label>
      <div className="pnx-input">
        <input
          id={props.id}
          type={secret && !shown ? 'password' : props.type === 'email' ? 'email' : 'text'}
          value={props.value}
          autoComplete={props.autoComplete}
          autoFocus={props.autoFocus}
          disabled={props.disabled}
          spellCheck={false}
          onChange={(e) => props.onChange(e.target.value)}
          onKeyDown={(e) => {
            props.onKey?.();
            if (secret) setCaps(e.getModifierState?.('CapsLock') ?? false);
          }}
        />
        {secret && (
          <button
            type="button"
            className="pnx-eye"
            aria-label={shown ? 'Hide' : 'Show'}
            aria-pressed={shown}
            onClick={() => setShown((s) => !s)}
          >
            {shown ? <PnxEyeOff20 /> : <PnxEye20 />}
          </button>
        )}
      </div>
      {secret && caps && (
        <div className="pnx-hint">
          <PnxWarning16 /> Caps Lock is on.
        </div>
      )}
    </div>
  );
}

function SignIn({ client, setMood }: { client: Session; setMood: (m: OrbMood) => void }) {
  const [mode, setMode] = useState<'signin' | 'signup'>('signin');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [shake, setShake] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!email.trim() || !password) return;
    setBusy(true);
    setMood('busy');
    setError(null);
    setNotice(null);
    try {
      if (mode === 'signin') await client.auth.signInWithPassword(email.trim(), password);
      else await client.auth.signUpWithPassword(email.trim(), password);
    } catch (err) {
      const m = err instanceof Error ? err.message : '';
      if (mode === 'signup' && /check your email/i.test(m)) {
        setNotice(`Account made. Open the link we sent to ${email.trim()}, then sign in here.`);
        setMode('signin');
        setMood('rest');
      } else {
        setError(signInError(err));
        setMood('flinch');
        setShake(true);
        setTimeout(() => setShake(false), 450);
      }
      setBusy(false);
    }
  };

  const stir = () => setMood('stir');
  return (
    <>
      <div className="pnx-stage-head">
        <h1 className="pnx-stage-title">
          {mode === 'signin' ? (
            <>
              Welcome to <em>Primnox</em>
            </>
          ) : (
            <>
              Make your <em>Primnox</em>
            </>
          )}
        </h1>
        <p className="pnx-stage-sub">
          {mode === 'signin' ? 'Sign in and your chats are here, on any browser.' : 'One account for the web and the desktop app.'}
        </p>
      </div>
      <div className={`pnx-card${shake ? ' shake' : ''}`}>
        <form onSubmit={submit} noValidate>
          <Field id="pnx-email" label="Email" type="email" value={email} onChange={setEmail} autoComplete="email" autoFocus disabled={busy} onKey={stir} />
          <Field
            id="pnx-password"
            label="Password"
            type="password"
            value={password}
            onChange={setPassword}
            autoComplete={mode === 'signup' ? 'new-password' : 'current-password'}
            disabled={busy}
            onKey={stir}
          />
          {error && <Say kind="err">{error}</Say>}
          {notice && <Say kind="ok">{notice}</Say>}
          <Go busy={busy} disabled={!email.trim() || !password}>
            {mode === 'signin' ? 'Sign in' : 'Create account'}
          </Go>
          <div className="pnx-switch">
            {mode === 'signin' ? 'New here? ' : 'Have an account? '}
            <button
              type="button"
              className="pnx-link"
              disabled={busy}
              onClick={() => {
                setMode(mode === 'signin' ? 'signup' : 'signin');
                setError(null);
                setNotice(null);
              }}
            >
              {mode === 'signin' ? 'Create an account' : 'Sign in'}
            </button>
          </div>
        </form>
      </div>
      <p className="pnx-fine">
        <PnxShield16 />
        Your chats are encrypted before they&apos;re saved. For a passphrase only you know, turn one on in Settings.
      </p>
    </>
  );
}

function Unlock({ client, setMood }: { client: Session; setMood: (m: OrbMood) => void }) {
  const [mode, setMode] = useState<'passphrase' | 'words'>('passphrase');
  const [value, setValue] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [shake, setShake] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!value.trim()) return;
    setBusy(true);
    setMood('busy');
    setError(null);
    try {
      if (mode === 'passphrase') await client.unlock(value);
      else await client.unlockWithMnemonic(value.trim().toLowerCase().replace(/\s+/g, ' '));
    } catch (err) {
      setError(vaultError(err));
      setMood('flinch');
      setShake(true);
      setTimeout(() => setShake(false), 450);
      setBusy(false);
    }
  };

  return (
    <>
      <div className="pnx-stage-head">
        <h1 className="pnx-stage-title">
          Unlock your <em>chats</em>
        </h1>
        <p className="pnx-stage-sub">
          {mode === 'passphrase' ? 'You turned on your own passphrase. It never leaves this browser.' : 'The 24 words you saved, in order.'}
        </p>
      </div>
      <div className={`pnx-card${shake ? ' shake' : ''}`}>
        <form onSubmit={submit} noValidate>
          {mode === 'passphrase' ? (
            <Field
              id="pnx-pass"
              label="Passphrase"
              type="password"
              value={value}
              onChange={setValue}
              autoComplete="current-password"
              autoFocus
              disabled={busy}
              onKey={() => setMood('stir')}
            />
          ) : (
            <div className="pnx-field">
              <label htmlFor="pnx-words">Recovery phrase</label>
              <div className="pnx-input">
                <textarea id="pnx-words" value={value} onChange={(e) => setValue(e.target.value)} disabled={busy} spellCheck={false} autoFocus />
              </div>
            </div>
          )}
          {error && <Say kind="err">{error}</Say>}
          <Go busy={busy} disabled={!value.trim()}>
            Unlock
          </Go>
          <div className="pnx-switch">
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
              {mode === 'passphrase' ? 'Use your recovery phrase instead' : 'Use your passphrase instead'}
            </button>
            {' · '}
            <button type="button" className="pnx-link" disabled={busy} onClick={() => void client.signOut()}>
              Sign out
            </button>
          </div>
        </form>
      </div>
    </>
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
  const [mood, setMood] = useMood();
  const started = useRef(false);
  const showedCard = useRef(false);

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

  useEffect(() => {
    if (vault.vault !== 'unlocked' || vault.pendingRecovery || started.current) return;
    started.current = true;
    const reduced = typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches;
    void onUnlocked().finally(() => {
      // A returning visit that never showed a card goes straight in.
      if (reduced || !showedCard.current) return setReady(true);
      setLeaving(true);
      setTimeout(() => setReady(true), 480);
    });
  }, [vault.vault, vault.pendingRecovery, onUnlocked]);

  if (ready) return <>{children}</>;

  const asking = auth.status === 'unauthenticated' || auth.status === 'expired' || (vault.vault === 'locked' && askPassphrase);
  let body: ReactNode;
  if (auth.status === 'loading') body = null;
  else if (auth.status !== 'authenticated') body = <SignIn client={client} setMood={setMood} />;
  else if (loadError)
    body = (
      <div className="pnx-card">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            setVaultFor(null);
          }}
        >
          <Say kind="err">{loadError}</Say>
          <Go busy={false}>Try again</Go>
        </form>
      </div>
    );
  else if (vault.vault === 'locked' && askPassphrase) body = <Unlock client={client} setMood={setMood} />;
  else body = <p className="pnx-stage-wait">Opening your chats…</p>;
  if (asking) showedCard.current = true;

  return (
    <Stage leaving={leaving}>
      <Orb mood={asking || loadError ? mood : 'busy'} />
      {body}
    </Stage>
  );
}
