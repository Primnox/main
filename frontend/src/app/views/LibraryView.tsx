import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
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
  Spinner,
  Tab,
  TabList,
  TableCellLayout,
  Tooltip,
  createTableColumn,
  makeStyles,
  tokens,
  type TableColumnDefinition,
} from '@fluentui/react-components';
import { ArrowClockwiseRegular, ArrowDownloadRegular, ArrowUploadRegular, DeleteRegular } from '@fluentui/react-icons';
import { fileCategory, fileKindLabel, formatBytes, type FileCategory } from '@primnox/ui';
import { api, type AssetRow } from '../../lib/crs';
import { FilePreviewDialog, type PreviewTarget } from '../FilePreviewDialog';
import { fileIcon } from '../fileIcons';
import { usePageFrame } from '../PageFrame';

const FILTERS = ['All', 'Documents', 'Images', 'Code', 'Others'] as const;
type Filter = 'All' | FileCategory;

const SOURCE_LABEL: Record<string, string> = {
  upload: 'Uploaded',
  tool_output: 'Made by Primnox',
  screenshot: 'Screenshot',
};

const useStyles = makeStyles({
  grid: { marginTop: tokens.spacingVerticalM },
  icon: { width: '20px', height: '20px' },
  name: { overflowWrap: 'anywhere' },
  row: { cursor: 'pointer' },
  actions: { display: 'flex', gap: tokens.spacingHorizontalXXS },
  /* DataGrid gives every column the same width, which left a third of the
     table to a two-button column and squeezed the names. Widths by what each
     column holds; the buttons sit at the right edge. */
  col_name: { flex: '3 1 0' },
  col_kind: { flex: '1.2 1 0' },
  col_size: { flex: '0.8 1 0' },
  col_created: { flex: '1 1 0' },
  col_actions: { flex: '0 0 88px', justifyContent: 'flex-end' },
  hiddenInput: { display: 'none' },
  message: { marginTop: tokens.spacingVerticalM },
  empty: {
    padding: tokens.spacingVerticalXXL,
    textAlign: 'center',
    color: tokens.colorNeutralForeground3,
  },
});

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' });

/* Every file Primnox holds — uploads, and what its tools produced — from
 * GET /assets.
 *
 * Delete is offered, but the backend only removes an asset that no turn ever
 * referenced: a file that was sent in a conversation is part of that
 * conversation's record. When it refuses, this says so instead of pretending
 * the row went away.
 */
export function LibraryView() {
  const styles = useStyles();
  const frame = usePageFrame();
  const colClass = (id: string | number) =>
    ({ name: styles.col_name, kind: styles.col_kind, size: styles.col_size, created: styles.col_created, actions: styles.col_actions })[String(id)];
  const [assets, setAssets] = useState<AssetRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>('All');
  const [query, setQuery] = useState('');
  const [uploading, setUploading] = useState(false);
  const [reprocessing, setReprocessing] = useState(false);
  const [preview, setPreview] = useState<PreviewTarget | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    try {
      const d = await api.assets();
      setAssets(d.assets ?? []);
      setError(null);
    } catch (e) {
      setAssets([]);
      setError(e instanceof Error ? e.message : 'Could not load files.');
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const upload = async (files: File[]) => {
    setUploading(true);
    setNotice(null);
    const failed: string[] = [];
    for (const file of files) {
      try {
        await api.upload(file);
      } catch (e) {
        failed.push(`${file.name}: ${e instanceof Error ? e.message : 'failed'}`);
      }
    }
    setUploading(false);
    if (failed.length) setError(failed.join(' · '));
    await load();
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
      setError(e instanceof Error ? e.message : 'Could not re-read files.');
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
      setError(e instanceof Error ? e.message : 'Could not delete that file.');
    }
  };

  const columns: TableColumnDefinition<AssetRow>[] = useMemo(
    () => [
      createTableColumn<AssetRow>({
        columnId: 'name',
        compare: (a, b) => a.original_name.localeCompare(b.original_name),
        renderHeaderCell: () => 'Name',
        renderCell: (item) => (
          <TableCellLayout
            media={<img src={fileIcon(item.kind, item.original_name)} alt="" aria-hidden="true" className={styles.icon} />}
            description={SOURCE_LABEL[item.source] ?? item.source}
          >
            <span className={styles.name}>{item.original_name}</span>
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
        renderHeaderCell: () => '',
        renderCell: (item) => (
          /* Stop propagation so a button press does not also open the row. */
          <div className={styles.actions} onClick={(e) => e.stopPropagation()}>
            <Tooltip content="Download" relationship="label">
              <Button
                as="a"
                href={api.assetUrl(item.id)}
                download={item.original_name}
                appearance="subtle"
                size="small"
                icon={<ArrowDownloadRegular />}
              />
            </Tooltip>
            <Tooltip content="Delete" relationship="label">
              <Button appearance="subtle" size="small" icon={<DeleteRegular />} onClick={() => remove(item)} />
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
        (filter === 'All' || fileCategory(f.kind) === filter) && (!q || f.original_name.toLowerCase().includes(q)),
    );
  }, [assets, filter, query]);

  return (
    <div className={frame.page}>
      <div className={frame.header}>
        <h1 className={frame.title}>Library</h1>
        <div className={frame.spacer} />
        <SearchBox placeholder="Search files…" value={query} onChange={(_, data) => setQuery(data.value)} />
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
        <Tooltip content="Re-read Word, Excel and PowerPoint files uploaded before their text could be extracted" relationship="description">
          <Button appearance="subtle" icon={reprocessing ? <Spinner size="tiny" /> : <ArrowClockwiseRegular />} disabled={reprocessing} onClick={reprocess}>
            Re-read old files
          </Button>
        </Tooltip>
        <Button
          appearance="primary"
          icon={uploading ? <Spinner size="tiny" /> : <ArrowUploadRegular />}
          disabled={uploading}
          onClick={() => inputRef.current?.click()}
        >
          Upload
        </Button>
      </div>

      <TabList selectedValue={filter} onTabSelect={(_, data) => setFilter(data.value as Filter)}>
        {FILTERS.map((f) => (
          <Tab key={f} value={f}>
            {f}
          </Tab>
        ))}
      </TabList>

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

      {assets === null ? (
        <div className={styles.empty}>
          <Spinner size="small" label="Loading files…" />
        </div>
      ) : files.length === 0 ? (
        <div className={styles.empty}>
          {assets.length === 0 ? 'No files yet. Upload one, or attach it in a chat.' : 'No files match this filter.'}
        </div>
      ) : (
        <DataGrid
          items={files}
          columns={columns}
          sortable
          defaultSortState={{ sortColumn: 'created', sortDirection: 'descending' }}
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
          <DataGridBody<AssetRow>>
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

      <FilePreviewDialog target={preview} onClose={() => setPreview(null)} />
    </div>
  );
}
