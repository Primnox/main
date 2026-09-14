import { useEffect, useMemo, useState } from 'react';
import {
  Body1,
  Caption1,
  MessageBar,
  MessageBarBody,
  SearchBox,
  Spinner,
  Text,
  Title2,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { CodeRegular, DocumentTextRegular } from '@fluentui/react-icons';
import { api, type WorkspaceRow } from '../../lib/crs';
import { CanvasBlock } from '../CanvasBlock';

const PROSE_KINDS = new Set(['markdown', 'doc', 'text']);

const useStyles = makeStyles({
  root: { display: 'flex', height: '100%' },
  list: {
    width: '300px',
    flex: 'none',
    borderRight: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    display: 'flex',
    flexDirection: 'column',
    minHeight: 0,
  },
  listHeader: {
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalS,
    padding: tokens.spacingHorizontalM,
  },
  intro: { color: tokens.colorNeutralForeground3 },
  rows: { flex: 1, minHeight: 0, overflowY: 'auto' },
  row: {
    display: 'flex',
    gap: tokens.spacingHorizontalS,
    alignItems: 'flex-start',
    width: '100%',
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`,
    textAlign: 'left',
    color: tokens.colorNeutralForeground1,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
  },
  rowActive: { backgroundColor: tokens.colorNeutralBackground1Selected },
  rowIcon: { color: tokens.colorNeutralForeground3, marginTop: '2px', flex: 'none' },
  rowText: { minWidth: 0, display: 'flex', flexDirection: 'column' },
  meta: { color: tokens.colorNeutralForeground3 },
  pane: { flex: 1, minWidth: 0, minHeight: 0, padding: tokens.spacingHorizontalXXL, display: 'flex', flexDirection: 'column' },
  empty: {
    flex: 1,
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    gap: tokens.spacingVerticalS,
    color: tokens.colorNeutralForeground3,
    textAlign: 'center',
    padding: tokens.spacingHorizontalXXL,
  },
});

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });

/* Notes are the documents Primnox writes with you: the workspaces a chat
 * creates and edits (GET /workspaces). Each opens with its full version
 * history, and restoring a version is a forward move — nothing is lost by
 * looking back.
 *
 * There is no create button because there is no endpoint that creates a
 * document outside a conversation; a note starts as a request in chat
 * ("draft a proposal for…"), which is also how it gets edited. The rich-text
 * editor that used to be here edited mock notes held in component state and
 * lost them on navigation.
 */
export function NotesView({ selectedId, onSelect }: { selectedId: string | null; onSelect: (id: string) => void }) {
  const styles = useStyles();
  const [docs, setDocs] = useState<WorkspaceRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState('');

  useEffect(() => {
    api
      .workspaces()
      .then((d) => {
        const list = [...(d.workspaces ?? [])].sort((a, b) => b.updated_at - a.updated_at);
        setDocs(list);
        if (!selectedId && list.length) onSelect(list[0].id);
      })
      .catch((e: Error) => {
        setDocs([]);
        setError(e.message);
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (docs ?? []).filter((d) => !q || d.title.toLowerCase().includes(q));
  }, [docs, query]);

  const active = docs?.find((d) => d.id === selectedId);

  return (
    <div className={styles.root}>
      <div className={styles.list}>
        <div className={styles.listHeader}>
          <Title2>Notes</Title2>
          <Caption1 className={styles.intro}>Documents written with Primnox. Ask for one in a chat to start a new note.</Caption1>
          <SearchBox placeholder="Search notes" value={query} onChange={(_, d) => setQuery(d.value)} />
        </div>
        <div className={styles.rows}>
          {docs === null && <Spinner size="tiny" />}
          {docs?.length === 0 && !error && <Body1 className={styles.empty}>No notes yet.</Body1>}
          {shown.map((d) => (
            <button
              key={d.id}
              type="button"
              className={mergeClasses(styles.row, d.id === selectedId && styles.rowActive)}
              aria-current={d.id === selectedId ? 'true' : undefined}
              onClick={() => onSelect(d.id)}
            >
              {PROSE_KINDS.has(d.kind) ? (
                <DocumentTextRegular fontSize={16} className={styles.rowIcon} />
              ) : (
                <CodeRegular fontSize={16} className={styles.rowIcon} />
              )}
              <span className={styles.rowText}>
                <Text weight="semibold">{d.title}</Text>
                <Caption1 className={styles.meta}>
                  v{d.current_version} · {dateFormat.format(new Date(d.updated_at))}
                </Caption1>
              </span>
            </button>
          ))}
        </div>
      </div>

      <div className={styles.pane}>
        {error && (
          <MessageBar intent="error" layout="multiline">
            <MessageBarBody>Could not load notes: {error}</MessageBarBody>
          </MessageBar>
        )}
        {active ? (
          <CanvasBlock key={active.id} id={active.id} title={active.title} version={active.current_version} fill />
        ) : (
          docs &&
          docs.length === 0 && (
            <div className={styles.empty}>
              <DocumentTextRegular fontSize={32} />
              <Text weight="semibold">Nothing written yet</Text>
              <Body1>Ask Primnox to draft something — an essay, a proposal, a script — and it will appear here.</Body1>
            </div>
          )
        )}
      </div>
    </div>
  );
}
