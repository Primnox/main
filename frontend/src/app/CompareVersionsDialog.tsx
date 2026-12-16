import { useEffect, useMemo, useState } from 'react';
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
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { Dialog } from './Dialog';
import { diffLines, diffStats, GooSpinner } from '@primnox/ui';
import { api } from '../lib/crs';

const useStyles = makeStyles({
  surface: { width: 'min(1000px, 94vw)', maxWidth: 'none' },
  body: { maxHeight: '80vh', display: 'flex', flexDirection: 'column' },
  content: { overflow: 'auto', flex: 1 },
  table: {
    width: '100%',
    borderCollapse: 'collapse',
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    lineHeight: tokens.lineHeightBase300,
  },
  num: {
    width: '44px',
    textAlign: 'right',
    paddingRight: tokens.spacingHorizontalS,
    color: tokens.colorNeutralForeground3,
    userSelect: 'none',
    verticalAlign: 'top',
  },
  mark: { width: '16px', color: tokens.colorNeutralForeground3, userSelect: 'none', verticalAlign: 'top' },
  text: { whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' },
  added: { backgroundColor: tokens.colorPaletteGreenBackground1 },
  removed: { backgroundColor: tokens.colorPaletteRedBackground1 },
  stats: { color: tokens.colorNeutralForeground3 },
});

type Files = Record<string, string>;

/* What restoring an old version of a document would change.
 *
 * The History menu used to restore on click. Restoring is a forward move — it
 * writes a new version carrying the old content, so nothing is destroyed — but
 * it still replaces what the document says now, so the change is shown first
 * and restoring is a separate, deliberate button.
 */
export function CompareVersionsDialog({
  workspaceId,
  current,
  target,
  onClose,
  onRestore,
}: {
  workspaceId: string;
  current: number;
  target: number | null;
  onClose: () => void;
  onRestore: (version: number) => Promise<void>;
}) {
  const styles = useStyles();
  const [before, setBefore] = useState<Files | null>(null);
  const [after, setAfter] = useState<Files | null>(null);
  const [changed, setChanged] = useState<{ created: string[]; modified: string[]; deleted: string[] } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (target == null) return;
    let live = true;
    setBefore(null);
    setAfter(null);
    setChanged(null);
    setError(null);
    Promise.all([api.workspace(workspaceId, current), api.workspace(workspaceId, target), api.workspaceDiff(workspaceId, current, target)])
      .then(([cur, old, diff]) => {
        if (!live) return;
        setBefore(cur.files ?? {});
        setAfter(old.files ?? {});
        setChanged(diff);
      })
      .catch((e: Error) => live && setError(e.message));
    return () => {
      live = false;
    };
  }, [workspaceId, current, target]);

  /* "Before" is what the document says now and "after" is what restoring
     would make it say, so the diff reads as the effect of pressing Restore. */
  const sections = useMemo(() => {
    if (!before || !after) return [];
    const paths = [...new Set([...Object.keys(before), ...Object.keys(after)])].sort();
    return paths.map((path) => ({ path, rows: diffLines(before[path] ?? '', after[path] ?? '') }));
  }, [before, after]);

  if (target == null) return null;
  const totals = sections.reduce(
    (acc, s) => {
      const st = diffStats(s.rows);
      return { added: acc.added + st.added, removed: acc.removed + st.removed };
    },
    { added: 0, removed: 0 },
  );

  return (
    <Dialog open onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface className={styles.surface}>
        <DialogBody className={styles.body}>
          <DialogTitle>
            Restore v{target}? <Caption1 className={styles.stats}>(currently v{current})</Caption1>
          </DialogTitle>
          <DialogContent className={styles.content}>
            {error && (
              <MessageBar intent="error">
                <MessageBarBody>{error}</MessageBarBody>
              </MessageBar>
            )}
            {!before && !error && <GooSpinner size="tiny" />}
            {changed && (
              <Caption1 className={styles.stats}>
                Restoring adds {totals.added} line{totals.added === 1 ? '' : 's'} and removes {totals.removed}
                {changed.created.length + changed.deleted.length > 0
                  ? ` · files ${[...changed.created.map((p) => `+${p}`), ...changed.deleted.map((p) => `−${p}`)].join(', ')}`
                  : ''}
                . It's saved as a new version, so the current text stays in history.
              </Caption1>
            )}
            {sections.map((section) => (
              <div key={section.path}>
                {sections.length > 1 && <Caption1>{section.path}</Caption1>}
                <table className={styles.table}>
                  <tbody>
                    {section.rows.map((row, i) => (
                      <tr
                        key={i}
                        className={mergeClasses(row.type === 'added' && styles.added, row.type === 'removed' && styles.removed)}
                      >
                        <td className={styles.num}>{row.oldLine ?? ''}</td>
                        <td className={styles.num}>{row.newLine ?? ''}</td>
                        <td className={styles.mark}>{row.type === 'added' ? '+' : row.type === 'removed' ? '−' : ''}</td>
                        <td className={styles.text}>{row.text || ' '}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ))}
          </DialogContent>
          <DialogActions>
            <Button appearance="secondary" onClick={onClose}>
              Cancel
            </Button>
            <Button
              appearance="primary"
              disabled={busy || !before}
              onClick={async () => {
                setBusy(true);
                try {
                  await onRestore(target);
                  onClose();
                } catch (e) {
                  setError(e instanceof Error ? e.message : 'Could not restore that version.');
                } finally {
                  setBusy(false);
                }
              }}
            >
              Restore v{target}
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
