import { useEffect, useId, useMemo, useState } from 'react';
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  SearchBox,
  Text,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { BrainCircuitRegular, ChatRegular, DocumentTextRegular, FolderRegular, SettingsRegular } from '@fluentui/react-icons';
import { fileKindLabel, GooSpinner } from '@primnox/ui';
import { api, type AssetRow, type MemoryRow, type SearchResults, type WorkspaceRow } from '../lib/crs';
import { FilePreviewDialog, type PreviewTarget } from './FilePreviewDialog';
import { fileIcon } from './fileIcons';
import { shownTitle } from './RecentsPanel';
import { searchSettings, type SettingEntry } from './settings/settingsIndex';

const PER_GROUP = 5;

const useStyles = makeStyles({
  /* Anchored near the top, not centred: centred, the box jumped up and down
     as results came and went under the words being typed. */
  surface: { maxWidth: '600px', marginTop: '14vh', marginBottom: 'auto' },
  // A match reads as lifted in the palette's tint, keeping its own colour.
  mark: {
    backgroundColor: 'color-mix(in srgb, var(--pnx-main, #8e95e1) 34%, transparent)',
    color: 'inherit',
    borderRadius: tokens.borderRadiusSmall,
    padding: '0 1px',
  },
  body: { padding: tokens.spacingHorizontalM },
  // The box spans the dialog; it stopped at 40% and cut its own placeholder.
  searchBox: { width: '100%', maxWidth: '100%' },
  srOnly: { position: 'absolute', width: '1px', height: '1px', overflow: 'hidden', clip: 'rect(0 0 0 0)', whiteSpace: 'nowrap' },
  results: {
    marginTop: tokens.spacingVerticalM,
    maxHeight: '420px',
    overflowY: 'auto',
    display: 'flex',
    flexDirection: 'column',
    gap: '2px',
  },
  groupLabel: {
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalXS} ${tokens.spacingVerticalXXS}`,
    fontSize: tokens.fontSizeBase100,
    fontWeight: tokens.fontWeightSemibold,
    color: tokens.colorNeutralForeground3,
  },
  row: {
    display: 'flex',
    width: '100%',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalS}`,
    borderRadius: tokens.borderRadiusMedium,
    textAlign: 'left',
    color: tokens.colorNeutralForeground1,
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
    ':focus-visible': { backgroundColor: tokens.colorNeutralBackground1Hover },
  },
  rowActive: { backgroundColor: tokens.colorNeutralBackground1Selected },
  rowBody: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column' },
  rowText: { flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  rowSnippet: {
    color: tokens.colorNeutralForeground3,
    fontSize: tokens.fontSizeBase200,
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
  },
  rowMeta: { color: tokens.colorNeutralForeground3, fontSize: tokens.fontSizeBase200, flex: 'none' },
  fileIcon: { width: '16px', height: '16px' },
  empty: {
    padding: tokens.spacingHorizontalM,
    color: tokens.colorNeutralForeground3,
    textAlign: 'center',
  },
});

/* The typed words, marked wherever they occur in a result, case ignored. */
export function Marked({ text, query, className }: { text: string; query: string; className?: string }) {
  const q = query.trim();
  if (!q) return <>{text}</>;
  const lower = text.toLowerCase();
  const needle = q.toLowerCase();
  // A few letters change length when lowercased (İ → i̇); the offsets would
  // then point at the wrong letters, so such a text is shown unmarked.
  if (lower.length !== text.length) return <>{text}</>;
  const parts: React.ReactNode[] = [];
  let at = 0;
  for (let i = lower.indexOf(needle); i !== -1; i = lower.indexOf(needle, at)) {
    if (i > at) parts.push(text.slice(at, i));
    parts.push(<mark key={i} className={className}>{text.slice(i, i + needle.length)}</mark>);
    at = i + needle.length;
  }
  if (at < text.length) parts.push(text.slice(at));
  return <>{parts}</>;
}

type Item = { key: string; icon: React.ReactNode; text: string; snippet?: string; meta?: string; run: () => void };
type Group = { label: string; items: Item[] };

/* Ctrl+K — one box over everything Primnox holds.
 *
 * File and project names are matched here against lists read when the box
 * opens. Chats and documents are matched by what they SAY, through the
 * backend's /search: matching titles alone missed any word in a reply, in a
 * document's body, or past the sixty characters a chat's title keeps of its
 * first message. Memory uses the backend's own ranked search. A file opens
 * into its preview, a document into Notes, a memory into the Memory screen.
 *
 * Arrow keys move through the results and Enter opens one, as in any command
 * palette; the results were buttons only a Tab could reach.
 */
export function GlobalSearch({
  open,
  onClose,
  conversations,
  recent = [],
  folders,
  onOpenConversation,
  onOpenDocument,
  onNavigate,
  onOpenSetting,
}: {
  open: boolean;
  onClose: () => void;
  conversations: { id: string; title: string }[];
  /** The newest chats, newest first: what an empty box offers. */
  recent?: { id: string; title: string }[];
  folders: { id: string; name: string }[];
  onOpenConversation: (id: string) => void;
  onOpenDocument: (id: string) => void;
  onNavigate: (view: 'projects' | 'memory') => void;
  /** A setting, by the tab it is on and its label (tracker 4.11). */
  onOpenSetting?: (entry: SettingEntry) => void;
}) {
  const styles = useStyles();
  const [query, setQuery] = useState('');
  const [assets, setAssets] = useState<AssetRow[]>([]);
  const [documents, setDocuments] = useState<WorkspaceRow[]>([]);
  const [memories, setMemories] = useState<MemoryRow[]>([]);
  const [searchingMemory, setSearchingMemory] = useState(false);
  const [content, setContent] = useState<SearchResults>({ conversations: [], documents: [] });
  const [preview, setPreview] = useState<PreviewTarget | null>(null);
  const [active, setActive] = useState(0);
  const listId = useId();

  useEffect(() => {
    if (!open) return;
    api.assets().then((d) => setAssets(d.assets ?? [])).catch(() => setAssets([]));
    api.workspaces().then((d) => setDocuments(d.workspaces ?? [])).catch(() => setDocuments([]));
  }, [open]);

  useEffect(() => {
    const q = query.trim();
    if (!open || !q) {
      setMemories([]);
      return;
    }
    let live = true;
    setSearchingMemory(true);
    const handle = setTimeout(() => {
      api
        .memories(q)
        .then((d) => live && setMemories(d.memories ?? []))
        .catch(() => live && setMemories([]))
        .finally(() => live && setSearchingMemory(false));
      api
        .search(q)
        .then((d) => live && setContent({ conversations: d.conversations ?? [], documents: d.documents ?? [] }))
        .catch(() => live && setContent({ conversations: [], documents: [] }));
    }, 200);
    return () => {
      live = false;
      clearTimeout(handle);
    };
  }, [query, open]);

  useEffect(() => setActive(0), [query]);

  const close = () => {
    setQuery('');
    setContent({ conversations: [], documents: [] });
    onClose();
  };

  const groups: Group[] | null = useMemo(() => {
    const q = query.trim().toLowerCase();
    // An empty box offers the newest chats, so the common case — going back
    // to something from today — is Ctrl+K, arrow, Enter.
    if (!q)
      return recent.length
        ? [
            {
              label: 'Recent chats',
              items: recent.map((c) => ({
                key: c.id,
                icon: <ChatRegular fontSize={16} />,
                text: shownTitle(c.title),
                run: () => {
                  onOpenConversation(c.id);
                  close();
                },
              })),
            },
          ]
        : null;
    const has = (s: string | undefined) => !!s && s.toLowerCase().includes(q);
    return [
      {
        label: 'Chats',
        items: [
          ...conversations.filter((c) => has(c.title)).map((c) => ({ id: c.id, title: c.title, snippet: '' })),
          ...content.conversations.filter((c) => !c.archived),
        ]
          .filter((c, i, all) => all.findIndex((x) => x.id === c.id) === i)
          .slice(0, PER_GROUP)
          .map((c) => ({
            key: c.id,
            icon: <ChatRegular fontSize={16} />,
            text: shownTitle(c.title),
            snippet: c.snippet || undefined,
            run: () => {
              onOpenConversation(c.id);
              close();
            },
          })),
      },
      {
        label: 'Projects',
        items: folders
          .filter((f) => has(f.name))
          .slice(0, PER_GROUP)
          .map((f) => ({
            key: f.id,
            icon: <FolderRegular fontSize={16} />,
            text: f.name,
            run: () => {
              onNavigate('projects');
              close();
            },
          })),
      },
      {
        label: 'Files',
        items: assets
          .filter((a) => has(a.original_name))
          .slice(0, PER_GROUP)
          .map((a) => ({
            key: a.id,
            icon: <img src={fileIcon(a.kind, a.original_name)} alt="" aria-hidden="true" className={styles.fileIcon} />,
            text: a.original_name,
            // The date too: five decks all named deck.pptx read as five copies
            // of one file when the only line under each said "PowerPoint".
            meta: `${fileKindLabel(a.kind, a.original_name)} · ${new Date(a.created_at).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })}`,
            run: () => setPreview({ id: a.id, name: a.original_name }),
          })),
      },
      {
        label: 'Documents',
        items: [
          ...documents.filter((w) => has(w.title)).map((w) => ({ id: w.id, title: w.title, snippet: '', meta: `v${w.current_version}` })),
          ...content.documents.map((w) => ({ id: w.id, title: w.title, snippet: w.snippet, meta: undefined as string | undefined })),
        ]
          .filter((w, i, all) => all.findIndex((x) => x.id === w.id) === i)
          .slice(0, PER_GROUP)
          .map((w) => ({
            key: w.id,
            icon: <DocumentTextRegular fontSize={16} />,
            text: w.title,
            snippet: w.snippet || undefined,
            meta: w.meta,
            run: () => {
              onOpenDocument(w.id);
              close();
            },
          })),
      },
      {
        label: 'Memory',
        items: memories.slice(0, PER_GROUP).map((m) => ({
          key: m.id,
          icon: <BrainCircuitRegular fontSize={16} />,
          text: m.text,
          meta: m.category,
          run: () => {
            onNavigate('memory');
            close();
          },
        })),
      },
      {
        // Matched here, from the settings index: settings live in the app,
        // not the backend, so nothing to wait for.
        label: 'Settings',
        items: onOpenSetting
          ? searchSettings(q, undefined, PER_GROUP).map((e) => ({
              key: `setting:${e.tab}:${e.label}`,
              icon: <SettingsRegular fontSize={16} />,
              text: e.label === e.tab ? e.tab : e.label,
              meta: e.label === e.tab ? 'Settings' : `Settings · ${e.tab}`,
              run: () => {
                onOpenSetting(e);
                close();
              },
            }))
          : [],
      },
    ].filter((g) => g.items.length > 0);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query, conversations, recent, folders, assets, documents, memories, content, onOpenSetting]);

  const flat = useMemo(() => (groups ?? []).flatMap((g) => g.items), [groups]);
  const activeItem = flat[Math.min(active, flat.length - 1)];
  const onKeyDown = (e: React.KeyboardEvent) => {
    if (flat.length === 0) return;
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActive((i) => (i + 1) % flat.length);
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActive((i) => (i - 1 + flat.length) % flat.length);
    } else if (e.key === 'Enter' && activeItem) {
      e.preventDefault();
      activeItem.run();
    }
  };
  const optionId = (key: string) => `${listId}-${key}`;

  return (
    <>
      <Dialog open={open} onOpenChange={(_, data) => !data.open && close()}>
        <DialogSurface className={styles.surface}>
          <DialogBody>
            {/* Named for assistive tech. The surface pointed its
                aria-labelledby at a title that was never rendered. */}
            <DialogTitle className={styles.srOnly}>Search</DialogTitle>
            <DialogContent className={styles.body}>
              <SearchBox
                autoFocus
                className={styles.searchBox}
                aria-label="Search chats, projects, files, documents, memory and settings"
                placeholder="Search chats, files, documents, memory, settings…"
                value={query}
                onChange={(_, data) => setQuery(data.value)}
                onKeyDown={onKeyDown}
                aria-controls={flat.length ? listId : undefined}
                aria-activedescendant={activeItem ? optionId(activeItem.key) : undefined}
              />
              {groups && (
                <div className={styles.results} id={listId} role="listbox" aria-label="Results">
                  {groups.length === 0 &&
                    (searchingMemory ? (
                      <GooSpinner size="tiny" />
                    ) : (
                      <Text className={styles.empty}>No matches for "{query}"</Text>
                    ))}
                  {groups.map((g) => (
                    <div key={g.label} role="group" aria-label={g.label}>
                      <Text className={styles.groupLabel} aria-hidden="true">
                        {g.label}
                      </Text>
                      {g.items.map((item) => (
                        <button
                          key={item.key}
                          id={optionId(item.key)}
                          type="button"
                          role="option"
                          aria-selected={item === activeItem}
                          tabIndex={-1}
                          className={mergeClasses(styles.row, item === activeItem && styles.rowActive)}
                          onClick={item.run}
                          onMouseEnter={() => setActive(flat.indexOf(item))}
                        >
                          {item.icon}
                          <span className={styles.rowBody}>
                            <Text className={styles.rowText} dir="auto">
                              <Marked text={item.text} query={query} className={styles.mark} />
                            </Text>
                            {item.snippet && (
                              <span className={styles.rowSnippet} dir="auto">
                                <Marked text={item.snippet} query={query} className={styles.mark} />
                              </span>
                            )}
                          </span>
                          {item.meta && <span className={styles.rowMeta}>{item.meta}</span>}
                        </button>
                      ))}
                    </div>
                  ))}
                </div>
              )}
            </DialogContent>
          </DialogBody>
        </DialogSurface>
      </Dialog>
      <FilePreviewDialog target={preview} onClose={() => setPreview(null)} />
    </>
  );
}
