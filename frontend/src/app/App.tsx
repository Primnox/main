import { matches } from './shortcutPrefs';
import { useNoFileNavigation } from '../lib/useNoFileNavigation';
import { Suspense, useEffect, useLayoutEffect, useRef, useState } from 'react';
import {
  Button,
  MessageBar,
  MessageBarActions,
  MessageBarBody,
  MessageBarTitle,
  Subtitle2,
  Tooltip,
  makeStyles,
  mergeClasses,
  Tab,
  TabList,
  tokens,
  useModalAttributes,
} from '@fluentui/react-components';
import { ConversationSkeleton, FluentRail, FluentTitleBar, GooSpinner, LiquidSelection, PnxDismiss, PnxPanelLeft20, PnxRefresh, type RailView } from '@primnox/ui';
import { useChat } from './data/useChat';
import { useLivePins } from './data/pinnedArtifacts';
import { PinnedArtifacts } from './PinnedArtifacts';
import { DeskContext, type DeskActions } from './desk/Desk';
import { placeOf, useDeskPins } from './desk/pins';
import { API, api } from '../lib/crs';
import { IS_REMOTE, IS_WEB } from '../lib/platform';
import { RemoteBar } from '../web/remote/RemoteBar';
import { ControlPanel } from './ControlPanel';
import { useControlMode, useMissedNotes, useShellRegistration } from './useControlMode';
import { GlobalSearch } from './GlobalSearch';
import { useAppStyle } from './appStyle';
import { RecentsPanel } from './RecentsPanel';
import { CodeRailSlot } from './CodeRailSlot';
import { EmptyState } from './PageChrome';
import { SafetyNet, Trouble } from './SafetyNet';
import { ArtifactPanel } from './artifactScreen';
import { ChatView } from './views/ChatView';
import { richMarkdown } from './richMarkdown';
import type { SettingsTab } from './views/SettingsView';
import { WellbeingReminder } from './WellbeingReminder';
import { EventReminder } from './EventReminder';
import { TodoView } from './views/TodoView';
import { BetaNotice } from '../web/BetaNotice';
import { openedAt, usePlace, type Place } from '../web/place';
import { SavingNotice } from '../web/SavingNotice';

/* Chat is what opens first; the other screens load when first visited, so the
   first paint does not wait for the code editor, settings and study screens. */
const CodeView = screen(() => import('./views/CodeView').then((m) => m.CodeView));
const ProjectsView = screen(() => import('./views/ProjectsView').then((m) => m.ProjectsView));
const MemoryView = screen(() => import('./views/MemoryView').then((m) => m.MemoryView));
const SkillsView = screen(() => import('./views/SkillsView').then((m) => m.SkillsView));
const NotesView = screen(() => import('./views/NotesView').then((m) => m.NotesView));
const CalendarView = screen(() => import('./views/CalendarView').then((m) => m.CalendarView));
const LibraryView = screen(() => import('./views/LibraryView').then((m) => m.LibraryView));
// For admins and managers, in Primnox Web and on the desktop.
const AdminView = screen(() => import('../web/AdminView').then((m) => m.AdminView));
const StudyView = screen(() => import('./views/StudyView').then((m) => m.StudyView));
const SettingsView = screen(() => import('./views/SettingsView').then((m) => m.SettingsView));
import { useWindowWidth } from './useWidth';
import { foldInto, glide, settleGlide, usePageIn } from '../lib/morph';
import { preloadWhenIdle, screen } from '../lib/screen';
import { inTauri } from '../lib/updates';

/* Below these window widths the rail and the context panel stop taking room
   from the conversation: the rail stays as icons (its full form opens over
   the page), and the context panel floats over the transcript. Side by side,
   at a half-screen window they left the conversation a 200px strip, and at
   phone width 79px. */
const RAIL_INLINE_MIN = 900;
/* The packaged app draws its own title bar; a browser window has one already. */
const IN_APP = inTauri();
const PANEL_INLINE_MIN = 1100;
/* Below this even the icon rail goes: at 375px its 68px was a fifth of the
   screen. The sidebar opens over the page from a button in the screen's own
   header instead. */
const RAIL_ICONS_MIN = 600;
/* How much of a chat's title an error heading quotes. */
const OPEN_ERROR_TITLE_MAX = 48;

/* Library's tabs. Lessons is Study: it opens by itself from a chat, and its
   lessons are kept here with everything else. */
/* Primnox Web keeps files and artifacts; the rest need the desktop's backend, and
   a tab that only says "not here" is worse than no tab. */
const LIBRARY_TABS: { view: RailView; label: string }[] = ([
  { view: 'library', label: 'Files' },
  { view: 'skills', label: 'Skills' },
  { view: 'notes', label: 'Notes' },
  { view: 'projects', label: 'Projects' },
  { view: 'calendar', label: 'Calendar' },
  { view: 'todo', label: 'To do' },
  { view: 'study', label: 'Lessons' },
] as { view: RailView; label: string }[]).filter((t) => !IS_WEB || t.view === 'library');

export function LibraryTabs({ active, onSelect }: { active: RailView; onSelect: (view: RailView) => void }) {
  const row = useRef<HTMLDivElement>(null);
  // In a narrow window the one that is open may be off the side: opened from Search or the desk, it was.
  useEffect(() => { row.current?.querySelector('[aria-selected="true"]')?.scrollIntoView?.({ block: 'nearest', inline: 'center' }); }, [active]);
  const dressed = useAppStyle() !== 'flat';
  if (LIBRARY_TABS.length < 2) return null;
  return (
    <TabList
      ref={row}
      className={dressed ? 'pnx-fade-x pnx-library-tabs' : 'pnx-fade-x'}
      selectedValue={active}
      onTabSelect={(_, d) => onSelect(d.value as RailView)}
      // Seven don't fit a phone or a narrow window, and the last three could not be got to.
      style={{ padding: '10px 28px 0', flex: 'none', overflowX: 'auto', scrollbarWidth: 'none' }}
      aria-label="Library"
    >
      {dressed && <LiquidSelection selector={'[aria-selected="true"]'} watch={active} keep="library" />}
      {LIBRARY_TABS.map((x) => (
        <Tab key={x.view} value={x.view}>
          {x.label}
        </Tab>
      ))}
    </TabList>
  );
}

const VIEW_TITLES: Record<RailView, string> = {
  chats: 'Chats',
  code: 'Code',
  projects: 'Projects',
  study: 'Study',
  memory: 'Memory',
  notes: 'Notes',
  calendar: 'Calendar',
  todo: 'To do',
  library: 'Library',
  skills: 'Skills',
  admin: 'Admin',
};
import { AccountGate } from './account/AccountGate';
import { UpdateButton } from './updates/UpdateButton';
import { UsageButton } from './UsagePanel';
import { NoticeHost } from './NoticeHost';
import { failed } from '../lib/notice';
import { UpdateProvider } from './updates/UpdateContext';
import { useAccount } from './account/context';
import { findWhenShown } from './findInTranscript';
import { showMessage } from './showMessage';
import { useLiveMark } from './liveMark';
import { StampLayer } from './stamp';
import { UndoBar } from './undo';
import { keepFocus } from './focusReturn';
import { useSwipeDrawer } from '../lib/useSwipeDrawer';
import { ShortcutsDialog } from './ShortcutsDialog';
import { opensShortcuts } from './shortcuts';

const useStyles = makeStyles({
  frame: {
    display: 'flex',
    flexDirection: 'column',
    height: ['100vh', '100dvh'],
    width: '100%',
    backgroundColor: tokens.colorNeutralBackground3,
    color: tokens.colorNeutralForeground1,
    overflow: 'hidden',
    // Installed on a phone, the page runs under the notch and the home bar.
    boxSizing: 'border-box',
    padding: 'env(safe-area-inset-top, 0px) env(safe-area-inset-right, 0px) env(safe-area-inset-bottom, 0px) env(safe-area-inset-left, 0px)',
  },
  body: {
    position: 'relative',
    display: 'flex',
    flex: 1,
    minHeight: 0,
  },
  railScrim: { position: 'absolute', inset: 0, zIndex: 29, backgroundColor: tokens.colorBackgroundOverlay },
  railOverlay: {
    position: 'absolute',
    top: 0,
    left: 0,
    bottom: 0,
    zIndex: 30,
    display: 'flex',
    maxWidth: '100%',
    boxShadow: tokens.shadow28,
    backgroundColor: tokens.colorNeutralBackground3,
  },
  loading: {
    flex: 1,
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    gap: tokens.spacingVerticalM,
    color: tokens.colorNeutralForeground3,
  },
  failed: {
    flex: 1,
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    gap: tokens.spacingVerticalS,
    padding: tokens.spacingHorizontalXXL,
    textAlign: 'center',
    overflowWrap: 'anywhere',
  },
  // Switching chats failed while another is open: said above the open one.
  openBar: {
    flexShrink: 0,
    boxSizing: 'border-box',
    width: `calc(100% - 2 * ${tokens.spacingHorizontalL})`,
    maxWidth: '680px',
    margin: `${tokens.spacingVerticalS} auto`,
    overflowWrap: 'anywhere',
  },
  main: {
    flex: 1,
    minWidth: 0,
    display: 'flex',
    flexDirection: 'column',
    // Not just out of sight: with `hidden` the browser still scrolls it to show something half
    // off the edge, and a panel opening over the chat on a phone stayed pushed to one side.
    overflow: 'clip !important',
  },
  // The screen inside main, laid out exactly as main lays out its children.
  page: {
    flex: 1,
    minWidth: 0,
    minHeight: 0,
    display: 'flex',
    flexDirection: 'column',
  },
  /* The header a screen gets when the rail is hidden and it has none of its
     own (the chat has its top bar). */
  appBar: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalXS,
    minHeight: '48px',
    padding: `0 ${tokens.spacingHorizontalS}`,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    flex: 'none',
  },
  /* Study's breadcrumb and model chip outside the packaged app, which has no
     title bar to hold them. */
  studyBar: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    minHeight: '44px',
    padding: `0 ${tokens.spacingHorizontalL}`,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    flex: 'none',
    // As in the title bar: the model chip sits beside the search box and
    // otherwise broke onto three lines.
    whiteSpace: 'nowrap',
  },
});

/* Primnox's app shell. Every screen reads the real backend:
 *
 *   Chat      — useChat (socket fold + conversation/folder mutations)
 *   Projects  — folders and the conversations filed in them
 *   Notes     — documents authored in chat (/workspaces)
 *   Library   — every stored file (/assets)
 *   Memory    — permanent memory (/memories)
 *   Calendar  — a real month grid; there is no calendar backend, and the
 *               screen says so instead of inventing events
 */
/* Newest activity first, whatever is pinned. */
const byRecency = <T extends { updated_at?: number | null }>(list: T[]): T[] =>
  [...list].sort((a, b) => (b.updated_at ?? 0) - (a.updated_at ?? 0));

/* Nothing below mounts — no socket, no conversation load — until someone has
 * signed in once. The gate answers from a local file, so this costs a signed-in
 * user nothing, online or off.
 *
 * Updates sit outside the gate: a build whose sign-in is broken must still be
 * able to receive the one that fixes it. */
export function App() {
  useNoFileNavigation();
  return (
    <UpdateProvider>
      <AccountGate>
        <Shell />
      </AccountGate>
    </UpdateProvider>
  );
}

function Shell() {
  const styles = useStyles();
  // The signed-in Primnox account — the gate guarantees there is one here.
  // A name is optional (email sign-ups have none), so the email's local part
  // stands in for it.
  const { account } = useAccount();
  const accountName = account.user?.name || account.user?.email?.split('@')[0] || '';
  const [activeView, setActiveView] = useState<RailView>('chats');
  /* Admins and managers get Admin in the sidebar: in Primnox Web, and on the desktop, whose backend asks
     Primnox's server for it (account/admin_proxy.py). The server checks the role again on every call.
     Asked again when someone else signs in. */
  const [staff, setStaff] = useState(false);
  const signedInAs = account.user?.email ?? null;
  useEffect(() => {
    if (!signedInAs && !IS_WEB) { setStaff(false); return; }
    fetch(`${API}/web/admin/me`)
      .then((r) => (r.ok ? r.json() : null))
      .then((j: { role?: string } | null) => setStaff(j?.role === 'admin' || j?.role === 'manager'))
      .catch(() => undefined);
  }, [signedInAs]);
  const [artifactRequest, setArtifactRequest] = useState<{ id: string; conversationId: string; ask?: string } | null>(null);
  /* A pinned artifact open on its own, filling the window beside the sidebar. */
  const [openArtifact, setOpenArtifact] = useState<string | null>(null);
  // Study puts its breadcrumb and model chip in the title bar, as the board does.
  const [studyTitle, setStudyTitle] = useState<React.ReactNode>(null);
  const [inLesson, setInLesson] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settingsTab, setSettingsTab] = useState<SettingsTab>('General');
  /* A setting picked in search: the tab and the label to land on. `n` makes
     picking the same one twice land twice. */
  const [settingLand, setSettingLand] = useState<{ tab: SettingsTab; label: string; n: number } | null>(null);
  useEffect(() => keepFocus(), []);
  // Forgotten once Settings closes, or opening it later from the Models button
  // would land on the old search result instead.
  useEffect(() => {
    if (!settingsOpen) setSettingLand(null);
  }, [settingsOpen]);
  const [searchOpen, setSearchOpen] = useState(false);
  /* Starts closed: open by default it took a third of the window beside chats
     that had nothing in it yet. The top bar's toggle opens it. */
  const [contextOpen, setContextOpen] = useState(false);
  const [documentId, setDocumentId] = useState<string | null>(null);
  /* Remembered per window: someone who collapses the rail wants the room on
     the next launch too. Storage can throw (private mode, blocked site data),
     in which case the rail simply starts open. */
  const [railCollapsed, setRailCollapsed] = useState(() => {
    try {
      return localStorage.getItem('primnox.rail-collapsed') === '1';
    } catch {
      return false;
    }
  });
  const toggleRail = () =>
    setRailCollapsed((c) => {
      try {
        localStorage.setItem('primnox.rail-collapsed', c ? '0' : '1');
      } catch {
        /* the choice just won't survive a restart */
      }
      return !c;
    });
  const chat = useChat();
  // The newest reply with words in it, for Copy the last reply.
  const lastReply = useRef('');
  lastReply.current = [...chat.state.turns].reverse().find((t) => t.assistantText.trim())?.assistantText ?? '';
  const { conversations, folders, conversationsLoaded, listError, openError, state, openConversation, newChat, openFirst } = chat;
  /* While Primnox controls another window, this window is a compact panel on
     top of it (ControlPanel); the backend hands the foreground back to it after
     any action that had to take it. */
  const control = useControlMode(state);
  useShellRegistration(state.connected);
  useLiveMark(state.connected);
  useMissedNotes(state, chat.sendMessage);
  const listFailed = !!listError && !conversationsLoaded;
  const retryOpen = () => {
    if (!conversationsLoaded) {
      chat.refreshList().catch(() => undefined);
      return;
    }
    const target = openError?.id;
    (target ? openConversation(target) : newChat()).catch(() => undefined);
  };
  // A title can be a paragraph; quoted whole it made a four-line heading.
  const failedTitle = openError?.id ? conversations.find((c) => c.id === openError.id)?.title : undefined;
  const openErrorTitle = openError?.id
    ? failedTitle
      ? `Couldn't open "${failedTitle.length > OPEN_ERROR_TITLE_MAX ? `${failedTitle.slice(0, OPEN_ERROR_TITLE_MAX).trimEnd()}…` : failedTitle}"`
      : "Couldn't open that chat"
    : "Couldn't start a new chat";

  const width = useWindowWidth();
  const [codeSlot, setCodeSlot] = useState<HTMLElement | null>(null);
  const [codeNew, setCodeNew] = useState(0);
  const railForced = width < RAIL_INLINE_MIN;
  const railHidden = width < RAIL_ICONS_MIN;
  const panelOverlay = width < PANEL_INLINE_MIN;
  const [railOverlay, setRailOverlay] = useState(false);
  /* The sidebar over a narrow window is modal: focus goes into it, Tab stays
     in it, Escape closes it and focus goes back to what opened it. Before,
     focus stayed on the button behind it, Tab walked the page underneath and
     Escape did nothing. */
  const { modalAttributes: railModal } = useModalAttributes({ trapFocus: true });
  const railOverlayRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!railForced) setRailOverlay(false);
  }, [railForced]);
  const railOverlayOpen = railForced && railOverlay;
  useSwipeDrawer({ enabled: railForced, open: railOverlayOpen, drawer: railOverlayRef, setOpen: setRailOverlay });
  useEffect(() => {
    if (!railOverlayOpen) return;
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    railOverlayRef.current?.querySelector<HTMLElement>('button:not([disabled]), [tabindex="0"]')?.focus();
    const onKey = (e: KeyboardEvent) => {
      // A menu inside (a chat's "…") takes its own Escape first.
      if (e.key === 'Escape' && !e.defaultPrevented && !document.querySelector('.fui-MenuPopover')) setRailOverlay(false);
    };
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('keydown', onKey);
      if (opener?.isConnected) opener.focus();
    };
  }, [railOverlayOpen]);
  /* Crossing into the narrow layout closes the panel once; it can still be
     opened, and then floats over the conversation. */
  useEffect(() => {
    if (panelOverlay) setContextOpen(false);
  }, [panelOverlay]);
  // Ctrl+B (the key listener below) reads this, so it never calls a stale one.
  const toggleSidebarRef = useRef<() => void>(() => undefined);
  /* One remembered state for both modes: Code's sessions live in the rail
     now, so it no longer folds to icons by itself. */
  /* Settings has its own list of sections, so the rail folds to its icon strip
     while it is open (the remembered choice is untouched): two full sidebars
     side by side left the settings column squeezed. */
  const [settingsRailOpen, setSettingsRailOpen] = useState(false);
  useEffect(() => {
    if (!settingsOpen) setSettingsRailOpen(false);
  }, [settingsOpen]);
  /* Home's desk already shows the newest things, so the sidebar is its icon strip there too,
     until you open it for that visit. */
  const onDesk = activeView === 'chats' && !settingsOpen && !openArtifact && !!state.id && !state.incognito && state.turns.length === 0;
  const [deskRailOpen, setDeskRailOpen] = useState(false);
  useEffect(() => {
    if (!onDesk) setDeskRailOpen(false);
  }, [onDesk]);
  const effectiveCollapsed = railForced || (settingsOpen ? !settingsRailOpen : onDesk ? !deskRailOpen : railCollapsed);
  /* In Settings the toggle opens and folds the rail for that visit only. */
  const flipSidebar = railForced
    ? () => setRailOverlay((o) => !o)
    : settingsOpen
      ? () => setSettingsRailOpen((o) => !o)
      : onDesk
        ? () => setDeskRailOpen((o) => !o)
      : toggleRail;
  const toggleSidebar = railForced ? flipSidebar : () => glide(flipSidebar, 'fold');
  toggleSidebarRef.current = toggleSidebar;
  /* Where the sessions are not on screen (rail folded or hidden), Code's own
     "Sessions" button opens them; with the list beside the session it has
     nothing to open. */
  const showCodeSessions =
    railForced || effectiveCollapsed ? (railForced ? () => setRailOverlay(true) : toggleSidebar) : undefined;

  /* Search gives focus back to wherever it was opened from. Closing it left
     focus on <body>, so the next keystrokes went nowhere. */
  const returnFocus = useRef<HTMLElement | null>(null);
  const openSearch = () => {
    returnFocus.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setSearchOpen(true);
  };
  const closeSearch = () => {
    setSearchOpen(false);
    const target = returnFocus.current;
    returnFocus.current = null;
    if (target) window.setTimeout(() => target.isConnected && target.focus(), 0);
  };

  /* Ctrl+Shift+O starts a new chat, as the rail's New chat does. Read through
     a ref so the listener, added once, never calls a stale navigate. */
  const startNewChat = useRef<() => void>(() => undefined);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  // As the window is drawn, not after: a shortcut in the 50 ms between was lost.
  useLayoutEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      // Settings and the rest open at once, so a screen still on its way must land first or it closes them.
      if (e.ctrlKey || e.metaKey || e.altKey) settleGlide();
      if (matches(e, 'search')) {
        e.preventDefault();
        returnFocus.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
        setSearchOpen(true);
      }
      /* Ctrl+B shows or hides the sidebar, except where it means bold (a
         note being written) or belongs to the terminal. */
      if (matches(e, 'sidebar')) {
        const t = e.target instanceof HTMLElement ? e.target : null;
        if (!t?.isContentEditable && !t?.closest('.xterm')) {
          e.preventDefault();
          toggleSidebarRef.current();
        }
      }
      if (matches(e, 'newChat')) {
        e.preventDefault();
        newInMode.current();
      }
      // Ctrl+, opens Settings, as it does in most desktop apps.
      if (matches(e, 'settings')) {
        e.preventDefault();
        setSettingsTab('Account');
        setSettingsOpen(true);
      }
      /* Copy the last reply, as plain Markdown. Not in the terminal, where
         Ctrl+Shift+C is the terminal's own copy. */
      if (matches(e, 'copyLast') && !(e.target instanceof HTMLElement && e.target.closest('.xterm'))) {
        const text = lastReply.current;
        if (text) {
          e.preventDefault();
          void navigator.clipboard?.writeText(text).catch(() => undefined);
        }
      }
      if (!e.defaultPrevented && opensShortcuts(e)) {
        e.preventDefault();
        setShortcutsOpen((o) => !o);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  /* Primnox opens on the desk, where the chat you left is the first tile. A link to a chat
     (Primnox Web) opens that one. newChat goes back to an empty chat if there is one, so opening
     the app again and again leaves nothing behind. */
  const openedInitial = useRef(false);
  useEffect(() => {
    if (!conversationsLoaded || openedInitial.current) return;
    openedInitial.current = true;
    const linked = IS_WEB && openedAt?.chat ? conversations.find((c) => c.id === openedAt?.chat && !c.incognito) : undefined;
    // A failure is held in openError and shown with a retry, not thrown here.
    openFirst(linked?.id).catch(() => undefined);
  }, [conversationsLoaded, conversations, openFirst]);

  // Clicking Study while already in it goes back to the Study home.
  const [studyHome, setStudyHome] = useState(0);
  // A lesson topic for Study to open as it mounts: a chat that asked to be
  // taught, or its "Open as a lesson". Cleared once Study has used it.
  const [studyTopic, setStudyTopic] = useState<string | null>(null);
  const studyOpened = useRef(new Set<string>());
  const navigate = (view: RailView) => {
    const go = () => {
      if (view === 'study' && activeView === 'study') setStudyHome((n) => n + 1);
      setSettingsOpen(false);
      setOpenArtifact(null);
      setActiveView(view);
      setRailOverlay(false);
    };
    // Before the comparison's answer is used: a screen still gliding in isn't `activeView` yet.
    settleGlide();
    // The same screen again (another chat) has its own, smaller motion.
    if (settingsOpen || openArtifact || view !== activeView) glide(go);
    else go();
  };

  const showArtifact = (id: string) =>
    glide(() => {
      setSettingsOpen(false);
      setActiveView('chats');
      setOpenArtifact(id);
      setRailOverlay(false);
    });
  useLivePins(conversationsLoaded, conversations.length);

  const openLesson = (topic: string) => {
    setStudyTopic(topic);
    navigate('study');
  };

  // "Teach me X" in a chat opens Study straight away; the reply goes on being
  // written in the chat behind it. Once per turn, and only from the live event.
  useEffect(() => {
    if (state.incognito) return;
    const turn = state.turns.find((t) => t.studyOpen && !studyOpened.current.has(t.id));
    if (!turn?.studyOpen) return;
    studyOpened.current.add(turn.id);
    openLesson(turn.studyOpen);
    // openLesson only calls setters and navigate.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state.turns, state.incognito]);

  const goToConversation = (id: string) => {
    navigate('chats');
    openConversation(id).catch(() => undefined);
  };

  // The most recent conversation that isn't the one already open — what "pick
  // up where you left off" would actually return you to. Undefined when there
  // is nothing to go back to, which hides the card rather than showing a
  // dead-end.
  //
  // Not an empty chat (it led to another blank "New Chat") and not an
  // incognito one (it offered back a chat that promised to keep nothing).
  /* The day a search found something on. */
  const [calendarAt, setCalendarAt] = useState<{ start: string; n: number } | null>(null);
  /* What Home's tiles open. */
  const [codeOpen, setCodeOpen] = useState<{ id: string; n: number } | null>(null);
  /* A message put in a new chat's box for you to send: a skill's "Try it". */
  const [toTry, setToTry] = useState<string | null>(null);
  const tryText = (text: string) => {
    navigate('chats');
    newChat().then(() => setToTry(text), () => undefined);
  };
  const { pins } = useDeskPins();
  const desk: DeskActions = {
    // The newest, and those pinned to the desk however old.
    chats: byRecency(conversations).filter((c, i) => i < 12 || placeOf(pins, c.id) !== undefined),
    openChat: (id) => openConversation(id).catch(() => undefined),
    openFile: (id) => {
      api.artifact(id).then((a) => {
        setArtifactRequest({ id, conversationId: a.conversation_id });
        goToConversation(a.conversation_id);
      }, () => undefined);
    },
    openCode: (id) => {
      setCodeOpen((o) => ({ id, n: (o?.n ?? 0) + 1 }));
      navigate('code');
    },
    openNote: (id) => {
      setDocumentId(id);
      navigate('notes');
    },
    go: navigate,
  };
  const resumeConversation = byRecency(conversations).find(
    (c) => c.id !== state.id && !c.incognito && (c.turn_count ?? 0) > 0,
  );
  /* The title is remembered per conversation, so a list that briefly lacks
     the open chat (archived from another window, a refresh mid-flight) does
     not flip the header to "New Chat" while you are still typing in it. */
  const titles = useRef(new Map<string, string>());
  for (const c of conversations) if (c.id && c.title) titles.current.set(c.id, c.title);
  const openTitle = conversations.find((c) => c.id === state.id)?.title ?? (state.id ? titles.current.get(state.id) ?? '' : '');

  startNewChat.current = () => {
    // The chat you are leaving goes back to being its tile.
    const head = activeView === 'chats' && !settingsOpen && !openArtifact && !state.incognito ? document.querySelector<HTMLElement>('.pnx-cover') : null;
    navigate('chats');
    if (head && state.id) void foldInto(head, state.id, () => newChat()).catch(() => undefined);
    else newChat();
  };
  /* Code's session list is drawn by CodeView (it owns the sessions' state)
     into this slot in the rail. */
  const newCodeSession = () => {
    setSettingsOpen(false);
    setOpenArtifact(null);
    setActiveView('code');
    setCodeNew((n) => n + 1);
    setRailOverlay(false);
  };
  /* Settings replaces Code's screen, so the sidebar shows the chat list then. */
  const inCode = activeView === 'code' && !settingsOpen;
  const newInMode = useRef<() => void>(() => undefined);
  newInMode.current = activeView === 'code' && !settingsOpen ? newCodeSession : startNewChat.current;
  const rail = (collapsed: boolean, onToggle: () => void) => (
    <FluentRail
      // Settings is none of the places in it: the one left behind looked chosen.
      activeView={settingsOpen ? 'chats' : activeView}
      still={settingsOpen}
      onNavigate={navigate}
      onNewChat={startNewChat.current}
      onNewSession={newCodeSession}
      onSearch={openSearch}
      chatOnly={IS_WEB}
      admin={staff}
      collapsed={collapsed}
      onToggleCollapsed={onToggle}
      connected={state.connected}
      accountName={accountName}
      // Nothing counts usage on the web: the panel only ever said the service had a
      // problem. What's left of the beta credit is in Settings › Account.
      headerActions={IN_APP || IS_WEB ? undefined : <UsageButton onOpenConversation={goToConversation} />}
      onSettings={() =>
        glide(() => {
          setSettingsTab('Account');
          setSettingsOpen(true);
          setRailOverlay(false);
        })
      }
      onMemory={IS_WEB ? undefined : () => {
        setSettingsOpen(false);
        navigate('memory');
      }}
      // A phone has no keys to list.
      onShortcuts={window.matchMedia?.('(pointer: coarse) and (hover: none)').matches ? undefined : () => {
        setRailOverlay(false);
        setShortcutsOpen(true);
      }}
    >
      {inCode ? (
        <CodeRailSlot onSlot={setCodeSlot} />
      ) : (
      <>
      <PinnedArtifacts
        activeId={settingsOpen ? null : openArtifact}
        onOpen={showArtifact}
        onOpenChat={(a) => {
          setArtifactRequest({ id: a.id, conversationId: a.conversation_id });
          goToConversation(a.conversation_id);
        }}
      />
      <RecentsPanel
        chat={chat}
        // Only while it is what you are looking at: with Library open, Library and the last chat were both lit.
        activeConversationId={(openArtifact || activeView !== 'chats') && !settingsOpen ? '' : state.id ?? ''}
        onOpen={goToConversation}
        onIncognito={() => {
          navigate('chats');
          newChat(true);
        }}
        onNewChatIn={(folderId) => {
          navigate('chats');
          newChat(false, folderId).catch(() => undefined);
        }}
      />
      </>
      )}
    </FluentRail>
  );

  /* Primnox Web: the address follows the screen, and Back moves inside the app (web/place.ts). */
  const showPlace = (p: Place) => {
    if (p.settings) {
      setSettingsTab(p.settings as SettingsTab);
      setSettingsOpen(true);
      return;
    }
    if (p.artifact) {
      showArtifact(p.artifact);
      return;
    }
    if (p.chat) {
      if (p.chat === state.id) navigate('chats');
      else goToConversation(p.chat);
    } else if (p.view === 'chats') {
      navigate('chats');
      if (state.turns.length) newChat().catch(() => undefined);
    } else navigate(p.view as RailView);
  };
  usePlace(
    IS_WEB,
    conversationsLoaded && !!state.id,
    { view: activeView, chat: state.id && state.turns.length && !state.incognito ? state.id : null, settings: settingsOpen ? settingsTab : null, artifact: openArtifact },
    showPlace,
  );
  // What everyone opens or reads sooner or later, fetched once the chats are up (lib/screen.tsx).
  useEffect(() => (conversationsLoaded ? preloadWhenIdle([richMarkdown, ArtifactPanel, SettingsView, LibraryView]) : undefined), [conversationsLoaded]);
  const openedPlace = useRef(false);
  // With the shortcuts above, so that nothing can be asked for before the page's own address is.
  useLayoutEffect(() => {
    if (!IS_WEB || openedPlace.current) return;
    openedPlace.current = true;
    if (openedAt && !openedAt.chat && (openedAt.settings || openedAt.artifact || openedAt.view !== 'chats')) showPlace(openedAt);
    // Once, as the app opens.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const pageKey = settingsOpen ? 'settings' : openArtifact ? `artifact-${openArtifact}` : activeView;
  const pageIn = usePageIn(pageKey);

  if (control.compact && state.id) {
    return (
      <ControlPanel
        state={state}
        live={control.live}
        onCancel={chat.cancelTurn}
        onSend={chat.sendMessage}
        onExpand={control.expand}
      />
    );
  }

  return (
    <div className={styles.frame}>
      <NoticeHost />
      <WellbeingReminder />
      {!IS_WEB && (
        <EventReminder
          onOpenCalendar={() => navigate('calendar')}
          onOpenTodo={() => navigate('todo')}
          onOpenChat={goToConversation}
          openChat={activeView === 'chats' && !settingsOpen ? state.id : null}
          onReady={() => void chat.refreshList().catch(() => undefined)}
        />
      )}
      {IS_REMOTE && <RemoteBar />}
      {IS_WEB && <SavingNotice />}
      {IS_WEB && (
        <BetaNotice
          onPrivacy={() => {
            setSettingsTab('Privacy & Security');
            setSettingsOpen(true);
          }}
        />
      )}
      <FluentTitleBar
        center={activeView === 'study' && !settingsOpen ? studyTitle : undefined}
        trailing={
          <>
            <UsageButton onOpenConversation={goToConversation} />
            <UpdateButton />
          </>
        }
      />
      <div className={styles.body}>
        {!railHidden && rail(effectiveCollapsed, toggleSidebar)}
        {railForced && railOverlay && (
          <>
            <div className={styles.railScrim} onClick={() => setRailOverlay(false)} aria-hidden="true" />
            <div
              ref={railOverlayRef}
              className={styles.railOverlay}
              role="dialog"
              aria-modal="true"
              aria-label="Sidebar"
              {...railModal}
            >
              {rail(false, () => setRailOverlay(false))}
            </div>
          </>
        )}

        <main className={mergeClasses(styles.main, activeView === 'chats' && !settingsOpen && !openArtifact && 'pnx-aurora')}>
          {railHidden && (settingsOpen || openArtifact || activeView !== 'chats' || !state.id) && (
            <div className={styles.appBar}>
              <Tooltip content="Show sidebar" relationship="label">
                <Button appearance="subtle" icon={<PnxPanelLeft20 />} onClick={() => setRailOverlay(true)} />
              </Tooltip>
              <Subtitle2 as={settingsOpen ? 'h1' : 'span'} style={{ margin: 0 }}>{settingsOpen ? 'Settings' : openArtifact ? 'Artifact' : VIEW_TITLES[activeView]}</Subtitle2>
            </div>
          )}
          {/* Keyed by the screen, so each screen you open lifts in
              (.pnx-page, styles/motion.css). Chats is one screen: moving
              between conversations does not re-key it, which would also
              have thrown away a half-typed message. */}
          <div key={pageKey} className={mergeClasses(pageIn, styles.page)}>
          <SafetyNet of={`${pageKey} ${activeView === 'chats' ? state.id : ''}`} instead={(retry, error) => <Trouble what="page" error={error} retry={retry} />}>
          <Suspense fallback={null}>
          {settingsOpen ? (
            <SettingsView initialTab={settingsTab} landOn={settingLand} />
          ) : openArtifact ? (
            <ArtifactPanel
              id={openArtifact}
              fill
              focusToken={1}
              onClose={() => navigate('chats')}
              onSwitch={showArtifact}
              // Said in the chat it came from, which opens with the artifact beside it.
              onAsk={(ask) => {
                const id = openArtifact;
                api.artifact(id).then((a) => {
                  setArtifactRequest({ id, conversationId: a.conversation_id, ask });
                  goToConversation(a.conversation_id);
                }, () => undefined);
              }}
            />
          ) : (
            <>
              {activeView === 'chats' && !state.id && (listFailed || openError) && (
                <div className={styles.failed} role="alert">
                  <EmptyState
                    scene="offline"
                    title={listFailed ? "Couldn't load your chats" : openErrorTitle}
                    action={
                      <Button appearance="primary" icon={<PnxRefresh />} onClick={retryOpen}>
                        Try again
                      </Button>
                    }
                  >
                    {listFailed ? listError : openError?.message}
                  </EmptyState>
                </div>
              )}
              {activeView === 'chats' && !state.id && !listFailed && !openError && (
                /* Until the last chat is open. The home screen used to flash
                   first, "New Chat" with a disabled composer, and anything
                   typed into it in that second went nowhere. */
                /* Connected, it is the chat's own shape arriving; without the
                   service there is nothing to draw yet, so it says why. */
                state.connected ? (
                  <ConversationSkeleton label={conversationsLoaded ? 'Opening your chat…' : 'Loading your chats…'} />
                ) : (
                  <div className={styles.loading} role="status">
                    <GooSpinner size="small" />
                    Waiting for the Primnox service…
                  </div>
                )
              )}
              {activeView === 'chats' && state.id && (
                <DeskContext.Provider value={desk}>
                <ChatView
                  state={state}
                  toTry={toTry}
                  onTried={() => setToTry(null)}
                  conversationTitle={openTitle}
                  projectName={folders.find((f) => f.id === conversations.find((c) => c.id === state.id)?.folder_id)?.name}
                  notice={
                    openError && (
                      <MessageBar intent="error" layout="multiline" className={styles.openBar}>
                        <MessageBarBody>
                          <MessageBarTitle>{openErrorTitle}</MessageBarTitle>
                          {openError.message}
                        </MessageBarBody>
                        <MessageBarActions
                          containerAction={
                            <Button appearance="transparent" icon={<PnxDismiss />} aria-label="Dismiss" onClick={chat.dismissOpenError} />
                          }
                        >
                          <Button size="small" icon={<PnxRefresh />} onClick={retryOpen}>
                            Try again
                          </Button>
                        </MessageBarActions>
                      </MessageBar>
                    )
                  }
                  onSend={chat.sendMessage}
                  onCancel={chat.cancelTurn}
                  onRetry={chat.retryTurn}
                  onBranch={async (turnId, text) => {
                    const turn = await api.branch(turnId, text);
                    await chat.refreshList();
                    await openConversation(turn.conversation_id);
                  }}
                  onFork={async (turnId) => {
                    const { conversation_id } = await api.fork(turnId);
                    await chat.refreshList();
                    await openConversation(conversation_id);
                  }}
                  onRetryFocused={chat.retryFocusedTurn}
                  onOpenSearch={openSearch}
                  onOpenMemory={() => navigate('memory')}
                  onOpenTodo={() => navigate('todo')}
                  contextOpen={contextOpen}
                  onToggleContext={() => setContextOpen((v) => !v)}
                  accountName={accountName}
                  resumeTitle={resumeConversation?.title}
                  onResume={() => resumeConversation && openConversation(resumeConversation.id)}
                  onEndIncognito={() => state.id && chat.deleteConversation(state.id).catch(failed('Could not end the incognito chat.'))}
                  onManageModels={() => {
                    setSettingsTab('Models');
                    setSettingsOpen(true);
                  }}
                  onOpenToolSettings={() => {
                    setSettingsTab('Tools');
                    setSettingsOpen(true);
                  }}
                  onRenameConversation={(title) => (state.id ? chat.renameConversation(state.id, title) : Promise.resolve())}
                  onStartIncognito={() => {
                    navigate('chats');
                    newChat(true);
                  }}
                  onDeleteConversation={() => state.id && chat.deleteConversation(state.id).catch(failed('Could not delete that chat.'))}
                  onSetMemoryOff={(off) => chat.setMemoryOff(off)}
                  /* Only when no rail is on screen: the icon rail carries its
                     own Show sidebar button, and the top bar repeated it. */
                  railCollapsed={railHidden}
                  onExpandRail={toggleSidebar}
                  nothingSaid={conversations.find((c) => c.id === state.id)?.turn_count === 0}
                  contextOverlay={panelOverlay}
                  onOpenDocument={(id) => {
                    setDocumentId(id);
                    navigate('notes');
                  }}
                  onOpenLesson={openLesson}
                  artifactRequest={artifactRequest}
                  onArtifactRequestHandled={() => setArtifactRequest(null)}
                />
                </DeskContext.Provider>
              )}
              {activeView === 'code' && (
                <CodeView
                  accountName={accountName}
                  railSlot={codeSlot}
                  newSessionTick={codeNew}
                  openSession={codeOpen}
                  onShowSessions={showCodeSessions}
                  onSessionOpen={() => setRailOverlay(false)}
                  onManageModels={() => {
                    setSettingsTab('Models');
                    setSettingsOpen(true);
                  }}
                />
              )}
              {/* Library holds what you keep: its five places share one tab bar. A lesson or a
                  course is a page of its own, with a way back in its bar. */}
              {LIBRARY_TABS.some((x) => x.view === activeView) && (activeView !== 'study' || !inLesson) && (
                <LibraryTabs active={activeView} onSelect={navigate} />
              )}
              {activeView === 'projects' && <ProjectsView
                chat={chat}
                onOpenConversation={goToConversation}
                onNewChat={(folderId) => {
                  navigate('chats');
                  newChat(false, folderId).catch(() => undefined);
                }}
              />}
              {activeView === 'skills' && <SkillsView onTry={tryText} />}
              {activeView === 'memory' && <MemoryView />}
              {activeView === 'notes' && <NotesView selectedId={documentId} onSelect={setDocumentId} />}
              {activeView === 'todo' && <TodoView onOpenChat={goToConversation} />}
              {activeView === 'calendar' && (
                <CalendarView
                  openAt={calendarAt}
                  onConnectGoogle={() => {
                    setSettingsTab('Integrations');
                    setSettingsOpen(true);
                  }}
                />
              )}
              {activeView === 'admin' && <AdminView />}
              {activeView === 'library' && (
                <LibraryView
                  onOpenArtifact={(a) => {
                    setArtifactRequest({ id: a.id, conversationId: a.conversation_id });
                    goToConversation(a.conversation_id);
                  }}
                />
              )}
              {/* Where the title bar would have held it (FluentTitleBar). */}
              {activeView === 'study' && !IN_APP && studyTitle && <div className={styles.studyBar}>{studyTitle}</div>}
              {activeView === 'study' && <StudyView
                  incognito={state.incognito}
                  onTitle={setStudyTitle}
                  onInside={setInLesson}
                  onSearch={openSearch}
                  homeSignal={studyHome}
                  startTopic={studyTopic}
                  onStartTopicUsed={() => setStudyTopic(null)}
                />}
            </>
          )}
          </Suspense>
          </SafetyNet>
          </div>
        </main>
      </div>

      <GlobalSearch
        open={searchOpen}
        onClose={closeSearch}
        conversations={conversations}
        recent={byRecency(conversations.filter((c) => !c.incognito && (c.turn_count ?? 1) > 0)).slice(0, 5)}
        folders={folders}
        onOpenConversation={(id, words) => {
          if (id !== state.id || activeView !== 'chats' || settingsOpen) {
            navigate('chats');
            openConversation(id).then(() => words && findWhenShown(words), () => undefined);
          } else if (words) findWhenShown(words);
        }}
        onOpenDocument={(id) => {
          setDocumentId(id);
          navigate('notes');
        }}
        onNavigate={navigate}
        // Code is the desktop's, or a PC's reached from the browser.
        onOpenCode={IS_WEB ? undefined : (id) => {
          navigate('code');
          setCodeOpen((o) => ({ id, n: (o?.n ?? 0) + 1 }));
        }}
        inCode={activeView === 'code' && !settingsOpen}
        onOpenMessage={(m) => {
          if (m.folder) {
            navigate('code');
            setCodeOpen((o) => ({ id: m.conversation_id, n: (o?.n ?? 0) + 1 }));
            showMessage(m.turn_id, m.role);
          } else if (m.conversation_id === state.id && activeView === 'chats' && !settingsOpen) showMessage(m.turn_id, m.role);
          else {
            navigate('chats');
            openConversation(m.conversation_id).then(() => showMessage(m.turn_id, m.role), () => undefined);
          }
        }}
        onOpenDay={(start) => {
          setCalendarAt((a) => ({ start, n: (a?.n ?? 0) + 1 }));
          navigate('calendar');
        }}
        commands={[
          { id: 'new-chat', label: 'New chat', words: 'start conversation', run: () => startNewChat.current() },
          { id: 'incognito', label: 'New incognito chat', words: 'private ghost not saved', run: () => { navigate('chats'); newChat(true); } },
          { id: 'settings', label: 'Open settings', words: 'preferences options', run: () => setSettingsOpen(true) },
          {
            id: 'export-chats',
            label: 'Export all chats',
            words: 'download save markdown backup',
            run: () => {
              setSettingsTab('Privacy & Security');
              setSettingLand((l) => ({ tab: 'Privacy & Security', label: 'Export your chats', n: (l?.n ?? 0) + 1 }));
              setSettingsOpen(true);
            },
          },
          { id: 'sidebar', label: 'Show or hide the sidebar', words: 'toggle rail panel', run: () => toggleSidebarRef.current() },
          { id: 'shortcuts', label: 'Keyboard shortcuts', words: 'keys hotkeys help', run: () => setShortcutsOpen(true) },
        ]}
        onOpenSetting={(e) => {
          setSettingsTab(e.tab);
          setSettingLand((l) => ({ tab: e.tab, label: e.label, n: (l?.n ?? 0) + 1 }));
          setSettingsOpen(true);
        }}
      />
      <UndoBar />
      <StampLayer />
      <ShortcutsDialog open={shortcutsOpen} onClose={() => setShortcutsOpen(false)} />
    </div>
  );
}
