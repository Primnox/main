import { useState } from 'react';
import { Button, Caption1, ProgressBar, Switch, Text } from '@fluentui/react-components';
import { Section, useSettingsStyles } from '../settings/shared';
import { InstallDialog } from './UpdateButton';
import { useUpdates, type UpdateStatus } from './UpdateContext';

const MB = 1024 * 1024;

function megabytes(bytes: number): string {
  return `${(bytes / MB).toFixed(bytes < 10 * MB ? 1 : 0)} MB`;
}

function when(ms: number): string {
  return new Date(ms).toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
}

export function statusLine(status: UpdateStatus): string {
  switch (status.kind) {
    case 'unsupported':
      return 'Updates come with the Primnox desktop app.';
    case 'off':
      return status.reason;
    case 'idle':
      return 'Not checked yet.';
    case 'checking':
      return 'Checking for updates…';
    case 'current':
      return `Primnox is up to date. Checked at ${when(status.checkedAt)}.`;
    case 'downloading':
      return status.total
        ? `Downloading Primnox ${status.update.version} — ${megabytes(status.downloaded)} of ${megabytes(status.total)}.`
        : `Downloading Primnox ${status.update.version} — ${megabytes(status.downloaded)}.`;
    case 'ready':
      return `Primnox ${status.update.version} is ready to install.`;
    case 'installing':
      return `Installing Primnox ${status.update.version}…`;
    case 'failed':
      return status.message;
  }
}

/* Settings › About. The version, where updates stand, and the two things a
 * person can decide: check now, and whether to check on their own. */
export function UpdatesSection() {
  const s = useSettingsStyles();
  const updates = useUpdates();
  const { status } = updates;
  const [open, setOpen] = useState(false);
  if (status.kind === 'unsupported') return null;

  const busy = status.kind === 'checking' || status.kind === 'downloading' || status.kind === 'installing';
  const tone = status.kind === 'failed' ? s.bad : status.kind === 'ready' ? s.ok : s.sub;

  return (
    <Section
      title="Updates"
      lead="New versions of Primnox are published on GitHub. Each one is checked against Primnox's signing key before it installs, and installing always waits for you."
      actions={
        status.kind === 'ready' ? (
          <Button appearance="primary" onClick={() => setOpen(true)}>
            Restart and update
          </Button>
        ) : (
          <Button onClick={() => void updates.check()} disabled={busy || status.kind === 'off'}>
            Check for updates
          </Button>
        )
      }
    >
      <Text role="status" className={tone}>
        {statusLine(status)}
      </Text>
      {status.kind === 'downloading' && (
        <ProgressBar value={status.total ? status.downloaded / status.total : undefined} aria-label="Update download" />
      )}
      {status.kind !== 'off' && (
        <div className={s.row}>
          <div className={s.rowText}>
            <Text weight="semibold">Check for updates automatically</Text>
            <Caption1 className={s.sub}>
              Asks for the newest version when Primnox starts, every hour, and when you come back to it, and downloads it.
              Off, Primnox only checks when you press the button.
            </Caption1>
          </div>
          <Switch
            checked={updates.auto}
            onChange={(_, d) => updates.setAuto(d.checked)}
            aria-label="Check for updates automatically"
          />
        </div>
      )}
      <InstallDialog
        open={open}
        onClose={() => setOpen(false)}
        updates={updates}
        version={'update' in status && status.update ? status.update.version : ''}
      />
    </Section>
  );
}
