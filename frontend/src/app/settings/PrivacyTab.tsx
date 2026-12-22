import { useCallback, useEffect, useState } from 'react';
import {
  Badge,
  Button,
  ProgressBar,
  Caption1,
  Card,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  MessageBar,
  MessageBarBody,
  Switch,
  Text,
  Title2,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { Dialog } from '../Dialog';
import { GooSpinner, PnxLock, PnxLockOpen } from '@primnox/ui';
import { api, friendlyError, turnsFromHistory, type VaultStatus } from '../../lib/crs';
import { allChatsAsMarkdown, type ExportedChat } from '../../lib/exportChat';
import { saveArtifact } from '../artifactMeta';
import { inTauri, restartApp } from '../../lib/updates';
import { useAccount } from '../account/context';
import { RecoveryWords } from '../account/RecoveryWords';
import { GuideInline } from './GuideInline';
import { Section, useSettingsStyles } from './shared';
import { IS_REMOTE, IS_WEB } from '../../lib/platform';
import { EncryptionSection } from '../../web/EncryptionSection';

const useStyles = makeStyles({
  vaultCard: { gap: tokens.spacingVerticalM },
  vaultHead: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS },
  vaultActions: { display: 'flex', flexWrap: 'wrap', gap: tokens.spacingHorizontalS },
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
 * button), being set up (the twelve words shown once and asked back before
 * encryption is switched on), and on (status and a confirmed disable).
 *
 * Switching it on or off converts the database the next time Primnox starts,
 * not while it is open (`vault.pending`), so both cards say so until then.
 */
export function PrivacyTab() {
  const styles = useStyles();
  const s = useSettingsStyles();
  const [mirrorOn, setMirrorOn] = useState<boolean | null>(null);
  const [modelStatus, setModelStatus] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);
  const [exportNote, setExportNote] = useState<string | null>(null);
  const [exportDone, setExportDone] = useState<{ done: number; total: number } | null>(null);
  const exportAll = async () => {
    setExporting(true);
    setExportNote('Reading your chats…');
    try {
      const { conversations } = await api.listConversations();
      const chats: ExportedChat[] = [];
      const skipped: string[] = [];
      for (const [i, c] of (conversations as { id: string; title: string }[]).entries()) {
        setExportNote(`Reading chat ${i + 1} of ${conversations.length}…`);
        setExportDone({ done: i, total: conversations.length });
        try {
          const h = await api.history(c.id);
          chats.push({ title: c.title, turns: turnsFromHistory(h.turns) });
        } catch {
          skipped.push(c.title || c.id);
        }
      }
      if (!chats.length) {
        setExportNote(conversations.length ? 'None of your chats could be read.' : 'There are no chats to export.');
        return;
      }
      saveArtifact('Primnox chats', 'markdown', null, allChatsAsMarkdown(chats, skipped));
      setExportNote(`Exported ${chats.length} chat${chats.length === 1 ? '' : 's'}${skipped.length ? `; ${skipped.length} could not be read` : ''}.`);
    } catch (e) {
      setExportNote(`Export failed. ${friendlyError(e)}`);
    } finally {
      setExporting(false);
      setExportDone(null);
    }
  };
  const [mirrorBusy, setMirrorBusy] = useState(false);
  const [mirrorError, setMirrorError] = useState<string | null>(null);

  const { account } = useAccount();
  const [vault, setVault] = useState<VaultStatus | null>(null);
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

  /* Turning encryption on or off converts the database at the next start;
     the desktop shell can do that start now. In a browser tab there is no
     shell to restart, so the button isn't offered. */
  const [restarting, setRestarting] = useState(false);
  const restartNow = async () => {
    setRestarting(true);
    setVaultError(null);
    try {
      await restartApp();
    } catch (e) {
      setRestarting(false);
      setVaultError(friendlyError(e, 'Could not restart Primnox. Close it and open it again.'));
    }
  };
  const restartButton =
    vault?.pending && inTauri() ? (
      <Button appearance="primary" disabled={restarting} onClick={restartNow}>
        {restarting ? 'Restarting…' : 'Restart now'}
      </Button>
    ) : null;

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
      <Caption1 className={s.lead}>
        {IS_WEB
          ? 'Who can open your chats, and how to take a copy of them with you.'
          : 'What leaves this device when a cloud model is in use, and how your data is stored on it.'}
      </Caption1>
      <br />

      {/* The Privacy Mirror and the encrypted database belong to the desktop app;
          the web has its own optional passphrase (web/EncryptionSection.tsx). */}
      {IS_WEB && <EncryptionSection />}
      {!IS_WEB && (
      <Section boxed title="Privacy Mirror">
        <div className={s.row}>
          <div className={s.rowText}>
            <Caption1 className={s.sub}>
              Replace names, emails, phone numbers, addresses, cards, keys and more with placeholders before a turn leaves this
              device, and swap them back before you see the reply. It is only for cloud models and gateways: a model on this
              computer reads your words as they are, because they never leave. Under a reply you can see what was hidden,
              while it's on screen; the list of what stood for what is never saved. Code sessions don't use it: a cloud
              model gets your files and what commands print there as they are.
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
      )}

      <Section title="Export your chats" lead="Everything you and Primnox said, in one Markdown file you can keep. Incognito chats were never saved, so they are not in it."
        control={
          <Button appearance="secondary" disabled={exporting} onClick={exportAll}>
            {exporting ? 'Exporting…' : 'Export all chats'}
          </Button>
        }
      >
        {exportNote && <Caption1 className={s.sub} role="status">{exportNote}</Caption1>}
        {exportDone && <ProgressBar value={exportDone.done} max={exportDone.total} aria-label="Export progress" />}
      </Section>

      {!IS_WEB && IS_REMOTE && (
        <Section title="Encrypted database" lead="Encryption, and the twelve words that open it, can only be changed on the PC itself." />
      )}
      {!IS_WEB && !IS_REMOTE && (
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
          <GooSpinner size="tiny" />
        ) : !vault.enabled ? (
          <Card className={styles.vaultCard}>
            <div className={styles.vaultHead}>
              <PnxLockOpen fontSize={20} />
              <Text weight="semibold">Off</Text>
            </div>
            {vault.pending === 'decrypt' ? (
              <Caption1 className={s.sub}>
                Encryption turns off the next time Primnox starts. Until then the database stays encrypted. To turn it back
                on, restart Primnox first.
              </Caption1>
            ) : (
              <Caption1 className={s.sub}>
                The database sits on disk unencrypted, readable by anything with file access — a backup tool or another
                account on this machine. Turning this on shows you a 12-word phrase, asks for three of them back, then
                encrypts the database with a key derived from it the next time Primnox starts. From then on it stays
                encrypted on disk, while Primnox is open too, and opens automatically on normal startup.
              </Caption1>
            )}
            <div className={styles.vaultActions}>
              {vault.pending === 'decrypt' && restartButton}
              <Button
                appearance={vault.pending === 'decrypt' ? 'secondary' : 'primary'}
                disabled={vaultBusy || vault.pending === 'decrypt'}
                onClick={() => setConfirmSetup(true)}
              >
                {vaultBusy ? 'Setting up…' : 'Set up encryption'}
              </Button>
            </div>
          </Card>
        ) : (
          <Card className={styles.vaultCard}>
            <div className={styles.vaultHead}>
              <PnxLock fontSize={20} />
              <Badge appearance="tint" color="success">
                Encrypted
              </Badge>
              {vault.locked && (
                <Badge appearance="tint" color="warning">
                  Locked
                </Badge>
              )}
              {vault.pending === 'encrypt' && (
                <Badge appearance="tint" color="informative">
                  Takes effect at next start
                </Badge>
              )}
            </div>
            <Caption1 className={s.sub}>
              {vault.pending === 'encrypt'
                ? 'Your 12 words are set. The next time Primnox starts it encrypts the database, and from then on it stays encrypted on disk while Primnox is open too. Until then it is encrypted only while Primnox is closed. '
                : 'The database is encrypted on disk, while Primnox is open and while it is closed. It opens on startup with the key held in this machine\'s OS keychain. '}
              If that keychain entry is ever lost, this screen can't unlock it — keep the recovery phrase.
            </Caption1>
            <div className={styles.vaultActions}>
              {vault.pending === 'encrypt' && restartButton}
              <Button disabled={vaultBusy} onClick={() => setConfirmDisable(true)}>
                {vaultBusy ? 'Disabling…' : 'Turn off encryption'}
              </Button>
            </div>
          </Card>
        )}
      </Section>
      )}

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
              The next time Primnox starts, the database goes back to being stored unencrypted on disk.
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
