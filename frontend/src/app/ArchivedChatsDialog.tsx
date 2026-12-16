import { useCallback, useEffect, useState } from 'react';
import {
  Button,
  Caption1,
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
import { Dialog } from './Dialog';
import { RailListSkeleton } from '@primnox/ui';
import { api, errorText } from '../lib/crs';

const useStyles = makeStyles({
  list: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS, maxHeight: '420px', overflowY: 'auto' },
  row: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalS}`,
    borderRadius: tokens.borderRadiusMedium,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  text: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column' },
  title: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  sub: { color: tokens.colorNeutralForeground3 },
});

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' });

/* Archived chats — hidden from the sidebar, kept on disk.
 *
 * Archiving had no way back: a conversation archived from the row menu left
 * the list and nothing in the app could ever show it again. Restore puts it
 * back where it was; delete is the permanent option, confirmed inline because
 * it is the one that does not come back.
 */
export function ArchivedChatsDialog({
  open,
  onClose,
  onRestored,
  onOpen,
}: {
  open: boolean;
  onClose: () => void;
  onRestored: () => void;
  onOpen: (id: string) => void;
}) {
  const styles = useStyles();
  const [rows, setRows] = useState<any[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api
      .archivedConversations()
      .then((d) => setRows((d.conversations ?? []).filter((c: any) => c.archived_at)))
      .catch((e: Error) => {
        setRows([]);
        setError(e.message);
      });
  }, []);

  useEffect(() => {
    if (open) {
      setRows(null);
      setError(null);
      load();
    }
  }, [open, load]);

  const act = async (id: string, work: () => Promise<unknown>) => {
    setBusy(id);
    setError(null);
    try {
      await work();
      load();
      onRestored();
    } catch (e) {
      setError(errorText(e, 'That did not work.'));
    } finally {
      setBusy(null);
      setConfirming(null);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface>
        <DialogBody>
          <DialogTitle>Archived chats</DialogTitle>
          <DialogContent>
            {error && (
              <MessageBar intent="error">
                <MessageBarBody>{error}</MessageBarBody>
              </MessageBar>
            )}
            {rows === null ? (
              <RailListSkeleton label="Loading archived chats…" rows={4} />
            ) : rows.length === 0 ? (
              <Caption1 className={styles.sub}>Nothing archived. Archive a chat from its menu to hide it without deleting it.</Caption1>
            ) : (
              <div className={styles.list}>
                {rows.map((c) => (
                  <div key={c.id} className={styles.row}>
                    <div className={styles.text}>
                      <Text className={styles.title}>{c.title}</Text>
                      <Caption1 className={styles.sub}>
                        Archived {dateFormat.format(new Date(c.archived_at))} · {c.turn_count} message{c.turn_count === 1 ? '' : 's'}
                      </Caption1>
                    </div>
                    {confirming === c.id ? (
                      <>
                        <Caption1>Delete permanently?</Caption1>
                        <Button size="small" appearance="primary" className="pnx-danger" disabled={busy === c.id} onClick={() => act(c.id, () => api.closeConversation(c.id))}>
                          Delete
                        </Button>
                        <Button size="small" appearance="subtle" onClick={() => setConfirming(null)}>
                          Cancel
                        </Button>
                      </>
                    ) : (
                      <>
                        <Button
                          size="small"
                          disabled={busy === c.id}
                          onClick={() =>
                            act(c.id, async () => {
                              await api.updateConversation(c.id, { archived: false });
                            })
                          }
                        >
                          Restore
                        </Button>
                        <Button
                          size="small"
                          appearance="subtle"
                          disabled={busy === c.id}
                          onClick={() =>
                            act(c.id, async () => {
                              await api.updateConversation(c.id, { archived: false });
                              onOpen(c.id);
                              onClose();
                            })
                          }
                        >
                          Open
                        </Button>
                        <Button size="small" appearance="subtle" disabled={busy === c.id} onClick={() => setConfirming(c.id)}>
                          Delete
                        </Button>
                      </>
                    )}
                  </div>
                ))}
              </div>
            )}
          </DialogContent>
          <DialogActions>
            <Button appearance="secondary" onClick={onClose}>
              Close
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
