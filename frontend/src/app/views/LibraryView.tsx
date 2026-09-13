import { useMemo, useState } from 'react';
import {
  Button,
  DataGrid,
  DataGridBody,
  DataGridCell,
  DataGridHeader,
  DataGridHeaderCell,
  DataGridRow,
  SearchBox,
  Tab,
  TabList,
  TableCellLayout,
  Title2,
  createTableColumn,
  makeStyles,
  tokens,
  type TableColumnDefinition,
} from '@fluentui/react-components';
import { ArrowDownloadRegular } from '@fluentui/react-icons';
import { fileIcon } from '../fileIcons';
import { MOCK_LIBRARY_FILES } from '../mock-data';

const FILTERS = ['All', 'Documents', 'Images', 'Code', 'Others'] as const;
type Filter = (typeof FILTERS)[number];

type LibraryFile = (typeof MOCK_LIBRARY_FILES)[number];

const useStyles = makeStyles({
  root: { padding: tokens.spacingHorizontalXXL, overflowY: 'auto', height: '100%' },
  header: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalM, marginBottom: tokens.spacingVerticalM },
  headerSpacer: { flex: 1 },
  grid: { marginTop: tokens.spacingVerticalM },
  icon: { width: '20px', height: '20px' },
  empty: {
    padding: tokens.spacingVerticalXXL,
    textAlign: 'center',
    color: tokens.colorNeutralForeground3,
  },
});

/* A real DataGrid rather than hand-rolled rows: sorting, the header/row
 * treatment, keyboard grid navigation and the hover/selection states all come
 * from Fluent instead of being approximated in makeStyles.
 */
function useColumns(styles: ReturnType<typeof useStyles>): TableColumnDefinition<LibraryFile>[] {
  return useMemo(
    () => [
      createTableColumn<LibraryFile>({
        columnId: 'name',
        compare: (a, b) => a.name.localeCompare(b.name),
        renderHeaderCell: () => 'Name',
        renderCell: (item) => (
          <TableCellLayout media={<img src={fileIcon(item.kind)} alt="" aria-hidden="true" className={styles.icon} />}>
            {item.name}
          </TableCellLayout>
        ),
      }),
      createTableColumn<LibraryFile>({
        columnId: 'kind',
        compare: (a, b) => a.kind.localeCompare(b.kind),
        renderHeaderCell: () => 'Kind',
        renderCell: (item) => item.kind,
      }),
      createTableColumn<LibraryFile>({
        columnId: 'size',
        compare: (a, b) => a.size.localeCompare(b.size),
        renderHeaderCell: () => 'Size',
        renderCell: (item) => item.size,
      }),
      createTableColumn<LibraryFile>({
        columnId: 'updatedAt',
        compare: (a, b) => a.updatedAt.localeCompare(b.updatedAt),
        renderHeaderCell: () => 'Updated',
        renderCell: (item) => item.updatedAt,
      }),
      createTableColumn<LibraryFile>({
        columnId: 'actions',
        renderHeaderCell: () => '',
        renderCell: (item) => (
          <Button appearance="subtle" icon={<ArrowDownloadRegular />} size="small" aria-label={`Download ${item.name}`} />
        ),
      }),
    ],
    [styles.icon],
  );
}

export function LibraryView() {
  const styles = useStyles();
  const [filter, setFilter] = useState<Filter>('All');
  const [query, setQuery] = useState('');
  const columns = useColumns(styles);

  const files = useMemo(() => {
    const q = query.trim().toLowerCase();
    return MOCK_LIBRARY_FILES.filter(
      (f) => (filter === 'All' || f.category === filter) && (!q || f.name.toLowerCase().includes(q)),
    );
  }, [filter, query]);

  return (
    <div className={styles.root}>
      <div className={styles.header}>
        <Title2>Library</Title2>
        <div className={styles.headerSpacer} />
        <SearchBox placeholder="Search files…" value={query} onChange={(_, data) => setQuery(data.value)} />
      </div>

      <TabList selectedValue={filter} onTabSelect={(_, data) => setFilter(data.value as Filter)}>
        {FILTERS.map((f) => (
          <Tab key={f} value={f}>
            {f}
          </Tab>
        ))}
      </TabList>

      {files.length === 0 ? (
        <div className={styles.empty}>No files match this filter.</div>
      ) : (
        <DataGrid items={files} columns={columns} sortable getRowId={(f) => f.id} focusMode="composite" className={styles.grid}>
          <DataGridHeader>
            <DataGridRow>{({ renderHeaderCell }) => <DataGridHeaderCell>{renderHeaderCell()}</DataGridHeaderCell>}</DataGridRow>
          </DataGridHeader>
          <DataGridBody<LibraryFile>>
            {({ item, rowId }) => (
              <DataGridRow<LibraryFile> key={rowId}>
                {({ renderCell }) => <DataGridCell>{renderCell(item)}</DataGridCell>}
              </DataGridRow>
            )}
          </DataGridBody>
        </DataGrid>
      )}
    </div>
  );
}
