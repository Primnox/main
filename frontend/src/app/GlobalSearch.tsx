import { useEffect, useMemo, useState } from 'react';
import {
  Dialog,
  DialogBody,
  DialogContent,
  DialogSurface,
  SearchBox,
  Spinner,
  Text,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { BrainCircuitRegular, ChatRegular, DocumentTextRegular, FolderRegular } from '@fluentui/react-icons';
import { fileKindLabel } from '@primnox/ui';
import { api, type AssetRow, type MemoryRow, type WorkspaceRow } from '../lib/crs';
import { FilePreviewDialog, type PreviewTarget } from './FilePreviewDialog';
import { fileIcon } from './fileIcons';

const PER_GROUP = 5;

const useStyles = makeStyles({
  surface: { maxWidth: '600px' },
  body: { padding: tokens.spacingHorizontalM },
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
  rowText: { flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  rowMeta: { color: tokens.colorNeutralForeground3, fontSize: tokens.fontSizeBase200, flex: 'none' },
  fileIcon: { width: '16px', height: '16px' },
  empty: {
    padding: tokens.spacingHorizontalM,
    color: tokens.colorNeutralForeground3,
    textAlign: 'center',
  },
});

type Group = { label: string; items: { key: string; icon: React.ReactNode; text: string; meta?: string; run: () => void }[] };

/* Ctrl+K — one box over everything Primnox holds.
 *
 * Titles, file names and project names are matched here against lists read
 * when the box opens; memory is matched by the backend's own search, because
 * a memory's text is what is being searched and the server ranks it. A
 * file opens straight into its preview, a document into Notes, a memory into
 * the Memory screen.
 */
export function GlobalSearch({
  open,
  onClose,
  conversations,
  folders,
  onOpenConversation,
  onOpenDocument,
  onNavigate,
}: {
  open: boolean;
  onClose: () => void;
  conversations: { id: string; title: string }[];
  folders: { id: string; name: string }[];
  onOpenConversation: (id: string) => void;
  onOpenDocument: (id: string) => void;
  onNavigate: (view: 'projects' | 'memory') => void;
}) {
  const styles = useStyles();
  const [query, setQuery] = useState('');
  const [assets, setAssets] = useState<AssetRow[]>([]);
  const [documents, setDocuments] = useState<WorkspaceRow[]>([]);
  const [memories, setMemories] = useState<MemoryRow[]>([]);
  const [searchingMemory, setSearchingMemory] = useState(false);
  const [preview, setPreview] = useState<PreviewTarget | null>(null);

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
    }, 200);
    return () => {
      live = false;
      clearTimeout(handle);
    };
  }, [query, open]);

  const close = () => {
    setQuery('');
    onClose();
  };

  const groups: Group[] | null = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return null;
    const has = (s: string | undefined) => !!s && s.toLowerCase().includes(q);
    return [
      {
        label: 'Chats',
        items: conversations
          .filter((c) => has(c.title))
          .slice(0, PER_GROUP)
          .map((c) => ({
            key: c.id,
            icon: <ChatRegular fontSize={16} />,
            text: c.title,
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
            meta: fileKindLabel(a.kind, a.original_name),
            run: () => setPreview({ id: a.id, name: a.original_name }),
          })),
      },
      {
        label: 'Documents',
        items: documents
          .filter((w) => has(w.title))
          .slice(0, PER_GROUP)
          .map((w) => ({
            key: w.id,
            icon: <DocumentTextRegular fontSize={16} />,
            text: w.title,
            meta: `v${w.current_version}`,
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
    ].filter((g) => g.items.length > 0);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query, conversations, folders, assets, documents, memories]);

  return (
    <>
      <Dialog open={open} onOpenChange={(_, data) => !data.open && close()}>
        <DialogSurface className={styles.surface}>
          <DialogBody>
            <DialogContent className={styles.body}>
              <SearchBox
                autoFocus
                placeholder="Search chats, projects, files, documents, memory…"
                value={query}
                onChange={(_, data) => setQuery(data.value)}
              />
              {groups && (
                <div className={styles.results}>
                  {groups.length === 0 &&
                    (searchingMemory ? (
                      <Spinner size="tiny" />
                    ) : (
                      <Text className={styles.empty}>No matches for "{query}"</Text>
                    ))}
                  {groups.map((g) => (
                    <div key={g.label}>
                      <Text className={styles.groupLabel}>{g.label}</Text>
                      {g.items.map((item) => (
                        <button key={item.key} type="button" className={styles.row} onClick={item.run}>
                          {item.icon}
                          <Text className={styles.rowText}>{item.text}</Text>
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
