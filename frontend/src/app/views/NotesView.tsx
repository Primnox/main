import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Body1,
  Button,
  Caption1,
  Input,
  MessageBar,
  MessageBarBody,
  SearchBox,
  Spinner,
  Text,
  Textarea,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { AddRegular, CodeRegular, DocumentTextRegular, EditRegular } from '@fluentui/react-icons';
import { api, type WorkspaceRow } from '../../lib/crs';
import { CanvasBlock } from '../CanvasBlock';
import { LinkedItems } from '../LinkedItems';
import { usePageFrame } from '../PageFrame';

const PROSE_KINDS = new Set(['markdown', 'doc', 'text']);
const PROSE_FILE = /\.(md|markdown|txt)$/i;

const useStyles = makeStyles({
  root: { display: 'flex', height: '100%' },
  links: {
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalL}`,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  list: {
    width: '300px',
    flex: 'none',
    borderRight: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground2,
    display: 'flex',
    flexDirection: 'column',
    minHeight: 0,
  },
  listHeader: {
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalS,
    // The page frame's top inset and title height (PageFrame.tsx), so "Notes"
    // sits where every other page's title does.
    padding: `${tokens.spacingVerticalXXL} ${tokens.spacingHorizontalL} ${tokens.spacingVerticalM}`,
  },
  titleRow: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', minHeight: '40px' },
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
  pane: { flex: 1, minWidth: 0, minHeight: 0, padding: `${tokens.spacingVerticalXXL} ${tokens.spacingHorizontalXXXL}`, display: 'flex', flexDirection: 'column' },
  paneBar: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'flex-end',
    gap: tokens.spacingHorizontalS,
    marginBottom: tokens.spacingVerticalS,
  },
  editor: { flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS },
  editorText: {
    flex: 1,
    minHeight: 0,
    '& textarea': { fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase300, maxHeight: 'none', height: '100%' },
  },
  saveHint: { flex: 1, color: tokens.colorNeutralForeground3 },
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

/* `id` is null for a note not yet saved: nothing exists until Save, so an
   abandoned "New note" leaves no empty document behind. */
type Draft = { id: string | null; path: string; title: string; content: string };

/* Notes are the documents Primnox writes with you: the workspaces a chat
 * creates and edits (GET /workspaces), and ones started here. Each opens with
 * its full version history, and restoring a version is a forward move —
 * nothing is lost by looking back.
 *
 * Editing by hand writes a new version through the same store the model
 * writes through, so a hand edit is exactly as reversible as one of its edits,
 * and a chat that later changes the note starts from what was typed here.
 * Only prose is editable here: a code workspace with several files is the
 * chat's to change, and one textarea can't honestly stand in for it.
 */
export function NotesView({ selectedId, onSelect }: { selectedId: string | null; onSelect: (id: string) => void }) {
  const styles = useStyles();
  const frame = usePageFrame();
  const [docs, setDocs] = useState<WorkspaceRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const [draft, setDraft] = useState<Draft | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const d = await api.workspaces();
      const list = [...(d.workspaces ?? [])].sort((a, b) => b.updated_at - a.updated_at);
      setDocs(list);
      setError(null);
      return list;
    } catch (e) {
      setDocs((prev) => prev ?? []);
      setError(e instanceof Error ? e.message : String(e));
      return [];
    }
  }, []);

  useEffect(() => {
    load().then((list) => {
      if (!selectedId && list.length) onSelect(list[0].id);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (docs ?? []).filter((d) => !q || d.title.toLowerCase().includes(q));
  }, [docs, query]);

  const active = docs?.find((d) => d.id === selectedId);

  const startEditing = async (doc: WorkspaceRow) => {
    setSaveError(null);
    try {
      const ws = await api.workspace(doc.id);
      const paths = Object.keys(ws.files ?? {});
      const path = paths.find((p) => PROSE_FILE.test(p)) ?? paths[0];
      setDraft({ id: doc.id, path, title: ws.title, content: ws.files[path] ?? '' });
    } catch (e) {
      setSaveError(e instanceof Error ? e.message : String(e));
    }
  };

  const newNote = () => {
    setSaveError(null);
    setDraft({ id: null, path: 'note.md', title: '', content: '' });
  };

  const save = async () => {
    if (!draft) return;
    setSaving(true);
    setSaveError(null);
    try {
      const title = draft.title.trim() || 'Untitled note';
      if (draft.id) {
        await api.saveWorkspaceFiles(draft.id, { [draft.path]: draft.content }, title);
        await load();
      } else {
        const ws = await api.createNote(title, draft.content);
        await load();
        onSelect(ws.id);
      }
      setDraft(null);
    } catch (e) {
      setSaveError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  const editable = !!active && PROSE_KINDS.has(active.kind);
  const editingActive = !!draft && (draft.id === null || (!!active && draft.id === active.id));

  return (
    <div className={styles.root}>
      <div className={styles.list}>
        <div className={styles.listHeader}>
          <div className={styles.titleRow}>
            <h1 className={frame.title}>Notes</h1>
            <Button appearance="primary" size="small" icon={<AddRegular />} onClick={newNote}>
              New note
            </Button>
          </div>
          <Caption1 className={styles.intro}>Notes you write, and documents written with Primnox in a chat.</Caption1>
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
              onClick={() => {
                if (draft && draft.id !== d.id) setDraft(null);
                onSelect(d.id);
              }}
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
        {saveError && (
          <MessageBar intent="error" layout="multiline">
            <MessageBarBody>Couldn't save: {saveError}</MessageBarBody>
          </MessageBar>
        )}
        {editingActive && draft ? (
          <div className={styles.editor}>
            <Input
              value={draft.title}
              placeholder="Untitled note"
              autoFocus={draft.id === null}
              aria-label="Note title"
              size="large"
              appearance="underline"
              onChange={(_, d) => setDraft({ ...draft, title: d.value })}
            />
            <Textarea
              className={styles.editorText}
              value={draft.content}
              aria-label="Note text"
              placeholder="Write in Markdown…"
              resize="none"
              autoFocus={draft.id !== null}
              onChange={(_, d) => setDraft({ ...draft, content: d.value })}
              onKeyDown={(e) => {
                if ((e.ctrlKey || e.metaKey) && e.key === 's') {
                  e.preventDefault();
                  save();
                }
              }}
            />
            <div className={styles.paneBar}>
              <Caption1 className={styles.saveHint}>Saving adds a version, so History can always bring back the last one.</Caption1>
              <Button onClick={() => setDraft(null)} disabled={saving}>
                Cancel
              </Button>
              <Button appearance="primary" onClick={save} disabled={saving}>
                {saving ? 'Saving…' : 'Save'}
              </Button>
            </div>
          </div>
        ) : active ? (
          <>
            {editable && (
              <div className={styles.paneBar}>
                <Button icon={<EditRegular />} onClick={() => startEditing(active)}>
                  Edit
                </Button>
              </div>
            )}
            <div className={styles.links}>
              <LinkedItems id={active.id} />
            </div>
            <CanvasBlock
              key={`${active.id}-${active.current_version}`}
              id={active.id}
              title={active.title}
              version={active.current_version}
              fill
            />
          </>
        ) : (
          docs &&
          docs.length === 0 && (
            <div className={styles.empty}>
              <DocumentTextRegular fontSize={32} />
              <Text weight="semibold">Nothing written yet</Text>
              <Body1>Start a note, or ask Primnox to draft something — an essay, a proposal, a script — and it will appear here.</Body1>
              <Button appearance="primary" icon={<AddRegular />} onClick={newNote}>
                New note
              </Button>
            </div>
          )
        )}
      </div>
    </div>
  );
}
