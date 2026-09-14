import { useMemo, useState } from 'react';
import {
  Button,
  MessageBar,
  MessageBarBody,
  MessageBarTitle,
  Text,
  Title2,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { ChevronLeftRegular, ChevronRightRegular } from '@fluentui/react-icons';

const useStyles = makeStyles({
  root: { padding: tokens.spacingHorizontalXXL, overflowY: 'auto', height: '100%' },
  header: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalM, marginBottom: tokens.spacingVerticalL },
  spacer: { flex: 1 },
  notice: { marginBottom: tokens.spacingVerticalL },
  grid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(7, 1fr)',
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    borderRadius: tokens.borderRadiusMedium,
    overflow: 'hidden',
  },
  dow: {
    padding: tokens.spacingVerticalXS,
    fontSize: tokens.fontSizeBase100,
    fontWeight: tokens.fontWeightSemibold,
    color: tokens.colorNeutralForeground3,
    textAlign: 'center',
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    backgroundColor: tokens.colorNeutralBackground2,
  },
  day: {
    minHeight: '88px',
    padding: tokens.spacingHorizontalXS,
    borderRight: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  dayNum: { fontSize: tokens.fontSizeBase200, color: tokens.colorNeutralForeground3 },
  today: {
    display: 'inline-grid',
    placeItems: 'center',
    minWidth: '22px',
    height: '22px',
    borderRadius: tokens.borderRadiusCircular,
    backgroundColor: tokens.colorBrandBackground,
    color: tokens.colorNeutralForegroundOnBrand,
    fontWeight: tokens.fontWeightSemibold,
  },
});

/* A real month grid — today is today, and the arrows move — with nothing on
 * it, because nothing exists to put there.
 *
 * There is no calendar store in the backend and no calendar tool the model
 * can call, so every event this screen used to show was invented. Showing a
 * plausible "Project Meeting" on the 15th is worse than an empty grid: it
 * reads as the app knowing your schedule. The notice says what is missing
 * rather than leaving the emptiness to be mistaken for a quiet month.
 */
export function CalendarView() {
  const styles = useStyles();
  const now = new Date();
  const [cursor, setCursor] = useState(() => new Date(now.getFullYear(), now.getMonth(), 1));

  const { cells, label } = useMemo(() => {
    const year = cursor.getFullYear();
    const month = cursor.getMonth();
    const startDow = new Date(year, month, 1).getDay();
    const daysInMonth = new Date(year, month + 1, 0).getDate();
    return {
      cells: [...Array(startDow).fill(null), ...Array.from({ length: daysInMonth }, (_, i) => i + 1)] as (number | null)[],
      label: new Intl.DateTimeFormat(undefined, { month: 'long', year: 'numeric' }).format(cursor),
    };
  }, [cursor]);

  const dow = useMemo(() => {
    const fmt = new Intl.DateTimeFormat(undefined, { weekday: 'short' });
    // 2023-01-01 was a Sunday; the grid starts on Sunday to match getDay().
    return Array.from({ length: 7 }, (_, i) => fmt.format(new Date(2023, 0, 1 + i)));
  }, []);

  const isThisMonth = cursor.getFullYear() === now.getFullYear() && cursor.getMonth() === now.getMonth();
  const move = (delta: number) => setCursor((c) => new Date(c.getFullYear(), c.getMonth() + delta, 1));

  return (
    <div className={styles.root}>
      <div className={styles.header}>
        <Tooltip content="Previous month" relationship="label">
          <Button appearance="subtle" icon={<ChevronLeftRegular />} onClick={() => move(-1)} />
        </Tooltip>
        <Title2>{label}</Title2>
        <Tooltip content="Next month" relationship="label">
          <Button appearance="subtle" icon={<ChevronRightRegular />} onClick={() => move(1)} />
        </Tooltip>
        <div className={styles.spacer} />
        {!isThisMonth && (
          <Button appearance="outline" onClick={() => setCursor(new Date(now.getFullYear(), now.getMonth(), 1))}>
            Today
          </Button>
        )}
      </div>

      <MessageBar intent="info" layout="multiline" className={styles.notice}>
        <MessageBarBody>
          <MessageBarTitle>No calendar connected</MessageBarTitle>
          Primnox doesn't have access to a calendar yet, so there are no events to show and it can't schedule anything
          for you.
        </MessageBarBody>
      </MessageBar>

      <div className={styles.grid}>
        {dow.map((d) => (
          <div key={d} className={styles.dow}>
            {d}
          </div>
        ))}
        {cells.map((day, i) => (
          <div key={i} className={styles.day}>
            {day && (
              <Text className={mergeClasses(styles.dayNum, isThisMonth && day === now.getDate() && styles.today)}>{day}</Text>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
