import { Button, Text, Title2, makeStyles, tokens } from '@fluentui/react-components';
import { ChevronLeftRegular, ChevronRightRegular } from '@fluentui/react-icons';
import { MOCK_EVENTS } from '../mock-data';

const DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

const useStyles = makeStyles({
  root: { padding: tokens.spacingHorizontalXXL, overflowY: 'auto', height: '100%' },
  header: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalM, marginBottom: tokens.spacingVerticalL },
  grid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(7, 1fr)',
    border: `1px solid ${tokens.colorNeutralStroke1}`,
    borderRadius: tokens.borderRadiusMedium,
    overflow: 'hidden',
  },
  dow: {
    padding: tokens.spacingVerticalXS,
    fontSize: tokens.fontSizeBase100,
    fontWeight: tokens.fontWeightSemibold,
    color: tokens.colorNeutralForeground3,
    textAlign: 'center',
    borderBottom: `1px solid ${tokens.colorNeutralStroke1}`,
    backgroundColor: tokens.colorNeutralBackground2,
  },
  day: {
    minHeight: '96px',
    padding: tokens.spacingHorizontalXS,
    borderRight: `1px solid ${tokens.colorNeutralStroke2}`,
    borderBottom: `1px solid ${tokens.colorNeutralStroke2}`,
  },
  dayNum: { fontSize: tokens.fontSizeBase200, color: tokens.colorNeutralForeground3 },
  event: {
    marginTop: tokens.spacingVerticalXXS,
    padding: `2px ${tokens.spacingHorizontalXS}`,
    borderRadius: tokens.borderRadiusSmall,
    fontSize: tokens.fontSizeBase100,
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
  },
});

export function CalendarView() {
  const styles = useStyles();
  const daysInMonth = 30;
  const startDow = 2; // September 2026 starts on a Tuesday

  const cells: (number | null)[] = [...Array(startDow).fill(null), ...Array.from({ length: daysInMonth }, (_, i) => i + 1)];

  return (
    <div className={styles.root}>
      <div className={styles.header}>
        <Button appearance="subtle" icon={<ChevronLeftRegular />} />
        <Title2>September 2026</Title2>
        <Button appearance="subtle" icon={<ChevronRightRegular />} />
      </div>
      <div className={styles.grid}>
        {DOW.map((d) => (
          <div key={d} className={styles.dow}>
            {d}
          </div>
        ))}
        {cells.map((day, i) => (
          <div key={i} className={styles.day}>
            {day && <Text className={styles.dayNum}>{day}</Text>}
            {day &&
              MOCK_EVENTS.filter((e) => e.day === day).map((e) => (
                <div
                  key={e.id}
                  className={styles.event}
                  style={{
                    backgroundColor:
                      e.kind === 'urgent'
                        ? tokens.colorPaletteRedBackground2
                        : e.kind === 'work'
                          ? tokens.colorBrandBackground2
                          : tokens.colorPaletteGreenBackground2,
                  }}
                >
                  {e.title}
                </div>
              ))}
          </div>
        ))}
      </div>
    </div>
  );
}
