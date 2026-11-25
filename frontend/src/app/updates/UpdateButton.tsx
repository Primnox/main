import { useRef, useState } from 'react';
import {
  Button,
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  MessageBar,
  MessageBarBody,
  Popover,
  PopoverSurface,
  PopoverTrigger,
  Text,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { GooSpinner, UpdateDropIcon, WaveBar } from '@primnox/ui';
import { ArrowSync16Regular } from '@fluentui/react-icons';
import { useUpdates, type Updates } from './UpdateContext';

const useStyles = makeStyles({
  pill: { height: '24px', minWidth: 0, whiteSpace: 'nowrap' },
  /* The download, small and then open (U2 → U1, the user's pick). */
  downloadSurface: { width: '260px', display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS },
  downloadHead: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: tokens.spacingHorizontalS },
  downloadMeta: { color: tokens.colorNeutralForeground3, fontVariantNumeric: 'tabular-nums' },
  body: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM },
  notes: {
    maxHeight: '240px',
    overflowY: 'auto',
    whiteSpace: 'pre-wrap',
    padding: tokens.spacingHorizontalM,
    borderRadius: tokens.borderRadiusMedium,
    backgroundColor: tokens.colorNeutralBackground3,
    fontSize: tokens.fontSizeBase200,
  },
});

/* In the title bar, once an update has downloaded — the one place visible on
 * every screen, the sign-in screen included. Nothing shows before then: a
 * check or a download in progress is not something to act on. */
export function UpdateButton() {
  const styles = useStyles();
  const updates = useUpdates();
  const [open, setOpen] = useState(false);
  /* Kept while a retry is checking again, when the status carries none. */
  const version = useRef('');
  const { status } = updates;
  if ('update' in status && status.update) version.current = status.update.version;
  const pill = status.kind === 'ready' || status.kind === 'installing';
  /* A download in progress gets a quiet chip (U2: a drop falling into a tray)
     that opens to the version and a wave bar (U1), and minimises again. It
     asks nothing of the person; it only says the update is on its way. */
  if (status.kind === 'downloading') {
    const pct = status.total ? (100 * status.downloaded) / status.total : null;
    const mb = (n: number) => `${(n / 1_048_576).toFixed(1)} MB`;
    return (
      <Popover withArrow positioning="below-end">
        <PopoverTrigger disableButtonEnhancement>
          <Button size="small" appearance="subtle" shape="rounded" className={styles.pill} icon={<UpdateDropIcon />} aria-label={`Downloading Primnox ${status.update.version}`}>
            {pct !== null ? `${Math.round(pct)}%` : 'Update'}
          </Button>
        </PopoverTrigger>
        <PopoverSurface className={styles.downloadSurface}>
          <div className={styles.downloadHead}>
            <Text weight="semibold">Primnox {status.update.version}</Text>
            <Text size={200} className={styles.downloadMeta}>
              {status.total ? `${mb(status.downloaded)} of ${mb(status.total)}` : mb(status.downloaded)}
            </Text>
          </div>
          <WaveBar percent={pct} label={`Downloading Primnox ${status.update.version}`} />
          <Text size={200} className={styles.downloadMeta}>Downloading. You can keep working; it installs only when you say so.</Text>
        </PopoverSurface>
      </Popover>
    );
  }
  /* The dialog outlives the pill: a failed install keeps it open to say why. */
  if (!pill && !open) return null;

  return (
    <>
      {pill && <Button
        size="small"
        appearance="primary"
        shape="rounded"
        className={styles.pill}
        icon={<ArrowSync16Regular />}
        onClick={() => setOpen(true)}
      >
        Update ready
      </Button>}
      <InstallDialog open={open} onClose={() => setOpen(false)} updates={updates} version={version.current} />
    </>
  );
}

export function InstallDialog({
  open,
  onClose,
  updates,
  version,
}: {
  open: boolean;
  onClose: () => void;
  updates: Updates;
  version: string;
}) {
  const styles = useStyles();
  const { status } = updates;
  const installing = status.kind === 'installing';
  const notes = 'update' in status ? status.update?.notes : null;

  return (
    <Dialog open={open} onOpenChange={(_, d) => !installing && !d.open && onClose()}>
      <DialogSurface>
        <DialogBody>
          <DialogTitle>Update to Primnox {version}</DialogTitle>
          <DialogContent className={styles.body}>
            <Text>
              Primnox will close, install the update and open again — usually within a minute. Anything still running
              stops: a reply being written, or a window Primnox is controlling.
            </Text>
            {notes && (
              <>
                <Text weight="semibold">What's new</Text>
                <div className={styles.notes}>{notes}</div>
              </>
            )}
            {status.kind === 'failed' && (
              <MessageBar intent="error">
                <MessageBarBody>{status.message}</MessageBarBody>
              </MessageBar>
            )}
          </DialogContent>
          <DialogActions>
            <Button appearance="secondary" onClick={onClose} disabled={installing}>
              Later
            </Button>
            {status.kind === 'failed' ? (
              <Button appearance="primary" onClick={() => void updates.check()}>
                Try again
              </Button>
            ) : (
              <Button
                appearance="primary"
                disabled={status.kind !== 'ready'}
                icon={installing ? <GooSpinner size="tiny" /> : undefined}
                onClick={() => void updates.install()}
              >
                {installing ? 'Closing Primnox…' : 'Restart and update'}
              </Button>
            )}
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
