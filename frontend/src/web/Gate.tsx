/* Primnox Web's way in, as a film title sequence.
 *
 *   Who are you?      your email, typed into the frame
 *   Your secret?      your password
 *   Welcome back.     holds while the account opens, then the camera pushes
 *                     in through it and the letterbox opens onto the app
 *
 * The first question is asked on a page laid out as the desktop app's sign-in
 * (WebSignIn.tsx, 2026-12-20); the film is for what follows.
 *
 * Black, moving grain, a vignette and letterbox bars (stage.css). The bars
 * open once and stay for the whole sequence; cards fade up out of black and
 * leave by a hard cut. Under each title one plain line says what it is for, and
 * the way on is right below what you type: in the bottom bar, where it used to be,
 * people looked for it (2026-12-16). The drop from Home is above it all: it leans
 * towards the pointer and dips as you type. Nothing says whether an account exists. A returning visitor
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
import { Drop } from '../app/Drop';
import { happened, type Mood } from '../app/dropMood';
import { wokeUp } from '../app/HomeDrop';
import { WebSignIn, MIN_SECRET } from './WebSignIn';
import { DeleteAccountDialog } from './DeleteAccountSection';

/** What went wrong opening or saving the vault, as something to act on. */
export function vaultError(e: unknown): string {
  const m = e instanceof Error ? `${e.name} ${e.message}` : String(e);
  // Said in sentences already (web/client/src/vault/remote.ts, web/server/src/routes.ts).
  if (e instanceof Error && /^(Primnox’s server didn’t answer|This account is set up already)\b/.test(e.message)) return e.message;
  if (/failed to fetch|networkerror|load failed/i.test(m))
    return 'Primnox couldn’t reach its server. Check your connection, then try again. Nothing was changed.';
  if (/\b401\b|invalid token|expired|not authenticated/i.test(m)) return 'Your sign-in expired. Reload the page and sign in again.';
  if (/operationerror|decrypt|wrong|unwrap|invalid mnemonic|checksum/i.test(m))
    return 'That doesn’t unlock this account. Check it and try again, or use your recovery phrase.';
  if (/\b5\d\d\b|internal/i.test(m)) return 'Primnox’s server had a problem. Wait a moment, then try again.';
  return 'That didn’t work. Try again.';
}

/** What went wrong deleting everything. The server and web/client/src/vault/remote.ts say it in sentences of their own. */
export function startOverError(e: unknown): string {
  const m = e instanceof Error ? e.message : '';
  if (/^[A-Z].* .*\.$/.test(m)) return m;
  if (/not authenticated|expired|\b401\b/i.test(m)) return 'Your sign-in expired. Reload the page and sign in again.';
  return 'That didn’t finish, so some of it is still there. Check your connection and try again.';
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

const reducedMotion = () => typeof matchMedia !== 'undefined' && matchMedia('(prefers-reduced-motion: reduce)').matches;
const later = (ms: number, fn: () => void) => setTimeout(fn, reducedMotion() ? 0 : ms);

/** The screening room: grain, vignette, flicker, the two bars, and the drop. */
function Film({ push = false, mood, children }: { push?: boolean; mood: Mood; children: ReactNode }) {
  const body = useRef<HTMLDivElement>(null);
  return (
    <div className={`cine${push ? ' push' : ''}`}>
      <div className="cine-grain" aria-hidden="true" />
      <div className="cine-vignette" aria-hidden="true" />
      <div className="cine-flicker" aria-hidden="true" />
      <div className="cine-bar top" aria-hidden="true">
        <span className="studio">Primnox</span>
      </div>
      <div className="cine-bar bottom" aria-hidden="true" />
      <div className="cine-body" ref={body}>
        <div className="cine-face">
          <Drop root={body} mood={mood} />
        </div>
        {/* Holds its room through the cuts, or the drop would jump. */}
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
  type: 'email' | 'password' | 'text';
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
    // Not out of a window opened meanwhile ("Delete account"): it lost the keyboard to the box behind it.
    const t = later(250, () => document.activeElement?.closest('[role="dialog"]') || ref.current?.focus({ preventScroll: true }));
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
              Choose a <em>password</em>.
            </>
          ) : (
            <>
              Choose a new <em>password</em>.
            </>
          )
        }
        plain={invite ? 'Choose a password.' : 'Choose a new password.'}
        sub={sub ?? (invite ? { kind: 'note', text: 'You were invited to Primnox. Pick a password for signing in next time.' } : null)}
        lead="You’ll sign in with it from now on."
        next={
          <button type="submit" className="go" disabled={busy}>
            {busy ? 'Saving…' : 'Continue'}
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

/** What has to be typed before everything is deleted. */
const START_OVER = 'start over';

/** The passphrase and the 24 words are both lost. Before December 2026 such an account could never be used again: nobody can open
 *  what is in it, and there was no way to put something else in its place. */
function StartOver({ client, onBack, onStarted }: { client: Session; onBack: () => void; onStarted: () => void }) {
  const [typed, setTyped] = useState('');
  const [busy, setBusy] = useState(false);
  const [sub, setSub] = useState<{ kind: 'err' | 'note'; text: string } | null>(null);
  const sure = typed.trim().toLowerCase().replace(/\s+/g, ' ') === START_OVER;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!sure || busy) return;
    setBusy(true);
    setSub(null);
    onStarted();
    try {
      await client.startOver();
      // The account is one without a vault now, and WebGate sets it up like any new one.
    } catch (err) {
      setBusy(false);
      setSub({ kind: 'err', text: startOverError(err) });
      happened('error', 1800);
    }
  };

  return (
    <form onSubmit={submit} noValidate>
      <Card
        title={
          <>
            Start <em>over</em>.
          </>
        }
        plain="Start over."
        lead={
          <>
            Without either, nobody can open this account, not even Primnox. You can empty it and begin again. <b>This deletes every
            chat, project, artifact, file and memory in Primnox Web, and your model keys.</b> It can’t be undone. Primnox on a PC keeps
            what it has.
          </>
        }
        sub={sub}
        next={
          <button type="submit" className="go" disabled={busy || !sure}>
            {busy ? 'Deleting' : 'Delete everything'}
          </button>
        }
        actions={
          <button type="button" disabled={busy} onClick={onBack}>
            Go back
          </button>
        }
      >
        <Typed
          id="cine-start-over"
          label={`Type “${START_OVER}” to confirm`}
          type="text"
          value={typed}
          onChange={setTyped}
          placeholder={`type “${START_OVER}”`}
          autoComplete="off"
          bad={false}
          busy={busy}
        />
      </Card>
    </form>
  );
}

/** Only for someone who turned on their own passphrase. */
function Unlock({ client, onStartedOver, onDelete }: { client: Session; onStartedOver: () => void; onDelete?: (email: string) => Promise<void> }) {
  const [deleting, setDeleting] = useState(false);
  const email = client.auth.getSnapshot().session?.email ?? '';
  const [words, setWords] = useState(false);
  const [lost, setLost] = useState(false);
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

  if (lost) return <StartOver client={client} onBack={() => setLost(false)} onStarted={onStartedOver} />;
  const card = (
    <form onSubmit={submit} noValidate>
      <Card
        key={words ? 'words' : 'key'}
        title={
          words ? (
            <>
              Enter your <em>recovery words</em>.
            </>
          ) : (
            <>
              Enter your <em>passphrase</em>.
            </>
          )
        }
        plain={words ? 'Enter your recovery words.' : 'Enter your passphrase.'}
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
            {words && (
              <button type="button" disabled={busy} onClick={() => setLost(true)}>
                I’ve lost both
              </button>
            )}
            <button type="button" disabled={busy} onClick={() => void client.signOut()}>
              Sign out
            </button>
            {/* Settings is behind this screen, so somebody who wants to leave for good needs it here. "I've lost both" keeps the account. */}
            {onDelete && email && (
              <button type="button" disabled={busy} onClick={() => setDeleting(true)}>
                Delete account
              </button>
            )}
          </>
        }
        lead={words ? 'The recovery words you wrote down when you turned on your passphrase.' : 'Your chats are locked with a passphrase only you know.'}
        next={
          <button type="submit" className="go" disabled={busy || !value.trim()}>
            {busy ? 'Unlocking…' : 'Unlock'}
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
  return (
    <>
      {card}
      {onDelete && <DeleteAccountDialog open={deleting} onClose={() => setDeleting(false)} email={email} erase={onDelete} />}
    </>
  );
}

export function WebGate({
  client,
  onUnlocked,
  children,
  recovery,
  onDelete,
  said,
}: {
  client: Session;
  /** Arrived from a password-reset email (readRecovery). */
  recovery?: Recovery;
  /** Deletes the account of whoever is signed in, and starts the page again. */
  onDelete?: (email: string) => Promise<void>;
  /** Something to say over the sign-in, such as that an account is deleted. */
  said?: string;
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
  const [note, setNote] = useState<string | undefined>(recovery?.expired ? EXPIRED_LINK : said);
  if (recovery?.expired && form === 'none') clearRecoveryUrl();
  const [isNew, setIsNew] = useState(false);
  const [awake, setAwake] = useState(false);
  useEffect(() => {
    wokeUp();
    const t = setTimeout(() => setAwake(true), 1800);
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
    // Laid out as the desktop's sign-in, not a film card (WebSignIn.tsx); the film takes over again for the welcome.
    return (
      <WebSignIn
        client={client}
        note={note}
        resetRedirect={resetRedirect}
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
              Couldn’t <em>open</em> your chats.
            </>
          }
          plain="Couldn’t open your chats."
          lead={loadError}
          alert
          next={<button type="submit" className="go">Try again</button>}
        />
      </form>
    );
  else if (vault.vault === 'locked' && askPassphrase) scene = <Unlock client={client} onStartedOver={() => setIsNew(true)} onDelete={onDelete} />;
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
