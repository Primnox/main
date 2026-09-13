import { useMemo, useState } from 'react';
import { Button, SearchBox, Tab, TabList, Text, Title2, makeStyles, tokens } from '@fluentui/react-components';
import {
  ArrowDownloadRegular,
  CodeRegular,
  DocumentPdfRegular,
  DocumentRegular,
  DocumentTableRegular,
  DocumentTextRegular,
  FolderZipRegular,
  ImageRegular,
} from '@fluentui/react-icons';
import { MOCK_LIBRARY_FILES } from '../mock-data';

const FILTERS = ['All', 'Documents', 'Images', 'Code', 'Others'] as const;
type Filter = (typeof FILTERS)[number];

const ICONS: Record<string, React.ReactElement> = {
  PDF: <DocumentPdfRegular fontSize={20} />,
  Markdown: <DocumentTextRegular fontSize={20} />,
  Word: <DocumentRegular fontSize={20} />,
  Image: <ImageRegular fontSize={20} />,
  Python: <CodeRegular fontSize={20} />,
  Spreadsheet: <DocumentTableRegular fontSize={20} />,
  Archive: <FolderZipRegular fontSize={20} />,
};

const useStyles = makeStyles({
  root: { padding: tokens.spacingHorizontalXXL, overflowY: 'auto', height: '100%' },
  header: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalM, marginBottom: tokens.spacingVerticalM },
  headerSpacer: { flex: 1 },
  row: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalS}`,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
  },
  icon: { display: 'flex', color: tokens.colorNeutralForeground2 },
  name: { flex: 1, minWidth: 0 },
  meta: { color: tokens.colorNeutralForeground3, fontSize: tokens.fontSizeBase200, width: '90px' },
  metaDate: { color: tokens.colorNeutralForeground3, fontSize: tokens.fontSizeBase200, width: '110px' },
  empty: {
    padding: tokens.spacingVerticalXXL,
    textAlign: 'center',
    color: tokens.colorNeutralForeground3,
  },
});

export function LibraryView() {
  const styles = useStyles();
  const [filter, setFilter] = useState<Filter>('All');
  const [query, setQuery] = useState('');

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

      <div style={{ marginTop: tokens.spacingVerticalM }}>
        {files.length === 0 && <div className={styles.empty}>No files match this filter.</div>}
        {files.map((f) => (
          <div key={f.id} className={styles.row}>
            <span className={styles.icon}>{ICONS[f.kind] ?? <DocumentRegular fontSize={20} />}</span>
            <Text className={styles.name}>{f.name}</Text>
            <span className={styles.meta}>
              {f.kind} · {f.size}
            </span>
            <span className={styles.metaDate}>{f.updatedAt}</span>
            <Button appearance="subtle" icon={<ArrowDownloadRegular />} size="small" aria-label={`Download ${f.name}`} />
          </div>
        ))}
      </div>
    </div>
  );
}
