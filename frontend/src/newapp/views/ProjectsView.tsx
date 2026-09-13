import { Button, Card, Text, Title2, makeStyles, tokens } from '@fluentui/react-components';
import { AddRegular, ChatRegular, DocumentMultipleRegular, FolderRegular } from '@fluentui/react-icons';
import { MOCK_PROJECTS } from '../mock-data';

const useStyles = makeStyles({
  root: { padding: tokens.spacingHorizontalXXL, overflowY: 'auto', height: '100%' },
  header: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: tokens.spacingVerticalL },
  grid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fill, minmax(240px, 1fr))',
    gap: tokens.spacingHorizontalM,
  },
  card: { padding: tokens.spacingHorizontalM, display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS },
  icon: {
    width: '32px',
    height: '32px',
    display: 'grid',
    placeItems: 'center',
    borderRadius: tokens.borderRadiusMedium,
    backgroundColor: tokens.colorBrandBackground2,
    color: tokens.colorBrandForeground2,
    marginBottom: tokens.spacingVerticalXS,
  },
  meta: { display: 'flex', gap: tokens.spacingHorizontalM, color: tokens.colorNeutralForeground3, fontSize: tokens.fontSizeBase100 },
  metaItem: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXXS },
});

export function ProjectsView() {
  const styles = useStyles();
  return (
    <div className={styles.root}>
      <div className={styles.header}>
        <Title2>Projects</Title2>
        <Button appearance="primary" icon={<AddRegular />}>
          New project
        </Button>
      </div>
      <div className={styles.grid}>
        {MOCK_PROJECTS.map((p) => (
          <Card key={p.id} className={styles.card}>
            <div className={styles.icon}>
              <FolderRegular fontSize={16} />
            </div>
            <Text weight="semibold">{p.name}</Text>
            <Text size={200} style={{ color: tokens.colorNeutralForeground3 }}>
              {p.kind} · Updated {p.updatedAt}
            </Text>
            <div className={styles.meta}>
              <span className={styles.metaItem}>
                <ChatRegular fontSize={12} /> {p.conversations}
              </span>
              <span className={styles.metaItem}>
                <DocumentMultipleRegular fontSize={12} /> {p.files}
              </span>
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}
