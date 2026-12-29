import { useEffect, useState } from 'react';
import {
  Avatar,
  Badge,
  Body1,
  Button,
  Caption1,
  Card,
  Field,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Link,
  MessageBar,
  MessageBarBody,
  MessageBarTitle,
  Switch,
  Text,
  Textarea,
  Title2,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { Dialog } from '../Dialog';
import { GooSpinner, PnxOpen, PnxSync } from '@primnox/ui';
import { api, ApiError, friendlyError, type Account } from '../../lib/crs';
import { BackupSetup } from '../account/BackupSetup';
import { useAccount } from '../account/context';
import { CONNECT_ENDINGS, DeviceCodePanel } from '../account/DeviceCodePanel';
import { Section, useSettingsStyles } from './shared';
import { IS_REMOTE, IS_WEB } from '../../lib/platform';
import { BetaCreditSection } from '../../web/BetaCreditSection';
import { YourPcsSection } from '../../web/remote/YourPcsSection';
import { RemoteControlSection } from './RemoteControlSection';
import { DevicesSection } from './DevicesSection';
import { DeleteAccountSection } from '../../web/DeleteAccountSection';

const useStyles = makeStyles({
  who: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalM },
  whoCard: {
    padding: `${tokens.spacingVerticalL} ${tokens.spacingHorizontalXL}`,
    borderRadius: tokens.borderRadiusXLarge,
    border: '1px solid var(--pnx-edge, rgba(255,255,255,.07))',
    backgroundColor: tokens.colorNeutralBackground1,
    backgroundImage: 'var(--pnx-glass)',
    boxShadow: 'var(--pnx-lit)',
  },
  whoText: { display: 'flex', flexDirection: 'column', minWidth: 0, flex: 1 },
  card: { gap: tokens.spacingVerticalM },
  /* Backup's state, unboxed like every other section on the page (a box here
     made it the one odd section out). */
  status: { display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: tokens.spacingVerticalM },
  head: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, flexWrap: 'wrap' },
  actions: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: tokens.spacingHorizontalS },
  device: { display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: tokens.spacingVerticalM },
  betaRow: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS, marginBottom: tokens.spacingVerticalM },
});

const when = (iso: string | null) => {
  if (!iso) return 'never';
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? iso
    : new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(d);
};

const PROVIDER_LABEL: Record<string, string> = { email: 'email', github: 'GitHub' };

/* The Primnox account, the GitHub connection, and the encrypted backup —
 * three sections because they are three things. The account is who you are
 * (the same as on the web); GitHub is only where backup writes; backup is the
 * data. Signing out removes the first two; disconnecting GitHub removes only
 * the second.
 *
 * Everything here reads and writes the one account the gate owns, so signing
 * out puts the sign-in screen up immediately. */
export function AccountTab() {
  const styles = useStyles();
  const s = useSettingsStyles();
  const { account, setAccount } = useAccount();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [settingUp, setSettingUp] = useState(false);
  const [confirmSignOut, setConfirmSignOut] = useState(false);
  const [confirmDisconnect, setConfirmDisconnect] = useState(false);
  const [confirmEscrow, setConfirmEscrow] = useState(false);
  /* Encryption on, escrow off: this computer keeps only the key the 12 words
     make, not the words. Switching escrow on then needs them typed back. */
  const [wordsNeeded, setWordsNeeded] = useState(false);
  const [words, setWords] = useState('');
  const [wordsError, setWordsError] = useState<string | null>(null);

  /* The account the gate holds is whatever it last heard. A backup that ran,
     or failed, in the background since then — or keys escrowed after a GitHub
     token rotated — would otherwise show here as it was, until restart. */
  useEffect(() => {
    let live = true;
    api
      .account()
      .then((fresh) => {
        if (live) setAccount(fresh);
      })
      .catch(() => {
        /* offline or restarting: what the gate already has is the best answer */
      });
    return () => {
      live = false;
    };
    // Once per opening of the tab.
  }, []);

  const closeEscrow = () => {
    setConfirmEscrow(false);
    setWords('');
    setWordsError(null);
  };

  const escrowOn = async () => {
    setBusy(true);
    setError(null);
    setWordsError(null);
    try {
      setAccount(await api.setBeta({ escrow: true, ...(wordsNeeded ? { words } : {}) }));
      setWordsNeeded(false);
      closeEscrow();
    } catch (e) {
      if (e instanceof ApiError && e.code === 'words_needed') {
        setWordsNeeded(true);
      } else if (e instanceof ApiError && e.code === 'wrong_words') {
        setWordsError(e.message);
      } else {
        closeEscrow();
        setError(friendlyError(e));
      }
    } finally {
      setBusy(false);
    }
  };

  const run = async (fn: () => Promise<Account>) => {
    setBusy(true);
    setError(null);
    try {
      setAccount(await fn());
    } catch (e) {
      setError(friendlyError(e));
    } finally {
      setBusy(false);
    }
  };

  const user = account.user;
  const gh = account.github;
  const backup = account.backup;
  const connecting = gh.device?.status === 'pending';
  const connectEnding = gh.device && !connecting ? CONNECT_ENDINGS[gh.device.status] : null;
  const displayName = user?.name || user?.email || 'Your account';

  return (
    <>
      <Title2>Account</Title2>
      <Caption1 className={s.lead}>
        {IS_WEB
          ? 'Your Primnox account. Your chats are kept in it, encrypted, so they follow you to any browser. Your own passphrase is in Privacy & Security.'
          : IS_REMOTE
            ? 'The Primnox account this PC is signed in to.'
            : 'Your Primnox account, the GitHub connection backup uses, and the encrypted backup.'}
      </Caption1>
      <br />

      {error && (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}

      <Section title="Primnox account" lead={IS_WEB ? 'The same account as the Primnox desktop app.' : 'The same account as Primnox on the web.'}>
        {!account.credentials_saved && (
          <MessageBar intent="warning" layout="multiline">
            <MessageBarBody>
              <MessageBarTitle>This computer couldn't save your Primnox sign-in</MessageBarTitle>
              There's no system keychain available, so the session only lasts until Primnox closes. You'll stay signed in
              here, but the beta check-in and key escrow stop working after a restart until you sign out and in again.
            </MessageBarBody>
          </MessageBar>
        )}
        <div className={mergeClasses(styles.who, styles.whoCard)}>
          <Avatar name={displayName} color="colorful" image={user?.avatar_url ? { src: user.avatar_url } : undefined} size={48} />
          <div className={styles.whoText}>
            <Text weight="semibold" truncate wrap={false} block title={displayName}>{displayName}</Text>
            {/* How they sign in, under the address: beside it, on a phone, it lay on top of it. */}
            <Caption1 className={s.sub} truncate wrap={false} block>
              {user?.name && user.email ? user.email : user?.provider ? `Signed in with ${PROVIDER_LABEL[user.provider] ?? user.provider}` : ''}
            </Caption1>
            {user?.name && user.email && user.provider && (
              <Caption1 className={s.sub}>Signed in with {PROVIDER_LABEL[user.provider] ?? user.provider}</Caption1>
            )}
          </div>
          {/* From a browser using this PC, signing the PC out is one of the things left to the PC (remote/policy.py). */}
          {!IS_REMOTE && (
            <Button disabled={busy} onClick={() => setConfirmSignOut(true)}>
              Sign out
            </Button>
          )}
        </div>
      </Section>

      <DevicesSection />

      {/* Not in a browser using this PC: the account stays at the PC (remote/policy.py). */}
      {!IS_REMOTE && <BetaCreditSection />}

      {/* Remote control: on the web, this account's PCs; on a PC, its switch. */}
      {IS_WEB ? <YourPcsSection /> : <RemoteControlSection />}

      {/* GitHub backup and the beta check-in belong to the desktop app: the web
          account is already the encrypted copy, kept by Primnox Web's server.
          From a browser using a PC they are left out too: they change only at the PC. */}
      {!IS_WEB && !IS_REMOTE && (
        <>
      <Section boxed title="GitHub for backup" lead="Backup writes to one private repository in your GitHub account. This isn't how you sign in.">
        {gh.connected ? (
          <div className={styles.who}>
            <Avatar name={gh.login ?? undefined} image={gh.avatar_url ? { src: gh.avatar_url } : undefined} size={32} />
            <div className={styles.whoText}>
              <Text weight="semibold">@{gh.login}</Text>
              {/* The token is still on disk, so the login shows — but GitHub
                  is refusing it. Saying "Connected" next to the warning bar
                  below would contradict it. */}
              <Caption1 className={s.sub}>{gh.reauth_needed ? 'Needs reconnecting' : 'Connected'}</Caption1>
            </div>
            <Button disabled={busy} onClick={() => setConfirmDisconnect(true)}>
              Disconnect
            </Button>
          </div>
        ) : (
          !connecting && (
            <div className={styles.actions}>
              <Caption1 className={s.sub}>Not connected.</Caption1>
              <Button disabled={busy} onClick={() => run(api.githubConnect)}>
                Connect GitHub
              </Button>
            </div>
          )
        )}

        {gh.connected && !gh.credentials_saved && (
          <MessageBar intent="warning" layout="multiline">
            <MessageBarBody>
              <MessageBarTitle>This computer couldn't save the GitHub connection</MessageBarTitle>
              There's no system keychain available, so it only lasts until Primnox closes. Backup stops after that until you
              connect again.
            </MessageBarBody>
          </MessageBar>
        )}

        {gh.reauth_needed && !connecting && (
          <MessageBar intent="warning" layout="multiline">
            <MessageBarBody>
              <MessageBarTitle>GitHub disconnected Primnox</MessageBarTitle>
              Everything here still works. Backup is paused until you connect GitHub again.
            </MessageBarBody>
            <Button disabled={busy} onClick={() => run(api.githubConnect)}>
              Connect again
            </Button>
          </MessageBar>
        )}

        {connecting && (
          <Card className={styles.device}>
            <DeviceCodePanel account={account} onChange={setAccount} />
          </Card>
        )}
        {connectEnding && (
          <MessageBar intent="warning" layout="multiline">
            <MessageBarBody>{connectEnding}</MessageBarBody>
          </MessageBar>
        )}
      </Section>

      <Section boxed title="Encrypted backup" lead="A copy of your chats, memory and settings in a private primnox-data repository. Only encrypted data is uploaded. Files you attached or Primnox made aren't included yet, so keep your own copies of those.">
        {settingUp ? (
          <Card className={styles.card}>
            <BackupSetup variant="settings" onClose={() => setSettingUp(false)} />
          </Card>
        ) : backup.state === 'blocked_account_mismatch' ? (
          <MessageBar intent="warning" layout="multiline">
            <MessageBarBody>
              <MessageBarTitle>This computer's data belonged to a different Primnox account</MessageBarTitle>
              Backup won't send it to this account's repository unless you say so.
            </MessageBarBody>
            <Button disabled={busy} onClick={() => run(api.backupConfirmOwner)}>
              Back up for {displayName}
            </Button>
          </MessageBar>
        ) : backup.state === 'off' || backup.state === 'needs_install' ? (
          <div className={styles.status}>
            <div className={styles.head}>
              <Badge appearance="tint" color="informative">
                Off
              </Badge>
            </div>
            {backup.last_error ? (
              <Caption1 className={s.sub}>{backup.last_error}</Caption1>
            ) : (
              <Caption1 className={s.sub}>
                Nothing is uploaded. Turning this on needs encryption (your 12 words) first, then GitHub connected.
              </Caption1>
            )}
            <div className={styles.actions}>
              <Button appearance="primary" disabled={busy || gh.reauth_needed} onClick={() => setSettingUp(true)}>
                Turn on backup
              </Button>
            </div>
          </div>
        ) : (
          <div className={styles.status}>
            <div className={styles.head}>
              {backup.state === 'running' ? (
                <>
                  <GooSpinner size="tiny" />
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
            {backup.access_warning && (
              <MessageBar intent="warning" layout="multiline">
                <MessageBarBody>{backup.access_warning}</MessageBarBody>
              </MessageBar>
            )}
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
                icon={<PnxSync />}
                disabled={busy || backup.state === 'running' || gh.reauth_needed}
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
          </div>
        )}
      </Section>

      <Section boxed title="Beta" lead="Primnox is in beta. These three are the only things it sends about you, and each is yours to switch off.">
        <div className={styles.betaRow}>
          <Switch
            checked={account.beta.checkin}
            disabled={busy}
            onChange={(_, d) => run(() => api.setBeta({ checkin: d.checked }))}
            label="Tell Primnox this build is in use"
          />
          <Caption1 className={s.sub}>
            Sends your account, this computer's id, and which version and operating system it runs, when Primnox starts and
            once a day while it's open. Never what you write, open or ask.
          </Caption1>
        </div>

        <div className={styles.betaRow}>
          <Switch
            checked={account.beta.stats}
            disabled={busy}
            onChange={(_, d) => run(() => api.setBeta({ stats: d.checked }))}
            label="Tell Primnox how replies on AI credits went"
          />
          <Caption1 className={s.sub}>
            Only for replies Primnox pays for: which model, how long it took, how many tokens, and whether it failed. Never
            what you wrote or the answer, and nothing from incognito chats.
          </Caption1>
        </div>

        <div className={styles.betaRow}>
          <Switch
            checked={account.beta.escrow}
            disabled={busy}
            /* Off needs no ceremony — it deletes. On is the consent, so it
               goes through the dialog where the whole sentence is visible. */
            onChange={(_, d) => (d.checked ? setConfirmEscrow(true) : run(() => api.setBeta({ escrow: false })))}
            label="Let the Primnox team recover my data if I lose my 12 words"
          />
          {account.beta.escrow && account.beta.escrow_error ? (
            /* Agreed to, but it never arrived. Saying "your keys are safe
               with Primnox" here is the one mistake that would cost somebody
               their data on the day they asked for them back. */
            <MessageBar intent="error" layout="multiline">
              <MessageBarBody>
                <MessageBarTitle>Your keys have not been copied</MessageBarTitle>
                {account.beta.escrow_error}
              </MessageBarBody>
            </MessageBar>
          ) : account.beta.escrow ? (
            <MessageBar intent="warning" layout="multiline">
              <MessageBarBody>
                <MessageBarTitle>Your keys are uploaded</MessageBarTitle>
                {account.beta.escrow_warning}
                {account.beta.escrow_pushed_at && ` Last copied ${when(account.beta.escrow_pushed_at)}.`}
              </MessageBarBody>
            </MessageBar>
          ) : account.beta.escrow_withdraw_pending ? (
            /* Off, but the delete hasn't reached Primnox yet. "Nobody at
               Primnox can open your backup" would be untrue until it does. */
            <MessageBar intent="warning" layout="multiline">
              <MessageBarBody>
                <MessageBarTitle>Your keys are still on Primnox's servers</MessageBarTitle>
                Escrow is off, but the uploaded copies couldn't be deleted yet — Primnox wasn't online. It deletes them
                automatically the next time it can.
              </MessageBarBody>
            </MessageBar>
          ) : (
            <Caption1 className={s.sub}>
              Off. Your 12 words stay on this computer, and nobody at Primnox can open your backup — including if you
              ask them to.
            </Caption1>
          )}
        </div>
      </Section>
        </>
      )}

      {!IS_REMOTE && user?.email && <DeleteAccountSection email={user.email} />}

      <Dialog open={confirmEscrow} onOpenChange={(_, d) => (d.open ? setConfirmEscrow(true) : closeEscrow())}>
        <DialogSurface>
          <DialogBody>
            <DialogTitle>Upload your keys to Primnox?</DialogTitle>
            <DialogContent>
              {account.beta.escrow_warning}
              {wordsNeeded && (
                <Field
                  label="Your 12 recovery words"
                  hint="This computer keeps only the key they make, not the words themselves, so type them here to upload them."
                  validationMessage={wordsError ?? undefined}
                  validationState={wordsError ? 'error' : 'none'}
                  style={{ marginTop: tokens.spacingVerticalM }}
                >
                  <Textarea
                    value={words}
                    onChange={(_, d) => setWords(d.value)}
                    autoComplete="off"
                    spellCheck={false}
                    resize="vertical"
                  />
                </Field>
              )}
            </DialogContent>
            <DialogActions>
              <Button appearance="secondary" onClick={closeEscrow}>
                Cancel
              </Button>
              <Button
                appearance="primary"
                disabled={busy || (wordsNeeded && words.trim().split(/\s+/).length !== 12)}
                onClick={() => void escrowOn()}
              >
                Upload my keys
              </Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>

      <Dialog open={confirmSignOut} onOpenChange={(_, d) => setConfirmSignOut(d.open)}>
        <DialogSurface>
          <DialogBody>
            <DialogTitle>Sign out of Primnox?</DialogTitle>
            <DialogContent>
              {IS_WEB
                ? 'Your chats stay in your account, encrypted. Sign in again, here or anywhere, to open them. If you set your own passphrase, you\u2019ll need that too.'
                : 'Your chats stay on this computer, and any backup already on GitHub stays there. Backup stops and GitHub is disconnected, and you\u2019ll need to sign in to use Primnox again.'}
              {(account.beta.escrow || account.beta.escrow_withdraw_pending) &&
                " The keys you uploaded to Primnox are deleted as you sign out — or, if you're offline, the next time you sign in on this computer."}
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

      <Dialog open={confirmDisconnect} onOpenChange={(_, d) => setConfirmDisconnect(d.open)}>
        <DialogSurface>
          <DialogBody>
            <DialogTitle>Disconnect GitHub?</DialogTitle>
            <DialogContent>
              Backup stops. What's already in the repository stays there, and you stay signed in to Primnox. To take away
              Primnox's GitHub access completely, also{' '}
              <Link as="button" inline onClick={() => run(() => api.openAccountPage('revoke'))}>
                revoke it on GitHub <PnxOpen fontSize={12} />
              </Link>
              .
            </DialogContent>
            <DialogActions>
              <Button appearance="secondary" onClick={() => setConfirmDisconnect(false)}>
                Cancel
              </Button>
              <Button
                appearance="primary"
                onClick={() => {
                  setConfirmDisconnect(false);
                  void run(api.githubDisconnect);
                }}
              >
                Disconnect
              </Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
    </>
  );
}
