import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Badge,
  Button,
  Caption1,
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Input,
  Label,
  Menu,
  MenuItem,
  MenuList,
  MenuPopover,
  MenuTrigger,
  MessageBar,
  MessageBarBody,
  SearchBox,
  Select,
  Spinner,
  Tab,
  TabList,
  Text,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import {
  CodeRegular,
  DeleteRegular,
  DismissRegular,
  DocumentRegular,
  FolderAddRegular,
  FolderRegular,
  GlobeRegular,
  HatGraduationRegular,
  LinkRegular,
  MoreHorizontalRegular,
  OpenRegular,
  RenameRegular,
} from '@fluentui/react-icons';
import { api, type ArtifactDetail, type ArtifactFolder, type ArtifactRow, type MemoryRow } from '../../lib/crs';
import { CanvasBlock } from '../CanvasBlock';
import { EmptyState, Page, PageHeader } from '../PageChrome';

/* The Library's Artifacts tab: everything Primnox made for you, in one place.
 *
 * An artifact is a document, page or app the model wrote, or a Study lesson (a
 * lesson is just an artifact of kind "lesson": opening it opens Study). Here
 * they are filed in folders and linked to memories. The list is small enough to
 * load whole and filter in the page, so a folder or a search answers at once. */

export type Group = 'all' | 'lessons' | 'documents' | 'pages' | 'code';
/* `all`, `none` (in no folder), or a folder id. */
export type FolderSel = string;

const GROUPS: { value: Group; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'lessons', label: 'Lessons' },
  { value: 'documents', label: 'Documents' },
  { value: 'pages', label: 'Pages & apps' },
  { value: 'code', label: 'Code' },
];

const KIND_LABEL: Record<string, string> = {
  lesson: 'Lesson', markdown: 'Markdown', doc: 'Document', notebook: 'Notebook', html: 'Web page',
  react: 'React app', python: 'Python', node: 'Node', shell: 'Shell script',
};

export const kindLabel = (kind: string): string => KIND_LABEL[kind] ?? kind;

export function kindGroup(kind: string): Exclude<Group, 'all'> {
  if (kind === 'lesson') return 'lessons';
  if (kind === 'markdown' || kind === 'doc' || kind === 'notebook') return 'documents';
  if (kind === 'html' || kind === 'react') return 'pages';
  return 'code';
}

export function filterArtifacts(
  rows: ArtifactRow[],
  { folder, group, q }: { folder: FolderSel; group: Group; q: string },
): ArtifactRow[] {
  const needle = q.trim().toLowerCase();
  return rows.filter((a) =>
    (folder === 'all' || (folder === 'none' ? a.folder_id === null : a.folder_id === folder)) &&
    (group === 'all' || kindGroup(a.kind) === group) &&
    (!needle || a.title.toLowerCase().includes(needle)));
}

/* Folders depth first, siblings by name, each with how deep it sits. */
export function orderedFolders(folders: ArtifactFolder[]): { folder: ArtifactFolder; depth: number }[] {
  const kids = new Map<string | null, ArtifactFolder[]>();
  const ids = new Set(folders.map((f) => f.id));
  for (const f of folders) {
    // A folder whose parent is gone is shown at the top rather than lost.
    const key = f.parent_id && ids.has(f.parent_id) ? f.parent_id : null;
    kids.set(key, [...(kids.get(key) ?? []), f]);
  }
  const out: { folder: ArtifactFolder; depth: number }[] = [];
  const seen = new Set<string>();
  const walk = (parent: string | null, depth: number) => {
    for (const f of [...(kids.get(parent) ?? [])].sort((a, b) => a.name.localeCompare(b.name))) {
      if (seen.has(f.id)) continue;
      seen.add(f.id);
      out.push({ folder: f, depth });
      walk(f.id, depth + 1);
    }
  };
  walk(null, 0);
  // The server refuses a folder inside itself, but a folder is never lost to a
  // loop in bad data: whatever the walk did not reach is shown at the top.
  for (const f of [...folders].sort((a, b) => a.name.localeCompare(b.name))) {
    if (seen.has(f.id)) continue;
    seen.add(f.id);
    out.push({ folder: f, depth: 0 });
    walk(f.id, 1);
  }
  return out;
}

const useStyles = makeStyles({
  layout: {
    display: 'grid',
    gridTemplateColumns: '236px minmax(0, 1fr)',
    gap: tokens.spacingHorizontalXXL,
    alignItems: 'start',
    '@media (max-width: 860px)': { gridTemplateColumns: 'minmax(0, 1fr)' },
  },
  side: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXXS },
  sideHead: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: tokens.spacingVerticalXS },
  folderRow: { display: 'flex', alignItems: 'center', borderRadius: tokens.borderRadiusMedium },
  folderRowSelected: { backgroundColor: tokens.colorNeutralBackground1Selected },
  folderButton: { flex: 1, minWidth: 0, justifyContent: 'flex-start', gap: tokens.spacingHorizontalS },
  folderName: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', flex: 1, textAlign: 'left' },
  count: { color: tokens.colorNeutralForeground3, fontVariantNumeric: 'tabular-nums' },
  toolbar: { display: 'flex', gap: tokens.spacingHorizontalM, alignItems: 'center', flexWrap: 'wrap', marginBottom: tokens.spacingVerticalM },
  search: { flex: 1, minWidth: '180px' },
  list: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS, margin: 0, padding: 0, listStyle: 'none' },
  item: {
    display: 'grid',
    gridTemplateColumns: '28px minmax(0, 1fr) auto',
    gap: tokens.spacingHorizontalM,
    alignItems: 'center',
    width: '100%',
    textAlign: 'left',
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`,
    border: `1px solid ${tokens.colorNeutralStroke2}`,
    borderRadius: tokens.borderRadiusMedium,
    backgroundColor: tokens.colorNeutralBackground2,
    color: 'inherit',
    cursor: 'pointer',
    ':hover': { backgroundColor: tokens.colorNeutralBackground2Hover },
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}` },
  },
  icon: { fontSize: '20px', color: tokens.colorNeutralForeground2, display: 'flex' },
  title: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', display: 'block' },
  meta: { color: tokens.colorNeutralForeground3, display: 'flex', gap: tokens.spacingHorizontalS, flexWrap: 'wrap' },
  trail: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS },
  field: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS, marginTop: tokens.spacingVerticalL },
  memories: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS, margin: 0, padding: 0, listStyle: 'none' },
  memory: {
    display: 'flex', alignItems: 'flex-start', gap: tokens.spacingHorizontalS, padding: tokens.spacingVerticalXS,
    borderRadius: tokens.borderRadiusMedium, backgroundColor: tokens.colorNeutralBackground3,
  },
  memoryText: {
    flex: 1, minWidth: 0, overflowWrap: 'anywhere',
    display: '-webkit-box', WebkitLineClamp: 3, WebkitBoxOrient: 'vertical', overflow: 'hidden',
  },
});

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' });
const message = (e: unknown) => (e instanceof Error ? e.message : 'Something went wrong.');

function KindIcon({ kind }: { kind: string }) {
  const g = kindGroup(kind);
  return g === 'lessons' ? <HatGraduationRegular /> : g === 'pages' ? <GlobeRegular />
    : g === 'code' ? <CodeRegular /> : <DocumentRegular />;
}

type FolderDialog =
  | { mode: 'create'; parent: ArtifactFolder | null }
  | { mode: 'rename'; folder: ArtifactFolder }
  | { mode: 'delete'; folder: ArtifactFolder };

export function ArtifactsView({ onOpenLesson }: {
  /* Opens a lesson in Study. */
  onOpenLesson: (id: string) => void;
}) {
  const s = useStyles();
  const [rows, setRows] = useState<ArtifactRow[] | null>(null);
  const [folders, setFolders] = useState<ArtifactFolder[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [folder, setFolder] = useState<FolderSel>('all');
  const [group, setGroup] = useState<Group>('all');
  const [q, setQ] = useState('');
  const [openId, setOpenId] = useState<string | null>(null);
  const [folderDialog, setFolderDialog] = useState<FolderDialog | null>(null);
  // The document open in the viewer: a page runs there, a note or script reads there.
  const [viewing, setViewing] = useState<{ id: string; title: string } | null>(null);

  const load = useCallback(async () => {
    try {
      const data = await api.artifacts();
      setRows(data.artifacts);
      setFolders(data.folders);
      setError(null);
    } catch (e) {
      setError(message(e));
    }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const tree = useMemo(() => orderedFolders(folders), [folders]);
  const shown = useMemo(() => filterArtifacts(rows ?? [], { folder, group, q }), [rows, folder, group, q]);
  const unfiled = (rows ?? []).filter((a) => a.folder_id === null).length;
  // What an empty list says depends on why it is empty: a library with nothing
  // in it, a folder not yet used, everything already filed, or a filter that
  // matches nothing. "No artifacts match" is only the last of these.
  const unfiltered = group === 'all' && !q.trim();
  const empty = (rows ?? []).length === 0
    ? { title: 'Nothing here yet', body: 'Ask Primnox to build a page, write a document, or teach you something. It lands here.' }
    : unfiltered && folder === 'none'
      ? { title: 'Everything is in a folder', body: 'Anything new that Primnox makes shows up here until you file it.' }
      : unfiltered && folder !== 'all'
        ? { title: 'This folder is empty', body: 'Open an artifact and choose this folder to file it here.' }
        : { title: 'No artifacts match', body: 'Try another folder, filter or search.' };
  const folderName = (id: string | null) => folders.find((f) => f.id === id)?.name ?? null;

  // A selected folder that was deleted goes back to "All".
  useEffect(() => {
    if (folder !== 'all' && folder !== 'none' && !folders.some((f) => f.id === folder)) setFolder('all');
  }, [folders, folder]);

  const open = (a: ArtifactRow) => {
    if (a.kind === 'lesson') onOpenLesson(a.id);
    else setViewing({ id: a.id, title: a.title });
  };

  const sideRow = (value: FolderSel, label: string, count: number, depth = 0, menu?: ArtifactFolder) => (
    <div key={value} className={mergeClasses(s.folderRow, folder === value && s.folderRowSelected)}
      style={{ paddingLeft: depth * 14 }}>
      <Button appearance="subtle" className={s.folderButton} aria-current={folder === value ? 'true' : undefined}
        icon={<FolderRegular />} onClick={() => setFolder(value)}>
        <span className={s.folderName}>{label}</span>
        <span className={s.count}>{count}</span>
      </Button>
      {menu && (
        <Menu>
          <MenuTrigger disableButtonEnhancement>
            <Button appearance="subtle" size="small" icon={<MoreHorizontalRegular />}
              aria-label={`Options for ${menu.name}`} />
          </MenuTrigger>
          <MenuPopover>
            <MenuList>
              <MenuItem icon={<FolderAddRegular />} onClick={() => setFolderDialog({ mode: 'create', parent: menu })}>New subfolder</MenuItem>
              <MenuItem icon={<RenameRegular />} onClick={() => setFolderDialog({ mode: 'rename', folder: menu })}>Rename</MenuItem>
              <MenuItem icon={<DeleteRegular />} onClick={() => setFolderDialog({ mode: 'delete', folder: menu })}>Delete</MenuItem>
            </MenuList>
          </MenuPopover>
        </Menu>
      )}
    </div>
  );

  return (
    <Page>
      <PageHeader
        title="Artifacts"
        meta={rows ? `${rows.length}` : undefined}
        description="What Primnox made for you: documents, pages, apps and Study lessons. File them in folders, and link them to what Primnox remembers."
      />
      {error && (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>{error} <Button size="small" onClick={() => void load()}>Retry</Button></MessageBarBody>
        </MessageBar>
      )}
      {rows === null && !error && <Spinner label="Loading artifacts…" />}
      {rows !== null && (
        <div className={s.layout}>
          <nav className={s.side} aria-label="Folders">
            <div className={s.sideHead}>
              <Text weight="semibold">Folders</Text>
              <Button appearance="subtle" size="small" icon={<FolderAddRegular />}
                onClick={() => setFolderDialog({ mode: 'create', parent: null })}>New folder</Button>
            </div>
            {sideRow('all', 'All artifacts', rows.length)}
            {sideRow('none', 'Not in a folder', unfiled)}
            {tree.map(({ folder: f, depth }) => sideRow(f.id, f.name, f.count, depth + 1, f))}
          </nav>
          <section aria-label="Artifacts">
            <div className={s.toolbar}>
              <TabList size="small" selectedValue={group} onTabSelect={(_, d) => setGroup(d.value as Group)}>
                {GROUPS.map((g) => <Tab key={g.value} value={g.value}>{g.label}</Tab>)}
              </TabList>
              <SearchBox className={s.search} placeholder="Search artifacts" value={q}
                onChange={(_, d) => setQ(d.value)} />
            </div>
            {shown.length === 0 ? (
              <EmptyState compact title={empty.title}>{empty.body}</EmptyState>
            ) : (
              <ul className={s.list}>
                {shown.map((a) => (
                  <li key={a.id}>
                    <button type="button" className={s.item} onClick={() => setOpenId(a.id)}
                      aria-label={`${a.title}, ${kindLabel(a.kind)}`}>
                      <span className={s.icon} aria-hidden><KindIcon kind={a.kind} /></span>
                      <span style={{ minWidth: 0 }}>
                        <Text className={s.title} weight="semibold">{a.title}</Text>
                        <Caption1 className={s.meta}>
                          <span>{kindLabel(a.kind)}</span>
                          <span>{dateFormat.format(a.updated_at)}</span>
                          {folderName(a.folder_id) && <span>in {folderName(a.folder_id)}</span>}
                          {a.status === 'generating' && <span>being made…</span>}
                        </Caption1>
                      </span>
                      <span className={s.trail}>
                        {a.memory_count > 0 && (
                          <Badge appearance="tint" color="informative" icon={<LinkRegular />}
                            aria-label={`${a.memory_count} linked ${a.memory_count === 1 ? 'memory' : 'memories'}`}>
                            {a.memory_count}
                          </Badge>
                        )}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      )}

      {openId && rows && (
        <ArtifactDialog
          id={openId}
          folders={tree}
          onClose={() => setOpenId(null)}
          onOpen={(a) => { setOpenId(null); open(a); }}
          onChanged={() => void load()}
        />
      )}
      {folderDialog && (
        <FolderDialogView state={folderDialog} onClose={() => setFolderDialog(null)}
          onDone={(selectId) => {
            setFolderDialog(null);
            // Selected only once the reload has brought the folder in: selecting it
            // first made the "folder is gone" guard below send the view back to All.
            void load().then(() => { if (selectId) setFolder(selectId); });
          }} />
      )}
      {viewing && (
        <Dialog open onOpenChange={(_, d) => { if (!d.open) setViewing(null); }}>
          <DialogSurface style={{ maxWidth: 'min(1040px, 94vw)', width: '94vw' }}>
            <DialogBody>
              <DialogTitle action={<Button appearance="subtle" aria-label="Close" icon={<DismissRegular />} onClick={() => setViewing(null)} />}>
                {viewing.title}
              </DialogTitle>
              <DialogContent>
                <div style={{ height: '68vh', display: 'flex', flexDirection: 'column' }}>
                  <CanvasBlock id={viewing.id} title={viewing.title} version={0} fill />
                </div>
              </DialogContent>
            </DialogBody>
          </DialogSurface>
        </Dialog>
      )}
    </Page>
  );
}

/* Create, rename or delete a folder. The server's own message (a duplicate
   name, folders too deep) is shown as it is: it is written for a person. */
function FolderDialogView({ state, onClose, onDone }: {
  state: FolderDialog;
  onClose: () => void;
  onDone: (selectFolderId?: string) => void;
}) {
  const [name, setName] = useState(state.mode === 'rename' ? state.folder.name : '');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      if (state.mode === 'create') {
        const made = await api.createArtifactFolder(name, state.parent?.id ?? null);
        onDone(made.id);
      } else if (state.mode === 'rename') {
        await api.updateArtifactFolder(state.folder.id, { name });
        onDone();
      } else {
        await api.deleteArtifactFolder(state.folder.id);
        onDone();
      }
    } catch (e) {
      setError(message(e));
      setBusy(false);
    }
  };

  const title = state.mode === 'create' ? (state.parent ? `New folder in ${state.parent.name}` : 'New folder')
    : state.mode === 'rename' ? 'Rename folder' : `Delete “${state.folder.name}”?`;

  return (
    <Dialog open onOpenChange={(_, d) => { if (!d.open) onClose(); }}>
      <DialogSurface>
        <DialogBody>
          <DialogTitle>{title}</DialogTitle>
          <DialogContent>
            {state.mode === 'delete' ? (
              <Text>
                {state.folder.count > 0
                  ? `Its ${state.folder.count} ${state.folder.count === 1 ? 'artifact stays' : 'artifacts stay'} in your Library, not in a folder.`
                  : 'The folder is empty.'}
                {' '}Folders inside it move up a level.
              </Text>
            ) : (
              <Input autoFocus value={name} aria-label="Folder name" placeholder="Folder name" style={{ width: '100%' }}
                onChange={(_, d) => setName(d.value)}
                onKeyDown={(e) => { if (e.key === 'Enter' && name.trim() && !busy) void submit(); }} />
            )}
            {error && <MessageBar intent="error" style={{ marginTop: 12 }}><MessageBarBody>{error}</MessageBarBody></MessageBar>}
          </DialogContent>
          <DialogActions>
            <Button appearance="secondary" onClick={onClose}>Cancel</Button>
            <Button appearance="primary" disabled={busy || (state.mode !== 'delete' && !name.trim())} onClick={() => void submit()}>
              {state.mode === 'delete' ? 'Delete folder' : state.mode === 'create' ? 'Create' : 'Save'}
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}

/* One artifact: open it, move it to a folder, and see or change the memories it
   is linked to. A lesson arrives with the memories its own predictions filed. */
function ArtifactDialog({ id, folders, onClose, onOpen, onChanged }: {
  id: string;
  folders: { folder: ArtifactFolder; depth: number }[];
  onClose: () => void;
  onOpen: (a: ArtifactDetail) => void;
  onChanged: () => void;
}) {
  const s = useStyles();
  const [detail, setDetail] = useState<ArtifactDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState('');
  const [found, setFound] = useState<MemoryRow[]>([]);

  const reload = useCallback(async () => {
    try {
      setDetail(await api.artifact(id));
      setError(null);
    } catch (e) {
      setError(message(e));
    }
  }, [id]);
  useEffect(() => { void reload(); }, [reload]);

  // Memories to link: the newest, or what the search finds. Already linked ones are left out.
  useEffect(() => {
    let live = true;
    const t = window.setTimeout(() => {
      api.memories(q).then((r) => { if (live) setFound(r.memories); }).catch(() => { if (live) setFound([]); });
    }, q ? 250 : 0);
    return () => { live = false; window.clearTimeout(t); };
  }, [q]);

  const act = async (fn: () => Promise<unknown>) => {
    try {
      await fn();
      await reload();
      onChanged();
    } catch (e) {
      setError(message(e));
    }
  };

  const linked = new Set(detail?.memories.map((m) => m.id));
  const candidates = found.filter((m) => !linked.has(m.id)).slice(0, 8);

  return (
    <Dialog open onOpenChange={(_, d) => { if (!d.open) onClose(); }}>
      <DialogSurface style={{ maxWidth: 560 }}>
        <DialogBody>
          <DialogTitle action={<Button appearance="subtle" aria-label="Close" icon={<DismissRegular />} onClick={onClose} />}>
            {detail?.title ?? 'Artifact'}
          </DialogTitle>
          <DialogContent>
            {error && <MessageBar intent="error"><MessageBarBody>{error}</MessageBarBody></MessageBar>}
            {!detail && !error && <Spinner />}
            {detail && (
              <>
                <Caption1 className={s.meta}>
                  <span>{kindLabel(detail.kind)}</span>
                  <span>Updated {dateFormat.format(detail.updated_at)}</span>
                </Caption1>
                <div className={s.field}>
                  <Label weight="semibold" htmlFor="artifact-folder">Folder</Label>
                  <Select id="artifact-folder" value={detail.folder_id ?? ''}
                    onChange={(_, d) => void act(() => api.fileArtifact(detail.id, d.value || null))}>
                    <option value="">Not in a folder</option>
                    {folders.map(({ folder: f, depth }) => (
                      <option key={f.id} value={f.id}>{`${' '.repeat(depth)}${f.name}`}</option>
                    ))}
                  </Select>
                </div>
                <div className={s.field}>
                  <Text weight="semibold">Linked memories</Text>
                  {detail.memories.length === 0 && (
                    <Caption1 className={s.meta}>Nothing linked yet. Link what this is about, so it comes up with it.</Caption1>
                  )}
                  <ul className={s.memories}>
                    {detail.memories.map((m) => (
                      <li key={m.id} className={s.memory}>
                        <span className={s.memoryText}>
                          {m.text}
                          {m.source === 'lesson' && <Caption1 className={s.meta}> · learned in this lesson</Caption1>}
                        </span>
                        <Button size="small" appearance="subtle" icon={<DismissRegular />}
                          aria-label={`Unlink memory: ${m.text.slice(0, 40)}`}
                          onClick={() => void act(() => api.unlinkArtifactMemory(detail.id, m.id))} />
                      </li>
                    ))}
                  </ul>
                </div>
                <div className={s.field}>
                  <Label weight="semibold" htmlFor="artifact-memory-search">Link a memory</Label>
                  <SearchBox id="artifact-memory-search" placeholder="Search your memories" value={q}
                    onChange={(_, d) => setQ(d.value)} />
                  <ul className={s.memories}>
                    {candidates.map((m) => (
                      <li key={m.id} className={s.memory}>
                        <span className={s.memoryText}>{m.text}</span>
                        <Button size="small" appearance="subtle" icon={<LinkRegular />}
                          aria-label={`Link memory: ${m.text.slice(0, 40)}`}
                          onClick={() => void act(() => api.linkArtifactMemory(detail.id, m.id))}>Link</Button>
                      </li>
                    ))}
                  </ul>
                  {candidates.length === 0 && (
                    <Caption1 className={s.meta}>{q ? 'No other memory matches.' : 'No other memories to link.'}</Caption1>
                  )}
                </div>
              </>
            )}
          </DialogContent>
          <DialogActions>
            <Button appearance="secondary" onClick={onClose}>Close</Button>
            <Button appearance="primary" icon={<OpenRegular />} disabled={!detail} onClick={() => detail && onOpen(detail)}>
              {detail?.kind === 'lesson' ? 'Open in Study' : 'Open'}
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
