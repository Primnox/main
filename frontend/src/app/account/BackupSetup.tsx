import { useEffect, useRef, useState, type ReactNode } from 'react';
import {
  Body1,
  Button,
  Caption1,
  MessageBar,
  MessageBarBody,
  MessageBarTitle,
  Subtitle1,
  Title2,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { GooSpinner, PnxOpen } from '@primnox/ui';
import { ApiError, api, friendlyError } from '../../lib/crs';
import { useAccount } from './context';
import { RecoveryWords } from './RecoveryWords';
import { CONNECT_ENDINGS, DeviceCodePanel } from './DeviceCodePanel';

const useStyles = makeStyles({
  panel: { display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: tokens.spacingVerticalL, width: '100%' },
  lead: { color: tokens.colorNeutralForeground2 },
  points: { margin: 0, paddingLeft: tokens.spacingHorizontalXL, display: 'grid', gap: tokens.spacingVerticalXS },
  actions: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: tokens.spacingHorizontalS },
  working: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS },
  fine: { color: tokens.colorNeutralForeground3 },
  under: { margin: 0 },
});

type Step = 'offer' | 'words' | 'connect' | 'working' | 'install' | 'done';

/* Turning on the encrypted backup, start to finish.
 *
 * `first-run` opens on the offer, right after the first sign-in, and "Not
 * now" is a real answer — the app works fully without it. From Settings it
 * starts straight away, because pressing "Turn on backup" already was the
 * answer.
 *
 * The order is the promise: encryption first (the 12 words, only if the
 * vault is off), then GitHub — connecting it here if it isn't already, which
 * is for backup only and never changes who is signed in. There is no path
 * through this screen that uploads anything unencrypted — the backend
 * refuses too, this just never asks it to. */
export function BackupSetup({ variant, onClose }: { variant: 'first-run' | 'setup' | 'settings'; onClose: () => void }) {
  const styles = useStyles();
  const { account, setAccount } = useAccount();
  const [step, setStep] = useState<Step>(variant === 'settings' ? 'working' : 'offer');
  const [words, setWords] = useState<string | null>(null);
  const [error, setError] = useState<{ code: string | null; message: string } | null>(null);
  /* The phrase the person has already written down and proved. If switching
     encryption on then fails, "Try again" must use these words — a fresh
     phrase would leave them holding paper that opens nothing. */
  const [confirmed, setConfirmed] = useState<string | null>(null);
  /* Clicks on "I've installed it" that came back still not installed. The
     screen otherwise looked exactly the same, like a dead button. */
  const [installChecks, setInstallChecks] = useState(0);
  const started = useRef(false);

  const enable = async () => {
    if (!account.github.connected) {
      setStep('connect');
      return;
    }
    setStep('working');
    setError(null);
    try {
      const next = await api.backupEnable();
      setAccount(next);
      if (next.backup.state === 'needs_install') {
        setInstallChecks((n) => n + (step === 'install' ? 1 : 0));
        setStep('install');
      } else {
        setStep('done');
      }
    } catch (e) {
      if (e instanceof ApiError && e.code === 'github_not_connected') {
        setStep('connect');
        return;
      }
      setError({
        code: e instanceof ApiError ? e.code : null,
        message: friendlyError(e, 'Backup could not be turned on.'),
      });
      setStep('done');
    }
  };

  const connect = async () => {
    setError(null);
    try {
      setAccount(await api.githubConnect());
    } catch (e) {
      setError({ code: e instanceof ApiError ? e.code : null, message: friendlyError(e, 'Could not start.') });
    }
  };

  /* The gate polls while the code is pending; the moment GitHub says yes the
     account arrives connected, and setup carries on by itself. */
  useEffect(() => {
    if (step === 'connect' && account.github.connected) void enable();
    // Only the connection arriving matters here; enable() reads the rest itself.
  }, [step, account.github.connected]);

  const begin = async () => {
    if (confirmed) {
      await confirmWords(confirmed);
      return;
    }
    setStep('working');
    setError(null);
    try {
      const vault = await api.vault();
      if (!vault.enabled) {
        /* Ask for a phrase to *show*, not to use. Turning encryption on here
           would key the data to twelve words the person may never have read —
           and if they close the window at the next step, nothing can show them
           again. Encryption goes on in confirmWords(), after they prove they
           wrote them down. */
        const { mnemonic } = await api.newVaultPhrase();
        setWords(mnemonic);
        setStep('words');
        return;
      }
    } catch (e) {
      setError({ code: null, message: friendlyError(e, 'Encryption could not be turned on.') });
      setStep('done');
      return;
    }
    await enable();
  };

  const confirmWords = async (mnemonic: string) => {
    setConfirmed(mnemonic);
    setStep('working');
    setError(null);
    try {
      await api.setupVault(mnemonic);
    } catch (e) {
      setError({ code: null, message: friendlyError(e, 'Encryption could not be turned on.') });
      setStep('done');
      return;
    }
    setWords(null);
    setConfirmed(null);
    await enable();
  };

  useEffect(() => {
    if (variant === 'settings' && !started.current) {
      started.current = true;
      if (account.backup.state === 'needs_install') setStep('install');
      else void begin();
    }
    // Runs once, deliberately: re-running would start a second setup over the first.
  }, []);

  const openInstall = async () => {
    try {
      setAccount(await api.openAccountPage('install'));
    } catch (e) {
      setError({ code: null, message: friendlyError(e, 'Could not open GitHub.') });
    }
  };

  const later = variant === 'settings' ? 'Cancel' : 'Not now';
  const finishLabel = variant === 'settings' ? 'Close' : variant === 'setup' ? 'Open Primnox' : 'Continue to Primnox';
  /* Among the first screens (setup/Setup.tsx) the page has its heading already. */
  const heading = (children: ReactNode) =>
    variant === 'setup' ? <Subtitle1 as="h2" className={styles.under}>{children}</Subtitle1> : <Title2 as="h1">{children}</Title2>;

  return (
    <div className={styles.panel}>
      {step === 'offer' && (
        <>
          {variant !== 'setup' && <Title2 as="h1">Keep an encrypted backup on GitHub?</Title2>}
          <Body1 className={styles.lead}>
            {variant !== 'setup' && 'If this computer is lost or breaks, your chats go with it. '}Primnox can keep a copy in a private repository in
            your own GitHub account.
          </Body1>
          <ul className={styles.points}>
            <li>
              <Body1>Only encrypted data is uploaded. It opens with 12 words that only you keep — not GitHub, not Primnox.</Body1>
            </li>
            <li>
              <Body1>Your chats, memory and settings are included. Attached files aren't yet.</Body1>
            </li>
            <li>
              <Body1>It runs about once a day, and only when something changed.</Body1>
            </li>
          </ul>
          <div className={styles.actions}>
            <Button appearance="primary" onClick={begin}>
              Turn on backup
            </Button>
            <Button onClick={onClose}>Not now</Button>
          </div>
          {variant !== 'setup' && <Caption1 className={styles.fine}>You can turn it on later in Settings › Account.</Caption1>}
        </>
      )}

      {step === 'words' && words && (
        <>
          {heading('First, your 12 words')}
          <Body1 className={styles.lead}>
            These words are the key to your data on this computer and to the backup. Primnox will ask for three of them
            back, so write them down now.
          </Body1>
          <RecoveryWords words={words} requireConfirm onDone={() => void confirmWords(words)} />
          <div className={styles.actions}>
            <Button appearance="subtle" onClick={onClose}>
              {later}
            </Button>
          </div>
        </>
      )}

      {step === 'connect' && (
        <>
          {heading('Connect GitHub for backup')}
          <Body1 className={styles.lead}>
            Backup writes to a private repository in your own GitHub account. Connecting GitHub doesn't change how you sign
            in to Primnox.
          </Body1>
          {account.github.device?.status === 'pending' ? (
            <DeviceCodePanel account={account} onChange={setAccount} />
          ) : (
            <>
              {account.github.device && CONNECT_ENDINGS[account.github.device.status] && (
                <MessageBar intent="warning" layout="multiline">
                  <MessageBarBody>{CONNECT_ENDINGS[account.github.device.status]}</MessageBarBody>
                </MessageBar>
              )}
              <div className={styles.actions}>
                <Button appearance="primary" onClick={connect}>
                  Connect GitHub
                </Button>
                <Button appearance="subtle" onClick={onClose}>
                  {later}
                </Button>
              </div>
            </>
          )}
          {error && (
            <MessageBar intent="error" layout="multiline">
              <MessageBarBody>{error.message}</MessageBarBody>
            </MessageBar>
          )}
        </>
      )}

      {step === 'working' && (
        <>
          <div className={styles.working} role="status">
            <GooSpinner size="small" />
            <Body1>Setting up your backup…</Body1>
          </div>
          {/* GitHub can take a long time, or never answer. On first run this
              screen is the whole window, so without a way out a slow request
              is indistinguishable from a locked app. Setup carries on in the
              backend; leaving only stops watching it. */}
          <div className={styles.actions}>
            <Button appearance="subtle" onClick={onClose}>
              {variant === 'settings' ? 'Cancel' : finishLabel}
            </Button>
          </div>
        </>
      )}

      {step === 'install' && (
        <>
          {heading('Allow Primnox to write one repository')}
          <Body1 className={styles.lead}>
            On GitHub, install Primnox and choose <strong>Only select repositories</strong>. Primnox asks for access to one
            private repository, primnox-data, and can't see any other.
          </Body1>
          {installChecks > 0 && (
            <MessageBar intent="warning" layout="multiline">
              <MessageBarBody>
                Primnox still can't see the installation on your GitHub account. Install it (choose primnox-data under
                Only select repositories), then press “I've installed it” again.
              </MessageBarBody>
            </MessageBar>
          )}
          <div className={styles.actions}>
            <Button appearance="primary" icon={<PnxOpen />} onClick={openInstall}>
              Install Primnox on GitHub
            </Button>
            <Button onClick={enable}>I've installed it</Button>
            <Button appearance="subtle" onClick={onClose}>
              {later}
            </Button>
          </div>
          {error && (
            <MessageBar intent="error" layout="multiline">
              <MessageBarBody>{error.message}</MessageBarBody>
            </MessageBar>
          )}
        </>
      )}

      {step === 'done' && (
        <>
          {error ? (
            <MessageBar intent="error" layout="multiline">
              <MessageBarBody>
                <MessageBarTitle>Backup isn't on</MessageBarTitle>
                {error.message}
              </MessageBarBody>
            </MessageBar>
          ) : (
            <>
              {heading('Backed up')}
              <Body1 className={styles.lead}>
                An encrypted copy is in {account.backup.repo_full_name ?? 'your primnox-data repository'}. Primnox keeps it
                up to date from now on.
              </Body1>
            </>
          )}
          <div className={styles.actions}>
            {error && error.code !== 'snapshot_too_large' && error.code !== 'account_mismatch' && (
              <Button appearance="primary" onClick={begin}>
                Try again
              </Button>
            )}
            <Button appearance={error ? 'secondary' : 'primary'} onClick={onClose}>
              {finishLabel}
            </Button>
          </div>
        </>
      )}
    </div>
  );
}
