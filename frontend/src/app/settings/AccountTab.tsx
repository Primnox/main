import { useState } from 'react';
import {
  Avatar,
  Badge,
  Body1,
  Button,
  Caption1,
  Card,
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Link,
  MessageBar,
  MessageBarBody,
  MessageBarTitle,
  Spinner,
  Text,
  Title2,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { ArrowSyncRegular, OpenRegular } from '@fluentui/react-icons';
import { api, type Account } from '../../lib/crs';
import { BackupSetup } from '../account/BackupSetup';
import { useAccount } from '../account/context';
import { DeviceCodePanel } from '../account/SignInScreen';
import { Section, useSettingsStyles } from './shared';

const useStyles = makeStyles({
  who: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalM },
  whoText: { display: 'flex', flexDirection: 'column', minWidth: 0, flex: 1 },
  card: { gap: tokens.spacingVerticalM },
  head: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, flexWrap: 'wrap' },
  actions: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: tokens.spacingHorizontalS },
  device: { display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: tokens.spacingVerticalM },
});

const when = (iso: string | null) => {
  if (!iso) return 'never';
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? iso
    : new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(d);
};

/* Who is signed in, and the encrypted backup.
 *
 * Everything here reads and writes the one account the gate owns, so signing
 * out puts the sign-in screen up immediately. The backup states each get one
 * sentence and at most two buttons — the one thing to do next, and the way
 * out. */
export function AccountTab() {
  const styles = useStyles();
  const s = useSettingsStyles();
  const { account, setAccount } = useAccount();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [settingUp, setSettingUp] = useState(false);
  const [confirmSignOut, setConfirmSignOut] = useState(false);

  const run = async (fn: () => Promise<Account>) => {
    setBusy(true);
    setError(null);
    try {
      setAccount(await fn());
    } catch (e) {
      setError(e instanceof Error ? e.message : 'That didn’t work. Try again.');
    } finally {
      setBusy(false);
    }
  };

  const user = account.user;
  const backup = account.backup;
  const signingInAgain = account.device?.status === 'pending';

  return (
    <>
      <Title2>Account</Title2>
      <Caption1 className={s.lead}>The GitHub account you sign in with, and the encrypted backup to your own repository.</Caption1>
      <br />

      <Section title="GitHub account">
        <div className={styles.who}>
          <Avatar name={user?.name ?? user?.login ?? undefined} image={user?.avatar_url ? { src: user.avatar_url } : undefined} size={48} />
          <div className={styles.whoText}>
            <Text weight="semibold">{user?.name ?? user?.login}</Text>
            <Caption1 className={s.sub}>@{user?.login}</Caption1>
          </div>
          <Button disabled={busy} onClick={() => setConfirmSignOut(true)}>
            Sign out
          </Button>
        </div>

        {!account.credentials_saved && (
          <MessageBar intent="warning" layout="multiline">
            <MessageBarBody>
              <MessageBarTitle>This computer couldn't save your GitHub sign-in</MessageBarTitle>
              There's no system keychain available, so the sign-in only lasts until Primnox closes. The app keeps working;
              backup stops until you sign in again.
            </MessageBarBody>
          </MessageBar>
        )}

        {account.reauth_needed && !signingInAgain && (
          <MessageBar intent="warning" layout="multiline">
            <MessageBarBody>
              <MessageBarTitle>GitHub signed Primnox out</MessageBarTitle>
              Everything here still works. Backup is paused until you sign in again.
            </MessageBarBody>
            <Button disabled={busy} onClick={() => run(api.signinStart)}>
              Sign in again
            </Button>
          </MessageBar>
        )}

        {signingInAgain && (
          <Card className={styles.device}>
            <DeviceCodePanel account={account} onChange={setAccount} />
          </Card>
        )}
      </Section>

      <Section title="Encrypted backup" lead="A copy of your chats, memory and settings in a private primnox-data repository in your GitHub account. Only encrypted data is uploaded.">
        {error && (
          <MessageBar intent="error" layout="multiline">
            <MessageBarBody>{error}</MessageBarBody>
          </MessageBar>
        )}

        {settingUp ? (
          <Card className={styles.card}>
            <BackupSetup variant="settings" onClose={() => setSettingUp(false)} />
          </Card>
        ) : backup.state === 'blocked_account_mismatch' ? (
          <MessageBar intent="warning" layout="multiline">
            <MessageBarBody>
              <MessageBarTitle>This computer's data belonged to a different GitHub account</MessageBarTitle>
              Backup won't send it to @{user?.login}'s repository unless you say so.
            </MessageBarBody>
            <Button disabled={busy} onClick={() => run(api.backupConfirmOwner)}>
              Back up to @{user?.login}
            </Button>
          </MessageBar>
        ) : backup.state === 'off' || backup.state === 'needs_install' ? (
          <Card className={styles.card}>
            <div className={styles.head}>
              <Badge appearance="tint" color="informative">
                Off
              </Badge>
            </div>
            {backup.last_error ? (
              <Caption1 className={s.sub}>{backup.last_error}</Caption1>
            ) : (
              <Caption1 className={s.sub}>
                Nothing is uploaded. Turning this on needs encryption (your 12 words) first, then permission for one private
                repository.
              </Caption1>
            )}
            <div className={styles.actions}>
              <Button appearance="primary" disabled={busy || account.reauth_needed} onClick={() => setSettingUp(true)}>
                Turn on backup
              </Button>
            </div>
          </Card>
        ) : (
          <Card className={styles.card}>
            <div className={styles.head}>
              {backup.state === 'running' ? (
                <>
                  <Spinner size="tiny" />
                  <Text>Backing up…</Text>
                </>
              ) : backup.state === 'error' ? (
                <Badge appearance="tint" color="danger">
                  Last backup failed
                </Badge>
              ) : (
                <Badge appearance="tint" color="success">
                  On
                </Badge>
              )}
              <Caption1 className={s.sub}>Last backup: {when(backup.last_pushed_at)}</Caption1>
            </div>
            {backup.state === 'error' && backup.last_error && <Body1>{backup.last_error}</Body1>}
            {backup.repo_full_name && (
              <Caption1 className={s.sub}>
                Stored in{' '}
                <Link as="button" inline onClick={() => run(() => api.openAccountPage('repo'))}>
                  {backup.repo_full_name}
                </Link>
              </Caption1>
            )}
            <div className={styles.actions}>
              <Button
                appearance="primary"
                icon={<ArrowSyncRegular />}
                disabled={busy || backup.state === 'running' || account.reauth_needed}
                onClick={() => run(api.backupRun)}
              >
                Back up now
              </Button>
              <Button disabled={busy} onClick={() => run(api.backupDisable)}>
                Turn off backup
              </Button>
            </div>
            <Caption1 className={s.sub}>
              Turning it off stops uploads. What's already in the repository stays until you delete it on GitHub.
            </Caption1>
          </Card>
        )}
      </Section>

      <Dialog open={confirmSignOut} onOpenChange={(_, d) => setConfirmSignOut(d.open)}>
        <DialogSurface>
          <DialogBody>
            <DialogTitle>Sign out of Primnox?</DialogTitle>
            <DialogContent>
              Your chats stay on this computer, and the backup already on GitHub stays there. Backup stops, and you'll need to
              sign in to use Primnox again. To take away Primnox's access completely, also{' '}
              <Link as="button" inline onClick={() => run(() => api.openAccountPage('revoke'))}>
                revoke it on GitHub <OpenRegular fontSize={12} />
              </Link>
              .
            </DialogContent>
            <DialogActions>
              <Button appearance="secondary" onClick={() => setConfirmSignOut(false)}>
                Cancel
              </Button>
              <Button
                appearance="primary"
                onClick={() => {
                  setConfirmSignOut(false);
                  void run(api.signout);
                }}
              >
                Sign out
              </Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
    </>
  );
}
