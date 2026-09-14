import { Body1Strong, Caption1, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import type { OutlineItem } from '@primnox/ui';

const useStyles = makeStyles({
  root: { display: 'flex', flexDirection: 'column', gap: '2px' },
  label: {
    display: 'block',
    color: tokens.colorNeutralForeground3,
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalXS} ${tokens.spacingVerticalXS}`,
  },
  item: {
    display: 'flex',
    alignItems: 'baseline',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalS}`,
    borderRadius: tokens.borderRadiusMedium,
    textAlign: 'left',
    color: tokens.colorNeutralForeground2,
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover, color: tokens.colorNeutralForeground1 },
  },
  // Sub-sections indent instead of getting their own numbering, so the
  // ordinals stay a flat "step 1..n" read of the plan.
  sub: { paddingLeft: tokens.spacingHorizontalXXL },
  ordinal: {
    color: tokens.colorBrandForeground1,
    fontVariantNumeric: 'tabular-nums',
    flex: 'none',
  },
  text: { minWidth: 0 },
});

/* The right rail when a reply is structured: the plan the model actually
 * produced, as a jump list. Numbering only the top-level sections keeps it
 * reading as "01 Concepts / 02 Diagrams / 03 Quiz" rather than as a nested
 * table of contents.
 */
export function OutlinePanel({ items, onJump }: { items: OutlineItem[]; onJump: (id: string) => void }) {
  const styles = useStyles();
  let ordinal = 0;

  return (
    <div className={styles.root}>
      <Caption1 className={styles.label}>In this answer</Caption1>
      {items.map((item) => {
        const top = item.level <= 2;
        if (top) ordinal += 1;
        return (
          <button
            key={item.id}
            type="button"
            className={mergeClasses(styles.item, !top && styles.sub)}
            onClick={() => onJump(item.id)}
          >
            {top && <Body1Strong className={styles.ordinal}>{String(ordinal).padStart(2, '0')}</Body1Strong>}
            <span className={styles.text}>{item.text}</span>
          </button>
        );
      })}
    </div>
  );
}
