import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import {
  Button,
  DataGrid,
  DataGridBody,
  DataGridCell,
  DataGridHeader,
  DataGridHeaderCell,
  DataGridRow,
  MessageBar,
  MessageBarBody,
  SearchBox,
  Tab,
  TabList,
  TableCellLayout,
  Tooltip,
  createTableColumn,
  makeStyles,
  mergeClasses,
  tokens,
  type DataGridProps,
  type TableColumnDefinition,
  type TableColumnId,
} from '@fluentui/react-components';
import { PnxDelete, PnxDownload, PnxRefresh, PnxUpload } from '@primnox/ui';
import { fileCategory, fileKindLabel, formatBytes, type FileCategory, BusyFill, SkeletonRows, busyButtonClass } from '@primnox/ui';
import { api, type ArtifactRow, type AssetRow, errorText } from '../../lib/crs';
import { CouldntLoad } from '../CouldntLoad';
import { AssetImage, assetLinkProps } from '../../lib/assetUrl';
import { IS_WEB } from '../../lib/platform';
import { ArtifactPanel } from '../artifactScreen';
import { ArtifactsList } from '../ArtifactsList';
import { FilePreviewDialog, type PreviewTarget } from '../FilePreviewDialog';
import { fileIcon } from '../fileIcons';
import { EmptyState, Page, PageHeader } from '../PageChrome';
import { useElementWidth } from '../useWidth';
import { useDressed } from '../liquid/Painted';
import { refreshPins } from '../data/pinnedArtifacts';
import { FilesShelf } from '../files/FilesShelf';
import { shelfItems, type ShelfItem } from '../files/shelfItems';

// Artifacts second: last, a phone showed only "Artif".
const FILTERS = ['All', 'Artifacts', 'Documents', 'Images', 'Code', 'Others'] as const;
type Filter = 'All' | 'Artifacts' | FileCategory;

const SOURCE_LABEL: Record<string, string> = {
  upload: 'Uploaded',
  tool_output: 'Made by Primnox',
  screenshot: 'Screenshot',
};

const useStyles = makeStyles({
  made: { marginTop: tokens.spacingVerticalXXL },
  frame: { position: 'relative', flex: 1, display: 'flex', minHeight: 0, minWidth: 0 },
  pageSlot: { flex: 1, minWidth: 0, minHeight: 0 },
  scrim: { position: 'absolute', inset: 0, zIndex: 21, backgroundColor: tokens.colorBackgroundOverlay },
  overlay: { position: 'absolute', top: 0, right: 0, bottom: 0, zIndex: 22, display: 'flex', maxWidth: '100%', width: '100%' },
  /* A phone is narrower than the six names: they scroll sideways. */
  filters: { overflowX: 'auto', scrollbarWidth: 'none' },
  grid: { marginTop: tokens.spacingVerticalM },
  more: { display: 'flex', margin: `${tokens.spacingVerticalL} auto 0` },
  icon: { width: '20px', height: '20px' },
  /* An image file shows itself, not a generic icon. */
  thumb: { width: '20px', height: '20px', objectFit: 'cover', borderRadius: tokens.borderRadiusSmall },
  // Two lines at most; the whole name is in its tooltip and the preview.
  name: { overflowWrap: 'anywhere', display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' },
  /* DataGrid gives every column an equal share, which left the file name a
     fifth of the table (wrapping to four lines) beside three mostly empty
     columns. The name takes what is left; the rest are sized to their content. */
  colName: { flexGrow: 4, minWidth: '220px' },
  /* A phone: the name gives way, so Download and Delete stay on the screen. */
  colNameCompact: { flexGrow: 4, minWidth: 0 },
  colSizeCompact: { flexBasis: '64px' },
  colKind: { flexGrow: 0, flexShrink: 0, flexBasis: '120px' },
  colSize: { flexGrow: 0, flexShrink: 0, flexBasis: '96px' },
  colCreated: { flexGrow: 0, flexShrink: 0, flexBasis: '132px' },
  colHidden: { display: 'none' },
  colActions: { flexGrow: 0, flexShrink: 0, flexBasis: '84px', justifyContent: 'flex-end' },
  row: { cursor: 'pointer', minHeight: '48px' },
  actions: { display: 'flex', gap: tokens.spacingHorizontalXXS },
  hiddenInput: { display: 'none' },
  srOnly: { position: 'absolute', width: '1px', height: '1px', overflow: 'hidden', clip: 'rect(0 0 0 0)', whiteSpace: 'nowrap' },
  message: { marginTop: tokens.spacingVerticalM },
  loading: { padding: tokens.spacingVerticalXXL, display: 'flex', justifyContent: 'center' },
});

/* Name (220) + Kind + Size + Added + actions is 652px. Below this the table
   ran off a phone-width window, taking the download and delete buttons with
   it, so Kind and Added give way: the name's icon and the preview still say
   what a file is. */
const FILES_FULL_MIN = 560;
const COMPACT_HIDES = new Set(['kind', 'created']);

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' });
const timeFormat = new Intl.DateTimeFormat(undefined, { timeStyle: 'short' });

/* Every file Primnox holds — uploads, and what its tools produced — from
 * GET /assets.
 *
 * Delete is offered, but the backend only removes an asset that no turn ever
 * referenced: a file that was sent in a conversation is part of that
 * conversation's record. When it refuses, this says so instead of pretending
 * the row went away.
 */
/* Kept on this computer. */
const AS = 'primnox.filesAs';
const readAs = (): 'shelf' | 'list' => { try { return localStorage.getItem(AS) === 'list' ? 'list' : 'shelf'; } catch { return 'shelf'; } };
/** So many in the table at first, and with each press on Show more. */
const ROWS = 200;

export function LibraryView({ onOpenArtifact }: { onOpenArtifact?: (a: ArtifactRow) => void } = {}) {
  const styles = useStyles();
  const [assets, setAssets] = useState<AssetRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [unread, setUnread] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>('All');
  const [query, setQuery] = useState('');
  const [uploading, setUploading] = useState(false);
  const [reprocessing, setReprocessing] = useState(false);
  const [preview, setPreview] = useState<PreviewTarget | null>(null);
  // An artifact opened from the Artifacts tab shows beside the list, so you
  // stay in the Library; its chat is one click away.
  const [openArtifactId, setOpenArtifactId] = useState<string | null>(null);
  const frameRef = useRef<HTMLDivElement>(null);
  const overlay = useElementWidth(frameRef) < 900;
  const inputRef = useRef<HTMLInputElement>(null);
  const widthRef = useRef<HTMLDivElement>(null);
  const compact = useElementWidth(widthRef) < FILES_FULL_MIN;
  const dressed = useDressed();
  const [over, setOver] = useState(false);
  /* A shelf to flip through or the list, in Poured and Liquid. Only the shelf has what Primnox made among the rest. */
  const [as, setAs] = useState(readAs);
  const shelf = !!dressed && as === 'shelf';
  /** Null until it is known: the newest thing is first, and it may be one of these. */
  const [works, setWorks] = useState<ArtifactRow[] | null>(null);
  const [sure, setSure] = useState<string | null>(null);
  const [rows, setRows] = useState(ROWS);

  const load = useCallback(async () => {
    try {
      const d = await api.assets();
      setAssets(d.assets ?? []);
      setError(null);
      setUnread(null);
    } catch (e) {
      // What is on screen already stays there.
      setAssets((was) => was ?? []);
      setUnread(errorText(e));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);
  const loadWorks = useCallback(() => api.artifacts().then((d) => setWorks(d.artifacts ?? []), () => setWorks((was) => was ?? [])), []);
  useEffect(() => { if (shelf) void loadWorks(); }, [shelf, loadWorks]);

  const upload = async (files: File[]) => {
    setUploading(true);
    setNotice(null);
    const failed: string[] = [];
    for (const file of files) {
      try {
        await api.upload(file);
      } catch (e) {
        const why = errorText(e, 'failed');
        failed.push(why.startsWith(file.name) ? why : `${file.name}: ${why}`);
      }
    }
    setUploading(false);
    if (failed.length) setError(failed.join(' · '));
    await load();
  };

  /* A file dropped anywhere on the page is uploaded (Poured and Liquid). It was turned away, with the pointer saying so,
     while the same drop in a chat was taken. */
  const carries = (e: React.DragEvent) => Array.from(e.dataTransfer.types).includes('Files');
  const drop = dressed && {
    onDragOver: (e: React.DragEvent) => {
      if (!carries(e)) return;
      e.preventDefault();
      e.dataTransfer.dropEffect = uploading ? 'none' : 'copy';
      if (!uploading) setOver(true);
    },
    onDragLeave: (e: React.DragEvent) => {
      if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setOver(false);
    },
    onDrop: (e: React.DragEvent) => {
      if (!carries(e)) return;
      e.preventDefault();
      setOver(false);
      const files = Array.from(e.dataTransfer.files);
      if (uploading || !files.length) return;
      // Among the artifacts it would arrive out of sight.
      if (filter === 'Artifacts') setFilter('All');
      void upload(files);
    },
  };

  /* A one-time catch-up for Office files uploaded before their text could be
     extracted. Safe to repeat: a file already fixed is a no-op. */
  const reprocess = async () => {
    setReprocessing(true);
    setNotice(null);
    setError(null);
    try {
      const res: any = await api.reprocessAssets();
      const count = res?.reprocessed ?? res?.updated ?? res?.count;
      setNotice(
        typeof count !== 'number'
          ? 'Old files were re-read.'
          : count === 0
            ? 'Nothing needed re-reading — every file is already readable.'
            : `Re-read ${count} file${count === 1 ? '' : 's'} that couldn't be read before.`,
      );
      await load();
    } catch (e) {
      setError(errorText(e, 'Could not re-read files.'));
    } finally {
      setReprocessing(false);
    }
  };

  const remove = async (asset: AssetRow) => {
    setNotice(null);
    try {
      const res = await api.deleteAsset(asset.id);
      if (res?.deleted === false) {
        setNotice(`"${asset.original_name}" was used in a conversation, so it stays with that conversation.`);
      }
      await load();
    } catch (e) {
      setError(errorText(e, 'Could not delete that file.'));
    }
  };

  const colClasses: Record<string, string> = {
    name: styles.colName,
    kind: styles.colKind,
    size: styles.colSize,
    created: styles.colCreated,
    actions: styles.colActions,
  };
  // Hidden rather than dropped, so the newest-first sort on Added still holds.
  const colClass = (id: TableColumnId): string | undefined =>
    mergeClasses(colClasses[String(id)], compact && id === 'name' && styles.colNameCompact, compact && id === 'size' && styles.colSizeCompact, compact && COMPACT_HIDES.has(String(id)) && styles.colHidden) || undefined;

  /* Five files called deck.pptx look like one file five times. Where a name
     repeats, the line under it also says when that one was made. Read through
     a ref because the columns below are built once. */
  const repeatedNames = useRef(new Set<string>());
  {
    const seen = new Set<string>();
    const again = new Set<string>();
    for (const a of assets ?? []) (seen.has(a.original_name) ? again : seen).add(a.original_name);
    repeatedNames.current = again;
  }
  const columns: TableColumnDefinition<AssetRow>[] = useMemo(
    () => [
      createTableColumn<AssetRow>({
        columnId: 'name',
        compare: (a, b) => a.original_name.localeCompare(b.original_name),
        renderHeaderCell: () => 'Name',
        renderCell: (item) => (
          <TableCellLayout
            media={
              item.kind === 'image' ? (
                <AssetImage assetId={item.id} alt="" aria-hidden="true" loading="lazy" className={styles.thumb}
                  onError={(e) => { e.currentTarget.src = fileIcon(item.kind, item.original_name); e.currentTarget.className = styles.icon; }} />
              ) : (
                <img src={fileIcon(item.kind, item.original_name)} alt="" aria-hidden="true" className={styles.icon} />
              )
            }
            description={
              repeatedNames.current.has(item.original_name)
                ? `${SOURCE_LABEL[item.source] ?? item.source} · ${timeFormat.format(new Date(item.created_at))}`
                : SOURCE_LABEL[item.source] ?? item.source
            }
          >
            <span className={styles.name} title={item.original_name}>{item.original_name}</span>
          </TableCellLayout>
        ),
      }),
      createTableColumn<AssetRow>({
        columnId: 'kind',
        compare: (a, b) => fileKindLabel(a.kind, a.original_name).localeCompare(fileKindLabel(b.kind, b.original_name)),
        renderHeaderCell: () => 'Kind',
        renderCell: (item) => fileKindLabel(item.kind, item.original_name),
      }),
      createTableColumn<AssetRow>({
        columnId: 'size',
        compare: (a, b) => a.bytes - b.bytes,
        renderHeaderCell: () => 'Size',
        renderCell: (item) => formatBytes(item.bytes),
      }),
      createTableColumn<AssetRow>({
        columnId: 'created',
        compare: (a, b) => a.created_at - b.created_at,
        renderHeaderCell: () => 'Added',
        renderCell: (item) => dateFormat.format(new Date(item.created_at)),
      }),
      createTableColumn<AssetRow>({
        columnId: 'actions',
        renderHeaderCell: () => <span className={styles.srOnly}>Actions</span>,
        renderCell: (item) => (
          /* Stop propagation so a button press does not also open the row. */
          <div className={styles.actions} onClick={(e) => e.stopPropagation()}>
            <Tooltip content="Download" relationship="label">
              <Button
                as="a"
                {...assetLinkProps(item.id, item.original_name)}
                appearance="subtle"
                size="small"
                icon={<PnxDownload />}
              />
            </Tooltip>
            <Tooltip content="Delete" relationship="label">
              <Button appearance="subtle" size="small" icon={<PnxDelete />} onClick={() => remove(item)} />
            </Tooltip>
          </div>
        ),
      }),
    ],
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [styles],
  );


  const files = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (assets ?? []).filter(
      (f) =>
        (filter === 'All' || filter === 'Artifacts' || fileCategory(f.kind) === filter) && (!q || f.original_name.toLowerCase().includes(q)),
    );
  }, [assets, filter, query]);
  /* All of them are sorted and the first of those are drawn: two thousand rows took the table seconds. */
  const [sorted, setSorted] = useState<Parameters<NonNullable<DataGridProps['onSortChange']>>[1]>({ sortColumn: 'created', sortDirection: 'descending' });
  const first = useMemo(() => {
    if (files.length <= rows) return files;
    const by = columns.find((c) => c.columnId === sorted.sortColumn)?.compare;
    return (by ? [...files].sort((a, b) => by(a, b) * (sorted.sortDirection === 'ascending' ? 1 : -1)) : files).slice(0, rows);
  }, [files, rows, sorted, columns]);

  const stands = useMemo(() => {
    if (!shelf) return [];
    const q = query.trim().toLowerCase();
    return shelfItems(filter === 'Artifacts' ? [] : files, filter === 'All' || filter === 'Artifacts' ? (works ?? []).filter((a) => !q || a.title.toLowerCase().includes(q)) : []);
  }, [shelf, files, works, filter, query]);
  const show = (next: 'shelf' | 'list') => {
    setAs(next);
    try { localStorage.setItem(AS, next); } catch { /* until the window closes */ }
  };
  const open = (it: ShelfItem) => (it.made ? setOpenArtifactId(it.id) : setPreview({ id: it.id, name: it.name }));
  /* Large and beside Open, so it asks once more, on itself: there is no way back from it. */
  const takeOut = async (it: ShelfItem) => {
    if (sure !== it.key) return setSure(it.key);
    setSure(null);
    if (it.file) return remove(it.file);
    try {
      await api.deleteArtifact(it.id);
      void refreshPins();
      if (openArtifactId === it.id) setOpenArtifactId(null);
      setWorks((all) => (all ?? []).filter((a) => a.id !== it.id));
    } catch (e) {
      setError(errorText(e, 'Could not delete that artifact.'));
    }
  };
  const deeds = (it: ShelfItem) => (
    <>
      {it.file && <a {...assetLinkProps(it.id, it.name)}>Download</a>}
      {it.made && onOpenArtifact && <button type="button" onClick={() => onOpenArtifact(it.made!)}>Open chat</button>}
      <button type="button" data-sure={sure === it.key || undefined} onClick={() => void takeOut(it)} onBlur={() => setSure(null)}>{sure === it.key ? 'Delete it for good?' : 'Delete'}</button>
    </>
  );

  const actions = (
    <>
        <SearchBox input={{ 'aria-label': filter === 'Artifacts' ? 'Search artifacts' : 'Search files' }} placeholder={filter === 'Artifacts' ? 'Search artifacts…' : 'Search files…'} value={query} onChange={(_, data) => setQuery(data.value)} />
        <input
          ref={inputRef}
          type="file"
          multiple
          className={styles.hiddenInput}
          onChange={(e) => {
            const chosen = Array.from(e.target.files ?? []);
            e.target.value = '';
            if (chosen.length) upload(chosen);
          }}
        />
        {filter !== 'Artifacts' && (<>
        {/* Primnox Web reads a file afresh each time, so it has no old ones to read again. */}
        {!IS_WEB && (
        <Tooltip content="Re-read Word, Excel and PowerPoint files uploaded before their text could be extracted" relationship="description">
          <Button appearance="subtle" className={busyButtonClass('long', reprocessing)} icon={<PnxRefresh />} disabled={reprocessing} onClick={reprocess}>
            Re-read old files
          </Button>
        </Tooltip>
        )}
        <Button className={uploading ? busyButtonClass('transfer', true) : 'pnx-jelly pnx-drop'}
          appearance="primary"
          icon={<PnxUpload />}
          disabled={uploading}
          onClick={() => inputRef.current?.click()}
        >
          {uploading && <BusyFill />}
          {uploading ? 'Uploading' : 'Upload'}
        </Button>
        </>)}
    </>
  );

  /* What Primnox made is a file too, so All shows it whether or not anything was uploaded. */
  const nothing =
    assets === null ? null : assets.length === 0 ? (
          <EmptyState
            scene="files"
            title="No files yet"
            action={
              <Button appearance="secondary" icon={<PnxUpload />} onClick={() => inputRef.current?.click()}>
                Upload a file
              </Button>
            }
          >
            Files you upload, attach in a chat, or that Primnox makes for you are kept here.
          </EmptyState>
        ) : (
          <EmptyState scene="nothing" compact title="Nothing matches">
            {query.trim()
              ? `No ${filter === 'All' ? '' : `${filter.toLowerCase()} `}files match "${query.trim()}".`
              : filter === 'Others'
                ? 'No other files yet.'
                : `No ${filter.toLowerCase()} yet.`}
          </EmptyState>
        );
  const made = (empty: ReactNode) => <ArtifactsList query={query} onOpen={(a) => setOpenArtifactId(a.id)} onOpenInChat={(a) => onOpenArtifact?.(a)} empty={empty} />;

  const page = (
    <Page>
      {/* Measures the column, which is always here; the table is not. */}
      <div ref={widthRef} aria-hidden="true" />
      <PageHeader
        title={filter === 'Artifacts' ? 'Artifacts' : 'Files'}
        meta={filter !== 'Artifacts' && assets && assets.length > 0 ? `${assets.length} ${assets.length === 1 ? 'file' : 'files'}` : undefined}
        actions={actions}
      />

      <div className={dressed ? 'pnx-files-top' : undefined}>
        <TabList className={mergeClasses('pnx-fade-x', styles.filters)} selectedValue={filter} onTabSelect={(_, data) => { setFilter(data.value as Filter); setRows(ROWS); }}>
          {FILTERS.map((f) => (
            <Tab key={f} value={f}>
              {f}
            </Tab>
          ))}
        </TabList>
        {dressed && (
          <div className="pnx-memory-as" role="group" aria-label="Show as">
            <button type="button" aria-pressed={shelf} onClick={() => show('shelf')}>Shelf</button>
            <button type="button" aria-pressed={!shelf} onClick={() => show('list')}>List</button>
          </div>
        )}
      </div>

      {filter === 'Artifacts' && !stands.length ? (
        <ArtifactsList query={query} onOpen={(a) => setOpenArtifactId(a.id)} onOpenInChat={(a) => onOpenArtifact?.(a)} />
      ) : (
      <>
      {unread && <CouldntLoad what="your files" error={unread} retry={() => void load()} className={styles.message} />}
      {error && (
        <MessageBar intent="error" layout="multiline" className={styles.message}>
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}
      {notice && (
        <MessageBar intent="info" layout="multiline" className={styles.message}>
          <MessageBarBody>{notice}</MessageBarBody>
        </MessageBar>
      )}

      {assets === null || (shelf && works === null) ? (
        <div className={styles.loading}>
          <SkeletonRows rows={5} label="Loading files…" />
        </div>
      ) : stands.length ? (
        <FilesShelf items={stands} onOpen={open} onAdd={() => inputRef.current?.click()} actions={deeds} />
      ) : unread && assets.length === 0 ? null : files.length === 0 ? (
        filter === 'All' ? made(nothing) : nothing
      ) : (
        <DataGrid
          items={first}
          columns={columns}
          sortable
          sortState={sorted}
          onSortChange={(_, next) => setSorted(next)}
          getRowId={(f) => f.id}
          focusMode="composite"
          className={styles.grid}
        >
          <DataGridHeader>
            <DataGridRow>
              {({ renderHeaderCell, columnId }) => (
                <DataGridHeaderCell className={colClass(columnId)}>{renderHeaderCell()}</DataGridHeaderCell>
              )}
            </DataGridRow>
          </DataGridHeader>
          <DataGridBody<AssetRow> className="pnx-stagger">
            {({ item, rowId }) => (
              <DataGridRow<AssetRow>
                key={rowId}
                className={styles.row}
                onClick={() => setPreview({ id: item.id, name: item.original_name })}
                onKeyDown={(e: React.KeyboardEvent<HTMLDivElement>) => {
                  if (e.key === 'Enter' && e.target === e.currentTarget) setPreview({ id: item.id, name: item.original_name });
                }}
              >
                {({ renderCell, columnId }) => <DataGridCell className={colClass(columnId)}>{renderCell(item)}</DataGridCell>}
              </DataGridRow>
            )}
          </DataGridBody>
        </DataGrid>
      )}
      {!stands.length && first.length < files.length && (
        <Button className={styles.more} onClick={() => setRows((n) => n + ROWS)}>{`Show ${Math.min(ROWS, files.length - rows).toLocaleString()} more of ${files.length.toLocaleString()}`}</Button>
      )}
      {!stands.length && filter === 'All' && files.length > 0 && <div className={styles.made}>{made(null)}</div>}

      </>
      )}

      {/* Changed in there, it is another version of the file, with another picture. */}
      <FilePreviewDialog target={preview} onClose={() => { setPreview(null); if (shelf) void load(); }} />
    </Page>
  );

  const takes = dressed && over && <p className="pnx-files-over" role="status">Drop to add to your files</p>;
  if (!openArtifactId) return <div ref={frameRef} className={styles.frame} {...drop}><div className={styles.pageSlot}>{page}</div>{takes}</div>;
  return (
    <div ref={frameRef} className={styles.frame} {...drop}>
      <div className={styles.pageSlot}>{page}</div>
      {takes}
      {overlay && <div className={styles.scrim} onClick={() => setOpenArtifactId(null)} aria-hidden="true" />}
      <div className={overlay ? styles.overlay : undefined} style={overlay ? undefined : { display: 'contents' }}>
        <ArtifactPanel id={openArtifactId} onClose={() => setOpenArtifactId(null)} resizable={!overlay} focusToken={1} />
      </div>
    </div>
  );
}
