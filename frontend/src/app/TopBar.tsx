import { useRef, useState } from 'react';
import {
  Button,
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
  ArrowDownload20Regular,
  Delete20Regular,
  EyeOff20Regular,
  PanelLeftExpand20Regular,
  PanelRightExpand20Regular,
  Rename20Regular,
} from '@fluentui/react-icons';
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
  /* No rule under the bar: the transcript fades out beneath it instead, so the
     header and the page read as one surface, not a strip bolted on top. */
  divided: {},
  // The title keeps its words; the search field is what gives way on a
  // narrow window, since its placeholder is the least important text here.
  title: {
    flexShrink: 1,
    minWidth: 0,
    fontSize: tokens.fontSizeBase400,
    fontWeight: tokens.fontWeightSemibold,
    // The Button keeps its own 20px line height, which cut off every
    // descender (q, y, p) in a truncated title: a taller line keeps them.
    lineHeight: tokens.lineHeightBase500,
    maxWidth: '420px',
    paddingLeft: tokens.spacingHorizontalS,
    paddingRight: tokens.spacingHorizontalS,
  },
  titleText: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  // The chat's title is quoted in the dialog; an unbroken one ran out of it.
  dialogText: { overflowWrap: 'anywhere' },
  spacer: { flex: 1 },
  memoryOff: {
    flexShrink: 0,
    marginLeft: tokens.spacingHorizontalS,
    color: tokens.colorNeutralForeground3,
    fontSize: tokens.fontSizeBase200,
  },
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
  contextOpen,
  onToggleContext,
  incognito = false,
  memoryOff = false,
  onEndIncognito,
  onRename,
  onStartIncognito,
  onDelete,
  onExport,
  railCollapsed = false,
  onExpandRail,
}: {
  title: string;
  home?: boolean;
  onOpenSearch: () => void;
  contextOpen: boolean;
  onToggleContext: () => void;
  incognito?: boolean;
  /** This chat was started with memory off (incognito says its own thing). */
  memoryOff?: boolean;
  onEndIncognito?: () => void;
  onRename?: (title: string) => Promise<unknown>;
  onStartIncognito?: () => void;
  onDelete?: () => void;
  /** Save the chat as a file. */
  onExport?: () => void;
  railCollapsed?: boolean;
  onExpandRail?: () => void;
}) {
  const styles = useStyles();
  const [renaming, setRenaming] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [confirmEnd, setConfirmEnd] = useState(false);
  /* Sized by the bar's own width, not the window's. Its contents used to keep
     their full size whatever the space: at a 1000px window the search field
     slid under the context panel, which took every click meant for it, and at
     375px the theme and panel toggles were off-screen with no way to reach
     them. Now the search becomes an icon and the title truncates, and the
     controls on the right always fit. */
  const barRef = useRef<HTMLDivElement>(null);
  const width = useElementWidth(barRef);
  const tight = width < 420;
  const titleTip = useOverflowTooltip<HTMLSpanElement>();

  return (
    <div ref={barRef} className={mergeClasses(styles.bar, !home && styles.divided, tight && styles.barTight)}>
      {railCollapsed && onExpandRail && (
        <Tooltip content="Show sidebar" relationship="label">
          <Button appearance="subtle" icon={<PanelLeftExpand20Regular />} onClick={onExpandRail} aria-label="Show sidebar" />
        </Tooltip>
      )}

      {/* The open conversation's name, and what can be done to it. Not on
          Home: a "New Chat" title over an empty page was clutter. */}
      {!home && <Menu>
        <MenuTrigger disableButtonEnhancement>
          <Tooltip content={title && title !== 'New Chat' ? title : 'New chat'} positioning="below-start" {...titleTip.tooltipProps}>
            <Button appearance="subtle" icon={<ChevronDown20Regular />} iconPosition="after" className={styles.title}>
              <span ref={titleTip.ref} className={styles.titleText}>
                {title && title !== 'New Chat' ? title : 'New chat'}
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
            {onExport && !incognito && (
              <MenuItem icon={<ArrowDownload20Regular />} onClick={onExport}>
                Export chat
              </MenuItem>
            )}
            {incognito && onEndIncognito ? (
              <MenuItem icon={<EyeOff20Regular />} onClick={() => setConfirmEnd(true)}>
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
      </Menu>}

      <TaskIndicator />
      {memoryOff && !incognito && (
        <Tooltip content="Nothing from this chat is saved to Memory, and saved memories aren't used in it." relationship="description">
          <span className={styles.memoryOff}>Memory off</span>
        </Tooltip>
      )}
      <div className={styles.spacer} />

      {/* Search lives in the sidebar and the theme in Settings › Appearance
          (and Ctrl+K still searches from here): one place each, not two. */}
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
                “{title && title !== 'New Chat' ? title : 'New chat'}” and its messages are deleted permanently. Files it produced stay in the Library, and anything remembered from it stays in Memory.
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

      {onEndIncognito && (
        <Dialog open={confirmEnd} onOpenChange={(_, d) => setConfirmEnd(d.open)}>
          <DialogSurface>
            <DialogBody>
              <DialogTitle>End this incognito chat?</DialogTitle>
              <DialogContent className={styles.dialogText}>
                It was never saved, so its messages are gone for good once it ends.
              </DialogContent>
              <DialogActions>
                <Button appearance="secondary" onClick={() => setConfirmEnd(false)}>
                  Keep chatting
                </Button>
                <Button
                  appearance="primary"
                  onClick={() => {
                    setConfirmEnd(false);
                    onEndIncognito();
                  }}
                >
                  End chat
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
