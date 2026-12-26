import { useEffect, useState } from 'react';
import {
  Body1,
  Button,
  Caption1,
  Checkbox,
  Field,
  MessageBar,
  MessageBarBody,
  MessageBarTitle,
  Radio,
  RadioGroup,
  Subtitle2,
  Textarea,
  Title2,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { GooSpinner } from '@primnox/ui';
import { ApiError, api, friendlyError, type BackupsFound } from '../../lib/crs';
import { inTauri, restartApp } from '../../lib/updates';
import { useAccount } from './context';
import { ConnectGitHub } from './ConnectGitHub';

const useStyles = makeStyles({
  panel: { display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: tokens.spacingVerticalL, width: '100%' },
  lead: { color: tokens.colorNeutralForeground2 },
  fine: { color: tokens.colorNeutralForeground3 },
  actions: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: tokens.spacingHorizontalS },
  working: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS },
  words: { width: '100%' },
});

const day = (iso: string | null) => {
  const d = new Date(iso ?? '');
  return Number.isNaN(d.getTime()) ? 'an unknown day' : new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(d);
};
const size = (bytes: number | null) => (bytes ? ` · ${bytes < 1_048_576 ? '<1' : Math.round(bytes / 1_048_576)} MB` : '');

/* Bringing a backup back, on a new computer or on this one (backend/primnox2/account/restore.py).
 *
 * What it replaces is said before anything happens, and has to be ticked: the database that is here isn't kept.
 * After that it is only laid ready. The swap is made at the next start, because the running app holds the
 * database open, so until then it can be called off. */
export function RestoreBackup({ variant, onClose }: { variant: 'first-run' | 'settings'; onClose: () => void }) {
  const styles = useStyles();
  const { account, setAccount } = useAccount();
  const [found, setFound] = useState<BackupsFound | null>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const [words, setWords] = useState('');
  const [sure, setSure] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [wordsError, setWordsError] = useState<string | null>(null);
  const connected = account.github.connected && !account.github.reauth_needed;
  const ready = account.backup.restore_from;
  const leave = variant === 'first-run' ? 'Back' : 'Cancel';

  const look = async () => {
    setError(null);
    setFound(null);
    try {
      const got = await api.backups();
      setFound(got);
      setPicked(got.backups.find((b) => !b.newer)?.id ?? null);
    } catch (e) {
      setError(friendlyError(e, 'Primnox could not look for your backups.'));
    }
  };
  useEffect(() => {
    if (connected && !ready) void look();
    // GitHub arriving connected is what starts it.
  }, [connected, ready]);

  const run = async (fn: () => Promise<void>, fallback: string) => {
    setBusy(true);
    setError(null);
    setWordsError(null);
    try {
      await fn();
    } catch (e) {
      if (e instanceof ApiError && e.code === 'wrong_words') setWordsError(e.message);
      else setError(friendlyError(e, fallback));
    } finally {
      setBusy(false);
    }
  };
  const restore = () =>
    run(async () => {
      setAccount(await api.backupRestore(picked!, words));
      setWords('');
    }, 'The backup could not be restored. Nothing was changed.');

  const problem = error && (
    <MessageBar intent="error" layout="multiline">
      <MessageBarBody>{error}</MessageBarBody>
    </MessageBar>
  );

  if (ready) {
    return (
      <div className={styles.panel}>
        <MessageBar intent="warning" layout="multiline">
          <MessageBarBody>
            <MessageBarTitle>Your backup from {day(ready)} is ready</MessageBarTitle>
            {inTauri() ? 'Restart Primnox to finish.' : 'Close Primnox and open it again to finish.'} It takes the place of
            what is here now, so what you do until then isn't kept.
          </MessageBarBody>
        </MessageBar>
        <div className={styles.actions}>
          {inTauri() && (
            <Button appearance="primary" disabled={busy} onClick={() => run(restartApp, 'Could not restart Primnox. Close it and open it again.')}>
              Restart now
            </Button>
          )}
          <Button disabled={busy} onClick={() => run(async () => { setAccount(await api.backupRestoreCancel()); onClose(); }, 'Could not call it off.')}>
            Keep what is here
          </Button>
        </div>
        {problem}
      </div>
    );
  }

  if (!connected) {
    return (
      <div className={styles.panel}>
        <ConnectGitHub
          title="Connect GitHub to find your backup"
          lead="Your backup is in a private repository in your own GitHub account. Connect the account you made it with."
          leave={leave}
          onLeave={onClose}
        />
      </div>
    );
  }

  const count = words.trim() ? words.trim().split(/\s+/).length : 0;
  const here = found?.chats_here ?? 0;
  return (
    <div className={styles.panel}>
      {/* On first run this is the whole window; in Settings it is a part of a section. */}
      {variant === 'first-run' ? <Title2 as="h1">Restore a backup</Title2> : <Subtitle2 as="h3">Restore a backup</Subtitle2>}
      {!found && !error && (
        <div className={styles.working} role="status">
          <GooSpinner size="small" />
          <Body1>Looking for your backups…</Body1>
        </div>
      )}
      {found && found.backups.length === 0 && (
        <Body1 className={styles.lead}>There is no backup in @{account.github.login}'s GitHub yet. If you made one with another account, connect that one.</Body1>
      )}
      {found && found.backups.length > 0 && (
        <>
          <Body1 className={styles.lead}>
            Your chats, memory and settings come back as they were that day, with anything you deleted or forgot since. Attached
            files and your model keys aren't in a backup.
          </Body1>
          <Field label="Which one">
            <RadioGroup value={picked ?? ''} onChange={(_, d) => setPicked(d.value)} disabled={busy}>
              {found.backups.map((b) => (
                <Radio
                  key={b.id}
                  value={b.id}
                  disabled={b.newer}
                  label={
                    <>
                      {day(b.created_at)}
                      <Caption1 className={styles.fine} block>
                        {b.this_computer ? 'This computer' : 'Another computer'}
                        {size(b.bytes)}
                        {b.newer && ' · Made by a newer Primnox. Update this one first.'}
                      </Caption1>
                    </>
                  }
                />
              ))}
            </RadioGroup>
          </Field>
          <Field
            className={styles.words}
            label="Its 12 words"
            hint="The ones you wrote down on the computer that made it. This computer is encrypted with them from then on."
            validationState={wordsError ? 'error' : 'none'}
            validationMessage={wordsError ?? undefined}
          >
            <Textarea value={words} disabled={busy} autoComplete="off" spellCheck={false} onChange={(_, d) => { setWords(d.value); setWordsError(null); }} />
          </Field>
          {here > 0 && (
            <Checkbox
              checked={sure}
              disabled={busy}
              onChange={(_, d) => setSure(!!d.checked)}
              label={`Replace what is on this computer: ${here === 1 ? 'one chat' : `${here} chats`}, and its memory, notes and settings. They can't be brought back.`}
            />
          )}
          {busy && (
            <div className={styles.working} role="status">
              <GooSpinner size="small" />
              <Body1>Fetching and opening your backup…</Body1>
            </div>
          )}
        </>
      )}
      {problem}
      <div className={styles.actions}>
        {found && found.backups.length > 0 && (
          <Button appearance="primary" disabled={busy || !picked || count !== 12 || (here > 0 && !sure)} onClick={restore}>
            Restore
          </Button>
        )}
        {error && !found && (
          <Button appearance="primary" onClick={() => void look()}>
            Try again
          </Button>
        )}
        <Button appearance="subtle" disabled={busy} onClick={onClose}>
          {leave}
        </Button>
      </div>
    </div>
  );
}
