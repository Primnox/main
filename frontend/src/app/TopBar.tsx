import { Button, Caption1, Tooltip, makeStyles, tokens } from '@fluentui/react-components';
import { EyeOffRegular, PanelRightExpandRegular, SearchRegular, WeatherMoonRegular, WeatherSunnyRegular } from '@fluentui/react-icons';
import { useThemeMode } from '@primnox/ui';
import { TaskIndicator } from './TaskIndicator';

const useStyles = makeStyles({
  bar: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalL}`,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  spacer: { flex: 1 },
  /* A button, not a real input: it opens the same Ctrl+K overlay that owns the
     query, so having a second field here would mean two places holding search
     state. It looks like a field because that is what makes the shortcut
     discoverable. */
  search: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    minWidth: '280px',
    maxWidth: '420px',
    flex: 1,
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalM}`,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground2,
    color: tokens.colorNeutralForeground3,
    ':hover': { backgroundColor: tokens.colorNeutralBackground2Hover },
  },
  searchLabel: { flex: 1, textAlign: 'left' },
  kbd: {
    padding: `2px ${tokens.spacingHorizontalXS}`,
    borderRadius: tokens.borderRadiusSmall,
    backgroundColor: tokens.colorNeutralBackground3,
    fontSize: tokens.fontSizeBase100,
  },
});

export function TopBar({
  onOpenSearch,
  contextOpen,
  onToggleContext,
  incognito = false,
  onEndIncognito,
}: {
  onOpenSearch: () => void;
  contextOpen: boolean;
  onToggleContext: () => void;
  incognito?: boolean;
  onEndIncognito?: () => void;
}) {
  const styles = useStyles();
  const { effectiveMode, setMode } = useThemeMode();
  const dark = effectiveMode === 'dark';

  return (
    <div className={styles.bar}>
      {/* Ending one is the point of having one, so it is a button rather than
          something you have to quit the app to do. */}
      {incognito && onEndIncognito && (
        <Button appearance="outline" size="small" icon={<EyeOffRegular />} onClick={onEndIncognito}>
          End incognito chat
        </Button>
      )}
      <TaskIndicator />
      <div className={styles.spacer} />

      <button type="button" className={styles.search} onClick={onOpenSearch}>
        <SearchRegular fontSize={16} />
        <Caption1 className={styles.searchLabel}>Search chats, files, or anything…</Caption1>
        <span className={styles.kbd}>Ctrl</span>
        <span className={styles.kbd}>K</span>
      </button>

      <Tooltip content={dark ? 'Switch to light theme' : 'Switch to dark theme'} relationship="label">
        <Button
          appearance="subtle"
          icon={dark ? <WeatherSunnyRegular /> : <WeatherMoonRegular />}
          onClick={() => setMode(dark ? 'light' : 'dark')}
          aria-label={dark ? 'Switch to light theme' : 'Switch to dark theme'}
        />
      </Tooltip>

      <Tooltip content={contextOpen ? 'Hide context panel' : 'Show context panel'} relationship="label">
        <Button
          appearance="subtle"
          icon={<PanelRightExpandRegular />}
          onClick={onToggleContext}
          aria-pressed={contextOpen}
          aria-label={contextOpen ? 'Hide context panel' : 'Show context panel'}
        />
      </Tooltip>
    </div>
  );
}
