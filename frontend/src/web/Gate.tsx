/* Primnox Web's way in: sign in, then open (or create) the vault, then the app.
 *
 * Sign-in is the desktop's own screen (SignInScreen) posting to account.ts.
 * The vault step is web-only: the passphrase derives the key that seals every
 * chat and provider key in this browser before anything is saved, so Primnox's
 * servers hold only ciphertext (docs/ARCHITECTURE_WEB.md). */
import { useEffect, useRef, useState, useSyncExternalStore, type FormEvent, type ReactNode } from 'react';
import {
  Body1,
  Button,
  Field,
  Input,
  Link,
  MessageBar,
  MessageBarBody,
  Textarea,
  Title3,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { PrimnoxMark, SplashLoader } from '@primnox/ui';
import type { Session } from './engine/session';
import { AccountContext } from '../app/account/context';
import { SignInScreen } from '../app/account/SignInScreen';
import type { Account } from '../lib/crs';
import { SIGNED_OUT } from './account';

const useStyles = makeStyles({
  frame: {
    display: 'flex',
    flexDirection: 'column',
    height: ['100vh', '100dvh'],
    width: '100%',
    backgroundColor: tokens.colorNeutralBackground3,
    color: tokens.colorNeutralForeground1,
    overflow: 'hidden',
  },
  stage: {
    flex: 1,
    minHeight: 0,
    overflowY: 'auto',
    display: 'flex',
    padding: `${tokens.spacingVerticalXXXL} ${tokens.spacingHorizontalXXL}`,
  },
  card: {
    margin: 'auto',
    width: 'min(560px, 100%)',
    padding: tokens.spacingHorizontalXXXL,
    borderRadius: tokens.borderRadiusXLarge,
    backgroundColor: tokens.colorNeutralBackground1,
    boxShadow: tokens.shadow16,
  },
  form: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalL },
  head: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalM },
  muted: { color: tokens.colorNeutralForeground3 },
  row: { display: 'flex', gap: tokens.spacingHorizontalM, alignItems: 'center', flexWrap: 'wrap' },
  center: { margin: 'auto' },
});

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

function Card({ children }: { children: ReactNode }) {
  const styles = useStyles();
  return (
    <div className={styles.frame}>
      <main className={styles.stage}>
        <div className={styles.card}>{children}</div>
      </main>
    </div>
  );
}

function Splash({ label }: { label: string }) {
  const styles = useStyles();
  return (
    <div className={styles.frame}>
      <div className={styles.center}>
        <SplashLoader label={label} />
      </div>
    </div>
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
  const [ready, setReady] = useState(false);
  const [account, setAccount] = useState<Account>(SIGNED_OUT as unknown as Account);
  const started = useRef(false);

  // The vault is per account: fetch it once for whoever is signed in.
  useEffect(() => {
    if (auth.status !== 'authenticated' || !userId || vaultFor === userId) return;
    let live = true;
    setLoadError(null);
    client
      .refreshVault()
      .then(() => live && setVaultFor(userId))
      .catch((e) => live && setLoadError(vaultError(e)));
    return () => {
      live = false;
    };
  }, [auth.status, userId, vaultFor, client]);

  // No passphrase to ask for: set up a new account, or open one without one.
  const [askPassphrase, setAskPassphrase] = useState(false);
  useEffect(() => {
    if (vaultFor !== userId || !userId) return;
    let live = true;
    if (vault.vault === 'no-vault') {
      client.createStandard().catch((e) => live && setLoadError(vaultError(e)));
    } else if (vault.vault === 'locked') {
      void client.autoUnlock().then((ok) => live && !ok && setAskPassphrase(true));
    }
    return () => {
      live = false;
    };
  }, [vaultFor, userId, vault.vault, client]);

  useEffect(() => {
    if (vault.vault !== 'unlocked' || vault.pendingRecovery || started.current) return;
    started.current = true;
    void onUnlocked().finally(() => setReady(true));
  }, [vault.vault, vault.pendingRecovery, onUnlocked]);

  if (ready) return <>{children}</>;
  if (auth.status === 'loading') return <Splash label="Starting Primnox…" />;
  if (auth.status !== 'authenticated') {
    return (
      <Card>
        <AccountContext.Provider value={{ account, setAccount }}>
          <SignInScreen />
        </AccountContext.Provider>
      </Card>
    );
  }
  if (loadError) {
    return (
      <Card>
        <MessageBar intent="error">
          <MessageBarBody>{loadError}</MessageBarBody>
        </MessageBar>
        <br />
        <Button appearance="primary" onClick={() => setVaultFor(null)}>
          Try again
        </Button>
      </Card>
    );
  }
  if (vaultFor !== userId) return <Splash label="Opening your account…" />;
  if (vault.vault === 'locked' && askPassphrase)
    return (
      <Card>
        <Unlock client={client} />
      </Card>
    );
  return <Splash label="Loading your chats…" />;
}

function Header({ title, lead }: { title: string; lead: string }) {
  const styles = useStyles();
  return (
    <>
      <div className={styles.head}>
        <PrimnoxMark size={28} />
        <Title3 as="h1">{title}</Title3>
      </div>
      <Body1 className={styles.muted}>{lead}</Body1>
    </>
  );
}

function Unlock({ client }: { client: Session }) {
  const styles = useStyles();
  const [mode, setMode] = useState<'passphrase' | 'words'>('passphrase');
  const [value, setValue] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === 'passphrase') await client.unlock(value);
      else await client.unlockWithMnemonic(value.trim().toLowerCase().replace(/\s+/g, ' '));
    } catch (err) {
      setError(vaultError(err));
      setBusy(false);
    }
  };

  return (
    <form className={styles.form} onSubmit={submit}>
      <Header title="Unlock your chats" lead="Enter the passphrase you chose for this account. It never leaves this browser." />
      {mode === 'passphrase' ? (
        <Field label="Passphrase">
          <Input type="password" value={value} autoComplete="current-password" onChange={(_, d) => setValue(d.value)} disabled={busy} />
        </Field>
      ) : (
        <Field label="Recovery phrase" hint="The words you saved when you made this account, in order.">
          <Textarea value={value} onChange={(_, d) => setValue(d.value)} disabled={busy} resize="vertical" />
        </Field>
      )}
      {error && (
        <MessageBar intent="error">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}
      <Button appearance="primary" size="large" type="submit" disabled={busy || !value.trim()}>
        {busy ? 'Unlocking…' : 'Unlock'}
      </Button>
      <div className={styles.row}>
        <Link
          as="button"
          inline
          disabled={busy}
          onClick={() => {
            setMode(mode === 'passphrase' ? 'words' : 'passphrase');
            setValue('');
            setError(null);
          }}
        >
          {mode === 'passphrase' ? 'Use your recovery phrase instead' : 'Use your passphrase instead'}
        </Link>
        <Link as="button" inline disabled={busy} onClick={() => void client.auth.signOut()}>
          Sign out
        </Link>
      </div>
    </form>
  );
}
