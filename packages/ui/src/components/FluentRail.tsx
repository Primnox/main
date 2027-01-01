import {
  Avatar,
  Button,
  Menu,
  MenuItem,
  MenuList,
  MenuPopover,
  MenuTrigger,
  NavDrawer,
  NavDrawerBody,
  NavDrawerFooter,
  NavDrawerHeader,
  NavItem,
  Persona,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { PnxShield24, PnxShieldFilled24, PnxBook24, PnxBookFilled24, PnxChat20, PnxAdd24, PnxChatFilled20, PnxChevronDown20, PnxCode20, PnxKeyboard, PnxMemory24, PnxMemoryFilled24, PnxPanelLeft20, PnxPanelLeftClose20, PnxSearch24, PnxSettings } from '../icons';
import { bundleIcon } from '@fluentui/react-icons';
import { useEffect, useRef, useState } from 'react';
import { LiquidSelection } from './LiquidSelection';
import { PrimnoxMark } from './PrimnoxMark';

/* The left shell: destinations + actions + user row. Recents (pinned, folders,
 * day-grouped conversation list) is passed in via `children` — this component
 * owns only the shell around it.
 *
 * Built on Fluent's own NavDrawer rather than hand-rolled buttons: NavItem
 * carries the selected/hover treatment, the indicator, roving focus and
 * aria-current that a bare <button> only approximates.
 *
 * No "Chats" destination: Recents *is* the default view. New chat and Search
 * are actions, not places, so they stay out of the NavItem selection model —
 * but they are drawn as rows of the same list, as in the reference.
 *
 * Icons are the sized 24px set. The unsized icons are 1em, so inside a NavItem
 * they took the text size and read as specks beside the button icons.
 */
const Book = bundleIcon(PnxBookFilled24, PnxBook24);
const Shield = bundleIcon(PnxShieldFilled24, PnxShield24);
/** Primnox Web's admin dashboard: only for admins and managers (the `admin` prop). */
const ADMIN_PLACE = { view: 'admin' as RailView, label: 'Admin', icon: <Shield /> };
const BrainCircuit = bundleIcon(PnxMemoryFilled24, PnxMemory24);
const ChatMode = bundleIcon(PnxChatFilled20, PnxChat20);
/* No filled code glyph: the active state is the same drawing at a heavier stroke. */
const CodeBold = (props: React.ComponentProps<typeof PnxCode20>) => <PnxCode20 {...props} strokeWidth={2.25} />;
const CodeMode = bundleIcon(CodeBold, PnxCode20);

export type RailView = 'chats' | 'code' | 'projects' | 'study' | 'memory' | 'notes' | 'calendar' | 'todo' | 'library' | 'skills' | 'admin';

/* The sidebar has two modes, Chat and Code, chosen by the switch in its header
 * (not by a place in the list): the list below it is that mode's own. */
const MODES: { view: 'chats' | 'code'; label: string; icon: React.ReactElement }[] = [
  { view: 'chats', label: 'Chat', icon: <ChatMode /> },
  { view: 'code', label: 'Code', icon: <CodeMode /> },
];

/* Two places, no headings. Seven destinations under two headings was most
 * of the rail and pushed the chats down; the user cut it (2026-11-25). Study
 * opens by itself from a chat, and everything you keep — files, notes,
 * projects, the calendar and lessons — is one Library with tabs. Memory is in
 * the account menu, next to Settings. */
const PLACES: { view: RailView; label: string; icon: React.ReactElement }[] = [
  { view: 'library', label: 'Library', icon: <Book /> },
];

/** The views that live inside Library, so the rail shows Library while you are in one. */
export const LIBRARY_VIEWS: ReadonlySet<RailView> = new Set<RailView>(['library', 'skills', 'notes', 'projects', 'calendar', 'todo', 'study']);
const railValue = (view: RailView): RailView => (LIBRARY_VIEWS.has(view) ? 'library' : view);

const useStyles = makeStyles({
  /* The same 10px either side. Fluent's body has 10 and 4, so every row and the
     open chat's plate ran nearly to the sidebar's right edge. */
  drawer: { width: '288px', height: '100%', flexShrink: 0, '& .fui-NavDrawerBody': { paddingRight: tokens.spacingHorizontalMNudge, paddingInlineEnd: tokens.spacingHorizontalMNudge } },
  /* The icon strip: every control the same 44×40 box, centred on the strip,
     with a 20px icon in the same colour. Buttons and NavItems used to sit on
     three different centres (49, 45, 39px), at 16 and 20px, in three colours.
     Only the place you are in is lilac. */
  drawerCollapsed: {
    width: '68px',
    '& .fui-Button, & .fui-NavItem': {
      width: '44px',
      minWidth: '44px',
      height: '40px',
      minHeight: '40px',
      padding: 0,
      marginLeft: 'auto',
      marginRight: 'auto',
      justifyContent: 'center',
      // The open place's icon sat against the top of its box.
      alignItems: 'center',
    },
    '& .fui-Button__icon, & .fui-NavItem__icon': { margin: 0 },
    // Over the whole box: the item's own grid keeps a place for a label that isn't there.
    '& .fui-NavItem__icon': { position: 'absolute', top: '50%', left: '50%', translate: '-50% -50%' },
    '& .fui-Button__icon svg, & .fui-NavItem__icon svg': { width: '20px', height: '20px' },
    '& .fui-Button': { color: tokens.colorNeutralForeground2 },
    // One 4px gap between every control, as between New chat and Search.
    '& .fui-NavItem + .fui-NavItem': { marginTop: '2px' },
    // Fluent's header and body keep an uneven side inset (14/0, 10/4px),
    // which pushed their controls off the strip's centre line.
    '& .fui-NavDrawerHeader, & .fui-NavDrawerBody': {
      paddingLeft: 0,
      paddingRight: 0,
      paddingInlineStart: 0,
      paddingInlineEnd: 0,
    },
  },
  // NavDrawerHeader lays its children out as a column by default.
  header: {
    display: 'flex',
    flexDirection: 'row',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    // The mark's tall panel is drawn in the text colour (PrimnoxMark).
    color: tokens.colorNeutralForeground1,
    padding: `${tokens.spacingVerticalXL} ${tokens.spacingHorizontalM} ${tokens.spacingVerticalL} ${tokens.spacingHorizontalL}`,
  },
  headerWrap: { flexWrap: 'wrap', rowGap: tokens.spacingVerticalM },
  /* Everything at the right edge has its middle 25px from it: this, the list's …, a project's, a chat's, and the account's
     arrow. They stood on four lines, 23 to 29px in (2026-12-31). */
  toggle: { marginRight: `calc(-1 * ${tokens.spacingHorizontalXS})` },
  // No box of its own: the open sidebar's header is drawn as it was.
  top: { display: 'contents' },
  /* The Chat / Code switch: one pill, two equal segments. The mode you are in
     is lilac-tinted; the rest is quiet. */
  modeSwitch: {
    display: 'flex',
    flexBasis: '100%',
    gap: '2px',
    padding: '2px',
    borderRadius: tokens.borderRadiusLarge,
    backgroundColor: tokens.colorNeutralBackground3,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  /* The strip slid open is the strip with its words: every row stays where its icon was. The two modes
     side by side took one row where the strip has two, so everything under them moved up by one, and a
     pointer on its way to Code was over Search by the time it pressed (Chat became New chat, and New
     chat Library; 2026-12-23). */
  modeSwitchPeek: { flexDirection: 'column', gap: tokens.spacingVerticalXS, padding: 0, border: 'none', backgroundColor: 'transparent' },
  modePeek: { flex: 'none', width: '100%', height: '40px', minHeight: '40px', justifyContent: 'flex-start', paddingLeft: `calc(${tokens.spacingHorizontalMNudge} - ${tokens.strokeWidthThin})`, '& .fui-Button__icon': { marginRight: tokens.spacingHorizontalS, width: '20px', height: '20px' }, '& .fui-Button__icon svg': { width: '20px', height: '20px' } },
  headerPeek: { padding: `${tokens.spacingVerticalXL} ${tokens.spacingHorizontalMNudge} ${tokens.spacingVerticalXS} ${tokens.spacingHorizontalSNudge}` },
  topPeek: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalM, flexBasis: '100%', height: '32px', boxSizing: 'border-box', paddingLeft: tokens.spacingHorizontalS },
  actionsPeek: { gap: tokens.spacingVerticalXS, marginBottom: tokens.spacingVerticalXXS },
  // As the strip has it: every row stays where its icon was.
  drawerPeek: { '& .fui-NavItem + .fui-NavItem': { marginTop: '2px' } },
  markStrip: { display: 'flex', alignItems: 'center', height: '32px' },
  modeSwitchCollapsed: { flexDirection: 'column', gap: tokens.spacingVerticalXS, flexBasis: 'auto', alignItems: 'center', padding: 0, border: 'none', backgroundColor: 'transparent' },
  mode: {
    flex: 1,
    minWidth: 0,
    height: '30px',
    gap: tokens.spacingHorizontalS,
    borderRadius: tokens.borderRadiusMedium,
    fontSize: tokens.fontSizeBase300,
    fontWeight: tokens.fontWeightRegular,
    color: tokens.colorNeutralForeground2,
    '& .fui-Button__icon svg': { width: '18px', height: '18px' },
  },
  /* In the icon strip the mode icons are 20px like every other control there. */
  modeStrip: { borderRadius: tokens.borderRadiusMedium, '& .fui-Button__icon svg': { width: '20px', height: '20px' } },
  modeOn: {
    backgroundColor: 'color-mix(in srgb, var(--pnx-main, #8e95e1) 22%, transparent)',
    color: tokens.colorNeutralForeground1,
    ':hover': { backgroundColor: 'color-mix(in srgb, var(--pnx-main, #8e95e1) 30%, transparent)' },
    '& .fui-Button__icon': { color: 'var(--pnx-main, #8e95e1)' },
    transitionProperty: 'background-color',
    transitionDuration: '160ms',
    '@media (prefers-reduced-motion: reduce)': { transitionDuration: '0ms' },
  },
  headerCollapsed: { flexDirection: 'column', gap: tokens.spacingVerticalM, padding: `${tokens.spacingVerticalXL} 0 ${tokens.spacingVerticalXS}` },
  /* The name, set as every heading is. */
  wordmark: {
    flex: 1,
    fontSize: tokens.fontSizeBase400,
    fontWeight: tokens.fontWeightBold,
    letterSpacing: '-0.035em',
    color: tokens.colorNeutralForeground1,
    userSelect: 'none',
  },
  /* One row geometry for every item in the rail — NavItems and the action rows
     alike — so icons and labels form one column. */
  /* 40px rows, 20px icons, body-size labels: at 48px and 24px the four rows
     at the top took a third of the rail and read louder than the chats. */
  item: {
    minHeight: '40px',
    fontSize: tokens.fontSizeBase300,
    '& .fui-NavItem__icon svg': { width: '20px', height: '20px' },
    /* Fluent's NavItem selects only when the click's target is an HTML
       element, so a click that landed on the icon's <svg> did nothing. In the
       icon-only rail the icon is most of the button: Code and Library lit up
       and never opened. The icon now lets clicks through to the button. */
    '& .fui-NavItem__icon': { pointerEvents: 'none' },
  },
  action: {
    width: '100%',
    minHeight: '40px',
    justifyContent: 'flex-start',
    // NavItem's own inset (10px) less the button's 1px border.
    paddingLeft: `calc(${tokens.spacingHorizontalMNudge} - ${tokens.strokeWidthThin})`,
    fontSize: tokens.fontSizeBase300,
    fontWeight: tokens.fontWeightRegular,
    '& .fui-Button__icon': { marginRight: tokens.spacingHorizontalL, fontSize: '20px', width: '20px', height: '20px' },
    '& .fui-Button__icon svg': { width: '20px', height: '20px' },
  },
  /* New chat is a row like the others, marked by its brand-coloured icon
     alone: a boxed button at the top of the rail read as a form control. */
  newChat: {
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
  },
  newChatIcon: { color: tokens.colorBrandForeground1 },
  /* The shortcut at the end of an action row: quiet, and only while the row
     is pointed at or focused, so the rail doesn't read as a cheat sheet. */
  hint: {
    marginLeft: 'auto',
    paddingLeft: tokens.spacingHorizontalS,
    fontSize: tokens.fontSizeBase200,
    fontWeight: tokens.fontWeightRegular,
    color: tokens.colorNeutralForeground4,
    opacity: 0,
    transitionProperty: 'opacity',
    transitionDuration: '160ms',
    transitionTimingFunction: 'var(--pnx-ease-out)',
    '@media (prefers-reduced-motion: reduce)': { transitionDuration: '0ms' },
  },
  actionWithHint: { ':hover .pnx-hint': { opacity: 1 }, ':focus-visible .pnx-hint': { opacity: 1 } },
  actions: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXXS },
  peekHost: { position: 'relative', display: 'flex', height: '100%', flexShrink: 0 },
  peek: { position: 'absolute', top: 0, left: 0, bottom: 0, zIndex: 40, display: 'flex' },
  collapsedActions: { display: 'flex', flexDirection: 'column', alignItems: 'center', gap: tokens.spacingVerticalXS, marginBottom: tokens.spacingVerticalXXS },
  /* At least ~5 rows tall. With minHeight 0 the fixed destinations above took
     the height first: at 375×812 the chat list got one row, at 320×640 none,
     so chats could not be reached at all. Now a short rail scrolls as a whole
     (NavDrawerBody is overflow: auto) instead of crushing the list. */
  recents: {
    flex: 1,
    minHeight: '240px',
    overflowY: 'auto',
    marginTop: tokens.spacingVerticalXS,
    // Where there is more above or below, the list fades out instead of cutting a name in half.
    '--pnx-above': '0px',
    '--pnx-below': '0px',
    maskImage: 'linear-gradient(to bottom, transparent, #000 var(--pnx-above), #000 calc(100% - var(--pnx-below)), transparent)',
    '&[data-above]': { '--pnx-above': '20px' },
    '&[data-below]': { '--pnx-below': '28px' },
  },
  /* Fluent 9.74's NavDrawerFooter sets a five-value `padding` shorthand
     (`2px 4px 2px 4px  10px`), which browsers drop as invalid — the footer
     rendered with no padding at all, the avatar on the window's left edge and
     clipped at the bottom. These are the insets it evidently meant: the same
     10px start inset as NavDrawerBody, so the avatar lines up with the icons
     above it, plus room above and below the row. */
  footer: {
    paddingTop: tokens.spacingVerticalS,
    paddingBottom: tokens.spacingVerticalM,
    paddingLeft: tokens.spacingHorizontalMNudge,
    paddingRight: tokens.spacingHorizontalMNudge,
  },
  account: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    width: '100%',
    boxSizing: 'border-box',
    padding: tokens.spacingHorizontalXS,
    borderRadius: tokens.borderRadiusMedium,
    color: tokens.colorNeutralForeground2,
    cursor: 'pointer',
    ':hover': { backgroundColor: tokens.colorNeutralBackground2Hover, color: tokens.colorNeutralForeground1 },
    ':focus-visible': { outline: `${tokens.strokeWidthThick} solid ${tokens.colorStrokeFocus2}` },
  },
  /* One line each, cut with an ellipsis. Persona's text column is `auto`, so a
     long name ("Maximiliana Alexandra Bartholomew-Featherstonehaugh") wrapped
     to three lines and pushed the chat list up. minmax(0, 1fr) lets it shrink;
     the full name is still the row's accessible name. */
  persona: { flex: 1, minWidth: 0, gridTemplateColumns: 'max-content [middle] minmax(0, 1fr)' },
  // maxWidth: Persona sets justify-items: start, so the text sized to itself
  // (350px) rather than to its 195px column, and ran under the chevron.
  personaText: { display: 'block', minWidth: 0, maxWidth: '100%', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  footerCollapsed: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS, alignItems: 'center', paddingLeft: 0, paddingRight: 0 },
});

/** The list under the places. It says whether there is more above and below it, for the fade. */
function Recents({ className, children }: { className: string; children?: React.ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  const look = () => {
    const el = ref.current;
    if (!el) return;
    el.toggleAttribute('data-above', el.scrollTop > 2);
    el.toggleAttribute('data-below', el.scrollHeight - el.clientHeight - el.scrollTop > 2);
  };
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    look();
    const seen = new ResizeObserver(look);
    seen.observe(el);
    if (el.firstElementChild) seen.observe(el.firstElementChild);
    return () => seen.disconnect();
  }, []);
  return (
    <div ref={ref} className={className} onScroll={look}>
      {children}
    </div>
  );
}

/** A tablet or phone: nothing can rest on the strip to slide the sidebar out. */
const NO_HOVER = typeof window !== 'undefined' && !!window.matchMedia?.('(hover: none)').matches;

const SELECTED = '.fui-NavItem[aria-current="page"]';

/* How long the pointer rests on the icon strip before the sidebar slides
   out, and how long it may stray before it tucks away again. */
export const PEEK_OPEN_MS = 220;
export const PEEK_CLOSE_MS = 260;

/* The two rail shortcuts App.tsx listens for (Ctrl or ⌘ both work), written
   the way each platform writes them. */
const ON_MAC = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);
const KEYS = ON_MAC
  ? { newChat: '⇧⌘O', search: '⌘K', shortcuts: '⌘/', aria: { newChat: 'Meta+Shift+O', search: 'Meta+K', shortcuts: 'Meta+/' } }
  : { newChat: 'Ctrl+Shift+O', search: 'Ctrl+K', shortcuts: 'Ctrl+/', aria: { newChat: 'Control+Shift+O', search: 'Control+K', shortcuts: 'Control+/' } };

export function FluentRail({
  activeView,
  onNavigate,
  onNewChat,
  onNewSession,
  onSearch,
  accountName,
  connected,
  onSettings,
  onMemory,
  onShortcuts,
  collapsed = false,
  onToggleCollapsed,
  still = false,
  headerActions,
  chatOnly = false,
  admin = false,
  children,
}: {
  activeView: RailView;
  onNavigate: (view: RailView) => void;
  onNewChat: () => void;
  /** New session, used instead of onNewChat while in Code. */
  onNewSession?: () => void;
  onSearch?: () => void;
  accountName?: string;
  connected: boolean;
  onSettings: () => void;
  /** What Primnox remembers about you: in the account menu, not the rail. */
  onMemory?: () => void;
  /** The keyboard shortcuts list, also in the account menu (tracker 6.3). */
  onShortcuts?: () => void;
  /** Icon-only rail. The destinations stay reachable; the chat list hides. */
  collapsed?: boolean;
  /** No Chat/Code switch: Primnox Web is for chatting, coding stays in the
   *  desktop app (docs/ARCHITECTURE_WEB.md, D10). */
  chatOnly?: boolean;
  /** Show Admin (Primnox Web, for admins and managers). */
  admin?: boolean;
  onToggleCollapsed?: () => void;
  /** The page beside the strip has a list of its own at this edge (Settings): the sidebar doesn't slide out over it until the pointer has
   *  been there once. Reaching for "Models" from the account button, the hand landed on "New chat". */
  still?: boolean;
  /** Small buttons beside the sidebar toggle: where the app-wide ones (usage)
      go when there is no title bar to hold them. */
  headerActions?: React.ReactNode;
  children?: React.ReactNode;
}) {
  const styles = useStyles();
  // An account with neither name nor email (and the dev guest) gave '' here,
  // which drew a nameless row and announced " — account menu".
  const name = accountName || 'Account';
  /* The row shows the first name only; the full name stays in the accessible
     name, the tooltip and the avatar's initials. */
  const shortName = name.trim().split(/\s+/)[0] || name;
  const mode: 'chats' | 'code' = activeView === 'code' ? 'code' : 'chats';
  const newLabel = mode === 'code' && onNewSession ? 'New session' : 'New chat';
  const onNew = mode === 'code' && onNewSession ? onNewSession : onNewChat;

  /* A radio group: one stop for Tab (the mode you are in), arrows move
     between the two and choose as they go, Home/End jump. */
  const modeButtons = useRef<Partial<Record<'chats' | 'code', HTMLElement | null>>>({});
  const onModeKey = (e: React.KeyboardEvent) => {
    const keys: Record<string, number> = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 };
    let next: number | undefined;
    const at = MODES.findIndex((m) => m.view === mode);
    if (e.key in keys) next = (at + keys[e.key] + MODES.length) % MODES.length;
    else if (e.key === 'Home') next = 0;
    else if (e.key === 'End') next = MODES.length - 1;
    if (next === undefined) return;
    e.preventDefault();
    const to = MODES[next].view;
    modeButtons.current[to]?.focus();
    if (to === mode) return;
    keepFocus.current = to;
    onNavigate(to);
  };
  /* The screen behind the switch (Code's composer) takes focus when it
     mounts; someone arrowing through the switch keeps it on the switch. */
  const keepFocus = useRef<'chats' | 'code' | null>(null);
  useEffect(() => {
    const to = keepFocus.current;
    if (!to) return;
    keepFocus.current = null;
    const t = window.setTimeout(() => modeButtons.current[to]?.focus(), 80);
    return () => window.clearTimeout(t);
  }, [mode]);

  const modeSwitch = (compact: boolean, peeking = false) => (
    <div
      role="radiogroup"
      aria-label="Mode"
      onKeyDown={onModeKey}
      className={mergeClasses('pnx-mode-switch', styles.modeSwitch, compact && styles.modeSwitchCollapsed, peeking && styles.modeSwitchPeek)}
    >
      {MODES.map((m) => {
        /* Expanded (the open sidebar and the peek), the segment says its name,
           so it gets no tooltip at all: one there only covered the wordmark. */
        const button = (
          <Button
            key={m.view}
            ref={(el) => {
              modeButtons.current[m.view] = el;
            }}
            appearance="subtle"
            size={compact ? 'large' : 'medium'}
            className={mergeClasses('pnx-mode', styles.mode, compact && styles.modeStrip, peeking && styles.modePeek, mode === m.view && styles.modeOn)}
            icon={m.icon}
            role="radio"
            aria-checked={mode === m.view}
            tabIndex={mode === m.view ? 0 : -1}
            onClick={() => mode !== m.view && onNavigate(m.view)}
            data-mode={m.view}
          >
            {compact ? undefined : m.label}
          </Button>
        );
        return compact ? (
          <Tooltip key={m.view} content={m.label} relationship="label">
            {button}
          </Tooltip>
        ) : (
          button
        );
      })}
    </div>
  );

  const [peek, setPeek] = useState(false);
  const timer = useRef<number | undefined>(undefined);
  const clear = () => window.clearTimeout(timer.current);
  /* Native mouseenter/leave, not React's onMouseEnter/Leave: React follows
     its own tree, and Code's session list is a portal into this sidebar, so
     moving onto it read as leaving the strip and tucked the peek away. */
  const host = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = host.current;
    if (!el) return;
    /* In Settings, only once the pointer has been somewhere else. It is on the strip when the account menu there opens Settings, and on its way to
       "Models" the sidebar slid out under it. Never sliding out at all left no way to the chats with a mouse (2027-01-01). */
    let ready = !still;
    const elsewhere = (e: PointerEvent) => {
      if (el.contains(e.target as Node | null)) return;
      ready = true;
      document.removeEventListener('pointermove', elsewhere);
    };
    if (still) document.addEventListener('pointermove', elsewhere);
    const peekSoon = () => {
      if (!ready) return;
      clear();
      timer.current = window.setTimeout(() => setPeek(true), PEEK_OPEN_MS);
    };
    /* A menu opened from the peek (the account menu, a chat's options) is drawn
       in a portal, outside this element, so reaching for it reads as leaving
       the strip. Tucking the peek away then unmounted the menu's own trigger
       and the menu with it, before an item could be clicked. While a menu is
       open the peek stays, and goes once the menu has closed. The same for a
       dialog that menu opened: Rename, Delete and Archived chats live in the
       peek too, and were gone before they could be read (2026-12-16). */
    const menuOpen = () => !!document.querySelector('[role="menu"], [aria-modal="true"]');
    const unpeekSoon = () => {
      clear();
      const tick = () => {
        if (menuOpen()) {
          timer.current = window.setTimeout(tick, PEEK_CLOSE_MS);
          return;
        }
        setPeek(false);
      };
      timer.current = window.setTimeout(tick, PEEK_CLOSE_MS);
    };
    el.addEventListener('mouseenter', peekSoon);
    el.addEventListener('mouseleave', unpeekSoon);
    return () => {
      document.removeEventListener('pointermove', elsewhere);
      el.removeEventListener('mouseenter', peekSoon);
      el.removeEventListener('mouseleave', unpeekSoon);
      clear();
    };
  }, [collapsed, still]);
  useEffect(() => clear, []);
  // Going somewhere from the peek (a place, a chat) puts it away; so does
  // the rail opening for good.
  // Switching between Chat and Code is not going somewhere else: the peek stays
  // and shows the other list.
  const peekPlace = railValue(activeView) === 'chats' || activeView === 'code' ? 'mode' : activeView;
  useEffect(() => setPeek(false), [peekPlace, collapsed, still]);
  // Esc puts it away wherever focus is: it opens on hover, not on focus.
  useEffect(() => {
    if (!peek) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setPeek(false);
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [peek]);

  /* Opened from the full account row, the menu takes the row's width, so it
     reads as the row unfolding rather than a box hung off its corner. */
  const accountMenu = (trigger: React.ReactElement, fullWidth = false) => (
    <Menu positioning={fullWidth ? { position: 'above', align: 'start', matchTargetSize: 'width' } : undefined}>
      <MenuTrigger disableButtonEnhancement>{trigger}</MenuTrigger>
      <MenuPopover>
        <MenuList>
          {onMemory && (
            <MenuItem icon={<BrainCircuit />} onClick={onMemory}>
              Memory
            </MenuItem>
          )}
          <MenuItem icon={<PnxSettings />} onClick={onSettings}>
            Settings
          </MenuItem>
          {onShortcuts && (
            <MenuItem
              icon={<PnxKeyboard />}
              onClick={onShortcuts}
              secondaryContent={KEYS.shortcuts}
              aria-keyshortcuts={KEYS.aria.shortcuts}
            >
              Keyboard shortcuts
            </MenuItem>
          )}
        </MenuList>
      </MenuPopover>
    </Menu>
  );

  if (collapsed) {
    const strip = (
      <NavDrawer
        type="inline"
        open
        className={mergeClasses('pnx-rail', styles.drawer, styles.drawerCollapsed)}
        selectedValue={railValue(activeView)}
        // Pressed something on the strip: the sidebar waiting to slide out doesn't.
        onClickCapture={clear}
        aria-label="Sidebar"
        onNavItemSelect={(_, data) => onNavigate(data.value as RailView)}
      >
        <NavDrawerHeader className={mergeClasses(styles.header, styles.headerCollapsed)}>
          <span className={styles.markStrip}><PrimnoxMark size={26} /></span>
          {/* The strip opens by resting the pointer on it, which a tablet has no way to do. */}
          {onToggleCollapsed && NO_HOVER && (
            <Tooltip content="Show sidebar" relationship="label" positioning="after">
              <Button appearance="subtle" icon={<PnxPanelLeft20 />} onClick={onToggleCollapsed} aria-label="Show sidebar" />
            </Tooltip>
          )}
          {!chatOnly && modeSwitch(true)}
        </NavDrawerHeader>
        <NavDrawerBody>
          <LiquidSelection selector={SELECTED} watch={activeView} />
          <div className={styles.collapsedActions}>
            <Tooltip content={`${newLabel} (${KEYS.newChat})`} relationship="description">
              <Button appearance="subtle" size="large" className="pnx-ripple" icon={<PnxAdd24 />} onClick={onNew} aria-label={newLabel} aria-keyshortcuts={KEYS.aria.newChat} />
            </Tooltip>
            {onSearch && (
              <Tooltip content={`Search (${KEYS.search})`} relationship="description">
                <Button appearance="subtle" size="large" icon={<PnxSearch24 />} onClick={onSearch} aria-label="Search" aria-keyshortcuts={KEYS.aria.search} />
              </Tooltip>
            )}
          </div>
          {(admin ? [...PLACES, ADMIN_PLACE] : PLACES).map((d) => (
            <Tooltip key={d.view} content={d.label} relationship="label" positioning="after">
              <NavItem value={d.view} icon={d.icon} aria-label={d.label} className={styles.item} />
            </Tooltip>
          ))}
        </NavDrawerBody>
        <NavDrawerFooter className={mergeClasses(styles.footer, styles.footerCollapsed)}>
          {/* Beside the name when the sidebar is open; over the avatar here, where it moves no row. */}
          {headerActions}
          {accountMenu(
            <Avatar
              name={name}
              color="colorful"
              badge={{ status: connected ? 'available' : 'offline' }}
              role="button"
              tabIndex={0}
              aria-label={`${name}, ${connected ? 'connected' : 'offline'}`}
            />,
          )}
        </NavDrawerFooter>
      </NavDrawer>
    );
    return (
      /* The strip opens the whole sidebar over the page while the pointer
         rests on it (a short wait, so passing over it on the way somewhere
         doesn't), and tucks it away when the pointer leaves. Esc closes it.
         "Keep sidebar open" in it turns the strip back into the sidebar. */
      <div
        className={styles.peekHost}
        data-testid="rail-strip"
        ref={host}
      >
        {strip}
        {peek && (
          <div className={mergeClasses('pnx-peek', styles.peek)} data-testid="rail-peek">
            {full(true)}
          </div>
        )}
      </div>
    );
  }

  return full(false);

  function full(peeking: boolean) {
  return (
    <NavDrawer
      type="inline"
      open
      aria-label={peeking ? 'Whole sidebar' : 'Sidebar'}
      className={mergeClasses('pnx-rail', styles.drawer, peeking && styles.drawerPeek)}
      selectedValue={railValue(activeView)}
      onNavItemSelect={(_, data) => onNavigate(data.value as RailView)}
    >
      <NavDrawerHeader className={mergeClasses(styles.header, styles.headerWrap, peeking && styles.headerPeek)}>
        <div className={peeking ? styles.topPeek : styles.top}>
        <PrimnoxMark size={30} />
        <span className={styles.wordmark}>Primnox</span>
        {headerActions}
        {onToggleCollapsed &&
          (peeking ? (
            <Tooltip content="Keep sidebar open" relationship="label">
              <Button
                appearance="subtle"
                className={styles.toggle}
                icon={<PnxPanelLeft20 />}
                onClick={() => {
                  setPeek(false);
                  onToggleCollapsed();
                }}
                aria-label="Keep sidebar open"
              />
            </Tooltip>
          ) : (
            <Tooltip content="Collapse sidebar" relationship="label">
              <Button appearance="subtle" className={styles.toggle} icon={<PnxPanelLeftClose20 />} onClick={onToggleCollapsed} aria-label="Collapse sidebar" />
            </Tooltip>
          ))}
        </div>
        {!chatOnly && modeSwitch(false, peeking)}
      </NavDrawerHeader>

      <NavDrawerBody>
        {/* N1: one liquid blob under the selected place, stretching to the next. */}
        <LiquidSelection selector={SELECTED} watch={activeView} />
        <div className={mergeClasses(styles.actions, peeking && styles.actionsPeek)}>
          <Button
            appearance="subtle"
            icon={<PnxAdd24 className={styles.newChatIcon} />}
            onClick={onNew}
            className={mergeClasses('pnx-jelly', 'pnx-ripple', styles.action, styles.actionWithHint, styles.newChat)}
            aria-keyshortcuts={KEYS.aria.newChat}
          >
            {newLabel}
            <span className={mergeClasses('pnx-hint', styles.hint)} aria-hidden="true">{KEYS.newChat}</span>
          </Button>
          {onSearch && (
            <Button
              appearance="subtle"
              icon={<PnxSearch24 />}
              onClick={onSearch}
              className={mergeClasses(styles.action, styles.actionWithHint)}
              aria-keyshortcuts={KEYS.aria.search}
            >
              Search
              <span className={mergeClasses('pnx-hint', styles.hint)} aria-hidden="true">{KEYS.search}</span>
            </Button>
          )}
        </div>

        {(admin ? [...PLACES, ADMIN_PLACE] : PLACES).map((d) => (
          <NavItem key={d.view} value={d.view} icon={d.icon} className={styles.item}>
            {d.label}
          </NavItem>
        ))}

        <Recents className={styles.recents}>{children}</Recents>
      </NavDrawerBody>

      <NavDrawerFooter className={styles.footer}>
        {accountMenu(
          <div className={styles.account} role="button" tabIndex={0} aria-label={`${name} — account menu`}>
            <Persona
              className={styles.persona}
              name={name}
              primaryText={{ children: shortName, className: styles.personaText, title: name }}
              secondaryText={{ children: connected ? 'Connected' : 'Offline', className: styles.personaText }}
              presence={{ status: connected ? 'available' : 'offline' }}
              avatar={{ color: 'colorful' }}
              size="large"
            />
            <PnxChevronDown20 />
          </div>,
          true,
        )}
      </NavDrawerFooter>
    </NavDrawer>
  );
  }
}
