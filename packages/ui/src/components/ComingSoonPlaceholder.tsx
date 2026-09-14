import { Text, Title2, makeStyles, tokens } from '@fluentui/react-components';
import { ClockRegular } from '@fluentui/react-icons';

/* One component for every unbuilt rail destination (Projects/Notes/Calendar/
 * Library today), not four bespoke screens — the only thing that differs
 * between them is copy. Each becomes a real screen in Feature 6; until then
 * this is what stands between a rail item and a dead click.
 */
const useStyles = makeStyles({
  root: {
    display: 'flex',
    height: '100%',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    gap: tokens.spacingVerticalM,
    padding: tokens.spacingHorizontalXXXL,
    textAlign: 'center',
  },
  icon: {
    width: '48px',
    height: '48px',
    display: 'grid',
    placeItems: 'center',
    borderRadius: tokens.borderRadiusCircular,
    backgroundColor: tokens.colorBrandBackground2,
    color: tokens.colorBrandForeground2,
  },
  description: {
    color: tokens.colorNeutralForeground3,
    maxWidth: '360px',
  },
});

export function ComingSoonPlaceholder({
  title,
  description = "This is coming in a future update — it's not broken, just not built yet.",
}: {
  title: string;
  description?: string;
}) {
  const styles = useStyles();
  return (
    <div className={styles.root}>
      <div className={styles.icon}>
        <ClockRegular fontSize={24} />
      </div>
      <Title2>{title}</Title2>
      <Text className={styles.description}>{description}</Text>
    </div>
  );
}
