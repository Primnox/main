import { useCallback, useEffect, useState } from 'react';
import {
  Badge,
  Button,
  Caption1,
  Card,
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  MessageBar,
  MessageBarBody,
  Spinner,
  Switch,
  Text,
  Title2,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { LockClosedRegular, LockOpenRegular } from '@fluentui/react-icons';
import { api, friendlyError } from '../../lib/crs';
import { useAccount } from '../account/context';
import { RecoveryWords } from '../account/RecoveryWords';
import { GuideInline } from './GuideInline';
import { Section, useSettingsStyles } from './shared';

const useStyles = makeStyles({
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
  // The beta carries no local models (privacy/mirror.py: included()).
  not_included: {
    color: 'informative',
    label: 'Patterns only',
    note: "This version has no on-device name detector: emails, phone numbers, IPs, cards and keys are replaced, names and addresses are not.",
  },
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
 * button), being set up (the twelve words shown once and asked back before
 * encryption is switched on), and on (status and a confirmed disable).
 */
export function PrivacyTab() {
  const styles = useStyles();
  const s = useSettingsStyles();
  const [mirrorOn, setMirrorOn] = useState<boolean | null>(null);
  const [modelStatus, setModelStatus] = useState<string | null>(null);
  const [mirrorBusy, setMirrorBusy] = useState(false);
  const [mirrorError, setMirrorError] = useState<string | null>(null);
  const [studyCloud, setStudyCloud] = useState<boolean | null>(null);
  const [studyBusy, setStudyBusy] = useState(false);
  const [studyError, setStudyError] = useState<string | null>(null);

  const { account } = useAccount();
  const [vault, setVault] = useState<{ enabled: boolean; locked: boolean } | null>(null);
  const [vaultUnknown, setVaultUnknown] = useState(false);
  const [vaultBusy, setVaultBusy] = useState(false);
  const [vaultError, setVaultError] = useState<string | null>(null);
  const [mnemonic, setMnemonic] = useState<string | null>(null);
  const [confirmSetup, setConfirmSetup] = useState(false);
  const [confirmDisable, setConfirmDisable] = useState(false);

  const loadVault = useCallback(() => {
    // A failure used to set null, which is also "still loading" — a spinner
    // for ever. Unknown is its own state, and it says so.
    api
      .vault()
      .then((v) => {
        setVault(v);
        setVaultUnknown(false);
      })
      .catch(() => setVaultUnknown(true));
  }, []);

  useEffect(() => {
    api
      .describeSettings()
      .then((d) => {
        // An absent value fails toward privacy on the backend, so it reads as on.
        setMirrorOn((d.stored?.['privacy.mirror_enabled'] ?? 'on') !== 'off');
        setModelStatus(d.status?.privacy_model ?? null);
        // Off unless the learner said yes (from Study, or here).
        setStudyCloud((d.stored?.['study.cloud_ok'] || d.effective?.['study.cloud_ok'] || 'off') === 'on');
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

  /* Study asks once, on its own screen, before it sends anything to a cloud
     model. This is where that yes is taken back (or given again): a consent
     with no way to withdraw it is not much of one. */
  const setStudy = async (next: boolean) => {
    setStudyBusy(true);
    setStudyError(null);
    try {
      const res = await api.writeSettings({ 'study.cloud_ok': next ? 'on' : 'off' });
      if (res?.rejected?.['study.cloud_ok']) throw new Error(res.rejected['study.cloud_ok']);
      setStudyCloud(next);
    } catch {
      setStudyError('Could not change that. The setting is unchanged.');
    } finally {
      setStudyBusy(false);
    }
  };

  /* Words first, encryption second. Switching encryption on here and then
     showing the words keyed the database to twelve words nobody had read yet
     — and clicking to another settings tab lost them for good. Nothing
     changes until the person types three of them back. */
  const startSetup = async () => {
    setConfirmSetup(false);
    setVaultBusy(true);
    setVaultError(null);
    try {
      const { mnemonic: phrase } = await api.newVaultPhrase();
      setMnemonic(phrase);
    } catch (e) {
      setVaultError(friendlyError(e, 'Could not start setting up encryption.'));
    } finally {
      setVaultBusy(false);
    }
  };

  const finishSetup = async (phrase: string) => {
    setVaultBusy(true);
    setVaultError(null);
    try {
      await api.setupVault(phrase);
      setMnemonic(null);
      loadVault();
    } catch (e) {
      // The words stay on screen: they are the ones the person wrote down,
      // and trying again must use them, not new ones.
      setVaultError(friendlyError(e, 'Could not turn on encryption.'));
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
      setVaultError(friendlyError(e, 'Could not turn off encryption.'));
    } finally {
      setVaultBusy(false);
    }
  };

  const status = modelStatus ? MODEL_STATUS[modelStatus] ?? { color: 'informative' as const, label: modelStatus } : null;
  const backupOn = account.backup.state !== 'off' && account.backup.state !== 'needs_install';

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

      <Section title="Study on a cloud model">
        <div className={s.row}>
          <div className={s.rowText}>
            <Caption1 className={s.sub}>
              Study writes lessons on a model on this PC. With this on, it uses your active model even when that model is in
              the cloud, and sends it the topic, your note for the lesson, your questions and the course pages you added. While
              Privacy Mirror is on, names, emails and the rest are replaced first, as in a chat.
            </Caption1>
          </div>
          <Switch
            checked={studyCloud ?? false}
            disabled={studyBusy || studyCloud === null}
            onChange={(_, d) => setStudy(d.checked)}
            aria-label="Let Study use a cloud model"
          />
        </div>
        {studyError && (
          <MessageBar intent="error" layout="multiline">
            <MessageBarBody>{studyError}</MessageBarBody>
          </MessageBar>
        )}
      </Section>

      <Section title="Encrypted database" lead="Encrypts primnox.db at rest with a key derived from twelve words only you hold.">
        {vaultError && (
          <MessageBar intent="error" layout="multiline">
            <MessageBarBody>{vaultError}</MessageBarBody>
          </MessageBar>
        )}

        {mnemonic ? (
          <>
            <RecoveryWords words={mnemonic} requireConfirm onDone={() => void finishSetup(mnemonic)} />
            <div>
              <Button appearance="subtle" disabled={vaultBusy} onClick={() => setMnemonic(null)}>
                Cancel — leave encryption off
              </Button>
            </div>
          </>
        ) : vaultUnknown && vault === null ? (
          <MessageBar intent="warning" layout="multiline">
            <MessageBarBody>
              Primnox couldn't check whether the database is encrypted — its background service isn't responding.
            </MessageBarBody>
            <Button onClick={loadVault}>Check again</Button>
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
              on this machine. Turning this on shows you a 12-word phrase, asks for three of them back, then encrypts the database with a key derived from it,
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
              You'll be shown a 12-word recovery phrase once, and asked for three of them back before anything is
              encrypted. Have somewhere to write it down before you continue.
            </DialogContent>
            <DialogActions>
              <Button appearance="secondary" onClick={() => setConfirmSetup(false)}>
                Not now
              </Button>
              <Button appearance="primary" onClick={startSetup}>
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
            <DialogContent>
              The database goes back to being stored unencrypted on disk.
              {backupOn &&
                ' Your GitHub backup stops too — it only ever uploads encrypted data. What is already in the repository stays, and still opens with your current 12 words.'}
            </DialogContent>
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
