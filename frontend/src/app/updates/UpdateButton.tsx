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
  Text,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { GooSpinner } from '@primnox/ui';
import { ArrowSync16Regular } from '@fluentui/react-icons';
import { useUpdates, type Updates } from './UpdateContext';

const useStyles = makeStyles({
  pill: { height: '24px', minWidth: 0, whiteSpace: 'nowrap' },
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
