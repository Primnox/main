import { useRef, useState } from 'react';
import {
  Button,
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
import { Dialog } from './Dialog';
import { PnxChevronDown20,
  PnxMore20, PnxDelete20, PnxDownload20, PnxEyeOff20, PnxPanelLeft20, PnxPanelRight20, PnxPrimnox20, PnxPrint20, PnxRename20, PnxShare20, PnxSearch20 } from '@primnox/ui';
import { IS_WEB } from '../lib/platform';
import { ChatName } from './chatNames';
import { NameDialog } from './NameDialog';
import { useOverflowTooltip } from './OverflowTooltip';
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
  // The page's heading for a screen reader: what's on screen is a menu button.
  srOnly: { position: 'absolute', width: '1px', height: '1px', margin: 0, overflow: 'hidden', clip: 'rect(0 0 0 0)', whiteSpace: 'nowrap' },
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
  said = false,
  contextOpen,
  onToggleContext,
  incognito = false,
  memoryOff = false,
  onEndIncognito,
  onRename,
  onAutoRename,
  chatId,
  onStartIncognito,
  onDelete,
  onExport,
  onShare,
  onFind,
  onPrint,
  railCollapsed = false,
  onExpandRail,
}: {
  title: string;
  home?: boolean;
  /** The chat's name is already on screen, large: the menu keeps its place without it. */
  said?: boolean;
  onOpenSearch: () => void;
  contextOpen: boolean;
  onToggleContext: () => void;
  incognito?: boolean;
  /** This chat was started with memory off (incognito says its own thing). */
  memoryOff?: boolean;
  onEndIncognito?: () => void;
  onRename?: (title: string) => Promise<unknown>;
  /** Its model names the chat now (chatNames.tsx). */
  onAutoRename?: () => void;
  chatId?: string | null;
  onStartIncognito?: () => void;
  onDelete?: () => void;
  /** Save the chat as a file. */
  onExport?: () => void;
  /** A link others can read this chat at (ShareChat.tsx). */
  onShare?: () => void;
  /** Find words in this chat. */
  onFind?: () => void;
  /** Print it, or save it as a PDF from the print window. */
  onPrint?: () => void;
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
          <Button appearance="subtle" icon={<PnxPanelLeft20 />} onClick={onExpandRail} aria-label="Show sidebar" />
        </Tooltip>
      )}

      {/* The open conversation's name, and what can be done to it. Not on
          Home: a "New Chat" title over an empty page was clutter. */}
      {!home && <h1 className={styles.srOnly}>{title && title !== 'New Chat' ? title : 'New chat'}</h1>}
      {!home && <Menu>
        <MenuTrigger disableButtonEnhancement>
          <Tooltip content={title && title !== 'New Chat' ? title : 'New chat'} positioning="below-start" {...titleTip.tooltipProps}>
            <Button appearance="subtle" icon={said ? <PnxMore20 /> : <PnxChevronDown20 />} iconPosition="after" className={styles.title} data-said={said || undefined}>
              <span ref={titleTip.ref} className={mergeClasses('pnx-bar-title', styles.titleText)} data-said={said || undefined}>
                <ChatName id={chatId} text={title && title !== 'New Chat' ? title : 'New chat'} />
              </span>
            </Button>
          </Tooltip>
        </MenuTrigger>
        <MenuPopover>
          <MenuList>
            {onRename && (
              <MenuItem icon={<PnxRename20 />} onClick={() => setRenaming(true)}>
                Rename
              </MenuItem>
            )}
            {onAutoRename && !incognito && (
              <MenuItem icon={<PnxPrimnox20 />} onClick={onAutoRename}>
                Auto rename
              </MenuItem>
            )}
            {onFind && (
              <MenuItem icon={<PnxSearch20 />} onClick={onFind}>
                Find in chat
              </MenuItem>
            )}
            {onShare && !incognito && (
              <MenuItem icon={<PnxShare20 />} onClick={onShare}>
                Share
              </MenuItem>
            )}
            {onExport && !incognito && (
              <MenuItem icon={<PnxDownload20 />} onClick={onExport}>
                Export chat
              </MenuItem>
            )}
            {onPrint && (
              <MenuItem icon={<PnxPrint20 />} onClick={onPrint}>
                Print or save as PDF
              </MenuItem>
            )}
            {incognito && onEndIncognito ? (
              <MenuItem icon={<PnxEyeOff20 />} onClick={() => setConfirmEnd(true)}>
                End incognito chat
              </MenuItem>
            ) : (
              onStartIncognito && (
                <MenuItem icon={<PnxEyeOff20 />} onClick={onStartIncognito}>
                  New incognito chat
                </MenuItem>
              )
            )}
            {onDelete && !incognito && (
              <>
                <MenuDivider />
                <MenuItem className="pnx-danger" icon={<PnxDelete20 />} onClick={() => setConfirmDelete(true)}>
                  Delete chat
                </MenuItem>
              </>
            )}
          </MenuList>
        </MenuPopover>
      </Menu>}

      {memoryOff && !incognito && (
        <Tooltip content="Nothing from this chat is saved to Memory or used in another chat, and saved memories aren't used in it." relationship="description">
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
            icon={<PnxPanelRight20 />}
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
                “{title && title !== 'New Chat' ? title : 'New chat'}” and its messages are deleted permanently, and so are the artifacts made in it. Other files stay in the Library{IS_WEB ? '.' : ', and anything remembered from it stays in Memory.'}
              </DialogContent>
              <DialogActions>
                <Button appearance="secondary" onClick={() => setConfirmDelete(false)}>
                  Cancel
                </Button>
                <Button
                  appearance="primary"
                  className="pnx-danger"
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
