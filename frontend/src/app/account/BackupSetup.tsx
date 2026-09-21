import { useEffect, useRef, useState } from 'react';
import {
  Body1,
  Button,
  Caption1,
  MessageBar,
  MessageBarBody,
  MessageBarTitle,
  Spinner,
  Title2,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { OpenRegular } from '@fluentui/react-icons';
import { ApiError, api } from '../../lib/crs';
import { useAccount } from './context';
import { RecoveryWords } from './RecoveryWords';

const useStyles = makeStyles({
  panel: { display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: tokens.spacingVerticalL, width: '100%' },
  lead: { color: tokens.colorNeutralForeground2 },
  points: { margin: 0, paddingLeft: tokens.spacingHorizontalXL, display: 'grid', gap: tokens.spacingVerticalXS },
  actions: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: tokens.spacingHorizontalS },
  working: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS },
  fine: { color: tokens.colorNeutralForeground3 },
});

type Step = 'offer' | 'words' | 'working' | 'install' | 'done';

/* Turning on the encrypted backup, start to finish.
 *
 * `first-run` opens on the offer, right after the first sign-in, and "Not
 * now" is a real answer — the app works fully without it. From Settings it
 * starts straight away, because pressing "Turn on backup" already was the
 * answer.
 *
 * The order is the promise: encryption first (the 12 words, only if the
 * vault is off), then GitHub. There is no path through this screen that
 * uploads anything unencrypted — the backend refuses too, this just never
 * asks it to. */
export function BackupSetup({ variant, onClose }: { variant: 'first-run' | 'settings'; onClose: () => void }) {
  const styles = useStyles();
  const { account, setAccount } = useAccount();
  const [step, setStep] = useState<Step>(variant === 'first-run' ? 'offer' : 'working');
  const [words, setWords] = useState<string | null>(null);
  const [error, setError] = useState<{ code: string | null; message: string } | null>(null);
  const started = useRef(false);

  const enable = async () => {
    setStep('working');
    setError(null);
    try {
      const next = await api.backupEnable();
      setAccount(next);
      setStep(next.backup.state === 'needs_install' ? 'install' : 'done');
    } catch (e) {
      setError({
        code: e instanceof ApiError ? e.code : null,
        message: e instanceof Error ? e.message : 'Backup could not be turned on.',
      });
      setStep('done');
    }
  };

  const begin = async () => {
    setStep('working');
    setError(null);
    try {
      const vault = await api.vault();
      if (!vault.enabled) {
        const { mnemonic } = await api.setupVault();
        setWords(mnemonic);
        setStep('words');
        return;
      }
    } catch (e) {
      setError({ code: null, message: e instanceof Error ? e.message : 'Encryption could not be turned on.' });
      setStep('done');
      return;
    }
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
      setError({ code: null, message: e instanceof Error ? e.message : 'Could not open GitHub.' });
    }
  };

  const finishLabel = variant === 'first-run' ? 'Continue to Primnox' : 'Close';

  return (
    <div className={styles.panel}>
      {step === 'offer' && (
        <>
          <Title2 as="h1">Keep an encrypted backup on GitHub?</Title2>
          <Body1 className={styles.lead}>
            If this computer is lost or breaks, your chats go with it. Primnox can keep a copy in a private repository in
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
          <Caption1 className={styles.fine}>You can turn it on later in Settings › Account.</Caption1>
        </>
      )}

      {step === 'words' && words && (
        <>
          <Title2 as="h1">First, your 12 words</Title2>
          <Body1 className={styles.lead}>
            These words are the key to your data on this computer and to the backup. Primnox will ask for three of them
            back, so write them down now.
          </Body1>
          <RecoveryWords
            words={words}
            requireConfirm
            onDone={() => {
              setWords(null);
              void enable();
            }}
          />
        </>
      )}

      {step === 'working' && (
        <div className={styles.working} role="status">
          <Spinner size="small" />
          <Body1>Setting up your backup…</Body1>
        </div>
      )}

      {step === 'install' && (
        <>
          <Title2 as="h1">Allow Primnox to write one repository</Title2>
          <Body1 className={styles.lead}>
            On GitHub, install Primnox and choose <strong>Only select repositories</strong>. Primnox asks for access to one
            private repository, primnox-data, and can't see any other.
          </Body1>
          <div className={styles.actions}>
            <Button appearance="primary" icon={<OpenRegular />} onClick={openInstall}>
              Install Primnox on GitHub
            </Button>
            <Button onClick={enable}>I've installed it</Button>
            <Button appearance="subtle" onClick={onClose}>
              {variant === 'first-run' ? 'Not now' : 'Cancel'}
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
              <Title2 as="h1">Backed up</Title2>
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
