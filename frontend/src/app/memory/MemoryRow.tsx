/* One thing that is remembered, and what can be done with it: in the list (views/MemoryView.tsx), and in the panel beside
 * the circles (Circles.tsx), which gives it other classes and the same buttons. */
import { Badge, Button, Caption1, Textarea, Tooltip, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import type { MemoryRow as Row } from '../../lib/crs';
import { isComposing } from '../../lib/keys';
import { toYou } from '../memoryWords';
import { cameFrom, dateFormat } from './words';

const useStyles = makeStyles({
  superseded: { textDecorationLine: 'line-through', color: tokens.colorNeutralForeground3 },
  /* One line about you and what you can do with it. Each was a card 110px high with a pencil and a bin. */
  memoryCard: {
    display: 'flex',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: '8px 16px',
    padding: '14px 12px 14px 20px',
    marginBottom: tokens.spacingVerticalS,
    borderRadius: '16px',
    backgroundColor: 'var(--pnx-desk)',
  },
  memoryBody: { flex: '1 1 260px', minWidth: 0, display: 'flex', flexDirection: 'column', gap: '2px' },
  memoryText: { fontSize: '18px', lineHeight: '25px', fontWeight: tokens.fontWeightSemibold, letterSpacing: '-0.01em', overflowWrap: 'anywhere' },
  meta: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, color: tokens.colorNeutralForeground3 },
  actions: { display: 'flex', gap: '6px', flex: 'none' },
});

/** What the screen does for a row. It keeps which one is being changed, so its words outlive another view of them. */
export type RowDeeds = {
  busy: boolean;
  editId: string | null;
  editText: string;
  setEditText: (text: string) => void;
  change: (m: Row) => void;
  cancel: () => void;
  save: (id: string) => void;
  forget: (id: string) => void;
  putBack: (id: string) => void;
  /** The words of the one that replaced it, where that is known. */
  replacedBy: (m: Row) => string | undefined;
};

export function MemoryRow({ m, deeds, inPanel = false }: { m: Row; deeds: RowDeeds; inPanel?: boolean }) {
  const styles = useStyles();
  const { busy, editId, editText, setEditText, change, cancel, save, forget, putBack, replacedBy } = deeds;
  const newer = m.superseded_by ? replacedBy(m) : undefined;
  const from = `${cameFrom(m.provenance)} · ${dateFormat.format(new Date(m.updated_at ?? m.created_at))}`;
  return (
    <article className={inPanel ? 'pnx-known-row' : styles.memoryCard}>
      <div className={inPanel ? 'pnx-known-body' : styles.memoryBody}>
        {editId === m.id ? (
          <Textarea
            aria-label={inPanel ? 'What is remembered' : undefined}
            value={editText}
            onChange={(_, d) => setEditText(d.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !isComposing(e) && !e.shiftKey) {
                e.preventDefault();
                save(m.id);
              }
              if (e.key === 'Escape') cancel();
            }}
            autoFocus
            resize="vertical"
          />
        ) : inPanel ? (
          <span className="pnx-known-text" dir="auto" data-long={m.text.length > 160 || undefined} data-replaced={!!m.superseded_by || undefined}>{toYou(m.text)}</span>
        ) : (
          <span className={mergeClasses(styles.memoryText, !!m.superseded_by && styles.superseded)}>{toYou(m.text)}</span>
        )}
        <div className={inPanel ? 'pnx-known-from' : styles.meta}>
          {/* A memory a later, similar one replaced stays findable and
              forgettable but is no longer what Primnox believes. Shown
              identically to a live one, two contradictory memories read
              as Primnox believing both. */}
          {m.superseded_by && (
            <Tooltip
              content={`Replaced by a more recent memory${newer ? `: "${newer}"` : ''}. Kept here, not shown to Primnox.`}
              relationship="description"
            >
              <Badge appearance="outline" size={inPanel ? 'large' : 'small'}>
                Replaced
              </Badge>
            </Tooltip>
          )}
          {inPanel ? <span>{from}</span> : <Caption1>{from}</Caption1>}
        </div>
      </div>
      <div className={inPanel ? 'pnx-known-do' : styles.actions}>
        {editId === m.id ? (
          <>
            <Button appearance="primary" disabled={busy} onClick={() => save(m.id)}>Save</Button>
            <Button onClick={cancel}>Cancel</Button>
          </>
        ) : (
          <>
            {m.superseded_by && (
              <Button disabled={busy} onClick={() => putBack(m.id)}>Use it again</Button>
            )}
            <Button aria-label={`Change: ${toYou(m.text)}`} onClick={() => change(m)}>
              Change
            </Button>
            <Button aria-label={`Forget: ${toYou(m.text)}`} disabled={busy} onClick={() => forget(m.id)}>Forget</Button>
          </>
        )}
      </div>
    </article>
  );
}
