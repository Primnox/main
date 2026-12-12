import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Button,
  Caption1,
  Input,
  MessageBar,
  MessageBarBody,
  SearchBox,
  Text,
  Textarea,
  Title2,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { SkeletonRows } from '@primnox/ui';
import { AddRegular, ArrowLeftRegular, CodeRegular, EditRegular } from '@fluentui/react-icons';
import { PnxDocument } from '@primnox/ui';
import { api, type WorkspaceRow, errorText } from '../../lib/crs';
import { CanvasBlock } from '../CanvasBlock';
import { EmptyState } from '../PageChrome';
import { useElementWidth } from '../useWidth';

const PROSE_KINDS = new Set(['markdown', 'doc', 'text']);
const PROSE_FILE = /\.(md|markdown|txt)$/i;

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
    /* The title starts where Library's tab labels do and at the height of
       the other Library pages' titles, so switching tabs doesn't jog it. */
    padding: `${tokens.spacingVerticalXXXL} ${tokens.spacingHorizontalM} ${tokens.spacingVerticalM} 40px`,
  },
  titleRow: { display: 'flex', alignItems: 'center', justifyContent: 'space-between' },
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
  /* One at a time under NOTES_SIDE_MIN: the list, or the open note with a way
     back. Side by side at phone width the 300px list left the note 150px, a
     word to a line. */
  rootNarrow: { flexDirection: 'column' },
  listNarrow: { width: 'auto', flex: 1, borderRight: 'none' },
  listNarrowTop: { flex: 'none' },
  paneNarrow: { padding: tokens.spacingHorizontalL },
  back: { alignSelf: 'flex-start', marginBottom: tokens.spacingVerticalS },
  pane: { flex: 1, minWidth: 0, minHeight: 0, padding: tokens.spacingHorizontalXXL, display: 'flex', flexDirection: 'column' },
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
  listEmpty: { display: 'block', padding: `${tokens.spacingVerticalM} ${tokens.spacingHorizontalM}`, color: tokens.colorNeutralForeground3 },
  emptyPane: { flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: tokens.spacingHorizontalXXL },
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
const NOTES_SIDE_MIN = 640;

export function NotesView({ selectedId, onSelect }: { selectedId: string | null; onSelect: (id: string) => void }) {
  const styles = useStyles();
  const [docs, setDocs] = useState<WorkspaceRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const [draft, setDraft] = useState<Draft | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const rootRef = useRef<HTMLDivElement>(null);
  const narrow = useElementWidth(rootRef) < NOTES_SIDE_MIN;
  /* In the narrow layout: the list (true) or the open note (false). A note
     opened from elsewhere (search) shows the note; the first note picked for
     you on load does not, so the list comes first. */
  const [onList, setOnList] = useState(() => !selectedId);
  const autoPicked = useRef<string | null>(null);
  /* Back to the list puts focus on the note you came from; left on the
     removed button, it fell to the page and the keyboard lost its place. */
  const listRef = useRef<HTMLDivElement>(null);
  const focusRow = useRef(false);
  useEffect(() => {
    if (!onList || !focusRow.current) return;
    focusRow.current = false;
    listRef.current?.querySelector<HTMLElement>('[aria-current="true"]')?.focus();
  }, [onList]);
  useEffect(() => {
    if (selectedId && selectedId !== autoPicked.current) setOnList(false);
  }, [selectedId]);

  const load = useCallback(async () => {
    try {
      const d = await api.workspaces();
      const list = [...(d.workspaces ?? [])].sort((a, b) => b.updated_at - a.updated_at);
      setDocs(list);
      setError(null);
      return list;
    } catch (e) {
      setDocs((prev) => prev ?? []);
      setError(errorText(e));
      return [];
    }
  }, []);

  useEffect(() => {
    load().then((list) => {
      if (!selectedId && list.length) {
        autoPicked.current = list[0].id;
        onSelect(list[0].id);
      }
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
      setSaveError(errorText(e));
    }
  };

  const newNote = () => {
    setOnList(false);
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
      setSaveError(errorText(e));
    } finally {
      setSaving(false);
    }
  };

  const editable = !!active && PROSE_KINDS.has(active.kind);
  // With no notes at all the empty state (and its button) shows under the list.
  const showList = !narrow || onList;
  const showPane = !narrow || !onList || docs?.length === 0;
  const editingActive = !!draft && (draft.id === null || (!!active && draft.id === active.id));

  return (
    <div ref={rootRef} className={mergeClasses(styles.root, narrow && styles.rootNarrow)}>
      {showList && (
      <div className={mergeClasses(styles.list, narrow && styles.listNarrow, narrow && showPane && styles.listNarrowTop)}>
        <div className={styles.listHeader}>
          <div className={styles.titleRow}>
            <Title2>Notes</Title2>
            <Button className="pnx-jelly pnx-drop" appearance="primary" size="small" icon={<AddRegular />} onClick={newNote}>
              New note
            </Button>
          </div>
          <Caption1 className={styles.intro}>Notes you write, and documents written with Primnox in a chat.</Caption1>
          <SearchBox placeholder="Search notes" value={query} onChange={(_, d) => setQuery(d.value)} />
        </div>
        <div ref={listRef} className={`pnx-stagger ${styles.rows}`}>
          {docs === null && <div style={{ padding: 12 }}><SkeletonRows rows={4} label="Loading notes…" /></div>}
          {/* With no notes at all the pane beside this says so, with the
              button; the list repeating "No notes yet." said it twice. A search
              that matches nothing is the list's own news, so it says that. */}
          {docs && docs.length > 0 && shown.length === 0 && (
            <Caption1 className={styles.listEmpty}>No notes match "{query.trim()}".</Caption1>
          )}
          {shown.map((d) => (
            <button
              key={d.id}
              type="button"
              className={mergeClasses(styles.row, d.id === selectedId && styles.rowActive)}
              aria-current={d.id === selectedId ? 'true' : undefined}
              onClick={() => {
                if (draft && draft.id !== d.id) setDraft(null);
                setOnList(false);
                onSelect(d.id);
              }}
            >
              {PROSE_KINDS.has(d.kind) ? (
                <PnxDocument fontSize={16} className={styles.rowIcon} />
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

      )}

      {showPane && (
      <div className={mergeClasses(styles.pane, narrow && styles.paneNarrow, narrow && !onList && 'pnx-page')}>
        {narrow && !onList && (
          <Button
            appearance="subtle"
            icon={<ArrowLeftRegular />}
            className={styles.back}
            onClick={() => {
              setDraft(null);
              focusRow.current = true;
              setOnList(true);
            }}
          >
            All notes
          </Button>
        )}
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
            /* The same empty state as Files and Projects: icon in its disc,
               title, one line, one secondary action. The header's New note
               is the primary; a second drop here repeated it. */
            <div className={styles.emptyPane}>
              <EmptyState
                icon={<PnxDocument />}
                title="Nothing written yet"
                action={
                  <Button appearance="secondary" icon={<AddRegular />} onClick={newNote}>
                    Write a note
                  </Button>
                }
              >
                Start a note, or ask Primnox to draft something — an essay, a proposal, a script — and it will appear here.
              </EmptyState>
            </div>
          )
        )}
      </div>
      )}
    </div>
  );
}
