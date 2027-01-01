import { createPortal } from 'react-dom';
import { Cover, wordCount } from '../desk/Cover';
import { HiddenNote, HiddenWords } from '../HiddenWords';
import { useFold } from '../useFold';
import { WorkLine, StepsDone } from '../WorkLine';
import { useDressed } from '../liquid/Painted';
import { ThinkStage, type Used } from '../liquid/ThinkStage';
import { TaskThread } from '../code/TaskThread';
import { stamp } from '../stamp';
import { COLOURS, colourOf } from '../desk/colours';
import { TileSkin } from '../liquid/Skin';
import { useCallback, createContext, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { FinishAnnouncer } from '../finishAnnounce';
import {
  Body1,
  Body1Strong,
  Button,
  Caption1,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Menu,
  MenuDivider,
  MenuItem,
  MenuItemCheckbox,
  MenuList,
  MenuPopover,
  Popover,
  PopoverSurface,
  PopoverTrigger,
  MenuTrigger,
  MessageBar,
  MessageBarBody,
  MessageBarActions,
  Subtitle2,
  Title3,
  ToggleButton,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { ago } from '../../lib/ago';
import { Dialog } from '../Dialog';
import { CODE_MOOD_LABEL, codeMoodFor, CodeReadLoader, ConversationSkeleton, PnxAdd16, PnxAdd20, PnxArchive16, PnxArrowDown, PnxBranch16, PnxCheckCircleFilled16, PnxChevronDown16, PnxChevronRight12, PnxChevronRight16, PnxCollapse16, PnxCopy16, PnxDelete16, PnxDismissCircleFilled16, PnxDocument16, PnxDocumentEdit16, PnxDocumentSearch16, PnxDownload16, PnxFolder16, PnxGlobe16, PnxHistory20, PnxMemory16, PnxMore16, PnxOpen16, PnxPeople16, PnxPin16, PnxPinOff16, PnxPrimnox16, PnxRefresh16, PnxRename16, PnxSearch16, PnxShield16, PnxTaskList16, PnxTerminal20, PnxUndo16, PnxWarning16, QuestionPrompt, QueuedLoader, RailListSkeleton, StepBlocked, StepDone, StepFailed, StepGlyph } from '@primnox/ui';
import { ArtifactCard } from '../ArtifactCard';
import { ArtifactPanel } from '../artifactScreen';
import { askToNotify, useNotifyFromList } from '../notifyAway';
import { kindIcon, kindLabel } from '../artifactMeta';
import { stripToolEcho } from '../code/echo';
import { api, type CodeEffort, type CodeMode, type CodeSessionRow } from '../../lib/crs';
import * as nativeBrowser from '../../lib/nativeBrowser';
import { IS_REMOTE } from '../../lib/platform';
import { codeError } from '../code/errors';
import { foldAllowed, foldExploration, isFinal, latestContext, gatherThinking, readingFacts, type CodeTurn, type Item, type PermissionItem, type SentFile, type ToolItem } from '../code/codeFold';
import { useCodeSession, useCodeSessions } from '../code/useCode';
import { FIX_CHECK_PROMPT, StrongerModel } from '../code/StrongerModel';
import {
  ChangesButton,
  ChangesDrawer,
  CopyCorner,
  DiffView,
  FolderMenu,
  sessionChanges,
  useGitStatus,
  type ChangesTab,
} from '../code/CodeParts';
import { commandLabel } from '../code/commandLabel';
import { BackgroundBar } from '../code/BackgroundBar';
import { escapeStopsReply } from '../code/escape';
import { takeMissedNotes, withRestored } from '../missedNotes';
import { typedCommand } from '../code/typedCommand';
import { useStatusLine } from '../code/useStatusLine';
import { StillToDo } from '../code/StillToDo';
import { changeSaid, diffCounts, pageOf, partOfAPage, turnChanges } from '../code/turnChanges';
import { nowDoing, runningKind, stepKind, toolPhrase, turnTasks } from '../code/nowDoing';
import { AskedLine } from '../AskedLine';
import { FilePreviewDialog, type PreviewTarget } from '../FilePreviewDialog';
import { SentFiles } from '../SentFiles';
import { COMMANDS, MODES, CodeComposer, EffortPicker, type ComposerHandle } from '../code/CodeComposer';
import { startIdeas } from '../code/startIdeas';
import { markdownFileName, sessionMarkdown } from '../code/sessionMarkdown';
import { AsideDialog, ContextDialog, GoalBar, useGoal } from '../code/Aside';
import { useTranscriptJumps } from '../transcriptJump';
import { FindBar } from '../findInTranscript';
import { AskAboutSelection } from '../AskAboutSelection';
import { keyHint, pressed } from '../shortcuts';
import { lastPrompt } from '../promptRecall';
import { usePersistedDraft } from '../data/draftStore';
import { StartScreen, type StartChoices } from '../code/StartScreen';
import { TerminalTabs } from '../code/XtermPane';
import {
  BrowserPane,
  useSessionBrowser,
  COMPACT_PROMPT,
  RewindDialog,
  ReviewDialog,
  StatusDialog,
  RulesDialog,
  isCompactTurn,
  localUrlsIn, browserCallsIn,
  summaryOf,
  useNotifyWhenDone,
} from '../code/SessionExtras';
import { CheckDialog } from '../code/CheckDialog';
import { BatchBoard, CodeSheet, SHEETS, type SheetName } from '../code/CodeSheets';
import { RaceDialog } from '../code/RaceDialog';
import { ProjectSetupDialog, parseLoop, useWaitingApproval, waitingText, type SetupTab } from '../code/ProjectSetup';
import {
  BranchMenu,
  FilePreview,
  QuickOpen,
  TaskIcon,
  TaskList,
  type Task,
  TasksPane,
  TerminalPane,
  checklistIn,
  latestTasks,
  tally,
  parseSteps,
  type TermEntry,
} from '../code/SessionPanes';
import { autoRename } from '../chatNames';
import { NameDialog } from '../NameDialog';
import { MarkdownMessage } from '../MarkdownMessage';
import { PlainTurn, SafetyNet } from '../SafetyNet';
import { SayContext } from '../ReplyCards';
import { cardsInWords } from '../cards';
import { cameBackWrong, pageDoing, stepSaid, workSaid } from '../code/plainWords';
import { MODEL_CHANGED, ModelPicker } from '../ModelPicker';
import { ENGINE_NAMES, EngineOptions, NOT_FOR_ENGINES } from '../code/EnginePicker';
import { useElementWidth } from '../useWidth';
import { riskOf } from '../code/risk';
import { ResizeHandle, usePaneWidth } from '../ResizeHandle';

/* The Code tab: Primnox working in a project folder, the way Claude Code
 * works inside the Claude app. A session is a conversation bound to a folder
 * (backend primnox2/coding); its turns read, search, edit and run there with
 * the code_* tools, and this screen draws each step in the order it happened.
 */

const SIDEBAR_INLINE_MIN = 760;

const useStyles = makeStyles({
  root: { flex: 1, minWidth: 0, minHeight: 0, display: 'flex', position: 'relative' },
  /* Floats over the transcript from the right, like the file preview. */
  artifactBeside: { display: 'contents' },
  artifactDock: { position: 'absolute', top: 0, right: 0, bottom: 0, zIndex: 30, display: 'flex', width: 'min(620px, 100%)', maxWidth: '100%' },
  side: {
    width: '264px',
    flexShrink: 0,
    display: 'flex',
    flexDirection: 'column',
    // Surface, edge and corners are .pnx-panel-card's (fluid-surfaces.css).
    minHeight: 0,
  },
  sideOverlay: { position: 'absolute', top: 0, bottom: 0, left: 0, zIndex: 20, boxShadow: tokens.shadow28 },
  sideHead: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    minHeight: '48px',
    padding: `0 ${tokens.spacingHorizontalS} 0 ${tokens.spacingHorizontalL}`,
  },
  railList: { display: 'flex', flexDirection: 'column', minHeight: 0, paddingTop: tokens.spacingVerticalS },
  sideList: { flex: 1, overflowY: 'auto', padding: `0 ${tokens.spacingHorizontalS} ${tokens.spacingVerticalM}` },
  sideEmpty: { padding: tokens.spacingHorizontalL, color: tokens.colorNeutralForeground3 },
  sideNote: { display: 'block', margin: `0 ${tokens.spacingHorizontalS} ${tokens.spacingVerticalS}`, padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalS}`, borderRadius: tokens.borderRadiusMedium, backgroundColor: tokens.colorNeutralBackground3, color: tokens.colorNeutralForeground2 },
  /* One line, as a chat has in Chat's list, and its words under the project's name. Two lines a session, a count and
     two icons a project, and words that began left of the name above them: that read as a mess (2026-12-28). */
  row: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'flex-start',
    justifyContent: 'center',
    width: '100%',
    minHeight: '32px',
    padding: `6px ${tokens.spacingHorizontalMNudge} 6px 28px`,
    fontSize: tokens.fontSizeBase300,
    border: 'none',
    borderRadius: tokens.borderRadiusLarge,
    background: 'transparent',
    color: tokens.colorNeutralForeground1,
    textAlign: 'left',
    cursor: 'pointer',
    transition: 'background-color 160ms var(--pnx-ease-out), box-shadow 160ms var(--pnx-ease-out)',
    ':hover': { backgroundColor: tokens.colorSubtleBackgroundHover },
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}`, outlineOffset: '-2px' },
  },
  rowWrap: {
    position: 'relative',
    ':hover .pnx-row-more': { opacity: 1 },
    ':focus-within .pnx-row-more': { opacity: 1 },
    // The menu's button takes the time's place.
    ':hover .pnx-row-when': { opacity: 0 },
    ':focus-within .pnx-row-when': { opacity: 0 },
  },
  rowWhen: { flexShrink: 0, maxWidth: '45%', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: tokens.colorNeutralForeground3 },
  rowWhenGone: { opacity: 0 },
  rowMore: {
    position: 'absolute',
    top: '50%',
    right: tokens.spacingHorizontalXS,
    transform: 'translateY(-50%)',
    opacity: 0,
    transition: `opacity ${tokens.durationFaster} ${tokens.curveEasyEase}`,
    ':focus-visible': { opacity: 1 },
  },
  rowMoreOpen: { opacity: 1 },
  /* An archived session's row: not a button, with Restore always in view beside it. */
  rowArchived: { paddingRight: '84px', cursor: 'default', color: tokens.colorNeutralForeground2, ':hover': { backgroundColor: 'transparent' } },
  restore: { position: 'absolute', top: '50%', right: tokens.spacingHorizontalXS, transform: 'translateY(-50%)' },
  rowTitleLine: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, width: '100%', minWidth: 0 },
  pin: { flexShrink: 0, color: tokens.colorNeutralForeground3 },
  /* The open session is lifted off the sidebar, as the open chat is. It had a lilac edge of its own,
     and Chat and Code looked like two apps. */
  rowActive: { backgroundColor: 'var(--pnx-desk-up)', ':hover': { backgroundColor: 'var(--pnx-desk-up)' } },
  rowTitle: { width: '100%', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  group: { marginBottom: tokens.spacingVerticalS },
  explored: {
    // Its padding hangs out, so its tick stands under the words' edge.
    width: 'calc(100% + 6px)',
    marginLeft: '-6px',
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalXS}`,
    border: 'none',
    borderRadius: tokens.borderRadiusMedium,
    background: 'none',
    color: tokens.colorNeutralForeground1,
    cursor: 'pointer',
    textAlign: 'left',
    ':hover': { backgroundColor: tokens.colorSubtleBackgroundHover },
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}`, outlineOffset: '-2px' },
  },
  /* What it says stands off from the steps round it; the steps keep together. */
  said: { marginTop: tokens.spacingVerticalXS, marginBottom: tokens.spacingVerticalXS, ':first-child': { marginTop: 0 } },
  exploredText: { color: tokens.colorNeutralForeground2, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', minWidth: 0 },
  exploredCount: { marginLeft: 'auto', color: tokens.colorNeutralForeground4, flexShrink: 0 },
  exploredBody: { paddingLeft: tokens.spacingHorizontalL, borderLeft: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`, marginLeft: '11px' },
  groupHead: {
    position: 'relative',
    display: 'flex',
    alignItems: 'center',
    ':hover .pnx-row-more': { opacity: 1 },
    ':focus-within .pnx-row-more': { opacity: 1 },
  },
  groupToggle: {
    flex: 1,
    minWidth: 0,
    display: 'flex',
    alignItems: 'center',
    gap: '6px',
    minHeight: '28px',
    padding: `0 36px 0 ${tokens.spacingHorizontalMNudge}`,
    border: 'none',
    borderRadius: tokens.borderRadiusLarge,
    background: 'none',
    fontSize: tokens.fontSizeBase300,
    color: tokens.colorNeutralForeground3,
    cursor: 'pointer',
    textAlign: 'left',
    ':hover': { color: tokens.colorNeutralForeground1, backgroundColor: tokens.colorSubtleBackgroundHover },
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}`, outlineOffset: '-2px' },
  },
  groupChevron: {
    flexShrink: 0,
    transition: 'transform 0.28s cubic-bezier(0.22, 1, 0.36, 1)',
    '@media (prefers-reduced-motion: reduce)': { transition: 'none' },
  },
  groupChevronOpen: { transform: 'rotate(90deg)' },
  groupName: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', minWidth: 0 },
  groupCount: { marginLeft: 'auto', color: tokens.colorNeutralForeground4 },
  groupAdd: {
    position: 'absolute',
    right: tokens.spacingHorizontalXS,
    opacity: 0,
    transition: `opacity ${tokens.durationFaster} ${tokens.curveEasyEase}`,
    ':focus-visible': { opacity: 1 },
  },
  rowMeta: { width: '100%', color: tokens.colorNeutralForeground3, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  rowActivity: { display: 'flex', alignItems: 'center', gap: '6px' },
  act_working: { color: tokens.colorBrandForeground1 },
  act_waiting: { color: tokens.colorPaletteMarigoldForeground1 },
  act_failed: { color: tokens.colorPaletteRedForeground1 },
  dot: { display: 'inline-block', width: '7px', height: '7px', borderRadius: '50%', backgroundColor: 'currentColor', flexShrink: 0 },

  main: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', minHeight: 0 },
  shell: { flex: 1, minWidth: 0, minHeight: 0, display: 'flex', position: 'relative' },
  /* In reach of its shortcut and of More, and not drawn: a drop with no words beside the model said nothing. */
  unseen: { width: 0, height: '24px', overflow: 'hidden', visibility: 'hidden' },
  emptyTip: { color: tokens.colorNeutralForeground3 },
  composerNote: { maxWidth: '800px', margin: `0 auto ${tokens.spacingVerticalS}` },
  note: {
    alignSelf: 'flex-end',
    maxWidth: '75%',
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'flex-end',
    gap: '2px',
  },
  noteText: {
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalM}`,
    borderRadius: '16px',
    border: `${tokens.strokeWidthThin} dashed ${tokens.colorNeutralStroke1}`,
    whiteSpace: 'pre-wrap',
    overflowWrap: 'anywhere',
  },
  planStep: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS },
  head: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    minHeight: '56px',
    padding: `0 ${tokens.spacingHorizontalL}`,
    flexShrink: 0,
  },
  /* The session's desk colour, so the bar says which thing this is (DESIGN.md, the desk). */
  headDot: { width: '10px', height: '10px', borderRadius: '50%', flexShrink: 0, marginLeft: tokens.spacingHorizontalXS },
  // The title keeps room for a few words; the folder path gives way first.
  headTitle: { minWidth: '120px', flexShrink: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', fontWeight: tokens.fontWeightBold, letterSpacing: '-0.01em' },
  headTitleNarrow: { minWidth: '64px' },
  // The tools keep their size and the title gives way: shrunk, the tools pushed More past a phone's edge.
  headTools: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXS, marginLeft: 'auto', minWidth: 0, flexShrink: 0 },
  chipText: { maxWidth: '180px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', direction: 'rtl', textAlign: 'left' },

  scroller: { flex: 1, overflowY: 'auto', minHeight: 0 },
  jumpDock: { position: 'relative', height: 0, zIndex: 1 },
  /* What Alt+↑/↓ did (transcriptJump.ts), floating above the composer. */
  jumpNote: {
    position: 'absolute',
    bottom: '56px',
    left: '50%',
    translate: '-50% 0',
    padding: '4px 12px',
    borderRadius: tokens.borderRadiusCircular,
    backgroundColor: tokens.colorNeutralBackground3,
    border: '1px solid color-mix(in srgb, var(--pnx-main, #8e95e1) 35%, transparent)',
    whiteSpace: 'nowrap',
    pointerEvents: 'none',
  },
  ctxRing: { flexShrink: 0, '& circle:last-child': { transition: 'stroke-dashoffset 0.6s cubic-bezier(0.22, 1, 0.36, 1)' },
    '@media (prefers-reduced-motion: reduce)': { '& circle:last-child': { transition: 'none' } } },
  ctxSurface: { maxWidth: '280px', display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS },
  ctxWarn: {
    color: tokens.colorPaletteMarigoldForeground1,
    '& .fui-Button__icon': { color: tokens.colorPaletteMarigoldForeground1 },
    ':hover': { color: tokens.colorPaletteMarigoldForeground1 },
    ':hover .fui-Button__icon': { color: tokens.colorPaletteMarigoldForeground1 },
  },
  jump: { position: 'absolute', left: 'calc(50% - 16px)', bottom: tokens.spacingVerticalM },
  column: {
    boxSizing: 'border-box',
    width: '100%',
    maxWidth: '840px',
    margin: '0 auto',
    padding: `${tokens.spacingVerticalXL} ${tokens.spacingHorizontalXL} ${tokens.spacingVerticalXXL}`,
    display: 'flex',
    flexDirection: 'column',
    gap: '28px',
  },
  columnNarrow: { padding: `${tokens.spacingVerticalL} ${tokens.spacingHorizontalM}` },
  turn: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM },
  youWrap: {
    width: '100%',
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'flex-start',
    gap: '2px',
    position: 'relative',
    ':hover .pnx-turn-actions': { opacity: 1 },
    ':focus-within .pnx-turn-actions': { opacity: 1 },
    // Where nothing hovers they are always there, so they have a line of their own.
    '@media (hover: none)': { '& .pnx-turn-actions': { position: 'static', opacity: 1 } },
  },
  /* Over the words' right end: with a line kept for them, unseen, every question stood 45px from its reply. */
  turnActions: { position: 'absolute', right: 0, bottom: 0, zIndex: 1, display: 'flex', gap: '2px', borderRadius: tokens.borderRadiusLarge, backgroundColor: 'var(--colorNeutralBackground3)', opacity: 0, transition: `opacity ${tokens.durationFaster} ${tokens.curveEasyEase}` },
  stepHead: { display: 'flex', alignItems: 'center', minWidth: 0, ':hover .pnx-step-open': { opacity: 1 } },
  stepGrow: { flex: 1 },
  stepOpen: { opacity: 0, flexShrink: 0, ':focus-visible': { opacity: 1 } },
  youCmd: { fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase200, color: tokens.colorBrandForeground1, marginRight: tokens.spacingHorizontalS },
  youDetail: { fontSize: tokens.fontSizeBase300 },
  youMore: { padding: 0, minWidth: 0, height: 'auto', marginLeft: tokens.spacingHorizontalS, color: tokens.colorNeutralForeground3, fontWeight: tokens.fontWeightRegular },
  youFull: { display: 'block', marginTop: tokens.spacingVerticalXS, color: tokens.colorNeutralForeground3 },
  you: {
    alignSelf: 'flex-end',
    maxWidth: '100%',
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`,
    borderRadius: '16px',
    backgroundColor: tokens.colorNeutralBackground1,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    whiteSpace: 'pre-wrap',
    overflowWrap: 'anywhere',
  },
  steps: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM },
  /* The steps, once the line about them is opened. */
  stepList: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS, padding: `${tokens.spacingVerticalS} 0 ${tokens.spacingVerticalXS} ${tokens.spacingHorizontalM}`, marginLeft: '3px', borderLeft: `2px solid ${tokens.colorNeutralStroke2}`,
    // What it said on the way is an aside here, and not the answer.
    '& p, & li': { fontSize: tokens.fontSizeBase300, lineHeight: tokens.lineHeightBase300, color: tokens.colorNeutralForeground2 } },

  step: { display: 'flex', flexDirection: 'column', minWidth: 0 },
  stepRow: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    minWidth: 0,
    padding: `${tokens.spacingVerticalXXS} ${tokens.spacingHorizontalXS}`,
    marginLeft: '-6px', // a minus before a token is no length to CSS, and was dropped
    border: 'none',
    borderRadius: tokens.borderRadiusMedium,
    background: 'transparent',
    color: tokens.colorNeutralForeground1,
    textAlign: 'left',
    fontSize: tokens.fontSizeBase300,
  },
  stepButton: { cursor: 'pointer', ':hover': { backgroundColor: tokens.colorSubtleBackgroundHover } },
  stepIcon: { display: 'inline-flex', flexShrink: 0, color: tokens.colorNeutralForeground3 },
  ok: { color: tokens.colorPaletteGreenForeground1 },
  bad: { color: tokens.colorPaletteRedForeground1 },
  verb: { fontWeight: tokens.fontWeightSemibold, flexShrink: 0 },
  stepSaid: { minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  target: {
    minWidth: 0,
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    color: tokens.colorNeutralForeground2,
  },
  summary: {
    marginLeft: 'auto',
    flexShrink: 0,
    paddingLeft: tokens.spacingHorizontalM,
    color: tokens.colorNeutralForeground3,
    fontSize: tokens.fontSizeBase200,
    whiteSpace: 'nowrap',
  },
  /* The changes card at the end of a request (ChangesCard). */
  changed: {
    display: 'flex',
    flexDirection: 'column',
    marginTop: tokens.spacingVerticalS,
    border: `1px solid ${tokens.colorNeutralStroke2}`,
    borderRadius: '12px',
    backgroundColor: tokens.colorNeutralBackground2,
    overflow: 'hidden',
  },
  // Beside an open page there is no room for the count and three buttons: they go under it, whole.
  changedHead: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '4px 8px', padding: '6px 6px 6px 12px', minHeight: '36px' },
  changedTitle: { flex: '1 0 auto', whiteSpace: 'nowrap', display: 'flex', alignItems: 'baseline', gap: '8px', fontSize: tokens.fontSizeBase300 },
  changedList: { display: 'flex', flexDirection: 'column', borderTop: `1px solid ${tokens.colorNeutralStroke2}`, padding: '4px' },
  changedFile: {
    display: 'flex',
    alignItems: 'center',
    gap: '8px',
    padding: '4px 8px',
    borderRadius: '8px',
    background: 'none',
    border: 'none',
    color: tokens.colorNeutralForeground2,
    font: 'inherit',
    textAlign: 'left',
    cursor: 'pointer',
    transitionProperty: 'background-color, color',
    transitionDuration: '120ms',
    ':hover': { backgroundColor: tokens.colorNeutralBackground2Hover, color: tokens.colorNeutralForeground1 },
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}`, outlineOffset: '-2px' },
  },
  changedWords: { color: tokens.colorNeutralForeground3, fontSize: tokens.fontSizeBase200, whiteSpace: 'nowrap' },
  changedPath: { flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase200 },
  changedDir: { color: tokens.colorNeutralForeground3 },
  changedMore: { padding: '2px 8px 4px', color: tokens.colorNeutralForeground3 },
  changedOffer: {
    display: 'flex',
    alignItems: 'center',
    gap: '8px',
    flexWrap: 'wrap',
    padding: '6px 6px 6px 12px',
    borderTop: `1px solid ${tokens.colorNeutralStroke2}`,
    color: tokens.colorNeutralForeground2,
  },
  changedOfferText: { flex: 1, minWidth: '200px' },
  // Yes and Not now stay side by side when the row wraps; on a phone "Not now" fell to a line of its own.
  changedOfferActions: { display: 'flex', gap: '4px', marginLeft: 'auto' },
  chevron: { display: 'inline-flex', flexShrink: 0, color: tokens.colorNeutralForeground3 },
  stepBody: { marginTop: tokens.spacingVerticalXS, marginLeft: '24px' },

  pre: {
    margin: 0,
    maxHeight: '320px',
    overflow: 'auto',
    padding: `${tokens.spacingVerticalS} 0`,
    borderRadius: tokens.borderRadiusMedium,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground1,
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    lineHeight: tokens.lineHeightBase300,
  },
  outputLine: { whiteSpace: 'pre', padding: `0 ${tokens.spacingHorizontalM}`, color: tokens.colorNeutralForeground2 },

  cardDanger: { border: `${tokens.strokeWidthThin} solid ${tokens.colorPaletteRedBorder2}` },
  riskLine: { display: 'flex', alignItems: 'center', gap: '6px' },
  warnText: { color: tokens.colorPaletteMarigoldForeground1 },
  card: {
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalS,
    padding: tokens.spacingHorizontalM,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorBrandStroke1}`,
    backgroundColor: tokens.colorNeutralBackground1,
    boxShadow: tokens.shadow4,
    overflowWrap: 'anywhere',
  },
  cardHead: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, color: tokens.colorNeutralForeground1 },
  cardActions: { display: 'flex', gap: tokens.spacingHorizontalS, flexWrap: 'wrap' },
  resolved: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXS, color: tokens.colorNeutralForeground3 },
  notice: { display: 'flex', alignItems: 'flex-start', gap: tokens.spacingHorizontalXS, color: tokens.colorPaletteDarkOrangeForeground1 },
  files: { display: 'flex', gap: tokens.spacingHorizontalS, flexWrap: 'wrap' },
  // SentFiles sits close under a chat's bubble; here it follows a heading or a line of text.
  youSent: { maxWidth: '100%', paddingTop: `calc(${tokens.spacingVerticalM} + ${tokens.spacingVerticalS})` },
  live: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS, minWidth: 0 },
  liveGlyph: { width: '18px', height: '18px' },
  liveTasks: { paddingLeft: '30px', minHeight: 0, overflow: 'hidden' },
  liveHint: { paddingLeft: '30px', color: tokens.colorNeutralForeground4 },
  thinking: { color: tokens.colorNeutralForeground3, fontStyle: 'italic', whiteSpace: 'pre-wrap' },
  request: { width: '100%', boxSizing: 'border-box', display: 'flex', flexDirection: 'column', alignItems: 'flex-start' },
  requestBody: { width: '100%', minWidth: 0 },
  requestFolded: {
    maxHeight: '240px', // REQUEST_FOLD_PX: makeStyles runs before that is declared
    overflow: 'hidden',
    maskImage: 'linear-gradient(to bottom, #000 60%, transparent)',
    WebkitMaskImage: 'linear-gradient(to bottom, #000 60%, transparent)',
  },
  requestMore: { padding: 0, minWidth: 0, marginTop: tokens.spacingVerticalXS, color: tokens.colorBrandForeground1, fontWeight: tokens.fontWeightSemibold },

  composerWrap: { flexShrink: 0, padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalXL} ${tokens.spacingVerticalL}` },
  hint: { display: 'block', textAlign: 'center', marginTop: tokens.spacingVerticalXS, color: tokens.colorNeutralForeground3 },

  center: {
    flex: 1,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    padding: tokens.spacingHorizontalXL,
    overflowY: 'auto',
  },
  empty: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM, paddingTop: '12vh' },
  emptyLead: { color: tokens.colorNeutralForeground2 },
  ideas: { display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 300px), 1fr))', gap: tokens.spacingHorizontalS },
  idea: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'flex-start',
    gap: '2px',
    minHeight: '64px',
    textAlign: 'left',
    font: 'inherit',
    color: tokens.colorNeutralForeground1,
    cursor: 'pointer',
    padding: `${tokens.spacingVerticalL} ${tokens.spacingHorizontalL}`,
    // A tile of the desk, as on Home, and not an outline.
    borderRadius: '16px',
    border: 'none',
    backgroundColor: 'var(--pnx-desk)',
    transition: 'transform 0.32s cubic-bezier(0.22, 1, 0.36, 1), background-color 0.18s ease',
    ':hover': { transform: 'translateY(-2px)', backgroundColor: 'var(--pnx-desk-up)' },
    ':focus-visible': { outline: `2px solid ${tokens.colorBrandStroke1}`, outlineOffset: '2px' },
    '@media (prefers-reduced-motion: reduce)': { transition: 'none', ':hover': { transform: 'none' } },
  },
  ideaWhy: { color: tokens.colorNeutralForeground3 },
  /* Something new to look at in the browser: a breathing drop on the button. */
  freshDot: {
    position: 'relative',
    '::after': {
      content: '""',
      position: 'absolute',
      top: '3px',
      right: '3px',
      width: '7px',
      height: '7px',
      borderRadius: '50%',
      backgroundColor: 'var(--pnx-main, #8e95e1)',
      boxShadow: '0 0 0 2px var(--colorNeutralBackground1)',
      animationName: { '0%, 100%': { transform: 'scale(1)', opacity: 1 }, '50%': { transform: 'scale(1.35)', opacity: 0.7 } },
      animationDuration: '1.8s',
      animationIterationCount: 'infinite',
      '@media (prefers-reduced-motion: reduce)': { animationName: 'none' },
    },
  },
  ideaGhost: {
    minHeight: '64px',
    borderRadius: '16px',
    border: `${tokens.strokeWidthThin} dashed ${tokens.colorNeutralStroke3}`,
    opacity: 0.5,
  },
});

const baseName = (folder: string) => folder.replace(/[\\/]+$/, '').split(/[\\/]/).pop() || folder;

/** For a list, where the column says what it is: "3m", "now". */
const shortAgo = (at: number) => ago(at).replace(/ ago$/, '').replace('just now', 'now');
const ACTIVITY_LABEL = { working: 'Working', waiting: 'Needs your approval', failed: 'Stopped with an error' } as const;

function useTick(active: boolean) {
  const [, setN] = useState(0);
  useEffect(() => {
    if (!active) return undefined;
    const t = window.setInterval(() => setN((n) => n + 1), 1000);
    return () => window.clearInterval(t);
  }, [active]);
}

/* `railSlot`: where the sidebar wants the session list. Given (even as null,
 * while no sidebar is on screen) the list is drawn there and Code has no
 * panel of its own; left out, CodeView stands alone with its own panel. */
export function CodeView({
  onManageModels,
  railSlot,
  newSessionTick,
  openSession,
  onShowSessions,
  onSessionOpen,
}: {
  onManageModels?: () => void;
  railSlot?: HTMLElement | null;
  /** Bumped by the sidebar's "New session": opens the start screen. */
  newSessionTick?: number;
  /** A session picked on Home's desk; `n` makes picking the same one again open it again. */
  openSession?: { id: string; n: number } | null;
  /** Only while the sidebar is not showing the list: opens it. */
  onShowSessions?: () => void;
  /** A session was picked (the sidebar over a narrow window closes). */
  onSessionOpen?: () => void;
}) {
  const inRail = railSlot !== undefined;
  const styles = useStyles();
  const sidePane = usePaneWidth('code.sessions', 264, 200, 420);
  const list = useCodeSessions();
  const [activeId, setActiveId] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [sideOpen, setSideOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const width = useElementWidth(rootRef);
  const narrow = width > 0 && width < SIDEBAR_INLINE_MIN;

  /* Open the most recent session once the list arrives; with none, the start
     screen is the screen. */
  const opened = useRef(false);
  useEffect(() => {
    if (!list.loaded || opened.current) return;
    opened.current = true;
    if (list.sessions[0]) setActiveId(list.sessions[0].id);
    else setStarting(true);
  }, [list.loaded, list.sessions]);

  const active = list.sessions.find((s) => s.id === activeId) ?? null;
  useNotifyFromList(list.sessions, activeId);
  const showStart = starting || (!active && list.loaded);
  const [renaming, setRenaming] = useState<CodeSessionRow | null>(null);
  const [deleting, setDeleting] = useState<CodeSessionRow | null>(null);
  const [menuFor, setMenuFor] = useState<string | null>(null);
  /* What a list action did or why it failed. Pinning, archiving, deleting and
     starting a session here swallowed their errors (`.catch(() => undefined)`):
     a failure looked like a button that did nothing. */
  const [sideNote, setSideNote] = useState<string | null>(null);
  useEffect(() => {
    if (!sideNote) return;
    const t = window.setTimeout(() => setSideNote(null), 6000);
    return () => window.clearTimeout(t);
  }, [sideNote]);
  const failed = (what: string) => (e: unknown) => setSideNote(`${what} ${codeError(e)}`);
  const [archivedOpen, setArchivedOpen] = useState(false);
  const [archived, setArchived] = useState<CodeSessionRow[] | null>(null);
  const showArchived = (open: boolean) => {
    setArchivedOpen(open);
    if (!open) return;
    setArchived(null);
    api.archivedCodeSessions().then((d) => setArchived(d.sessions), (e) => {
      setArchived([]);
      failed('Could not read the archived sessions.')(e);
    });
  };
  const restore = (s: CodeSessionRow) =>
    api
      .updateConversation(s.id, { archived: false })
      .then(async () => {
        setArchived((rows) => rows?.filter((r) => r.id !== s.id) ?? null);
        await list.refresh();
        open(s.id);
      })
      .catch(failed('Could not bring that session back.'));
  /* Pinned sessions first, newest pin on top; the rest as the backend sends them, most recently worked on first.
     Finding one is Search's (GlobalSearch): a box of its own here stood under that one, and people asked why there were two. */
  const shown = useMemo(() => [...list.sessions].sort((a, b) => (b.pinned_at ?? 0) - (a.pinned_at ?? 0)), [list.sessions]);
  const titleOf = (s: CodeSessionRow) => (s.turn_count ? s.title : 'New session');
  /* By project, as the rows' folder names said over and over: pinned first,
     then each folder, the one worked in most recently on top. */
  const groups = useMemo(() => {
    const out: { key: string; folder: string | null; rows: CodeSessionRow[] }[] = [];
    const pinned = shown.filter((s) => s.pinned_at);
    if (pinned.length) out.push({ key: 'pinned', folder: null, rows: pinned });
    const byFolder = new Map<string, CodeSessionRow[]>();
    for (const s of shown) {
      if (s.pinned_at) continue;
      const home = projectOf(s.folder);
      byFolder.set(home, [...(byFolder.get(home) ?? []), s]);
    }
    for (const [folder, rows] of byFolder) out.push({ key: folder, folder, rows });
    return out;
  }, [shown]);
  const [folded, setFolded] = useState<Set<string>>(new Set());
  const toggleFold = (key: string) =>
    setFolded((f) => {
      const n = new Set(f);
      if (n.has(key)) n.delete(key);
      else n.add(key);
      return n;
    });

  const lastTick = useRef(newSessionTick);
  useEffect(() => {
    if (newSessionTick === lastTick.current) return;
    lastTick.current = newSessionTick;
    setStarting(true);
    setSideOpen(false);
  }, [newSessionTick]);

  const openedFor = useRef(0);
  useEffect(() => {
    if (!openSession || openSession.n === openedFor.current) return;
    openedFor.current = openSession.n;
    setActiveId(openSession.id);
    setStarting(false);
  }, [openSession]);

  const open = (id: string) => {
    setActiveId(id);
    setStarting(false);
    setSideOpen(false);
    onSessionOpen?.();
    // The session being left may be mid-request: read its state now, so its
    // row says so and the list keeps checking until it settles.
    void list.refresh();
  };

  const startIn = async (o: StartChoices) => {
    const row = await list.create(o.folder, {
      mode: o.mode,
      worktree: o.worktree,
      worktreeName: o.text.split(/\s+/).slice(0, 4).join('-'),
      branch: o.branch ?? undefined,
      engine: o.engine,
      model: o.model,
      thinking: o.thinking,
    });
    // Chosen before the first message, as the model is; a new session starts on "auto".
    if (o.effort && o.effort !== 'auto') await api.setCodeEffort(row.id, o.effort).catch(failed('The session started, but its effort could not be set.'));
    if (o.text || o.assetIds.length) await api.send(row.id, o.text || 'Here are some files.', o.assetIds);
    open(row.id);
  };

  const sessionList = (
    <>
      <div className={`pnx-stagger ${inRail ? styles.railList : styles.sideList}`}>
        {sideNote && (
          <Caption1 role="status" className={styles.sideNote}>
            {sideNote}
          </Caption1>
        )}
        {list.error && <Caption1 className={styles.sideEmpty}>{list.error}</Caption1>}
        {/* The rail's own rows, so the list lands where its shape was. */}
        {!list.loaded && !list.error && <RailListSkeleton label="Loading sessions…" rows={5} groups={2} />}
        {list.loaded && !list.sessions.length && !list.error && (
          <Caption1 className={styles.sideEmpty}>Sessions you start appear here.</Caption1>
        )}
        {groups.map((g) => {
          const isFolded = folded.has(g.key);
          const live = g.rows.some((s) => s.activity === 'working' || s.activity === 'waiting');
          return (
            <div key={g.key} className={styles.group} role="group" aria-label={g.folder ? baseName(g.folder) : 'Pinned'}>
              <div className={styles.groupHead}>
                <button
                  type="button"
                  className={styles.groupToggle}
                  aria-expanded={!isFolded}
                  title={g.folder ?? undefined}
                  onClick={() => toggleFold(g.key)}
                >
                  <PnxChevronRight12 className={mergeClasses(styles.groupChevron, !isFolded && styles.groupChevronOpen)} />
                  <span className={styles.groupName}>{g.folder ? baseName(g.folder) : 'Pinned'}</span>
                  {isFolded && live ? <span role="img" className={mergeClasses('pnx-live-dot', styles.act_working)} aria-label="A session here is working" /> : null}
                  {/* Said only of what isn't shown. */}
                  {isFolded && <Caption1 className={styles.groupCount}>{g.rows.length}</Caption1>}
                </button>
                {g.folder && (
                  <Tooltip content={`New session in ${baseName(g.folder)}`} relationship="label">
                    <Button
                      appearance="subtle"
                      size="small"
                      className={mergeClasses('pnx-row-more', styles.groupAdd)}
                      icon={<PnxAdd16 />}
                      onClick={() => void list.create(g.folder!, {}).then((row) => open(row.id)).catch(failed('Could not start a session there.'))}
                    />
                  </Tooltip>
                )}
              </div>
              {!isFolded && (
                <div className="pnx-flow">
        {g.rows.map((s) => (
          <div key={s.id} className={styles.rowWrap}>
            <button
              type="button"
              className={mergeClasses(styles.row, s.id === activeId && !showStart && styles.rowActive)}
              aria-current={s.id === activeId && !showStart ? 'true' : undefined}
              title={[titleOf(s), s.engine && s.engine !== 'primnox' ? ENGINE_NAMES[s.engine] : '', baseName(s.folder), ago(s.updated_at)].filter(Boolean).join(' · ')}
              onClick={() => open(s.id)}
            >
              <span className={styles.rowTitleLine}>
                <span className={styles.rowTitle}>{titleOf(s)}</span>
                {s.mode === 'plan' && <PnxTaskList16 className={styles.pin} aria-label="Plan mode" />}
                {/* A pinned one stands apart from its project, so it says which that is. */}
                <Caption1 className={mergeClasses('pnx-row-when', styles.rowWhen, menuFor === s.id && styles.rowWhenGone)}>
                  {s.pinned_at ? baseName(s.folder) : shortAgo(s.updated_at)}
                </Caption1>
              </span>
              {/* A second line only for one that has something to say. */}
              {s.activity && !(s.id === activeId && !showStart) && (
                <Caption1 className={mergeClasses(styles.rowMeta, styles.rowActivity, styles[`act_${s.activity}`])}>
                  <span className={s.activity === 'failed' ? styles.dot : 'pnx-live-dot'} aria-hidden />
                  {ACTIVITY_LABEL[s.activity]}
                </Caption1>
              )}
            </button>
            <Menu open={menuFor === s.id} onOpenChange={(_, d) => setMenuFor(d.open ? s.id : null)}>
              <MenuTrigger disableButtonEnhancement>
                <Button
                  className={mergeClasses('pnx-row-more', styles.rowMore, menuFor === s.id && styles.rowMoreOpen)}
                  appearance="subtle"
                  size="small"
                  icon={<PnxMore16 />}
                  aria-label={`More for ${titleOf(s)}`}
                />
              </MenuTrigger>
              <MenuPopover>
                <MenuList>
                  <MenuItem icon={<PnxRename16 />} onClick={() => setRenaming(s)}>
                    Rename
                  </MenuItem>
                  <MenuItem icon={<PnxPrimnox16 />} onClick={() => void autoRename(s.id, list.refresh)}>
                    Auto rename
                  </MenuItem>
                  <MenuItem
                    icon={s.pinned_at ? <PnxPinOff16 /> : <PnxPin16 />}
                    onClick={() => void list.update(s.id, { pinned: !s.pinned_at }).catch(failed(s.pinned_at ? 'Could not unpin that session.' : 'Could not pin that session.'))}
                  >
                    {s.pinned_at ? 'Unpin' : 'Pin'}
                  </MenuItem>
                  <MenuItem
                    icon={<PnxAdd20 style={{ width: 16, height: 16 }} />}
                    onClick={() => void list.create(s.folder, { mode: s.mode }).then((row) => open(row.id)).catch(failed('Could not start a session there.'))}
                  >
                    New session in this folder
                  </MenuItem>
                  {/* An archived session comes back from Archived, at the end of this list. */}
                  <MenuItem
                    icon={<PnxArchive16 />}
                    onClick={() => {
                      /* Archiving the open session moves to the next one
                         rather than leaving an empty screen. */
                      if (s.id === activeId) {
                        const next = shown.find((o) => o.id !== s.id);
                        setActiveId(next?.id ?? null);
                        setStarting(!next);
                      }
                      list
                        .update(s.id, { archived: true })
                        .then(() => {
                          setSideNote(`Archived “${titleOf(s)}”. Archived, at the end of this list, brings it back.`);
                          if (archivedOpen) showArchived(true);
                        })
                        .catch(failed('Could not archive that session.'));
                    }}
                  >
                    Archive
                  </MenuItem>
                  <MenuDivider />
                  <MenuItem icon={<PnxDelete16 />} onClick={() => setDeleting(s)}>
                    Delete…
                  </MenuItem>
                </MenuList>
              </MenuPopover>
            </Menu>
          </div>
        ))}
                </div>
              )}
            </div>
          );
        })}
        {list.loaded && (
          <div className={styles.group} role="group" aria-label="Archived sessions">
            <div className={styles.groupHead}>
              <button type="button" className={styles.groupToggle} aria-expanded={archivedOpen} onClick={() => showArchived(!archivedOpen)}>
                <PnxChevronRight12 className={mergeClasses(styles.groupChevron, archivedOpen && styles.groupChevronOpen)} />
                <span className={styles.groupName}>Archived</span>
              </button>
            </div>
            {archivedOpen &&
              (archived === null ? (
                <Caption1 className={styles.sideEmpty}>Reading…</Caption1>
              ) : !archived.length ? (
                <Caption1 className={styles.sideEmpty}>Nothing archived. Archive a session from its menu to move it here.</Caption1>
              ) : (
                archived.map((s) => (
                  <div key={s.id} className={styles.rowWrap}>
                    <div className={mergeClasses(styles.row, styles.rowArchived)}>
                      <span className={styles.rowTitleLine}>
                        <span className={styles.rowTitle}>{titleOf(s)}</span>
                      </span>
                      <Caption1 className={styles.rowMeta}>
                        {baseName(s.folder)} · {ago(s.updated_at)}
                      </Caption1>
                    </div>
                    <Button size="small" appearance="subtle" className={styles.restore} onClick={() => void restore(s)} aria-label={`Restore ${titleOf(s)}`}>
                      Restore
                    </Button>
                  </div>
                ))
              ))}
          </div>
        )}
      </div>
    </>
  );
  const sidebar = (
    <aside
      className={mergeClasses('pnx-panel-card', styles.side, narrow && styles.sideOverlay)}
      style={narrow ? undefined : { width: sidePane.width, position: 'relative' }}
      aria-label="Code sessions"
    >
      {!narrow && <ResizeHandle pane={sidePane} edge="right" label="Resize sessions list" />}
      <div className={styles.sideHead}>
        <Subtitle2>Code</Subtitle2>
        <Tooltip content="New session" relationship="label">
          <Button
            appearance="subtle"
            className="pnx-ripple"
            icon={<PnxAdd20 />}
            onClick={() => {
              setStarting(true);
              setSideOpen(false);
            }}
          />
        </Tooltip>
      </div>
      {sessionList}
    </aside>
  );

  return (
    <div className={styles.root} ref={rootRef}>
      <NameDialog
        open={!!renaming}
        title="Rename session"
        label="Name"
        initial={renaming ? titleOf(renaming) : ''}
        onSubmit={(title) => (renaming ? list.update(renaming.id, { title }) : Promise.resolve())}
        onClose={() => setRenaming(null)}
      />
      <Dialog open={!!deleting} onOpenChange={(_, d) => !d.open && setDeleting(null)}>
        <DialogSurface style={{ maxWidth: 440 }}>
          <DialogBody>
            <DialogTitle>Delete this session?</DialogTitle>
            <DialogContent>
              “{deleting ? titleOf(deleting) : ''}” and its history are deleted permanently. Files it changed in the project stay as they are.
            </DialogContent>
            <DialogActions>
              <Button appearance="secondary" onClick={() => setDeleting(null)}>
                Cancel
              </Button>
              <Button
                appearance="primary"
                onClick={() => {
                  const s = deleting;
                  setDeleting(null);
                  if (!s) return;
                  if (s.id === activeId) {
                    const next = shown.find((o) => o.id !== s.id);
                    setActiveId(next?.id ?? null);
                    setStarting(!next);
                  }
                  list.remove(s.id).catch(failed('Could not delete that session.'));
                }}
              >
                Delete
              </Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
      {inRail ? railSlot && createPortal(sessionList, railSlot) : (!narrow || sideOpen) && sidebar}
      <section className={styles.main}>
        {showStart ? (
          <StartScreen
            projects={list.projects}
            loaded={list.loaded}
            narrow={narrow}
            showSessions={inRail ? !!onShowSessions : narrow}
            onShowSessions={onShowSessions && inRail ? onShowSessions : () => setSideOpen((v) => !v)}
            onStart={startIn}
            onManageModels={onManageModels}
          />
        ) : active ? (
          <Session
            key={active.id}
            session={active}
            narrow={narrow}
            showSessions={inRail ? !!onShowSessions : narrow}
            onShowSessions={onShowSessions && inRail ? onShowSessions : () => setSideOpen((v) => !v)}
            onSettled={list.refresh}
            onManageModels={onManageModels}
            vscode={list.editors.vscode}
            onNewSession={(folder, text) =>
              void list
                // By who worked here too: "Summarise into a fresh session" had gone on with another model.
                .create(folder, { mode: active.mode, engine: active.engine })
                .then(async (row) => {
                  if (text) await api.send(row.id, text);
                  open(row.id);
                })
                .catch(failed('Could not start the new session.'))
            }
            onOpenSession={(id) => void list.refresh().then(() => open(id))}
          />
        ) : (
          // The last session opens here once the list is in.
          <ConversationSkeleton label="Opening your last session…" />
        )}
      </section>
    </div>
  );
}

const fmtTokens = (n: number) => (n >= 1_000_000 ? `${(n / 1_000_000).toFixed(1)}M` : n >= 1000 ? `${(n / 1000).toFixed(1)}k` : String(n));

/* Below this the Tasks, Browser and similar panes lie over the session. At 1040
   a 1280px window with the session list open (1016px left) laid Tasks over the
   composer's send button; 900 leaves the transcript 600px beside a pane. */
const PANE_INLINE_MIN = 900;
/** Below this the bar and the box show their icons without the words. */
const BOX_FULL_MIN = 560;

/* The open session's folder, for the approval card's "in <folder>". */
const FolderContext = createContext('');

/* Each session keeps its own unsent text and the place scrolled up to, while
   you look at another — as chats do. The session view is remounted per
   session, so these live outside it. Only for this run of the app. */
const sessionDrafts = new Map<string, string>();
const sessionReadingAt = new Map<string, number>();

function Session({
  session,
  narrow,
  showSessions,
  onShowSessions,
  onSettled,
  onManageModels,
  vscode,
  onNewSession,
  onOpenSession,
}: {
  session: CodeSessionRow;
  narrow: boolean;
  showSessions: boolean;
  onShowSessions: () => void;
  onSettled: () => void;
  onManageModels?: () => void;
  vscode: boolean;
  onNewSession: (folder: string, text?: string) => void;
  onOpenSession: (id: string) => void;
}) {
  const styles = useStyles();
  const code = useCodeSession(session.id, onSettled);
  const { turns } = code.state;
  const engine = session.engine ?? 'primnox';
  const worker = ENGINE_NAMES[engine];
  const running = turns.find((t) => !isFinal(t.status));
  const [draft, setDraftState] = useState(() => sessionDrafts.get(session.id) ?? '');
  const setDraft = (text: string) => {
    if (text) sessionDrafts.set(session.id, text);
    else sessionDrafts.delete(session.id);
    setDraftState(text);
  };
  /* Kept across restarts as well (data/draftStore.ts). */
  usePersistedDraft(session.id, false, draft, setDraft);
  const statusLine = useStatusLine(session.id, turns.filter((t) => isFinal(t.status)).length);
  /* A message typed while a request ran that it never read (missedNotes.ts): sent on after a
     request that finished by itself, handed back to the box after one that was stopped. */
  const missedHandled = useRef(new Set<string>());
  const missedSeenRunning = useRef(new Set<string>());
  const draftNow = useRef(draft);
  draftNow.current = draft;
  useEffect(() => {
    const { send: out, restore } = takeMissedNotes(turns, missedSeenRunning.current, missedHandled.current);
    if (restore.length) setDraft(withRestored(draftNow.current, restore));
    for (const text of out) code.send(text).catch(() => undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [turns]);
  const scroller = useRef<HTMLDivElement>(null);
  const jumped = useTranscriptJumps(scroller);
  const stick = useRef(!sessionReadingAt.has(session.id));
  /* Scrolled up to read, the view stays put; this brings you back. */
  const [awayFromEnd, setAwayFromEnd] = useState(false);
  const composer = useRef<ComposerHandle | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const shellRef = useRef<HTMLDivElement>(null);
  const shellWidth = useElementWidth(shellRef);
  const paneOverlay = shellWidth > 0 && shellWidth < PANE_INLINE_MIN;
  /* The room the session has itself, beside whatever panel is open. The bar and the box went by the
     window: at the app's own size (1280) with the browser open there were 424px, six buttons lay under
     the browser, out of reach, and Send had dropped to a second row. */
  const mainRef = useRef<HTMLDivElement>(null);
  const mainWidth = useElementWidth(mainRef);
  const cramped = narrow || mainWidth < BOX_FULL_MIN;

  /* The session's mode is its own (coding/sessions.py), changed here at once
     and stored; a failed store puts the old one back. */
  const [mode, setModeState] = useState<CodeMode>(session.mode ?? 'ask');
  useEffect(() => setModeState(session.mode ?? 'ask'), [session.mode]);
  const setMode = (m: CodeMode) => {
    const before = mode;
    setModeState(m);
    api
      .setCodeMode(session.id, m)
      .then(onSettled)
      .catch((e) => {
        setModeState(before);
        setActionError(codeError(e));
      });
  };

  /* Effort the same way (tracker 9.16): at once, stored, put back on failure. */
  const [effort, setEffortState] = useState<CodeEffort>(session.effort ?? 'auto');
  useEffect(() => setEffortState(session.effort ?? 'auto'), [session.effort]);
  const setEffort = (e: CodeEffort) => {
    const before = effort;
    setEffortState(e);
    api
      .setCodeEffort(session.id, e)
      .then(onSettled)
      .catch((err) => {
        setEffortState(before);
        setActionError(codeError(err));
      });
  };

  /* Git is read again whenever a request finishes: that is when files change. */
  const settled = turns.filter((t) => isFinal(t.status)).length;
  const git = useGitStatus(session.id, settled);
  const changes = useMemo(() => sessionChanges(turns), [turns]);
  const tasks = useMemo(() => latestTasks(turns), [turns]);
  const [changesOpen, setChangesOpen] = useState(false);
  const [changesTab, setChangesTab] = useState<ChangesTab>('session');
  const [tasksOpen, setTasksOpen] = useState(false);
  const [termOpen, setTermOpen] = useState(false);
  const [termEntries, setTermEntries] = useState<TermEntry[]>([]);
  /* The real terminal where the machine can run one; the command runner otherwise. */
  const [pty, setPty] = useState<boolean | null>(null);
  /* Claude Code on this PC, as itself in the terminal (coding/pty.py): whether it is there, and asked for. */
  const [claudeHere, setClaudeHere] = useState(false);
  const [claudeAsked, setClaudeAsked] = useState(false);
  const [ptyUrls, setPtyUrls] = useState<string[]>([]);
  const lookForTerminal = useCallback(() => {
    Promise.resolve(api.codeTerminalSupport())
      .then((r) => {
        setPty(r.pty);
        setClaudeHere(!!r.claude);
      })
      .catch(() => setPty((was) => was ?? false));
  }, []);
  useEffect(lookForTerminal, [lookForTerminal]);
  const [quickOpen, setQuickOpen] = useState(false);
  const [preview, setPreview] = useState<{ path: string; line?: number } | null>(null);
  const [artifactId, setArtifactId] = useState<string | null>(null);
  /* Pressed open, the panel gets the keys. One that opens by itself leaves them in the message box. */
  const [artifactFocus, setArtifactFocus] = useState(0);
  const openArtifact = (id: string) => {
    setArtifactFocus((n) => n + 1);
    setArtifactId(id);
  };
  /* What the session made (pages, diagrams, documents), newest first. Only
     each one's card in the transcript led to it, so a long session's first
     artifact meant scrolling back to find it. */
  const made = useMemo(() => {
    const byId = new Map<string, Extract<Item, { k: 'artifact' }>>();
    for (const t of turns) for (const it of t.items) if (it.k === 'artifact') byId.set(it.id, it);
    return [...byId.values()].reverse();
  }, [turns]);
  const [browserOpen, setBrowserOpen] = useState(false);
  const [rewindTurn, setRewindTurn] = useState<string | null>(null);
  const [rulesOpen, setRulesOpen] = useState(false);
  const [reviewOpen, setReviewOpen] = useState(false);
  const [statusOpen, setStatusOpen] = useState(false);
  const [setupTab, setSetupTab] = useState<SetupTab | null>(null);
  const [race, setRace] = useState<{ prompt?: string } | null>(null);
  const [loopPrompt, setLoopPrompt] = useState<string | undefined>(undefined);
  const waiting = useWaitingApproval(session.id);
  const [waitingHidden, setWaitingHidden] = useState(false);
  const [info, setInfo] = useState<string | null>(null);
  useNotifyWhenDone(session.turn_count ? session.title : '', turns);
  const asked = useRef(false);
  const [instructions, setInstructions] = useState<string | null>(null);
  const [instructionsKnown, setInstructionsKnown] = useState(false);
  useEffect(() => {
    setInstructionsKnown(false);
    api
      .codeInstructions(session.id)
      .then((r) => setInstructions(r.file))
      .catch(() => setInstructions(null))
      .finally(() => setInstructionsKnown(true));
  }, [session.id, settled]);
  /* What a new session offers first comes from the folder (code/startIdeas.ts):
     only looked up while the session is still empty. */
  const [hasTests, setHasTests] = useState<boolean | null>(null);
  const fresh = !code.loading && !turns.length;
  useEffect(() => {
    if (!fresh) return;
    let live = true;
    setHasTests(null);
    api
      .codeFiles(session.id, 'test', 5)
      .then((r) => live && setHasTests(r.files.some((f) => /(^|[\\/])(tests?|__tests__|spec)([\\/]|$)|[._-](test|spec)\.[a-z]+$|^test_.*\.py$|[\\/]test_[^\\/]*\.py$/i.test(f))))
      .catch(() => live && setHasTests(false));
    return () => {
      live = false;
    };
  }, [session.id, fresh]);
  const ideas = useMemo(
    () => (git.status && instructionsKnown && hasTests !== null ? startIdeas({ git: git.status, instructions, hasTests }) : null),
    [git.status, instructionsKnown, instructions, hasTests],
  );
  const urls = useMemo(
    () => localUrlsIn(turns, [...termEntries.map((e) => e.output ?? ''), ...ptyUrls]),
    [turns, termEntries, ptyUrls],
  );
  /* A dev server that starts while you watch opens beside the session by
     itself (where there is room; otherwise the Browser button gets a dot).
     Only addresses printed by a request that is still running, or by the
     terminal, count: opening an old session never opens anything. */
  const liveUrls = useMemo(
    () => localUrlsIn(turns.filter((t) => !isFinal(t.status)), [...termEntries.map((e) => e.output ?? ''), ...ptyUrls]),
    [turns, termEntries, ptyUrls],
  );
  const pageCalls = useMemo(() => browserCallsIn(turns.filter((t) => !isFinal(t.status))), [turns]);
  /* The browser Primnox drives and you use too (coding/browser.py). */
  const shared = useSessionBrowser(session.id, pageCalls.length);
  /** A page the person asked for, or their project's own: in the shared browser where that is the one showing, or where there is no better. */
  const showPage = (u: string) => {
    setFreshUrl(null);
    if (shared.open || (shared.can && !nativeBrowser.available())) void shared.go(u).catch(() => setBrowserStart(u));      // it wouldn't start: the page in a frame, as without one
    else setBrowserStart(u);
    showBrowser(true);
  };
  const seenUrls = useRef<Set<string> | null>(null);
  const [browserStart, setBrowserStart] = useState<string | undefined>(undefined);
  const [freshUrl, setFreshUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!seenUrls.current) {
      seenUrls.current = new Set(liveUrls);
      return;
    }
    const added = liveUrls.filter((u) => !seenUrls.current!.has(u));
    if (!added.length) return;
    added.forEach((u) => seenUrls.current!.add(u));
    const u = added[0];
    // Not over what Primnox has open in the shared one, which it may be in the middle of using.
    if (!browserOpen && !paneOverlay && !shared.open) {
      showPage(u);
      setInfo(`Opened ${u.replace(/^https?:\/\//, '').replace(/\/$/, '')} beside the session: it started just now.`);
    } else if (!browserOpen || browserStart !== u) {
      setFreshUrl(u);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [liveUrls]);
  /* The agent asked to show a page (code_browser): open the pane on it, or
     move the open pane there. Each call opens once; an old session's calls
     are taken as already seen. */
  const pageCallsSeen = useRef<number | null>(null);
  useEffect(() => {
    if (pageCallsSeen.current === null || pageCalls.length < pageCallsSeen.current) {
      pageCallsSeen.current = pageCalls.length;
      return;
    }
    if (pageCalls.length === pageCallsSeen.current) return;
    pageCallsSeen.current = pageCalls.length;
    const u = pageCalls[pageCalls.length - 1];
    if (!u && !shared.can) return;
    if (u) seenUrls.current?.add(u);
    setFreshUrl(null);
    if (!shared.can) setBrowserStart(u);
    showBrowser(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pageCalls]);
  /* The newest finished request that changed files gets the changes card. */
  const lastChanged = useMemo(() => {
    for (let i = turns.length - 1; i >= 0; i--) {
      if (isFinal(turns[i].status) && turnChanges(turns[i].items).files.length) return i;
    }
    return -1;
  }, [turns]);
  /* "Make a page for my shop" used to end with files in a folder and nothing to look at. The page this
     session made or changed is opened beside it: by itself when it is new and there is room, else by the
     button, and it shows each later change by itself. On another screen the address would be that screen's. */
  const page = useMemo(() => {
    if (IS_REMOTE || lastChanged < 0) return null;
    const { files } = turnChanges(turns[lastChanged].items);
    return pageOf(files) ?? (files.some((f) => partOfAPage(f.path)) ? pageOf(turns.flatMap((t) => turnChanges(t.items).files)) : null);
  }, [turns, lastChanged]);
  const [pageChanged, setPageChanged] = useState(0);
  const openPage = (path: string) =>
    api.codePage(session.id, path).then(({ url }) => showPage(url));
  const wasRunning = useRef(false);
  useEffect(() => {
    const ended = wasRunning.current && !running;
    wasRunning.current = !!running;
    if (!ended || !page || lastChanged !== turns.length - 1) return;
    setPageChanged((n) => n + 1);
    const isNew = turnChanges(turns[lastChanged].items).files.some((f) => f.path === page && f.made);
    // What it can't show it leaves alone: the button says why.
    if (isNew && !browserOpen && !paneOverlay && !artifactId) void openPage(page).catch(() => undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [running]);
  /* A project with no check after changes, but one it could use (its test or
     lint script): offered once on the changes card. "Not now" is kept per folder. */
  const [check, setCheck] = useState<{ command: string | null; suggestions: string[] } | null>(null);
  const offerKey = `pnx.checkOffer.no:${session.folder}`;
  const [offerDeclined, setOfferDeclined] = useState(() => !!localStorage.getItem(offerKey));
  useEffect(() => {
    setCheck(null);
    setOfferDeclined(!!localStorage.getItem(`pnx.checkOffer.no:${session.folder}`));
    api
      .codeCheck(session.id)
      .then(setCheck)
      .catch(() => undefined);
  }, [session.id, session.folder]);
  const checkOffer: CheckOffer | undefined =
    engine === 'primnox' && check && !check.command && check.suggestions[0] && !offerDeclined && lastChanged >= 0
      ? {
          command: check.suggestions[0],
          onYes: () =>
            api
              .codeSetCheck(session.id, check.suggestions[0])
              .then((r) => {
                setCheck({ ...check, command: r.command });
                setInfo(`Primnox will run ${r.command} after it changes files, and fix what it reports. Change it in the folder menu.`);
              })
              .catch((e) => setActionError(codeError(e))),
          onNo: () => {
            localStorage.setItem(offerKey, '1');
            setOfferDeclined(true);
          },
        }
      : undefined;
  /* When a run, check or stop lands, the background bar looks again. */
  const bgPoke = useMemo(
    () =>
      String(
        turns.reduce(
          (n, t) => n + t.items.filter((i) => i.k === 'tool' && /^code_(run|output|stop)$/.test(i.name) && i.status !== 'running').length,
          0,
        ),
      ),
    [turns],
  );
  /* Tasks, the browser and an artifact share the right side: one at a time. */
  /* What a running request makes opens beside the session as it is made, as in a chat (ChatView.tsx). It left a card in the
     text and nothing else, so it looked as if nothing had come. One from before stays closed, and so does one that was
     closed while its request runs; the browser is there again behind it. */
  const openedMade = useRef<Set<string>>(new Set());
  const sawAtWork = useRef<Set<string>>(new Set());
  useEffect(() => {
    openedMade.current = new Set();
    sawAtWork.current = new Set();
  }, [session.id]);
  useEffect(() => {
    for (const t of turns) {
      if (!isFinal(t.status)) sawAtWork.current.add(t.id);
      else if (!sawAtWork.current.has(t.id)) continue;
      for (const it of t.items) {
        if (it.k !== 'artifact' || openedMade.current.has(`${t.id} ${it.id}`)) continue;
        openedMade.current.add(`${t.id} ${it.id}`);
        setTasksOpen(false);
        setArtifactFocus(0);
        setArtifactId(it.id);
      }
    }
  }, [turns]);
  const showTasks = (open: boolean) => {
    setTasksOpen(open);
    if (open) setBrowserOpen(false);
    if (open) setArtifactId(null);
  };
  const showBrowser = (open: boolean) => {
    setBrowserOpen(open);
    if (open) setTasksOpen(false);
    if (open) setArtifactId(null);
  };
  const fork = async (turnId?: string) => {
    try {
      const row = await api.codeFork(session.id, turnId);
      onOpenSession(row.id);
    } catch (e) {
      setActionError(codeError(e));
    }
  };
  /* The session as Markdown (tracker 9.15): copied, or saved as a file named
     after its title. A running turn is written as it stands, and says so. */
  const exportMarkdown = async (how: 'copy' | 'save') => {
    const title = session.turn_count ? session.title : 'New session';
    const md = sessionMarkdown(
      { title, folder: session.folder, branch: git.status?.repo ? git.status.branch : null },
      turns,
    );
    if (how === 'copy') {
      try {
        await navigator.clipboard.writeText(md);
        setInfo(`Copied ${turns.length} turn${turns.length === 1 ? '' : 's'} as Markdown.`);
      } catch {
        setActionError("Couldn't copy: the clipboard wasn't available. Save it as a file instead.");
      }
      return;
    }
    const url = URL.createObjectURL(new Blob([md], { type: 'text/markdown;charset=utf-8' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = markdownFileName(title);
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    setInfo(`Saved as ${a.download}.`);
    stamp('Exported');
  };
  const openFile = (path: string, line?: number) => setPreview({ path, line });

  const openChanges = (tab: ChangesTab) => {
    setChangesTab(tab);
    setChangesOpen(true);
    if (tab === 'git') git.refresh();
  };

  /* The window made smaller: a panel that stood beside the session would now lie over it, Send included. */
  useEffect(() => {
    if (paneOverlay) setTasksOpen(false);
  }, [paneOverlay]);

  /* Ctrl+P finds a file, Ctrl+` opens the terminal, as in an editor; and the
     panes open from the keyboard as in Claude Code: Ctrl+Shift+D changes,
     Ctrl+Shift+B browser, Ctrl+\ closes whatever pane is open. */
  const paneKeys = useRef({ changes: () => {}, browser: () => {}, closePanes: () => {} });
  paneKeys.current = {
    changes: () => (changesOpen ? setChangesOpen(false) : openChanges('session')),
    browser: () => showBrowser(!browserOpen),
    closePanes: () => {
      setChangesOpen(false);
      setBrowserOpen(false);
      setTasksOpen(false);
      setTermOpen(false);
    },
  };
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.altKey) return;
      const k = (['p', 'd', 'b', 'm', 'i', 'e'] as const).find((c) => pressed(e, c)) ?? '';
      if (k === 'p' && !e.shiftKey) {
        e.preventDefault();
        setQuickOpen(true);
      } else if (pressed(e, '`')) {
        e.preventDefault();
        setTermOpen((o) => !o);
      } else if (e.shiftKey && k === 'd') {
        e.preventDefault();
        paneKeys.current.changes();
      } else if (e.shiftKey && k === 'b') {
        e.preventDefault();
        paneKeys.current.browser();
      } else if (e.shiftKey && (k === 'm' || k === 'i' || k === 'e')) {
        // The composer's menus, as in Claude Code: mode, model, effort.
        const label = k === 'm' ? 'Mode: ' : k === 'i' ? 'Model: ' : 'Effort: ';
        const button = shellRef.current?.querySelector<HTMLElement>(`[aria-label^="${label}"]:not([disabled])`);
        if (button) {
          e.preventDefault();
          button.click();
          button.focus();
        }
      } else if (pressed(e, '\\') && !e.shiftKey) {
        e.preventDefault();
        paneKeys.current.closePanes();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  /* Esc stops the running reply wherever the focus is (code/escape.ts). */
  const runningId = running?.id;
  useEffect(() => {
    if (!runningId) return;
    const onKey = (e: KeyboardEvent) => {
      if (!escapeStopsReply(e)) return;
      e.preventDefault();
      code.cancel(runningId).catch((err) => setActionError(`Could not stop it. ${codeError(err)}`));
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- code.cancel is stable per session
  }, [runningId]);

  /* Follow the newest step while the reader is at the bottom; stop following
     as soon as they scroll up to read something. */
  const onScroll = () => {
    const el = scroller.current;
    if (!el || restoring.current) return;
    stick.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
    setAwayFromEnd(!stick.current);
    if (stick.current) sessionReadingAt.delete(session.id);
    else sessionReadingAt.set(session.id, el.scrollTop);
  };
  const askedLines = useMemo(
    () => turns.filter((t) => t.userText.trim()).map((t) => {
      const command = isCompactTurn(t) ? null : commandLabel(t.userText);
      return { id: t.id, text: isCompactTurn(t) ? 'Summarise this session to continue in a fresh one.' : command ? `/${command.name} ${command.detail ?? ''}` : t.userText, files: t.sent?.length };
    }),
    [turns],
  );
  const jumpToEnd = () => {
    const el = scroller.current;
    if (!el) return;
    stick.current = true;
    setAwayFromEnd(false);
    sessionReadingAt.delete(session.id);
    const still = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    el.scrollTo({ top: el.scrollHeight, behavior: still ? 'auto' : 'smooth' });
  };
  /* Back in a session you had scrolled up in: the same place, once its turns
     are there to scroll through. */
  const restoring = useRef(sessionReadingAt.has(session.id));
  const steps = turns.reduce((n, t) => n + t.items.length, 0);
  const lastItems = turns.length ? turns[turns.length - 1].items : [];
  const tail = lastItems.length ? JSON.stringify(lastItems[lastItems.length - 1]).length : 0;
  useLayoutEffect(() => {
    const el = scroller.current;
    if (!el) return;
    if (restoring.current) {
      if (code.loading || !turns.length) return;
      el.scrollTop = sessionReadingAt.get(session.id) ?? el.scrollHeight;
      restoring.current = false;
    }
    if (stick.current) el.scrollTop = el.scrollHeight;
    setAwayFromEnd(!stick.current && el.scrollHeight - el.scrollTop - el.clientHeight >= 80);
  }, [turns.length, steps, tail, code.loading]);

  const keepAtEnd = useCallback(() => {
    if (stick.current && scroller.current) scroller.current.scrollTop = scroller.current.scrollHeight;
  }, []);

  /* The transcript gets shorter when something appears under it (the
     background bar, a notice, a taller composer): if you were at the end,
     stay there instead of letting the last lines slip behind it. */
  useEffect(() => {
    const el = scroller.current;
    if (!el || typeof ResizeObserver === 'undefined') return;
    let h = el.clientHeight;
    const ro = new ResizeObserver(() => {
      if (el.clientHeight !== h && stick.current) el.scrollTop = el.scrollHeight;
      h = el.clientHeight;
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  /* While a request runs, a message without attachments steers it: Primnox
     reads it after its current step. Otherwise (or once it has finished) it
     is the next request. */
  const send = async (text: string, assetIds: string[] = [], typedHere = true) => {
    if (!text.trim() && !assetIds.length) return false;
    setActionError(null);
    setInfo(null);
    if (!asked.current) {
      asked.current = true;
      askToNotify();
    }
    stick.current = true;
    setAwayFromEnd(false);
    sessionReadingAt.delete(session.id);
    /* `!npm test` runs the command as typed, with no model, and its output stays in the
       session for the next request (Claude Code's `!`). Only between requests. */
    const typed = typedHere ? typedCommand(text) : null;
    if (typed !== null && !assetIds.length && !running) {
      await api.codeShell(session.id, typed);
      setDraft('');
      return true;
    }
    if (running && !assetIds.length) {
      const r = await api.sendNote(running.id, text).catch(() => 'finished' as const);
      if (r === 'accepted') {
        if (typedHere) setDraft('');
        return true;
      }
    }
    await code.send(text || 'Here are some files.', assetIds);
    if (typedHere) setDraft('');
    return true;
  };

  /** A card's button: its words are the next message, and only words. The model wrote them, so a "!" in front runs
   *  nothing: it goes to the model like any other, whose commands ask. What is half typed in the box stays. */
  const say = (text: string) => send(text, [], false).catch((e) => { setActionError(codeError(e)); return false; });

  const SETUP: Record<string, SetupTab> = {
    hooks: 'rules', mcp: 'mcp', agents: 'agents', schedules: 'schedules', plugins: 'plugins',
    memory: 'memory', worktree: 'session',
  };
  const { goal, setGoal, checking } = useGoal(session.id, !!running);
  const [asideFor, setAsideFor] = useState<{ question?: string; recap?: boolean } | null>(null);
  const [contextOpen, setContextOpen] = useState(false);
  const [sheet, setSheet] = useState<{ name: SheetName; args?: string } | null>(null);
  const [checkOpen, setCheckOpen] = useState(false);
  const [focused, setFocused] = useState(() => localStorage.getItem(FOCUS_KEY) === '1');
  /** For who reads along: every request's steps open, from here on. */
  const [everyStep, setEveryStep] = useState(() => localStorage.getItem(STEPS_KEY) === '1');
  const showEveryStep = (on: boolean) => {
    setEveryStep(on);
    try { localStorage.setItem(STEPS_KEY, on ? '1' : ''); } catch { /* kept until the window closes */ }
  };
  const toggleBrowser = () => {
    if (!freshUrl && !browserOpen && !browserStart && !shared.open && page) return void openPage(page).catch(() => showBrowser(true));
    if (!freshUrl) return showBrowser(!browserOpen);
    showPage(freshUrl);
  };
  /** A fix a sheet offers: the slash command of that name, as if it were typed. */
  const fix = (name: string) => {
    setSheet(null);
    const known = COMMANDS.find((c) => c.name === name);
    if (known?.action) command(known.action);
    else if (known?.prompt) void send(known.prompt).catch((e) => setActionError(codeError(e)));
  };
  const pursue = (body: { condition?: string; resume?: boolean }) =>
    api
      .setCodeGoal(session.id, body)
      .then(async (r) => {
        setActionError(null);
        setGoal(r.goal);
        await code.send(r.text);
      })
      .catch((e) => setActionError(codeError(e)));
  /** Opens one of the composer's own menus, as its shortcut does. */
  const openMenu = (label: 'Model' | 'Effort') =>
    // After the "/" menu has closed and given the keys back.
    window.setTimeout(() => shellRef.current?.querySelector<HTMLElement>(`[aria-label^="${label}: "]:not([disabled])`)?.click(), 60);
  const command = (action: string, args?: string) => {
    if (action === 'goal') {
      if (!args) {
        if (goal) setInfo(goal.state === 'met' ? `The goal is met: ${goal.condition}` : `Working towards: ${goal.condition}`);
        else composer.current?.insert('/goal ');
      } else if (/^(clear|stop|off|none|cancel)$/i.test(args)) {
        void api.clearCodeGoal(session.id).then(() => setGoal(null), (e) => setActionError(codeError(e)));
      } else void pursue({ condition: args });
      return;
    }
    if (action === 'btw' || action === 'recap') {
      setAsideFor(action === 'recap' ? { recap: true } : { question: args || undefined });
      return;
    }
    if (SHEETS.has(action)) { setSheet({ name: action as SheetName, args: args || undefined }); return; }
    if (action === 'check') { setCheckOpen(true); return; }
    if (action === 'focus') {
      const next = !focused;
      setFocused(next);
      try { localStorage.setItem(FOCUS_KEY, next ? '1' : ''); } catch { /* kept until the window closes */ }
      setInfo(next ? 'Only requests and answers are shown. /focus shows everything again.' : 'Every step is shown again.');
      return;
    }
    if (action === 'context') { setContextOpen(true); return; }
    if (action === 'model') { openMenu('Model'); return; }
    if (action === 'effort') { openMenu('Effort'); return; }
    if (action === 'export') { void exportMarkdown('save'); return; }
    if (action === 'rewind') {
      const done = [...turns].reverse().find((t) => isFinal(t.status));
      if (done) setRewindTurn(done.id);
      else setInfo('Nothing to go back to yet.');
      return;
    }
    if (action === 'rename') {
      if (!args) composer.current?.insert('/rename ');
      else void api.updateConversation(session.id, { title: args.slice(0, 200) }).then(onSettled, (e) => setActionError(codeError(e)));
      return;
    }
    if (action === 'copy') {
      const said = [...turns].reverse().flatMap((t) => t.items.filter((i) => i.k === 'text').map((i) => (i as { text: string }).text).slice(-1)).find(Boolean);
      if (!said) { setInfo('There is no reply to copy yet.'); return; }
      navigator.clipboard.writeText(cardsInWords(said)).then(() => setInfo('Copied the last reply.'), () => setActionError('Couldn’t copy: the clipboard wasn’t available.'));
      return;
    }
    if (action === 'loop') {
      const parsed = args ? parseLoop(args) : null;
      if (parsed) {
        api
          .createCodeSchedule(session.id, { prompt: parsed.prompt, every: parsed.every, until: parsed.until, start_now: true })
          .then(() => setInfo(`Scheduled: every ${parsed.every}${parsed.until ? `, until “${parsed.until}”` : ''}. /schedules shows it.`))
          .catch((e) => setActionError(codeError(e)));
      } else {
        setLoopPrompt(args || undefined);
        setSetupTab('schedules');
      }
      return;
    }
    if (action === 'race') {
      setRace({ prompt: args || undefined });
      return;
    }
    if (SETUP[action]) {
      setLoopPrompt(undefined);
      setSetupTab(SETUP[action]);
      return;
    }
    if (action === 'files') setQuickOpen(true);
    else if (action === 'changes') openChanges('session');
    else if (action === 'terminal') setTermOpen(true);
    else if (action === 'tasks') showTasks(true);
    else if (action === 'browser') showBrowser(true);
    else if (action === 'rules') setRulesOpen(true);
    else if (action === 'review') setReviewOpen(true);
    else if (action === 'status') setStatusOpen(true);
    else if (action === 'fork') void fork();
    else if (action === 'compact') void send(COMPACT_PROMPT).catch((e) => setActionError(codeError(e)));
    else if (action === 'new') onNewSession(session.folder);
  };

  const comment = (path: string, line: string, note: string) => {
    setChangesOpen(false);
    composer.current?.insert(`${draft && !draft.endsWith('\n') ? '\n' : ''}In \`${path}\`, at \`${line.trim().slice(0, 120)}\`: ${note}\n`);
  };

  /* Plan mode's last word is a plan; it waits here for a go-ahead. */
  const last = turns[turns.length - 1];
  const planReady =
    mode === 'plan' &&
    !!last &&
    last.status === 'completed' &&
    last.items.some((it) => it.k === 'text' && (checklistIn(it.text).length > 0 || /^#+\s*plan\b/im.test(it.text)));

  const build = async (next: CodeMode) => {
    setMode(next);
    try {
      await code.send('The plan is approved. Go ahead and build it, keeping the task list up to date as you go.');
    } catch (e) {
      setActionError(codeError(e));
    }
  };

  /* How full the context is, from the newest turn that said. Older turns are
     already left out on their own when they stop fitting; this says so, and
     offers the summary that carries the session on without losing them. */
  const lastCtx = useMemo(() => latestContext(turns), [turns]);
  /* The meter read only the last reply's context.used, so after a switch to a
     model with another window it showed the old one until the next reply. A
     switch reads the window again; the next reply's own reading replaces it. */
  const [ctxNow, setCtxNow] = useState<{ tokens: number; budget: number } | null>(null);
  useEffect(() => {
    let live = true;
    const look = () =>
      api.codeContext(session.id).then(
        (d) => live && setCtxNow({ tokens: d.used, budget: d.budget }),
        () => undefined,
      );
    window.addEventListener(MODEL_CHANGED, look);
    return () => {
      // A switch of session mid-request would put the old one's figures on the new one's meter.
      live = false;
      window.removeEventListener(MODEL_CHANGED, look);
    };
  }, [session.id]);
  useEffect(() => setCtxNow(null), [session.id, lastCtx?.tokens, lastCtx?.budget]);
  const ctx = useMemo(() => (lastCtx && ctxNow ? { ...lastCtx, ...ctxNow } : lastCtx), [lastCtx, ctxNow]);
  const ctxPct = ctx ? Math.min(100, Math.round((100 * ctx.tokens) / ctx.budget)) : 0;
  const ctxTight = !!ctx && (ctx.dropped > 0 || ctxPct >= 80);
  const ctxChip = ctx && (
    <Popover withArrow positioning="above">
      <PopoverTrigger disableButtonEnhancement>
        <Button
          appearance="subtle"
          size="small"
          aria-label={`Context ${ctxPct}% full${
            ctx.summarized ? `, older turns sent as a summary` : ctx.dropped ? `, ${ctx.dropped} older turn${ctx.dropped === 1 ? '' : 's'} left out` : ''
          }`}
          className={ctxTight ? styles.ctxWarn : undefined}
          icon={
            <svg className={styles.ctxRing} width="16" height="16" viewBox="0 0 16 16" aria-hidden>
              <circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" strokeOpacity="0.25" strokeWidth="2" />
              <circle cx="8" cy="8" r="6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"
                strokeDasharray={2 * Math.PI * 6} strokeDashoffset={2 * Math.PI * 6 * (1 - ctxPct / 100)}
                transform="rotate(-90 8 8)" />
            </svg>
          }
        >
          {cramped ? undefined : `${ctxPct}%`}
        </Button>
      </PopoverTrigger>
      <PopoverSurface className={mergeClasses(styles.ctxSurface, 'pnx-pop')}>
        <Body1Strong>Context {ctxPct}% full</Body1Strong>
        <Caption1>
          {ctxNow
            ? ctx.tokens > ctx.budget
              ? `The next request would be ${fmtTokens(ctx.tokens)} tokens, more than the ${fmtTokens(ctx.budget)} this model can read at once, so the oldest turns will be left out or summarised.`
              : `The next request would use ${fmtTokens(ctx.tokens)} of the ${fmtTokens(ctx.budget)} tokens this model can read at once.`
            : ctx.tokens > ctx.budget
              ? `The last request was ${fmtTokens(ctx.tokens)} tokens, more than the ${fmtTokens(ctx.budget)} this model can read at once, so some of it was cut.`
              : `The last request used ${fmtTokens(ctx.tokens)} of the ${fmtTokens(ctx.budget)} tokens this model can read at once.`}
        </Caption1>
        {ctx.summarized > 0 ? (
          <Caption1>
            The oldest turns no longer fit whole, so Primnox sends a summary of them in their place, written on its own
            after a reply that came near the limit.
          </Caption1>
        ) : ctx.dropped > 0 ? (
          <Caption1>
            The oldest {ctx.dropped === 1 ? 'turn no longer fits' : `${ctx.dropped} turns no longer fit`}, so Primnox left{' '}
            {ctx.dropped === 1 ? 'it' : 'them'} out. A summary of them is written after this reply, unless that is turned
            off in Tuning.
          </Caption1>
        ) : ctxPct >= 80 ? (
          <Caption1>Nearly full. After this reply Primnox summarises the oldest turns, so the session can go on.</Caption1>
        ) : null}
        {ctxTight && (
          <Button appearance="primary" size="small" disabled={!!running} onClick={() => command('compact')}>
            Summarise into a fresh session
          </Button>
        )}
      </PopoverSurface>
    </Popover>
  );

  return (
    <FolderContext.Provider value={session.folder}>
    <SayContext.Provider value={say}>
    <div className={styles.shell} ref={shellRef}>
      <div className={styles.main} ref={mainRef}>
        <div className={styles.head}>
          {showSessions && (
            <Tooltip content="Sessions" relationship="label">
              <Button appearance="subtle" icon={<PnxHistory20 />} onClick={onShowSessions} />
            </Tooltip>
          )}
          {session.turn_count > 0 && <span className={styles.headDot} style={{ backgroundColor: colourOf(session.id) }} aria-hidden />}
          <Subtitle2 className={mergeClasses(styles.headTitle, narrow && styles.headTitleNarrow)}>
            {session.turn_count ? session.title : 'New session'}
          </Subtitle2>
          {/* What changed, what it looks like, and More. The bar had ten buttons, eight of them a small picture
              with no word (branch, "main · 3", "+18 −1"): nobody knew which to press. All of it is in More, in words. */}
          <div className={styles.headTools}>
            {(changes.length > 0 || (!!git.status?.repo && git.status.files.length > 0)) && (
              <ChangesButton count={changes.length} compact={narrow} onOpen={() => openChanges(changes.length ? 'session' : 'git')} />
            )}
            {(browserOpen || urls.length > 0 || page) && (
              <Tooltip content={freshUrl ? `${freshUrl.replace(/^https?:\/\//, '')} just started` : 'What it looks like, beside the session'} relationship="description">
                <ToggleButton
                  appearance="subtle"
                  size="small"
                  checked={browserOpen}
                  className={freshUrl ? styles.freshDot : undefined}
                  icon={<PnxGlobe16 />}
                  aria-label="Preview"
                  onClick={toggleBrowser}
                >
                  {cramped ? null : 'Preview'}
                </ToggleButton>
              </Tooltip>
            )}
            {/* Looked for again each time: it may have been installed since. */}
            <Menu onOpenChange={(_, d) => d.open && lookForTerminal()} checkedValues={{ view: everyStep ? ['steps'] : [] }} onCheckedValueChange={(_, d) => showEveryStep(d.checkedItems.includes('steps'))}>
              <MenuTrigger disableButtonEnhancement>
                <Tooltip content="More" relationship="label">
                  <Button appearance="subtle" size="small" icon={<PnxMore16 />} />
                </Tooltip>
              </MenuTrigger>
              <MenuPopover>
                <MenuList>
                  <MenuItem icon={<PnxGlobe16 />} onClick={toggleBrowser} secondaryContent={keyHint(['Ctrl', 'Shift', 'B'])}>
                    {browserOpen ? 'Close the browser' : 'Browser'}
                  </MenuItem>
                  <MenuItem icon={<PnxTerminal20 style={{ width: 16, height: 16 }} />} onClick={() => setTermOpen((o) => !o)} secondaryContent={keyHint(['Ctrl', '`'])}>
                    {termOpen ? 'Hide the terminal' : 'Terminal'}
                  </MenuItem>
                  {claudeHere && (
                    <MenuItem
                      icon={<PnxTerminal20 style={{ width: 16, height: 16 }} />}
                      onClick={() => {
                        setClaudeAsked(true);
                        setTermOpen(true);
                      }}
                    >
                      Open Claude Code
                    </MenuItem>
                  )}
                  <MenuItem icon={<PnxDocumentSearch16 />} onClick={() => setQuickOpen(true)} secondaryContent={keyHint(['Ctrl', 'P'])}>
                    Find a file
                  </MenuItem>
                  <MenuItem icon={<PnxBranch16 />} onClick={() => openChanges('git')} secondaryContent={keyHint(['Ctrl', 'Shift', 'D'])}>
                    Changes and Git
                  </MenuItem>
                  <MenuItem icon={<PnxTaskList16 />} onClick={() => showTasks(!tasksOpen)}>
                    {tasks ? `Tasks (${tally(tasks.tasks).done} of ${tally(tasks.tasks).of} done)` : 'Tasks'}
                  </MenuItem>
                  {made.length > 0 && (
                    <Menu>
                      <MenuTrigger disableButtonEnhancement>
                        <MenuItem icon={<PnxDocument16 />}>What it made ({made.length})</MenuItem>
                      </MenuTrigger>
                      <MenuPopover>
                        <MenuList>
                          {made.map((a) => (
                            <MenuItem key={a.id} icon={kindIcon(a.kind)} secondaryContent={kindLabel(a.kind, a.language)} onClick={() => openArtifact(a.id)}>
                              {a.title}
                            </MenuItem>
                          ))}
                        </MenuList>
                      </MenuPopover>
                    </Menu>
                  )}
                  <MenuDivider />
                  <MenuItemCheckbox name="view" value="steps">
                    Show every step
                  </MenuItemCheckbox>
                  {engine === 'primnox' && (
                    <MenuItem icon={<PnxMemory16 />} onClick={() => openMenu('Effort')}>
                      Thinking effort…
                    </MenuItem>
                  )}
                  <MenuItem icon={<PnxShield16 />} onClick={() => setRulesOpen(true)}>
                    Commands that run without asking…
                  </MenuItem>
                  <MenuDivider />
                  <Menu>
                    <MenuTrigger disableButtonEnhancement>
                      <MenuItem icon={<PnxCopy16 />} disabled={!turns.length}>Copy or save the session</MenuItem>
                    </MenuTrigger>
                    <MenuPopover>
                      <MenuList>
                        <MenuItem icon={<PnxCopy16 />} onClick={() => void exportMarkdown('copy')}>
                          Copy as Markdown
                        </MenuItem>
                        <MenuItem icon={<PnxDownload16 />} onClick={() => void exportMarkdown('save')}>
                          Save as Markdown
                        </MenuItem>
                      </MenuList>
                    </MenuPopover>
                  </Menu>
                  <MenuItem icon={<PnxBranch16 />} onClick={() => void fork()} disabled={!turns.length}>
                    Fork this session
                  </MenuItem>
                  <MenuItem
                    icon={<PnxCollapse16 />}
                    disabled={!turns.length || !!running}
                    onClick={() => void send(COMPACT_PROMPT).catch((e) => setActionError(codeError(e)))}
                  >
                    {/* One name for one action: it was also "Summarise and continue" and "Summarise into a fresh session". */}
                    Summarise into a fresh session
                  </MenuItem>
                  <MenuItem icon={<PnxAdd20 style={{ width: 16, height: 16 }} />} onClick={() => onNewSession(session.folder)}>
                    New session in this folder
                  </MenuItem>
                </MenuList>
              </MenuPopover>
            </Menu>
          </div>
        </div>
        <ChangesDrawer
          open={changesOpen}
          onClose={() => setChangesOpen(false)}
          tab={changesTab}
          onTab={(t) => {
            setChangesTab(t);
            if (t === 'git') git.refresh();
          }}
          sessionId={session.id}
          turns={turns}
          git={git.status}
          onRefreshGit={git.refresh}
          onComment={comment}
          branch={
            <BranchMenu sessionId={session.id} status={git.status} onChanged={git.refresh} onOpenChanges={() => openChanges('git')} onError={setActionError} />
          }
        />
        <QuickOpen sessionId={session.id} open={quickOpen} onClose={() => setQuickOpen(false)} onPick={(p) => setPreview({ path: p })} />
        <FilePreview
          sessionId={session.id}
          path={preview?.path ?? null}
          onClose={() => setPreview(null)}
          onMention={(p) => {
            setPreview(null);
            composer.current?.insert(`@${p} `);
          }}
          editorLabel={vscode ? `Open in VS Code${preview?.line ? ` at line ${preview.line}` : ''}` : 'Open in its app'}
          onOpenInEditor={(p) => api.codeOpenFile(session.id, p, preview?.line).catch((e) => setActionError(codeError(e)))}
        />
        <RewindDialog
          sessionId={session.id}
          turnId={rewindTurn}
          onClose={() => setRewindTurn(null)}
          onDone={(m) => {
            setInfo(m);
            git.refresh();
          }}
          onRestoreConversation={async () => {
            const at = turns.findIndex((t) => t.id === rewindTurn);
            if (at < 0) return;
            const before = turns[at - 1];
            try {
              const row = before ? await api.codeFork(session.id, before.id) : await api.createCodeSession(session.folder, { mode: session.mode, engine: session.engine });
              sessionDrafts.set(row.id, turns[at].userText);
              onOpenSession(row.id);
            } catch (e) {
              setActionError(codeError(e));
            }
          }}
        />
        <RulesDialog sessionId={session.id} open={rulesOpen} onClose={() => setRulesOpen(false)} />
        <RaceDialog
          open={race !== null}
          folder={session.folder}
          initialPrompt={race?.prompt}
          onClose={() => setRace(null)}
          onOpenSession={(id) => {
            setRace(null);
            onOpenSession(id);
          }}
        />
        <ProjectSetupDialog
          sessionId={session.id}
          open={setupTab !== null}
          tab={setupTab ?? 'rules'}
          onTab={setSetupTab}
          loopPrompt={loopPrompt}
          onClose={() => {
            setSetupTab(null);
            waiting.refresh();
          }}
          onSessionClosed={(mainFolder) => {
            setSetupTab(null);
            onNewSession(mainFolder);
          }}
        />
        <StatusDialog
          sessionId={session.id}
          open={statusOpen}
          onClose={() => setStatusOpen(false)}
          folder={session.folder}
          mode={MODES.find((m) => m.value === mode)?.label ?? mode}
          git={git.status ?? null}
          context={ctx ?? null}
          onRules={() => {
            setStatusOpen(false);
            setRulesOpen(true);
          }}
        />
        {sheet && <CodeSheet key={sheet.name} name={sheet.name} args={sheet.args} sessionId={session.id} onClose={() => setSheet(null)} onFix={fix} />}
        <CheckDialog sessionId={session.id} open={checkOpen} onClose={() => setCheckOpen(false)} onSaved={(c) => setInfo(c ? `Primnox runs ${c} after it changes files here.` : 'No check runs after changes now.')} />
        {asideFor && <AsideDialog sessionId={session.id} first={asideFor} onClose={() => setAsideFor(null)} />}
        {contextOpen && <ContextDialog sessionId={session.id} onClose={() => setContextOpen(false)} onCompact={() => command('compact')} />}
        <ReviewDialog
          sessionId={session.id}
          open={reviewOpen}
          onClose={() => setReviewOpen(false)}
          onReview={(p) => void send(p).catch((e) => setActionError(codeError(e)))}
        />

        <FindBar scroller={scroller} />
        <AskAboutSelection
          scroller={scroller}
          onQuote={(quote) => {
            // In front of what is being typed, as in Chat.
            setDraft(quote + draftNow.current);
            composer.current?.focus();
          }}
        />
        <AskedLine scroller={scroller} asked={askedLines} />
        <div className={mergeClasses('pnx-fade-edges', styles.scroller)} ref={scroller} onScroll={onScroll}>
          <div className={mergeClasses(styles.column, narrow && styles.columnNarrow)}>
            {code.error && (
              <MessageBar intent="error" layout="multiline">
                <MessageBarBody>{code.error}</MessageBarBody>
              </MessageBar>
            )}
            {!waitingHidden && (waiting.rules > 0 || waiting.hooks > 0 || waiting.servers > 0) && (
              <MessageBar intent="warning" layout="multiline">
                <MessageBarBody>
                  This project brings {waitingText(waiting)}. They stay off until you approve them.
                </MessageBarBody>
                <MessageBarActions>
                  <Button size="small" onClick={() => setSetupTab(waiting.rules || waiting.hooks ? 'rules' : 'mcp')}>
                    Review
                  </Button>
                  <Button size="small" appearance="subtle" onClick={() => setWaitingHidden(true)}>
                    Not now
                  </Button>
                </MessageBarActions>
              </MessageBar>
            )}
            {code.loading && !turns.length && <ConversationSkeleton label="Opening the session…" />}
            {!code.loading && !turns.length && (
              <div className={styles.empty}>
                <Title3 as="h1">{baseName(session.folder)}</Title3>
                <Body1 className={styles.emptyLead}>
                  What should Primnox do in this folder? It can read the code, change files and run commands. You
                  approve each command before it runs.
                  {instructions ? ` It follows the project's ${instructions}.` : ''}
                </Body1>
                <div className={mergeClasses('pnx-flow', styles.ideas)} aria-busy={!ideas}>
                  {ideas
                    ? ideas.map((idea) => (
                        <button
                          key={idea.key}
                          type="button"
                          className={mergeClasses('pnx-sheen', styles.idea)}
                          onClick={() => void send(idea.prompt).catch((e) => setActionError(codeError(e)))}
                        >
                          <Body1Strong>{idea.label}</Body1Strong>
                          {idea.why && <Caption1 className={styles.ideaWhy}>{idea.why}</Caption1>}
                        </button>
                      ))
                    : [0, 1, 2].map((n) => <div key={n} className={styles.ideaGhost} aria-hidden />)}
                </div>
                <Caption1 className={styles.emptyTip}>Type / for commands, @ to mention a file, Shift+Tab to switch mode.</Caption1>
              </div>
            )}
            <FinishAnnouncer turns={turns} scope={session.id} />
            {turns.map((t, i) => (
              <SafetyNet key={t.id} of={t.status} instead={(retry) => <PlainTurn asked={t.userText} answered={t.items.flatMap((i) => (i.k === 'text' ? [i.text] : [])).join('\n\n')} retry={retry} />}>
              <TurnBlock
                turn={t}
                focused={focused}
                everyStep={everyStep}
                coverId={i === 0 ? session.id : undefined}
                coverTitle={i === 0 && session.turn_count ? session.title : undefined}
                onAnswer={code.answer}
                onRetry={() => code.retry(t.id).catch((e) => setActionError(codeError(e)))}
                newest={i === turns.length - 1}
                onOtherModel={
                  i === turns.length - 1 && !running
                    ? (profile) => void api.send(session.id, FIX_CHECK_PROMPT, [], profile).catch((e) => setActionError(codeError(e)))
                    : undefined
                }
                onComment={comment}
                onOpenFile={openFile}
                onOpenArtifact={openArtifact}
                activeArtifact={artifactId}
                onFork={isFinal(t.status) ? () => void fork(t.id) : undefined}
                onRewind={isFinal(t.status) && !running ? () => setRewindTurn(t.id) : undefined}
                onReview={i === lastChanged && !running ? () => openChanges('session') : undefined}
                checkOffer={i === lastChanged && !running ? checkOffer : undefined}
                onSeePage={i === lastChanged && !running && page ? () => void openPage(page).catch((e) => setActionError(codeError(e))) : undefined}
                onContinue={
                  i === turns.length - 1 && t.status === 'cancelled' && !running
                    ? () => void send(CONTINUE_PROMPT).catch((e) => setActionError(codeError(e)))
                    : undefined
                }
              />
              </SafetyNet>
            ))}
            <BatchBoard sessionId={session.id} tick={turns.filter((t) => isFinal(t.status)).length} onOpenSession={onOpenSession} onGrow={keepAtEnd} />
            {last && isCompactTurn(last) && last.status === 'completed' && !running && (
              <div className="pnx-approve pnx-reply-in" data-kind="ready" role="group" aria-label="Summary ready">
                <TileSkin colour={COLOURS[0]} seed={5} />
                <div className="pnx-approve-head">
                  <b>Continue in a fresh session?</b>
                </div>
                <Caption1>
                  A new session in this folder starts from the summary above, with a clean context. This one stays as it is.
                </Caption1>
                <div className={styles.cardActions}>
                  <Button
                    appearance="primary"
                    onClick={() =>
                      onNewSession(
                        session.folder,
                        `Context from the previous session in this folder:\n\n${summaryOf(last)}\n\nContinue from here. Start by confirming where things stand in one or two lines.`,
                      )
                    }
                  >
                    Continue in a fresh session
                  </Button>
                </div>
              </div>
            )}
            {/* What the model left open on its own list stays in sight until it is done or dropped (coding/todo.py). */}
            {tasks?.kept && mode !== 'plan' && !running && (
              <StillToDo
                open={tally(tasks.tasks).open}
                onCarryOn={last?.status === 'cancelled' ? undefined : () => void send(CARRY_ON_PROMPT).catch((e) => setActionError(codeError(e)))}
              />
            )}
            {planReady && !running && (
              <div className="pnx-approve pnx-reply-in" data-kind="ready" role="group" aria-label="Plan ready">
                <TileSkin colour={COLOURS[0]} seed={5} />
                <div className="pnx-approve-head">
                  <b>Build this plan?</b>
                </div>
                <Caption1>Plan mode is on, so nothing has changed yet. Pick how it should go, or keep refining the plan.</Caption1>
                <div className={styles.cardActions}>
                  <Button appearance="primary" onClick={() => void build('edits')}>
                    Build it, edit automatically
                  </Button>
                  <Button onClick={() => void build('auto')}>Build it on Auto</Button>
                  <Button onClick={() => void build('ask')}>Build it, ask before edits</Button>
                  <Button appearance="subtle" onClick={() => composer.current?.focus()}>
                    Keep planning
                  </Button>
                </div>
              </div>
            )}
          </div>
        </div>
        <div className={styles.jumpDock}>
          {jumped && (
            <Caption1 key={jumped.n} role="status" className={mergeClasses('pnx-pop', styles.jumpNote)}>
              {jumped.text}
            </Caption1>
          )}
          {awayFromEnd && (
            <Tooltip content="Jump to the latest" relationship="label">
              <Button shape="circular" icon={<PnxArrowDown />} className={mergeClasses('pnx-jump', styles.jump)} onClick={jumpToEnd} />
            </Tooltip>
          )}
        </div>

        {termOpen && pty && (
          <TerminalTabs
            sessionId={session.id}
            folder={session.folder}
            onClose={() => setTermOpen(false)}
            claude={claudeAsked}
            onClaude={(opened) => {
              setClaudeAsked(false);
              if (!opened) setActionError('This session has as many terminals as it can. Close one, then open Claude Code.');
            }}
            onSendToChat={(text) => composer.current?.insert(text)}
            onLocalUrl={(u) => setPtyUrls((list) => (list.includes(u) ? list : [...list, u].slice(-6)))}
          />
        )}
        {termOpen && pty === false && (
          <TerminalPane
            sessionId={session.id}
            folder={session.folder}
            entries={termEntries}
            setEntries={setTermEntries}
            onClose={() => setTermOpen(false)}
            onSendToChat={(text) => composer.current?.insert(text)}
          />
        )}

        <div className={styles.composerWrap}>
          <BackgroundBar
            sessionId={session.id}
            poke={bgPoke}
            onOpen={(u) => {
              setFreshUrl(null);
              setBrowserStart(u);
              showBrowser(true);
            }}
          />
          {actionError && (
            <MessageBar intent="error" layout="multiline" className={styles.composerNote}>
              <MessageBarBody>{actionError}</MessageBarBody>
            </MessageBar>
          )}
          {info && !actionError && (
            <MessageBar intent="success" layout="multiline" className={styles.composerNote}>
              <MessageBarBody>{info}</MessageBarBody>
            </MessageBar>
          )}
          {goal && <GoalBar goal={goal} checking={checking} onGo={() => void pursue({ resume: true })} onClear={() => void api.clearCodeGoal(session.id).then(() => setGoal(null), (e) => setActionError(codeError(e)))} />}
          <CodeComposer
            sessionId={session.id}
            handle={composer}
            value={draft}
            onChange={setDraft}
            lastPrompt={lastPrompt(
              turns.map((t) => t.userText),
              [CONTINUE_PROMPT, CARRY_ON_PROMPT, COMPACT_PROMPT, ...COMMANDS.map((c) => c.prompt ?? '').filter(Boolean)],
            )}
            onSend={send}
            onCommand={command}
            without={engine === 'primnox' ? undefined : NOT_FOR_ENGINES}
            onRemember={(text) =>
              api
                .codeRemember(session.id, text)
                .then((r) => {
                  setActionError(null);
                  setInfo(`Added to ${r.file}: “${text}”. Primnox follows it from the next request.`);
                })
                .catch((e) => setActionError(codeError(e)))
            }
            running={!!running}
            // A stop that failed looked like one that worked while the request ran on.
            onStop={() => running && code.cancel(running.id).catch((e) => setActionError(`Could not stop it. ${codeError(e)}`))}
            onRewind={() => {
              const last = [...turns].reverse().find((t) => isFinal(t.status));
              if (last) setRewindTurn(last.id);
            }}
            mode={mode}
            onMode={setMode}
            autoFocus
            placeholder={
              running
                ? `${worker} is working. Type to steer it…`
                : mode === 'plan'
                  ? `Describe what to plan in ${baseName(session.folder)}…`
                  : // The hint wrapped onto a second line in a phone's box; the keys still work there.
                    // A project of its own is named from the first request: "…done in Make a web page" is no sentence.
                    turns.length ? 'Ask for a change…' : `Describe a change in ${baseName(session.folder)}…`
            }
            leading={
              // Here only: the folder was named in the bar as well, and in the sidebar, and the title was cut for it.
              <FolderMenu
                sessionId={session.id}
                folder={session.folder}
                vscode={vscode}
                onError={setActionError}
                // Primnox runs the check when it has done the work itself (kernel/scheduler.py).
                withCheck={engine === 'primnox'}
                onCheck={(c) => {
                  setCheck((v) => (v ? { ...v, command: c } : v));
                  setInfo(c ? `Primnox will run ${c} after it changes files, and fix what it reports.` : 'The check after changes is off.');
                }}
              >
                <Button appearance="subtle" size="small" icon={<PnxFolder16 />} title={session.folder} aria-label={`Folder: ${baseName(session.folder)}`}>
                  {cramped ? undefined : <span className={styles.chipText}>{baseName(session.folder)}</span>}
                </Button>
              </FolderMenu>
            }
            trailing={
              <>
                {/* Only when it matters: "54%" and "12.9k" said nothing to anybody the rest of the time (More has both). */}
                {ctxPct >= 70 && ctxChip}
                {engine === 'primnox' ? (
                  <>
                    <span className={effort === 'auto' ? styles.unseen : undefined}>
                      <EffortPicker effort={effort} onChange={setEffort} />
                    </span>
                    <ModelPicker onManage={onManageModels} />
                  </>
                ) : (
                  <EngineOptions sessionId={session.id} engine={engine} settled={settled} onError={setActionError} />
                )}
              </>
            }
          />
          {statusLine && (
            <Caption1 className={styles.hint} data-testid="code-status-line">{statusLine}</Caption1>
          )}
        </div>
      </div>
      {artifactId && (
        <div className={paneOverlay ? styles.artifactDock : styles.artifactBeside}>
          <ArtifactPanel id={artifactId} onClose={() => setArtifactId(null)} resizable={!paneOverlay} focusToken={artifactFocus} />
        </div>
      )}
      {tasksOpen && !artifactId && <TasksPane turns={turns} overlay={paneOverlay} onClose={() => setTasksOpen(false)} />}
      {browserOpen && !artifactId && <BrowserPane key={shared.open || shared.opening ? 'shared' : browserStart} session={session.id} shared={shared} start={browserStart} changed={pageChanged} overlay={paneOverlay} suggestions={urls} onClose={() => setBrowserOpen(false)} />}
    </div>
    </SayContext.Provider>
    </FolderContext.Provider>
  );
}

/* Look-around steps of a finished request, as one line that opens. */
function ExploredRow({ summary, count, children }: { summary: string; count: number; children: React.ReactNode }) {
  const styles = useStyles();
  const [open, setOpen] = useState(false);
  return (
    <div data-jump="tool">
      <button type="button" className={styles.explored} aria-expanded={open} onClick={() => setOpen((o) => !o)}>
        <PnxCheckCircleFilled16 className={styles.ok} />
        <Body1 className={styles.exploredText}>{summary}</Body1>
        <Caption1 className={styles.exploredCount}>{count} steps</Caption1>
        <PnxChevronRight12 className={mergeClasses(styles.groupChevron, open && styles.groupChevronOpen)} />
      </button>
      {open && <div className={mergeClasses(styles.exploredBody, 'pnx-flow')}>{children}</div>}
    </div>
  );
}

const FRESH_MS = 8000;

/* Sent by Continue after Stop. The stopped reply is in the history, so the
   model can see where it was. */
const CONTINUE_PROMPT = 'Continue from where you stopped.';
const CARRY_ON_PROMPT = 'Go on with what is still open on your list.';

/** How long the large drop is up over it. */
const STAGE_SECS = 150;

/* The line under a request while Code works, as Claude shows it: a loader,
   what it is doing in words, the time so far, and the task list under it
   (› folds it). Only the words are announced (tracker 2.8): the seconds in a
   status region were read out again every second. */

function LiveLine({ loader, label, secs, tasks, used }: { loader: JSX.Element; label: string; secs: number; tasks: Task[]; /** What it is at, for the drop to reach out to. None while it waits to start. */ used?: Used[] }) {
  const styles = useStyles();
  const dressed = useDressed();
  const { done, of } = tally(tasks);
  return (
    <div className={styles.live}>
      {/* As in a chat (ChatView.tsx), where there is no list to look at. A job here can take an hour, and moves for less. */}
      {dressed && used && !tasks.length && secs < STAGE_SECS && <ThinkStage used={used} />}
      <WorkLine
        mark={loader}
        label={`${label}…`}
        secs={secs}
        note={of ? `${done}/${of}` : undefined}
        steps={!tasks.length ? undefined : dressed ? <TaskThread tasks={tasks} /> : <div className={styles.liveTasks}><TaskList tasks={tasks} animate /></div>}
        stepsName="the task list"
        startOpen
      />
      <Caption1 className={styles.liveHint} aria-hidden="true">
        Esc to stop
      </Caption1>
    </div>
  );
}

/* What you asked. A slash command's request shows as the command, with the
   prompt it sent behind "Show prompt". */
function YouText({ text, compact, hidden }: { text: string; compact: boolean; hidden?: CodeTurn['hidden'] }) {
  const styles = useStyles();
  const [full, setFull] = useState(false);
  const label = useMemo(() => (compact ? null : commandLabel(text)), [text, compact]);
  if (compact) return <Body1 className={styles.you}>Summarise this session to continue in a fresh one.</Body1>;
  if (!label && wordCount(text) === 'many') return <LongRequest text={text} hidden={hidden} />;
  if (!label) return <div className="pnx-you" data-words={wordCount(text)}><Body1 className="pnx-you-words" block style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}><HiddenWords text={text} hidden={hidden} /></Body1></div>;
  return (
    <div className={styles.you}>
      <span className={styles.youCmd}>/{label.name}</span>
      {label.detail && <span className={styles.youDetail}>{label.detail}</span>}
      <Button appearance="transparent" size="small" className={styles.youMore} aria-expanded={full} onClick={() => setFull((f) => !f)}>
        {full ? 'Hide prompt' : 'Show prompt'}
      </Button>
      {!full && <HiddenNote hidden={hidden} open={false} onToggle={() => setFull(true)} />}
      {full && <Caption1 className={styles.youFull}><HiddenWords text={text} hidden={hidden} /></Caption1>}
    </div>
  );
}

/* A brief pasted into Code (a spec, a list of requirements) was set as raw
   text in a grey box that filled the first screen: `# Build FREQUENCY` and
   all. It reads as what it is, formatted, and folds to its first lines. */
const REQUEST_FOLD_PX = 240;

function LongRequest({ text, hidden }: { text: string; hidden?: CodeTurn['hidden'] }) {
  const styles = useStyles();
  // As it was typed, with its bars, in place of the page it is set out as.
  const [exact, setExact] = useState(false);
  const body = useRef<HTMLDivElement>(null);
  const fold = useFold(body, text, () => REQUEST_FOLD_PX);
  const folded = fold.folded && !exact;
  return (
    <div className={mergeClasses('pnx-you', styles.request)} data-words="many">
      <div ref={body} className={mergeClasses(styles.requestBody, folded && styles.requestFolded)}>
        {exact ? <Body1 block style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}><HiddenWords text={text} hidden={hidden} /></Body1> : <MarkdownMessage text={text} />}
      </div>
      <HiddenNote hidden={hidden} open={exact} onToggle={() => setExact((x) => !x)} />
      {fold.folds && !exact && (
        <Button appearance="transparent" size="small" className={styles.requestMore} aria-expanded={!fold.folded} onClick={fold.toggle}>
          {fold.folded ? 'Show the whole request' : 'Show less'}
        </Button>
      )}
    </div>
  );
}

const FOCUS_KEY = 'primnox.code.focus';
const STEPS_KEY = 'pnx.code.everyStep';

/** A worktree's project: a race, a batch or a session of its own is listed with the project it works on. */
export const projectOf = (folder: string) => folder.replace(/[\\/]\.primnox[\\/]worktrees[\\/][^\\/]+[\\/]?$/i, '');

/** Exported for its test. */
export function TurnBlock({
  turn,
  focused,
  everyStep = false,
  coverId,
  coverTitle,
  newest = true,
  onAnswer,
  onRetry,
  onOtherModel,
  onComment,
  onOpenFile,
  onOpenArtifact,
  activeArtifact,
  onFork,
  onRewind,
  onContinue,
  onReview,
  checkOffer,
  onSeePage,
}: {
  turn: CodeTurn;
  /** /focus: the request and its answer, without the steps between. */
  focused?: boolean;
  /** Steps open from the start (More › Show every step). */
  everyStep?: boolean;
  /** The session's first request, whose words are its head (desk/Cover.tsx). */
  coverId?: string;
  /** The session's name: the head instead, when the first request is a long brief. */
  coverTitle?: string;
  /** The last request: only it offers to try a failure again; later ones went on without it. */
  newest?: boolean;
  onAnswer: (jobId: string, choice: string, text?: string) => Promise<unknown>;
  onRetry: () => void;
  /** Set on the last request, once finished: goes on with another saved model. */
  onOtherModel?: (profile: string) => void;
  onComment: (path: string, line: string, note: string) => void;
  onOpenFile: (path: string, line?: number) => void;
  onOpenArtifact: (id: string) => void;
  activeArtifact: string | null;
  /** Set when the request has finished: a new session with the conversation up to here. */
  onFork?: () => void;
  /** Set when the request changed files that can be put back. */
  onRewind?: () => void;
  /** Set on the last request when it was stopped: picks up where it left off. */
  onContinue?: () => void;
  /** Set on the newest finished request that changed files: its changes card opens the Changes pane. */
  onReview?: () => void;
  /** No check after changes yet, and the project has one to offer (CheckDialog). */
  checkOffer?: CheckOffer;
  onSeePage?: () => void;
}) {
  const styles = useStyles();
  const live = !isFinal(turn.status);
  useTick(live);
  const waiting = turn.items.some(
    (it) => (it.k === 'permission' && !it.resolved) || (it.k === 'question' && !it.answered),
  );
  const secs = Math.max(0, Math.round((Date.now() - (turn.startedAt || Date.now())) / 1000));
  /* Which request a Rewind or Fork belongs to: a long session had a dozen
     buttons all called "Rewind", the same to a screen reader. */
  const gist = useMemo(() => {
    const first = turn.userText.replace(/^#+\s*/, '').split('\n').find((l) => l.trim()) ?? '';
    return first.length > 48 ? `${first.slice(0, 47).trimEnd()}…` : first.trim();
  }, [turn.userText]);
  /* The task list is rewritten as the work goes; one row per rewrite was a
     column of "Tasks". Only the newest stays, and none while the live list
     under the working line shows it. */
  const lastPlan = turn.items.reduce((at, it, i) => (it.k === 'tool' && it.name === 'code_plan' ? i : at), -1);
  const { items: thought, thoughts } = gatherThinking(
    turn.items.filter((it, i) => !(it.k === 'tool' && it.name === 'code_plan') || (i === lastPlan && !live)),
  );
  const every = foldAllowed(thought);
  const answer = every.reduce((at, it, i) => (it.k === 'text' ? i : at), -1);
  /* What was done goes in one line that opens (code/plainWords.ts), and under it only what is for the
     reader: what was made, what needs an answer, and what Primnox said last. Every step, diff and
     remark on the way used to be drawn one under another, and nobody could tell what was going on. */
  const lastStep = every.reduce((at, it, i) => (it.k === 'tool' || (it.k === 'permission' && !!it.resolved && it.resolved !== 'deny') ? i : at), -1);
  const forReader = (it: Item, i: number) =>
    i > lastStep || i === answer || it.k === 'artifact' || it.k === 'files' || it.k === 'note' || it.k === 'notice' ||
    // What you were asked, until you answer; and what you said no to, or nothing told you it wasn't done.
    (it.k === 'permission' && (!it.resolved || it.resolved === 'deny')) || (it.k === 'question' && !it.answered);
  // What still needs an answer is never put away with the steps.
  const shown = focused
    ? every.filter((it, i) => (i === answer && !live) || (it.k === 'permission' && !it.resolved) || (it.k === 'question' && !it.answered))
    : every.filter(forReader);
  const steps = focused ? [] : every.filter((it, i) => !forReader(it, i));
  const did = workSaid(turn.items, live);
  /* A turn you just sent, or one still running, has its steps rise in as
     they arrive (styles/motion.css); an opened session's history is still. */
  const fresh = live || (turn.startedAt > 0 && Date.now() - turn.startedAt < FRESH_MS);
  return (
    <article data-turn={turn.id} className={mergeClasses(styles.turn, fresh && 'pnx-reply-in')}>
      {turn.userText && (
        <div className={styles.youWrap} data-jump="prompt">
          {(() => {
            /* Every session opens on its desk colour. A short first request is
               its head; a long brief (a pasted spec) is read below a head that
               carries the session's name, as its tile on the desk does. */
            const plain = !!coverId && !isCompactTurn(turn) && !commandLabel(turn.userText);
            const long = wordCount(turn.userText) === 'many';
            const title = coverTitle?.trim();
            if (plain && !long) return <Cover id={coverId!} text={turn.userText} hidden={turn.hidden} />;
            const you = <YouText text={turn.userText} compact={isCompactTurn(turn)} hidden={turn.hidden} />;
            if (plain && title && wordCount(title) !== 'many')
              return (
                <>
                  <Cover id={coverId!} text={title} titled />
                  {you}
                </>
              );
            return you;
          })()}
          {!!turn.sent?.length && <YouSent files={turn.sent} />}
          {(onFork || onRewind) && (
            <div className={mergeClasses('pnx-turn-actions', styles.turnActions)}>
              {onRewind && (
                <Tooltip content="Go back to before this request: its file changes, the conversation, or both" relationship="description">
                  <Button appearance="subtle" size="small" icon={<PnxUndo16 />} onClick={onRewind} aria-label={`Rewind to before “${gist}”`}>
                    Rewind
                  </Button>
                </Tooltip>
              )}
              {onFork && (
                <Tooltip content="A new session with the conversation up to here" relationship="description">
                  <Button appearance="subtle" size="small" icon={<PnxBranch16 />} onClick={onFork} aria-label={`Fork from “${gist}”`}>
                    Fork
                  </Button>
                </Tooltip>
              )}
            </div>
          )}
        </div>
      )}
      <div className={mergeClasses(styles.steps, fresh && 'pnx-flow')}>
        {!focused && did && (steps.length > 0 || thoughts) && (
          <StepsDone said={did} startOpen={everyStep}>
            <div className={styles.stepList}>
              {thoughts && <Thinking text={thoughts} />}
              {foldExploration(steps).map((e) =>
                e.kind === 'explored' ? (
                  <ExploredRow key={`x${e.start}`} summary={e.summary} count={e.items.length}>
                    {e.items.map((it, j) => (
                      <ItemView key={j} item={it} last={false} live={false} onAnswer={onAnswer} onComment={onComment} onOpenFile={onOpenFile} onOpenArtifact={onOpenArtifact} activeArtifact={activeArtifact} />
                    ))}
                  </ExploredRow>
                ) : (
                  <ItemView key={e.index} item={e.item} last={false} live={live} onAnswer={onAnswer} onComment={onComment} onOpenFile={onOpenFile} onOpenArtifact={onOpenArtifact} activeArtifact={activeArtifact} />
                ),
              )}
            </div>
          </StepsDone>
        )}
        {shown.map((item, i) => (
          <ItemView
            key={every.indexOf(item)}
            item={item}
            last={i === shown.length - 1}
            live={live}
            onAnswer={onAnswer}
            onComment={onComment}
            onOpenFile={onOpenFile}
            onOpenArtifact={onOpenArtifact}
            activeArtifact={activeArtifact}
          />
        ))}
        {live && !waiting && (() => {
          /* Reading code shows its mood (C1–C5, the user's picks): focused,
             curious, investigating, eager or satisfied, from what the steps
             around the read say. Anything else: Q2 queued, T4 working. */
          const facts = readingFacts(turn.items);
          const mood = facts ? codeMoodFor(facts) : null;
          // What it's doing, in words (code/nowDoing.ts): the active task, else the running step.
          const doing = turn.status === 'queued' ? null : nowDoing(turn.items);
          const label = turn.status === 'queued' ? 'Waiting to start' : doing ?? (mood ? CODE_MOOD_LABEL[mood] : 'Working');
          return (
            <LiveLine
              loader={
                mood ? (
                  <CodeReadLoader mood={mood} scale={0.42} />
                ) : turn.status === 'queued' ? (
                  <QueuedLoader />
                ) : (
                  <StepGlyph kind={runningKind(turn.items) ?? 'think'} className={styles.liveGlyph} />
                )
              }
              label={label}
              secs={secs}
              tasks={turnTasks(turn.items)}
              used={turn.status === 'queued' ? undefined : turn.items.flatMap((it, i) => { const words = it.k === 'tool' ? toolPhrase(it) : null; return it.k === 'tool' && words ? [{ key: String(i), words, done: it.status !== 'running' }] : []; })}
            />
          );
        })()}
        {!live && onReview && <ChangesCard items={turn.items} onReview={onReview} onUndo={onRewind} onOpenFile={onOpenFile} onSeePage={onSeePage} fresh={fresh} offer={checkOffer} />}
        {turn.status === 'cancelled' && (
          <div className={styles.resolved}>
            <Caption1>{turn.items.length ? 'Stopped — this request is unfinished.' : 'Stopped before starting.'}</Caption1>
            {onContinue && (
              <Button size="small" appearance="subtle" className="pnx-pop" icon={<PnxRefresh16 />} onClick={onContinue}>
                Continue
              </Button>
            )}
          </div>
        )}
        {onOtherModel && !live && turn.items.some((it) => it.k === 'notice' && it.code === 'check_failing') && <StrongerModel onChoose={onOtherModel} />}
        {turn.status === 'failed' && turn.error && (
          <MessageBar intent="error" layout="multiline" data-jump="error">
            <MessageBarBody>{turn.error.message}</MessageBarBody>
            {turn.error.retryable && newest && (
              <Button size="small" icon={<PnxRefresh16 />} onClick={onRetry}>
                Retry
              </Button>
            )}
          </MessageBar>
        )}
      </div>
    </article>
  );
}

/* What the request changed, at its end (as Codex sums up a task): the files
   with their line counts, each opening the file; Review opens the Changes
   pane; Undo is Rewind, which lists the files it would put back first. */
type CheckOffer = { command: string; onYes: () => void; onNo: () => void };

function ChangesCard({
  items,
  onReview,
  onUndo,
  onOpenFile,
  onSeePage,
  fresh,
  offer,
}: {
  items: Item[];
  onReview: () => void;
  onUndo?: () => void;
  onOpenFile: (path: string) => void;
  /** There is a web page to look at. */
  onSeePage?: () => void;
  fresh: boolean;
  offer?: CheckOffer;
}) {
  const styles = useStyles();
  const { files } = useMemo(() => turnChanges(items), [items]);
  if (!files.length) return null;
  const SHOWN = 6;
  return (
    <section className={mergeClasses(styles.changed, fresh && 'pnx-pop')} aria-label="Changes in this request">
      <div className={styles.changedHead}>
        <PnxDocumentEdit16 />
        <span className={styles.changedTitle}>
          <Body1Strong>
            {files.length} file{files.length === 1 ? '' : 's'} changed
          </Body1Strong>
        </span>
        {onUndo && (
          <Tooltip content="Put these files back as they were before this request" relationship="description">
            <Button size="small" appearance="subtle" icon={<PnxUndo16 />} onClick={onUndo}>
              Undo
            </Button>
          </Tooltip>
        )}
        <Button size="small" appearance={onSeePage ? 'subtle' : 'secondary'} onClick={onReview}>
          See what changed
        </Button>
        {onSeePage && (
          <Button size="small" appearance="primary" icon={<PnxGlobe16 />} onClick={onSeePage}>
            See the page
          </Button>
        )}
      </div>
      <div className={styles.changedList}>
        {files.slice(0, SHOWN).map((f) => {
          const cut = f.path.lastIndexOf('/');
          return (
            <button key={f.path} type="button" className={styles.changedFile} onClick={() => onOpenFile(f.path)} title={`Open ${f.path}`}>
              <span className={styles.changedPath}>
                {cut > 0 && <span className={styles.changedDir}>{f.path.slice(0, cut + 1)}</span>}
                {f.path.slice(cut + 1)}
              </span>
              <span className={styles.changedWords}>
                {changeSaid(f)}
              </span>
            </button>
          );
        })}
        {files.length > SHOWN && <Caption1 className={styles.changedMore}>and {files.length - SHOWN} more</Caption1>}
      </div>
      {offer && (
        <div className={mergeClasses(styles.changedOffer, 'pnx-pop')}>
          <PnxShield16 />
          <Caption1 className={styles.changedOfferText}>
            <span title={offer.command}>Test the project after every change, and fix what breaks?</span>
          </Caption1>
          <span className={styles.changedOfferActions}>
            <Button size="small" appearance="primary" onClick={offer.onYes}>
              Yes
            </Button>
            <Button size="small" appearance="subtle" onClick={offer.onNo}>
              Not now
            </Button>
          </span>
        </div>
      )}
    </section>
  );
}

function ItemView({
  item,
  last,
  live,
  onAnswer,
  onComment,
  onOpenFile,
  onOpenArtifact,
  activeArtifact,
}: {
  item: Item;
  last: boolean;
  live: boolean;
  onAnswer: (jobId: string, choice: string, text?: string) => Promise<unknown>;
  onComment: (path: string, line: string, note: string) => void;
  onOpenFile: (path: string, line?: number) => void;
  onOpenArtifact: (id: string) => void;
  activeArtifact: string | null;
}) {
  const styles = useStyles();
  switch (item.k) {
    case 'text': {
      /* Text around a tool block can be the block's own leftovers: a bare
         ``` the runtime did not strip drew as an empty code box. */
      const said = stripToolEcho(item.text);
      return said.replace(/`/g, '').trim() ? <div className={styles.said}><MarkdownMessage text={said.trim()} streaming={live && last} /></div> : null;
    }
    case 'thinking':
      return <Thinking text={item.text} />;
    case 'tool':
      return item.name === 'code_plan' ? <PlanStep item={item} /> : <ToolStep item={item} live={live} onComment={onComment} onOpenFile={onOpenFile} />;
    case 'note':
      return (
        <div className={styles.note}>
          <Body1 className={styles.noteText}>{item.text}</Body1>
          <Caption1 className={styles.emptyTip}>{item.delivered ? 'Read while working' : 'Waiting for the current step'}</Caption1>
        </div>
      );
    case 'permission':
      return <PermissionCard item={item} onAnswer={onAnswer} expired={!live} />;
    case 'question':
      return <QuestionPrompt question={item} onAnswer={onAnswer} />;
    case 'notice':
      return (
        <Caption1 className={styles.notice}>
          <PnxWarning16 /> {item.text}
        </Caption1>
      );
    case 'artifact':
      return (
        <ArtifactCard
          id={item.id}
          title={item.title}
          kind={item.kind}
          language={item.language}
          version={item.version}
          active={activeArtifact === item.id}
          onOpen={onOpenArtifact}
        />
      );
    case 'files':
      return (
        <div className={styles.files}>
          {item.files.map((f) => (
            <Button
              key={f.id}
              as="a"
              href={`${api.assetUrl(f.id)}?latest=1`}
              size="small"
              appearance="outline"
              icon={<PnxDocument16 />}
            >
              {f.name}
            </Button>
          ))}
        </div>
      );
    default:
      return null;
  }
}

/** The files your request went with, under its words. */
function YouSent({ files }: { files: SentFile[] }) {
  const styles = useStyles();
  const [seen, setSeen] = useState<PreviewTarget | null>(null);
  return (
    <div className={styles.youSent}>
      <SentFiles files={files} onOpen={(id, name) => setSeen({ id, name })} />
      <FilePreviewDialog target={seen} onClose={() => setSeen(null)} siblings={files} onNavigate={setSeen} />
    </div>
  );
}

function Thinking({ text }: { text: string }) {
  const styles = useStyles();
  const [open, setOpen] = useState(false);
  return (
    <div className={styles.step}>
      <button type="button" className={mergeClasses(styles.stepRow, styles.stepButton)} onClick={() => setOpen((o) => !o)} aria-expanded={open}>
        <span className={styles.chevron}>{open ? <PnxChevronDown16 /> : <PnxChevronRight16 />}</span>
        <Caption1 className={styles.thinking}>Thinking</Caption1>
      </button>
      {open && <Caption1 className={mergeClasses(styles.stepBody, styles.thinking)}>{text.trim()}</Caption1>}
    </div>
  );
}

/* How a step reads in the transcript: a verb, what it acted on, and how it
   went. Tools outside the code_* set read as their own names. */
function describe(item: ToolItem): { verb: string; target: string; icon: JSX.Element } {
  const a = item.args ?? {};
  // While it runs, what it is doing; then what it did (code/plainWords.ts). The path or the command is its tooltip.
  const verb = item.status === 'running' ? toolPhrase(item) ?? stepSaid(item) : item.status === 'error' && !cameBackWrong(item) ? `${stepSaid(item)}: didn’t work` : stepSaid(item);
  const of = (target: unknown, icon: JSX.Element) => ({ verb, target: String(target ?? ''), icon });
  const terminal = <PnxTerminal20 style={{ width: 16, height: 16 }} />;
  switch (item.name) {
    case 'code_read':
      return of(a.path, <PnxDocument16 />);
    case 'code_list':
    case 'code_map':
    case 'code_add_folder':
      return of(a.pattern || a.path || a.folder, <PnxFolder16 />);
    case 'code_search':
      return of(a.pattern, <PnxSearch16 />);
    case 'code_edit':
    case 'code_write':
      return of(a.path, <PnxDocumentEdit16 />);
    case 'code_run':
      return of(a.command, terminal);
    case 'code_output':
    case 'code_stop':
      return of(a.id, terminal);
    case 'code_batch':
      return of(a.goal, <PnxPeople16 />);
    case 'code_agent':
      return of(Array.isArray(a.tasks) ? a.tasks.map((t: unknown) => (typeof t === 'string' ? t : String((t as { task?: string })?.task ?? ''))).join(' · ') : a.tasks, <PnxPeople16 />);
    case 'code_check':
      return of('', <PnxShield16 />);
    case 'code_browser':
      return of(a.url, <PnxGlobe16 />);
    case 'code_page':
      return of(item.summary || pageDoing(a), <PnxGlobe16 />);      // "Click “Save”", where the call only had its number
    default:
      return of('', item.name.startsWith('artifact_') ? <PnxDocument16 /> : <PnxSearch16 />);
  }
}

/* A code_plan call: the task list as it stood then, folded to one line once
   it is not the newest step. */
function PlanStep({ item }: { item: ToolItem }) {
  const styles = useStyles();
  const [open, setOpen] = useState(false);
  const tasks = parseSteps(item.args?.steps);
  const { done, of } = tally(tasks);
  const active = tasks.find((t) => t.status === 'active');
  return (
    <div className={styles.planStep}>
      <button type="button" className={mergeClasses(styles.stepRow, styles.stepButton)} aria-expanded={open} onClick={() => setOpen((o) => !o)}>
        <span className={styles.stepIcon}>
          <TaskIcon status={done === of ? 'done' : active ? 'active' : 'todo'} />
        </span>
        <span className={styles.verb}>Tasks</span>
        <span className={styles.target} style={{ fontFamily: 'inherit' }}>
          {active ? active.text : done === of ? 'All done' : `${of} ${of === 1 ? 'step' : 'steps'}`}
        </span>
        <span className={styles.summary}>
          {done}/{of}
        </span>
        <span className={styles.chevron}>{open ? <PnxChevronDown16 /> : <PnxChevronRight16 />}</span>
      </button>
      {open && (
        <div className={styles.stepBody}>
          <TaskList tasks={tasks} />
        </div>
      )}
    </div>
  );
}

/* The first changed line of a diff ("@@ -a,b +c,d @@" → c), to open the file there. */
function firstLine(diff: string | undefined): number | undefined {
  const m = diff?.match(/^@@ -\d+(?:,\d+)? \+(\d+)/m);
  return m ? Number(m[1]) : undefined;
}

function ToolStep({
  item,
  live = false,
  onComment,
  onOpenFile,
}: {
  item: ToolItem;
  /** In a request still running: a step that lands now draws its check on. */
  live?: boolean;
  onComment: (path: string, line: string, note: string) => void;
  onOpenFile: (path: string, line?: number) => void;
}) {
  const styles = useStyles();
  const { verb, target, icon } = describe(item);
  const wrong = item.name === 'code_run' && cameBackWrong(item);
  const filePath =
    (item.name === 'code_read' || item.name === 'code_edit' || item.name === 'code_write') && item.status === 'success'
      ? String(item.args?.path ?? item.path ?? '')
      : '';
  const isChange = item.name === 'code_edit' || item.name === 'code_write';
  const isRun = item.name === 'code_run';
  const hasBody = (isChange && !!item.diff) || (item.output.length > 0) || (isRun && item.status !== 'running');
  /* Diffs open while the request runs: they are what the reader wants to
     check. Opened later, a finished session was every file it ever wrote in
     full, one after another (FREQUENCY: package.json, tsconfig.json, …), so
     there only a small edit stays open; the rest are a press away, and the
     changes card reviews them all. Command output opens while it runs, and
     when it failed in the request still going. */
  const [open, setOpen] = useState<boolean | null>(null);
  const fromSummary = item.summary?.match(/\+(\d+)\s*[−-](\d+)/);
  const counts = fromSummary ? { added: Number(fromSummary[1]), removed: Number(fromSummary[2]) } : isChange ? diffCounts(item.diff) : null;
  // Closed until it is asked for, but for a command still printing: whoever opened the steps chooses which to read.
  const shownOpen = open ?? (isRun && item.status === 'running');

  // Animated while it runs (StepGlyph, per kind of step); then a check that
  // draws itself on, a cross that shakes, or a shield for a step a rule
  // blocked, animated only for steps that land now.
  const status =
    item.status === 'running' ? (
      <StepGlyph kind={stepKind(item.name, item.args, item)} />
    ) : item.status === 'success' && !wrong ? (
      <StepDone className={live ? undefined : 'pnx-sg-still'} />
    ) : item.blocked ? (
      <StepBlocked className={live ? undefined : 'pnx-sg-still'} />
    ) : (
      <StepFailed className={live ? undefined : 'pnx-sg-still'} />
    );

  const row = (
    <>
      <span className={styles.stepIcon}>{status}</span>
      <span className={styles.stepIcon}>{icon}</span>
      <span className={styles.stepSaid} title={target || undefined}>{verb}</span>
      <span className={styles.summary}>
        {counts ? (
          changeSaid({ path: '', ...counts })
        ) : (
          shortSummary(item)
        )}
      </span>
      {hasBody && <span className={styles.chevron}>{shownOpen ? <PnxChevronDown16 /> : <PnxChevronRight16 />}</span>}
    </>
  );

  const openButton = filePath ? (
    <Tooltip content="Preview the file" relationship="label">
      <Button
        className={mergeClasses('pnx-step-open', styles.stepOpen)}
        appearance="subtle"
        size="small"
        icon={<PnxOpen16 />}
        onClick={() => onOpenFile(filePath, item.name === 'code_read' ? Number(item.args?.offset) || undefined : firstLine(item.diff))}
      />
    </Tooltip>
  ) : null;
  return (
    <div className={styles.step} data-jump="tool">
      <div className={styles.stepHead}>
        {hasBody ? (
          <button
            type="button"
            className={mergeClasses(styles.stepRow, styles.stepButton, styles.stepGrow)}
            aria-expanded={shownOpen}
            onClick={() => setOpen(!shownOpen)}
          >
            {row}
          </button>
        ) : (
          <div className={mergeClasses(styles.stepRow, styles.stepGrow)}>{row}</div>
        )}
        {openButton}
      </div>
      {hasBody && shownOpen && (
        <div className={styles.stepBody}>
          {isChange && item.diff ? (
            <DiffView text={item.diff} onComment={(line, note) => onComment(String(item.args?.path ?? item.path ?? ''), line, note)} />
          ) : (
            <Output
              lines={[
                // The row says what it was for; the command itself is in here.
                ...(isRun ? [`$ ${String(item.args?.command ?? '')}`] : []),
                ...(item.output.length ? item.output : [item.status === 'running' ? '' : '(no output)']),
              ]}
            />
          )}
        </div>
      )}
    </div>
  );
}

function shortSummary(item: ToolItem): string {
  if (item.status === 'running') return '';
  const s = item.summary ?? '';
  if (item.name === 'code_run' && (item.status === 'success' || cameBackWrong(item))) return cameBackWrong(item) ? 'ended with a problem' : '';
  // What it found, what a check said, and why a step failed. The rest repeats the sentence beside it.
  if (item.status === 'success' && item.name !== 'code_search' && item.name !== 'code_check') return '';
  return s.length > 64 ? `${s.slice(0, 63)}…` : s;
}

function Output({ lines, copyLabel = 'Copy output' }: { lines: string[]; copyLabel?: string }) {
  const styles = useStyles();
  const ref = useRef<HTMLPreElement>(null);
  useLayoutEffect(() => {
    if (ref.current) ref.current.scrollTop = ref.current.scrollHeight;
  }, [lines.length]);
  return (
    <CopyCorner text={lines.join('\n')} label={copyLabel}>
      <pre className={styles.pre} ref={ref} aria-label="Output">
        {lines.map((l, i) => (
          <div key={i} className={styles.outputLine}>
            {l || ' '}
          </div>
        ))}
      </pre>
    </CopyCorner>
  );
}

const RESOLVED: Record<string, string> = {
  allow_once: 'Allowed once',
  allow_turn: 'Allowed for this turn',
  allow_auto: 'Allowed',
  allow_always: 'Always allowed',
  allow_site: 'Allowed on this site',
  deny: 'Not allowed',
};

export function PermissionCard({
  item,
  onAnswer,
  expired = false,
}: {
  item: PermissionItem;
  onAnswer: (id: string, choice: string) => Promise<unknown>;
  /** The request ended (stopped, failed, interrupted) before anyone answered: nothing is waiting any more. */
  expired?: boolean;
}) {
  const styles = useStyles();
  const [busy, setBusy] = useState(false);
  /* What is asked, and under it what else there is to know ("This is outside the project folder."). */
  const [head, ...more] = item.detail.split('\n\n');
  const title =
    item.action === 'code_run'
      ? /: (.+)$/.test(head)
        ? `${head.replace(/^[^:]*: /, '').replace(/\.$/, '')}?`
        : 'Run this command?'
      : item.action === 'code_edit' || item.action === 'code_write'
        ? `${head.replace(/^(Edit|Write) (.+)$/, (_, how: string, path: string) => `${how === 'Edit' ? 'Change' : 'Write'} ${path.split(/[\\/]/).pop()}`) || 'Change a file'}?`
        : item.action === 'code_batch'
          ? `${item.detail.replace(/ at once for: [\s\S]*$/, '') || 'Start these sessions'}?`
          : item.action === 'code_add_folder'
            ? 'Add this folder to the session?'
            : item.action === 'agent_step'      // another agent's, which has said what it is (coding/antigravity.py)
              ? head.endsWith('?') ? head : `Allow “${head}”?`
              : item.action === 'code_page' || item.action === 'code_browser'      // its own question, which names the site (coding/browser.py)
                ? head
                : `Allow ${item.action.replace(/_/g, ' ')}?`;
  const isDiff = !!item.code && /^(---|\+\+\+|@@)/m.test(item.code);
  const folder = useContext(FolderContext);
  const risk = item.action === 'code_run' && item.code ? riskOf(item.code) : null;

  if (!item.resolved && expired) {
    return (
      <Caption1 className={styles.resolved}>
        <PnxDismissCircleFilled16 className={styles.bad} />
        Not answered · {title.replace(/\?$/, '')}
      </Caption1>
    );
  }
  if (item.resolved) {
    const ok = item.resolved !== 'deny' && !item.resolved.startsWith('__');
    return (
      <Caption1 className={styles.resolved}>
        {ok ? <PnxCheckCircleFilled16 className={styles.ok} /> : <PnxDismissCircleFilled16 className={styles.bad} />}
        {RESOLVED[item.resolved] ?? item.resolved} · {title.replace(/\?$/, '')}
      </Caption1>
    );
  }
  const answer = async (choice: string) => {
    setBusy(true);
    try {
      await onAnswer(item.id, choice);
    } finally {
      setBusy(false);
    }
  };
  const turnOption = item.options.find((o) => o.id === 'allow_turn');
  const alwaysOption = item.options.find((o) => o.id === 'allow_always');
  const siteOption = item.options.find((o) => o.id === 'allow_site');
  return (
    <div className="pnx-approve" data-danger={risk?.level === 'danger' || undefined} role="group" aria-label="Approval needed">
      <TileSkin colour={risk?.level === 'danger' ? COLOURS[4] : COLOURS[3]} seed={3} />
      <div className="pnx-approve-head">
        <b>{title}</b>
        {item.action === 'code_run' && folder && <span>in {baseName(folder)}</span>}
        {item.action === 'code_batch' && <span>{item.detail.replace(/^.*? at once for: /, '')}</span>}
      </div>
      {risk && (
        <Caption1 className={styles.riskLine}>
          <PnxWarning16 aria-hidden /> {risk.text}
        </Caption1>
      )}
      {!['code_edit', 'code_write', 'code_run', 'code_batch', 'agent_step', 'code_page', 'code_browser'].includes(item.action) && item.detail && (
        <Caption1>{item.detail}</Caption1>
      )}
      {(['code_edit', 'code_write', 'agent_step'].includes(item.action) || (item.action === 'code_run' && !risk)) && more.map((line) => <Caption1 key={line}>{line}</Caption1>)}
      {item.code && (isDiff ? <DiffView text={item.code} /> : <Output lines={item.code.split('\n')} copyLabel={item.action === 'code_run' ? 'Copy command' : undefined} />)}
      <div className={styles.cardActions}>
        {/* Not the inviting default when it could destroy something. */}
        <Button appearance={risk?.level === 'danger' ? 'secondary' : 'primary'} disabled={busy} onClick={() => answer('allow_once')}>
          {item.action === 'code_run' ? 'Run' : 'Allow'}
        </Button>
        {turnOption && (
          <Button disabled={busy} onClick={() => answer('allow_turn')}>
            Allow for this turn
          </Button>
        )}
        {siteOption && (
          <Button disabled={busy} onClick={() => answer('allow_site')}>
            {siteOption.label}
          </Button>
        )}
        {alwaysOption && (
          <Tooltip content="Runs without asking from now on in this session, with any arguments. Never when chained to another command." relationship="description">
            <Button disabled={busy} onClick={() => answer('allow_always')}>
              {alwaysOption.label}
            </Button>
          </Tooltip>
        )}
        <Button appearance="subtle" disabled={busy} onClick={() => answer('deny')}>
          Deny
        </Button>
      </div>
    </div>
  );
}

