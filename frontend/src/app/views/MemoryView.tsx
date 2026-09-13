import { Body1, Button, Card, Text, Title2, makeStyles, tokens } from '@fluentui/react-components';
import { DeleteRegular } from '@fluentui/react-icons';
import { MOCK_MEMORIES } from '../mock-data';

const useStyles = makeStyles({
  root: { padding: tokens.spacingHorizontalXXL, overflowY: 'auto', height: '100%' },
  intro: {
    color: tokens.colorNeutralForeground3,
    display: 'block',
    marginTop: tokens.spacingVerticalXS,
    marginBottom: tokens.spacingVerticalL,
  },
  memoryCard: {
    display: 'flex',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: tokens.spacingHorizontalM,
    padding: tokens.spacingHorizontalM,
    marginBottom: tokens.spacingVerticalS,
  },
});

/* A rail destination, not a Settings tab — separate from the on/off
 * preference for whether Primnox remembers at all (that toggle stays under
 * Settings > Privacy). This is the data itself: what's actually remembered,
 * browsable and forgettable one item at a time.
 */
export function MemoryView() {
  const styles = useStyles();
  return (
    <div className={styles.root}>
      <Title2>Memory</Title2>
      <Body1 className={styles.intro}>What Primnox remembers about you, and can forget on request.</Body1>
      {MOCK_MEMORIES.map((m) => (
        <Card key={m.id} className={styles.memoryCard}>
          <div>
            <Text>{m.text}</Text>
            <br />
            <Text size={100} style={{ color: tokens.colorNeutralForeground3 }}>
              Added {m.addedAt}
            </Text>
          </div>
          <Button appearance="subtle" icon={<DeleteRegular />} size="small" aria-label="Forget" />
        </Card>
      ))}
    </div>
  );
}
