import { Caption1, Body1Strong, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { OpenRegular } from '@fluentui/react-icons';
import { ACCENT, kindIcon, kindLabel } from './artifactMeta';

const useStyles = makeStyles({
  card: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    marginTop: tokens.spacingVerticalS,
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    borderLeft: `3px solid ${ACCENT}`,
    backgroundColor: tokens.colorNeutralBackground1,
    cursor: 'pointer',
    textAlign: 'left',
    width: '100%',
    maxWidth: '420px',
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
    ':focus-visible': { outline: `2px solid ${ACCENT}`, outlineOffset: '2px' },
  },
  active: { backgroundColor: tokens.colorNeutralBackground1Selected },
  icon: {
    flex: 'none',
    display: 'grid',
    placeItems: 'center',
    width: '36px',
    height: '36px',
    borderRadius: tokens.borderRadiusMedium,
    fontSize: '20px',
    color: ACCENT,
    backgroundColor: `color-mix(in srgb, ${ACCENT} 14%, transparent)`,
  },
  text: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column' },
  title: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  meta: { color: tokens.colorNeutralForeground3 },
  open: {
    flex: 'none',
    display: 'inline-flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalXS,
    fontSize: tokens.fontSizeBase200,
    color: ACCENT,
  },
});

/* The marker in the transcript where an artifact was made or changed: what it
 * is, its title and the version THIS turn left, and one press to open it in
 * the panel. The whole card is the button, so it is one tab stop and a large
 * target; "Open" is its visible label, not a second control. */
export function ArtifactCard({
  id,
  title,
  kind,
  language,
  version,
  latest,
  active = false,
  onOpen,
}: {
  id: string;
  title: string;
  kind: string;
  language?: string | null;
  version: number;
  /** The newest version, when it is past the one this turn left. */
  latest?: number;
  active?: boolean;
  onOpen: (id: string) => void;
}) {
  const styles = useStyles();
  return (
    <button
      type="button"
      className={mergeClasses('pnx-reply-in', 'pnx-artifact-card', styles.card, active && styles.active)}
      data-artifact-id={id}
      aria-label={`Open ${kindLabel(kind, language)} artifact: ${title}, version ${version}`}
      aria-pressed={active}
      onClick={() => onOpen(id)}
    >
      <span className={styles.icon} aria-hidden="true">
        {kindIcon(kind)}
      </span>
      <span className={styles.text}>
        <Body1Strong className={styles.title}>{title}</Body1Strong>
        <Caption1 className={styles.meta}>
          {kindLabel(kind, language)} · v{version}
          {latest && latest > version ? ` · latest is v${latest}` : ''}
        </Caption1>
      </span>
      <span className={styles.open} aria-hidden="true">
        <OpenRegular /> Open
      </span>
    </button>
  );
}
