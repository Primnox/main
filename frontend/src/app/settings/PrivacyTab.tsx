import { useCallback, useEffect, useState } from 'react';
import {
  Badge,
  Button,
  Caption1,
  Card,
  Checkbox,
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  MessageBar,
  MessageBarBody,
  MessageBarTitle,
  Spinner,
  Switch,
  Text,
  Title2,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { CheckmarkRegular, CopyRegular, LockClosedRegular, LockOpenRegular } from '@fluentui/react-icons';
import { api } from '../../lib/crs';
import { GuideInline } from './GuideInline';
import { Section, useSettingsStyles } from './shared';

const useStyles = makeStyles({
  words: {
    display: 'grid',
    gridTemplateColumns: 'repeat(3, minmax(0, 1fr))',
    gap: tokens.spacingHorizontalS,
    margin: 0,
    padding: 0,
    listStyle: 'none',
  },
  word: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalS}`,
    borderRadius: tokens.borderRadiusMedium,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    fontFamily: tokens.fontFamilyMonospace,
  },
  wordIndex: { color: tokens.colorNeutralForeground3, width: '18px', textAlign: 'right' },
  vaultCard: { gap: tokens.spacingVerticalM },
  vaultHead: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS },
});

const MODEL_STATUS: Record<string, { color: 'success' | 'warning' | 'danger' | 'informative'; label: string; note?: string }> = {
  ready: { color: 'success', label: 'Ready' },
  loading: {
    color: 'warning',
    label: 'Loading',
    note: "Names and addresses aren't caught until this finishes — emails, IPs, cards and keys still are.",
  },
  failed: { color: 'danger', label: 'Failed', note: 'Running on pattern matching only — emails, IPs, cards and keys are still caught.' },
  not_started: {
    color: 'informative',
    label: 'Not loaded yet',
    note: 'The detection model loads the first time a turn goes to a cloud model or gateway.',
  },
};

/* What leaves the device, and what is stored on it.
 *
 * Privacy Mirror is the one switch; beside it, whether the detection model it
 * depends on is actually ready — "is the setting on" and "is it protecting
 * me" are different questions.
 *
 * The vault has three states and three presentations: off (a reason and one
 * button), just set up (the twelve words shown exactly once, closed only by an
 * explicit acknowledgement — they exist nowhere else), and on (status and a
 * confirmed disable).
 */
export function PrivacyTab() {
  const styles = useStyles();
  const s = useSettingsStyles();
  const [mirrorOn, setMirrorOn] = useState<boolean | null>(null);
  const [modelStatus, setModelStatus] = useState<string | null>(null);
  const [mirrorBusy, setMirrorBusy] = useState(false);
  const [mirrorError, setMirrorError] = useState<string | null>(null);

  const [vault, setVault] = useState<{ enabled: boolean; locked: boolean } | null>(null);
  const [vaultBusy, setVaultBusy] = useState(false);
  const [vaultError, setVaultError] = useState<string | null>(null);
  const [mnemonic, setMnemonic] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [copied, setCopied] = useState(false);
  const [confirmSetup, setConfirmSetup] = useState(false);
  const [confirmDisable, setConfirmDisable] = useState(false);

  const loadVault = useCallback(() => {
    api.vault().then(setVault).catch(() => setVault(null));
  }, []);

  useEffect(() => {
    api
      .describeSettings()
      .then((d) => {
        // An absent value fails toward privacy on the backend, so it reads as on.
        setMirrorOn((d.stored?.['privacy.mirror_enabled'] ?? 'on') !== 'off');
        setModelStatus(d.status?.privacy_model ?? null);
      })
      .catch(() => setMirrorError('Could not read the current privacy setting.'));
    loadVault();
  }, [loadVault]);

  const setMirror = async (next: boolean) => {
    setMirrorBusy(true);
    setMirrorError(null);
    try {
      const res = await api.writeSettings({ 'privacy.mirror_enabled': next ? 'on' : 'off' });
      // A refused value comes back in `rejected`, not as an error; showing a
      // change the backend refused would misreport what protects the user.
      if (res?.rejected?.['privacy.mirror_enabled']) throw new Error(res.rejected['privacy.mirror_enabled']);
      setMirrorOn(next);
    } catch {
      setMirrorError('Could not change that. The setting is unchanged.');
    } finally {
      setMirrorBusy(false);
    }
  };

  const setupVault = async () => {
    setConfirmSetup(false);
    setVaultBusy(true);
    setVaultError(null);
    try {
      const { mnemonic: phrase } = await api.setupVault();
      setMnemonic(phrase);
      setSaved(false);
      loadVault();
    } catch (e) {
      setVaultError(e instanceof Error ? e.message : 'Could not enable encryption.');
    } finally {
      setVaultBusy(false);
    }
  };

  const disableVault = async () => {
    setConfirmDisable(false);
    setVaultBusy(true);
    setVaultError(null);
    try {
      await api.disableVault();
      loadVault();
    } catch (e) {
      setVaultError(e instanceof Error ? e.message : 'Could not disable encryption.');
    } finally {
      setVaultBusy(false);
    }
  };

  const status = modelStatus ? MODEL_STATUS[modelStatus] ?? { color: 'informative' as const, label: modelStatus } : null;

  return (
    <>
      <Title2>Privacy & Security</Title2>
      <Caption1 className={s.lead}>What leaves this device when a cloud model is in use, and how your data is stored on it.</Caption1>
      <br />

      <Section title="Privacy Mirror">
        <div className={s.row}>
          <div className={s.rowText}>
            <Caption1 className={s.sub}>
              Replace names, emails, phone numbers, addresses, cards, keys and more with placeholders before a turn leaves this
              device, and swap them back before you see the reply. Only turns that go to a cloud model or a gateway are
              scrubbed — a model on this machine is never sent anything to replace. What was replaced appears in the turn
              while it's on screen; the map of real values is never written to disk.
            </Caption1>
          </div>
          <Switch
            checked={mirrorOn ?? false}
            disabled={mirrorBusy || mirrorOn === null}
            onChange={(_, d) => setMirror(d.checked)}
            aria-label="Privacy Mirror"
          />
        </div>
        {status && (
          <div className={s.row}>
            <div className={s.rowText}>
              <Text weight="semibold">Detection model</Text>
              {status.note && <Caption1 className={s.sub}>{status.note}</Caption1>}
            </div>
            <Badge appearance="tint" color={status.color}>
              {status.label}
            </Badge>
          </div>
        )}
        {mirrorError && (
          <MessageBar intent="error" layout="multiline">
            <MessageBarBody>{mirrorError}</MessageBarBody>
          </MessageBar>
        )}
        <GuideInline slug="what-leaves-your-device" label="What leaves this device" />
      </Section>

      <Section title="Encrypted database" lead="Encrypts primnox.db at rest with a key derived from twelve words only you hold.">
        {vaultError && (
          <MessageBar intent="error" layout="multiline">
            <MessageBarBody>{vaultError}</MessageBarBody>
          </MessageBar>
        )}

        {mnemonic ? (
          <MessageBar intent="warning" layout="multiline">
            <MessageBarBody>
              <MessageBarTitle>Write down these 12 words now</MessageBarTitle>
              This is the only time they're shown. They aren't stored anywhere this app can read back — lose them and the
              encrypted database can't be opened again, by you or anyone.
              <ol className={styles.words} aria-label="Recovery phrase, 12 words in order">
                {mnemonic.split(' ').map((w, i) => (
                  <li key={i} className={styles.word}>
                    <span className={styles.wordIndex}>{i + 1}</span>
                    <span>{w}</span>
                  </li>
                ))}
              </ol>
              <Button
                size="small"
                icon={copied ? <CheckmarkRegular /> : <CopyRegular />}
                onClick={async () => {
                  await navigator.clipboard.writeText(mnemonic);
                  setCopied(true);
                  window.setTimeout(() => setCopied(false), 2000);
                }}
              >
                {copied ? 'Copied' : 'Copy'}
              </Button>
              <Checkbox
                checked={saved}
                onChange={(_, d) => setSaved(!!d.checked)}
                label="I've written this down somewhere that isn't this screen."
              />
              <Button appearance="primary" disabled={!saved} onClick={() => setMnemonic(null)}>
                Done
              </Button>
            </MessageBarBody>
          </MessageBar>
        ) : vault === null ? (
          <Spinner size="tiny" />
        ) : !vault.enabled ? (
          <Card className={styles.vaultCard}>
            <div className={styles.vaultHead}>
              <LockOpenRegular fontSize={20} />
              <Text weight="semibold">Off</Text>
            </div>
            <Caption1 className={s.sub}>
              The database sits on disk unencrypted, readable by anything with file access — a backup tool or another account
              on this machine. Turning this on generates a 12-word phrase, encrypts the database with a key derived from it,
              and unlocks automatically on normal startup.
            </Caption1>
            <div>
              <Button appearance="primary" disabled={vaultBusy} onClick={() => setConfirmSetup(true)}>
                {vaultBusy ? 'Setting up…' : 'Set up encryption'}
              </Button>
            </div>
          </Card>
        ) : (
          <Card className={styles.vaultCard}>
            <div className={styles.vaultHead}>
              <LockClosedRegular fontSize={20} />
              <Badge appearance="tint" color="success">
                Encrypted
              </Badge>
              {vault.locked && (
                <Badge appearance="tint" color="warning">
                  Locked
                </Badge>
              )}
            </div>
            <Caption1 className={s.sub}>
              The database is encrypted at rest and unlocks on startup with the key held in this machine's OS keychain. If that
              keychain entry is ever lost, this screen can't unlock it — keep the recovery phrase.
            </Caption1>
            <div>
              <Button disabled={vaultBusy} onClick={() => setConfirmDisable(true)}>
                {vaultBusy ? 'Disabling…' : 'Turn off encryption'}
              </Button>
            </div>
          </Card>
        )}
      </Section>

      <Dialog open={confirmSetup} onOpenChange={(_, d) => setConfirmSetup(d.open)}>
        <DialogSurface>
          <DialogBody>
            <DialogTitle>Encrypt the database?</DialogTitle>
            <DialogContent>
              You'll be shown a 12-word recovery phrase once. Have somewhere to write it down before you continue.
            </DialogContent>
            <DialogActions>
              <Button appearance="secondary" onClick={() => setConfirmSetup(false)}>
                Not now
              </Button>
              <Button appearance="primary" onClick={setupVault}>
                Encrypt
              </Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
      <Dialog open={confirmDisable} onOpenChange={(_, d) => setConfirmDisable(d.open)}>
        <DialogSurface>
          <DialogBody>
            <DialogTitle>Turn off encryption?</DialogTitle>
            <DialogContent>The database goes back to being stored unencrypted on disk.</DialogContent>
            <DialogActions>
              <Button appearance="secondary" onClick={() => setConfirmDisable(false)}>
                Keep it on
              </Button>
              <Button appearance="primary" onClick={disableVault}>
                Turn off
              </Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
    </>
  );
}
