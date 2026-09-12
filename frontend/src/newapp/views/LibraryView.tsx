import { Button, Text, Title2, makeStyles, tokens } from '@fluentui/react-components';
import { ArrowDownloadRegular, DocumentPdfRegular, DocumentRegular, DocumentTableRegular, FolderZipRegular } from '@fluentui/react-icons';
import { MOCK_LIBRARY_FILES } from '../mock-data';

const ICONS: Record<string, React.ReactElement> = {
  PDF: <DocumentPdfRegular />,
  Document: <DocumentRegular />,
  Spreadsheet: <DocumentTableRegular />,
  Archive: <FolderZipRegular />,
};

const useStyles = makeStyles({
  root: { padding: tokens.spacingHorizontalXXL, overflowY: 'auto', height: '100%' },
  header: { marginBottom: tokens.spacingVerticalL },
  table: { width: '100%', borderCollapse: 'collapse' },
  headRow: { borderBottom: `1px solid ${tokens.colorNeutralStroke1}` },
  th: {
    textAlign: 'left',
    padding: tokens.spacingVerticalXS,
    fontSize: tokens.fontSizeBase100,
    color: tokens.colorNeutralForeground3,
    fontWeight: tokens.fontWeightSemibold,
  },
  row: { borderBottom: `1px solid ${tokens.colorNeutralStroke2}` },
  td: { padding: tokens.spacingVerticalXS, fontSize: tokens.fontSizeBase200 },
  nameCell: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS },
});

export function LibraryView() {
  const styles = useStyles();
  return (
    <div className={styles.root}>
      <div className={styles.header}>
        <Title2>Library</Title2>
      </div>
      <table className={styles.table}>
        <thead>
          <tr className={styles.headRow}>
            <th className={styles.th}>Name</th>
            <th className={styles.th}>Kind</th>
            <th className={styles.th}>Size</th>
            <th className={styles.th}>Updated</th>
            <th className={styles.th} />
          </tr>
        </thead>
        <tbody>
          {MOCK_LIBRARY_FILES.map((f) => (
            <tr key={f.id} className={styles.row}>
              <td className={styles.td}>
                <div className={styles.nameCell}>
                  {ICONS[f.kind] ?? <DocumentRegular />}
                  <Text>{f.name}</Text>
                </div>
              </td>
              <td className={styles.td}>{f.kind}</td>
              <td className={styles.td}>{f.size}</td>
              <td className={styles.td}>{f.updatedAt}</td>
              <td className={styles.td}>
                <Button appearance="subtle" icon={<ArrowDownloadRegular />} size="small" />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
