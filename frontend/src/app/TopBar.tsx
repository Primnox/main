import { useRef, useState } from 'react';
import {
  Button,
  Caption1,
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Menu,
  MenuDivider,
  MenuItem,
  MenuList,
  MenuPopover,
  MenuTrigger,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import {
  ChevronDown20Regular,
  Delete20Regular,
  EyeOff20Regular,
  PanelLeftExpand20Regular,
  PanelRightExpand20Regular,
  Rename20Regular,
  Search20Regular,
  WeatherMoon20Regular,
  WeatherSunny20Regular,
} from '@fluentui/react-icons';
import { useThemeMode } from '@primnox/ui';
import { NameDialog } from './NameDialog';
import { useOverflowTooltip } from './OverflowTooltip';
import { TaskIndicator } from './TaskIndicator';
import { useElementWidth } from './useWidth';

const useStyles = makeStyles({
  bar: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    minHeight: '72px',
    minWidth: 0,
    padding: `${tokens.spacingVerticalM} ${tokens.spacingHorizontalXXL} ${tokens.spacingVerticalM} ${tokens.spacingHorizontalXXXL}`,
    boxSizing: 'border-box',
  },
  // Beside a narrow window the padding is what gives way first.
  barTight: { gap: tokens.spacingHorizontalXS, padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalS}` },
  // The conversation screen keeps a hairline under the bar so the transcript
  // has an edge to scroll under; home has nothing beneath it to separate.
  divided: { borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}` },
  // The title keeps its words; the search field is what gives way on a
  // narrow window, since its placeholder is the least important text here.
  title: {
    flexShrink: 1,
    minWidth: 0,
    fontSize: tokens.fontSizeBase500,
    fontWeight: tokens.fontWeightRegular,
    // The type is 20px but the Button kept its own 20px line height, so the
    // clipping span cut off every descender (q, y, p) in a truncated title.
    lineHeight: tokens.lineHeightBase500,
    maxWidth: '420px',
    paddingLeft: tokens.spacingHorizontalS,
    paddingRight: tokens.spacingHorizontalS,
  },
  titleText: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  // The chat's title is quoted in the dialog; an unbroken one ran out of it.
  dialogText: { overflowWrap: 'anywhere' },
  spacer: { flex: 1 },
  /* A button, not a real input: it opens the same Ctrl+K overlay that owns the
     query, so a second field here would mean two places holding search state.
     It looks like a field because that is what makes the shortcut findable. */
  search: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    flex: '0 1 408px',
    minWidth: '140px',
    height: '48px',
    padding: `0 ${tokens.spacingHorizontalS} 0 ${tokens.spacingHorizontalL}`,
    boxSizing: 'border-box',
    borderRadius: tokens.borderRadiusXLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    backgroundColor: tokens.colorNeutralBackground1,
    color: tokens.colorNeutralForeground3,
    cursor: 'pointer',
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
  },
  searchLabel: { flex: 1, textAlign: 'left', fontSize: tokens.fontSizeBase300, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  kbd: {
    padding: `${tokens.spacingVerticalXXS} ${tokens.spacingHorizontalS}`,
    borderRadius: tokens.borderRadiusMedium,
    backgroundColor: tokens.colorNeutralBackground3,
    color: tokens.colorNeutralForeground2,
    fontSize: tokens.fontSizeBase200,
  },
});

export function TopBar({
  title,
  home = false,
  onOpenSearch,
  contextOpen,
  onToggleContext,
  incognito = false,
  onEndIncognito,
  onRename,
  onStartIncognito,
  onDelete,
  railCollapsed = false,
  onExpandRail,
}: {
  title: string;
  home?: boolean;
  onOpenSearch: () => void;
  contextOpen: boolean;
  onToggleContext: () => void;
  incognito?: boolean;
  onEndIncognito?: () => void;
  onRename?: (title: string) => Promise<unknown>;
  onStartIncognito?: () => void;
  onDelete?: () => void;
  railCollapsed?: boolean;
  onExpandRail?: () => void;
}) {
  const styles = useStyles();
  const { effectiveMode, setMode } = useThemeMode();
  const dark = effectiveMode === 'dark';
  const [renaming, setRenaming] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  /* Sized by the bar's own width, not the window's. Its contents used to keep
     their full size whatever the space: at a 1000px window the search field
     slid under the context panel, which took every click meant for it, and at
     375px the theme and panel toggles were off-screen with no way to reach
     them. Now the search becomes an icon and the title truncates, and the
     controls on the right always fit. */
  const barRef = useRef<HTMLDivElement>(null);
  const width = useElementWidth(barRef);
  /* 720, not 620: between the two the search field sat at its 140px minimum,
     where the placeholder truncated to nothing and only "Ctrl K" showed. The
     icon is the honest form of that much room. */
  const compact = width < 720;
  const tight = width < 420;
  const titleTip = useOverflowTooltip<HTMLSpanElement>();

  return (
    <div ref={barRef} className={mergeClasses(styles.bar, !home && styles.divided, tight && styles.barTight)}>
      {railCollapsed && onExpandRail && (
        <Tooltip content="Show sidebar" relationship="label">
          <Button appearance="subtle" icon={<PanelLeftExpand20Regular />} onClick={onExpandRail} aria-label="Show sidebar" />
        </Tooltip>
      )}

      {/* The open conversation's name, and what can be done to it. On a chat
          with nothing sent yet that name is "New Chat", as in the reference. */}
      <Menu>
        <MenuTrigger disableButtonEnhancement>
          <Tooltip content={title || 'New Chat'} positioning="below-start" {...titleTip.tooltipProps}>
            <Button appearance="subtle" icon={<ChevronDown20Regular />} iconPosition="after" className={styles.title}>
              <span ref={titleTip.ref} className={styles.titleText}>
                {title || 'New Chat'}
              </span>
            </Button>
          </Tooltip>
        </MenuTrigger>
        <MenuPopover>
          <MenuList>
            {onRename && (
              <MenuItem icon={<Rename20Regular />} onClick={() => setRenaming(true)}>
                Rename
              </MenuItem>
            )}
            {incognito && onEndIncognito ? (
              <MenuItem icon={<EyeOff20Regular />} onClick={onEndIncognito}>
                End incognito chat
              </MenuItem>
            ) : (
              onStartIncognito && (
                <MenuItem icon={<EyeOff20Regular />} onClick={onStartIncognito}>
                  New incognito chat
                </MenuItem>
              )
            )}
            {onDelete && !incognito && (
              <>
                <MenuDivider />
                <MenuItem icon={<Delete20Regular />} onClick={() => setConfirmDelete(true)}>
                  Delete chat
                </MenuItem>
              </>
            )}
          </MenuList>
        </MenuPopover>
      </Menu>

      <TaskIndicator />
      <div className={styles.spacer} />

      {compact ? (
        <Tooltip content="Search (Ctrl+K)" relationship="label">
          <Button appearance="subtle" size="large" icon={<Search20Regular />} onClick={onOpenSearch} aria-label="Search" />
        </Tooltip>
      ) : (
        <button type="button" className={styles.search} onClick={onOpenSearch}>
          <Search20Regular />
          <Caption1 className={styles.searchLabel}>Search chats, files, or anything…</Caption1>
          <span className={styles.kbd}>Ctrl</span>
          <span className={styles.kbd}>K</span>
        </button>
      )}

      <Tooltip content={dark ? 'Switch to light theme' : 'Switch to dark theme'} relationship="label">
        <Button
          appearance="subtle"
          size="large"
          icon={dark ? <WeatherSunny20Regular /> : <WeatherMoon20Regular />}
          onClick={() => setMode(dark ? 'light' : 'dark')}
          aria-label={dark ? 'Switch to light theme' : 'Switch to dark theme'}
        />
      </Tooltip>

      {/* Home has no conversation to give context for, so the toggle only
          appears once there is one. */}
      {!home && (
        <Tooltip content={contextOpen ? 'Hide context panel' : 'Show context panel'} relationship="label">
          <Button
            appearance="subtle"
            size="large"
            icon={<PanelRightExpand20Regular />}
            onClick={onToggleContext}
            aria-pressed={contextOpen}
            aria-label={contextOpen ? 'Hide context panel' : 'Show context panel'}
          />
        </Tooltip>
      )}

      {onDelete && (
        <Dialog open={confirmDelete} onOpenChange={(_, d) => setConfirmDelete(d.open)}>
          <DialogSurface>
            <DialogBody>
              <DialogTitle>Delete this chat?</DialogTitle>
              <DialogContent className={styles.dialogText}>
                "{title || 'New Chat'}" and its messages are deleted permanently. Files it produced stay in the Library.
              </DialogContent>
              <DialogActions>
                <Button appearance="secondary" onClick={() => setConfirmDelete(false)}>
                  Cancel
                </Button>
                <Button
                  appearance="primary"
                  onClick={() => {
                    setConfirmDelete(false);
                    onDelete();
                  }}
                >
                  Delete
                </Button>
              </DialogActions>
            </DialogBody>
          </DialogSurface>
        </Dialog>
      )}

      {onRename && (
        <NameDialog
          open={renaming}
          title="Rename chat"
          label="Title"
          initial={title}
          onSubmit={onRename}
          onClose={() => setRenaming(false)}
        />
      )}
    </div>
  );
}
