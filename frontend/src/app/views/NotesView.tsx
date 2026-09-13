import { useState } from 'react';
import { Button, Text, Title2, Title3, makeStyles, tokens } from '@fluentui/react-components';
import { AddRegular, PinFilled } from '@fluentui/react-icons';
import { MOCK_NOTES } from '../mock-data';

const useStyles = makeStyles({
  root: { display: 'flex', height: '100%' },
  list: {
    width: '300px',
    flex: 'none',
    borderRight: `1px solid ${tokens.colorNeutralStroke1}`,
    display: 'flex',
    flexDirection: 'column',
    overflowY: 'auto',
  },
  listHeader: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: tokens.spacingHorizontalM },
  row: {
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalXXS,
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`,
    textAlign: 'left',
    borderBottom: `1px solid ${tokens.colorNeutralStroke2}`,
  },
  rowActive: { backgroundColor: tokens.colorNeutralBackground1 },
  preview: {
    color: tokens.colorNeutralForeground3,
    fontSize: tokens.fontSizeBase200,
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
  },
  editor: { flex: 1, padding: tokens.spacingHorizontalXXL, overflowY: 'auto' },
  body: { marginTop: tokens.spacingVerticalM, color: tokens.colorNeutralForeground2, whiteSpace: 'pre-wrap', lineHeight: tokens.lineHeightBase300 },
});

export function NotesView() {
  const styles = useStyles();
  const [activeId, setActiveId] = useState(MOCK_NOTES[0].id);
  const active = MOCK_NOTES.find((n) => n.id === activeId) ?? MOCK_NOTES[0];

  return (
    <div className={styles.root}>
      <div className={styles.list}>
        <div className={styles.listHeader}>
          <Title2>Notes</Title2>
          <Button appearance="primary" icon={<AddRegular />} size="small">
            New note
          </Button>
        </div>
        {MOCK_NOTES.map((n) => (
          <button
            key={n.id}
            type="button"
            className={`${styles.row} ${n.id === activeId ? styles.rowActive : ''}`}
            onClick={() => setActiveId(n.id)}
          >
            <Text weight="semibold">
              {n.pinned && <PinFilled fontSize={10} />} {n.title}
            </Text>
            <span className={styles.preview}>{n.preview}</span>
            <Text size={100} style={{ color: tokens.colorNeutralForeground3 }}>
              {n.updatedAt}
            </Text>
          </button>
        ))}
      </div>
      <div className={styles.editor}>
        <Title3>{active.title}</Title3>
        <div className={styles.body}>{active.preview}</div>
      </div>
    </div>
  );
}
