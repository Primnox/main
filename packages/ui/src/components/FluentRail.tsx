import {
  Avatar,
  Button,
  Menu,
  MenuItem,
  MenuList,
  MenuPopover,
  MenuTrigger,
  NavDivider,
  NavDrawer,
  NavDrawerBody,
  NavDrawerFooter,
  NavDrawerHeader,
  NavItem,
  NavSectionHeader,
  Persona,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import {
  Book24Filled,
  Book24Regular,
  BrainCircuit24Filled,
  BrainCircuit24Regular,
  CalendarLtr24Filled,
  CalendarLtr24Regular,
  ChatAdd24Regular,
  ChevronDown20Regular,
  Code24Filled,
  Code24Regular,
  Folder24Filled,
  Folder24Regular,
  HatGraduation24Filled,
  HatGraduation24Regular,
  Note24Filled,
  Note24Regular,
  PanelLeftContract20Regular,
  PanelLeftExpand20Regular,
  Search24Regular,
  SettingsRegular,
  bundleIcon,
} from '@fluentui/react-icons';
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
const Folder = bundleIcon(Folder24Filled, Folder24Regular);
const Note = bundleIcon(Note24Filled, Note24Regular);
const CalendarLtr = bundleIcon(CalendarLtr24Filled, CalendarLtr24Regular);
const Book = bundleIcon(Book24Filled, Book24Regular);
const HatGraduation = bundleIcon(HatGraduation24Filled, HatGraduation24Regular);
const BrainCircuit = bundleIcon(BrainCircuit24Filled, BrainCircuit24Regular);
const Code = bundleIcon(Code24Filled, Code24Regular);

export type RailView = 'chats' | 'code' | 'projects' | 'study' | 'memory' | 'notes' | 'calendar' | 'library';

/* Grouped rather than one flat list: the destinations split cleanly into
 * things you keep (Projects/Notes/Calendar/Library) and what Primnox keeps
 * about you (Memory). */
const SECTIONS: { heading: string; items: { view: RailView; label: string; icon: React.ReactElement }[] }[] = [
  {
    heading: 'Workspace',
    items: [
      { view: 'code', label: 'Code', icon: <Code /> },
      { view: 'projects', label: 'Projects', icon: <Folder /> },
      { view: 'study', label: 'Study', icon: <HatGraduation /> },
      { view: 'notes', label: 'Notes', icon: <Note /> },
      { view: 'calendar', label: 'Calendar', icon: <CalendarLtr /> },
      { view: 'library', label: 'Library', icon: <Book /> },
    ],
  },
  { heading: 'Personal', items: [{ view: 'memory', label: 'Memory', icon: <BrainCircuit /> }] },
];

const useStyles = makeStyles({
  drawer: { width: '296px', height: '100%', flexShrink: 0 },
  drawerCollapsed: { width: '68px' },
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
  headerCollapsed: { flexDirection: 'column', padding: `${tokens.spacingVerticalXL} 0 ${tokens.spacingVerticalM}` },
  /* The reference sets the name as a letter-spaced wordmark, not as a label. */
  wordmark: {
    flex: 1,
    fontSize: tokens.fontSizeBase400,
    fontWeight: tokens.fontWeightRegular,
    letterSpacing: '0.38em',
    textTransform: 'uppercase',
    color: tokens.colorNeutralForeground1,
    userSelect: 'none',
  },
  /* One row geometry for every item in the rail — NavItems and the action rows
     alike — so icons and labels form one column. */
  item: {
    minHeight: '48px',
    fontSize: tokens.fontSizeBase400,
  },
  action: {
    width: '100%',
    minHeight: '48px',
    justifyContent: 'flex-start',
    // NavItem's own inset (10px) less the button's 1px border.
    paddingLeft: `calc(${tokens.spacingHorizontalMNudge} - ${tokens.strokeWidthThin})`,
    fontSize: tokens.fontSizeBase400,
    fontWeight: tokens.fontWeightRegular,
    '& .fui-Button__icon': { marginRight: tokens.spacingHorizontalL, fontSize: '24px', width: '24px', height: '24px' },
  },
  /* New chat carries the reference's selected-looking surface: it is where the
     rail starts, and the one action that is always available. */
  newChat: {
    backgroundColor: tokens.colorNeutralBackground1,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
  },
  newChatIcon: { color: tokens.colorBrandForeground1 },
  actions: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXXS, marginBottom: tokens.spacingVerticalS },
  collapsedActions: { display: 'flex', flexDirection: 'column', alignItems: 'center', gap: tokens.spacingVerticalXS },
  /* At least ~5 rows tall. With minHeight 0 the fixed destinations above took
     the height first: at 375×812 the chat list got one row, at 320×640 none,
     so chats could not be reached at all. Now a short rail scrolls as a whole
     (NavDrawerBody is overflow: auto) instead of crushing the list. */
  recents: {
    flex: 1,
    minHeight: '240px',
    overflowY: 'auto',
    marginTop: tokens.spacingVerticalS,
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
    paddingRight: tokens.spacingHorizontalS,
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
  footerCollapsed: { alignItems: 'center', paddingLeft: 0, paddingRight: 0 },
});

const SELECTED = '.fui-NavItem[aria-current="page"]';

export function FluentRail({
  activeView,
  onNavigate,
  onNewChat,
  onSearch,
  accountName,
  connected,
  onSettings,
  collapsed = false,
  onToggleCollapsed,
  headerActions,
  children,
}: {
  activeView: RailView;
  onNavigate: (view: RailView) => void;
  onNewChat: () => void;
  onSearch?: () => void;
  accountName?: string;
  connected: boolean;
  onSettings: () => void;
  /** Icon-only rail. The destinations stay reachable; the chat list hides. */
  collapsed?: boolean;
  onToggleCollapsed?: () => void;
  /** Small buttons beside the sidebar toggle: where the app-wide ones (usage)
      go when there is no title bar to hold them. */
  headerActions?: React.ReactNode;
  children?: React.ReactNode;
}) {
  const styles = useStyles();
  // An account with neither name nor email (and the dev guest) gave '' here,
  // which drew a nameless row and announced " — account menu".
  const name = accountName || 'Account';

  const accountMenu = (trigger: React.ReactElement) => (
    <Menu>
      <MenuTrigger disableButtonEnhancement>{trigger}</MenuTrigger>
      <MenuPopover>
        <MenuList>
          <MenuItem icon={<SettingsRegular />} onClick={onSettings}>
            Settings
          </MenuItem>
        </MenuList>
      </MenuPopover>
    </Menu>
  );

  if (collapsed) {
    return (
      <NavDrawer
        type="inline"
        open
        className={mergeClasses('pnx-rail', styles.drawer, styles.drawerCollapsed)}
        selectedValue={activeView}
        onNavItemSelect={(_, data) => onNavigate(data.value as RailView)}
      >
        <NavDrawerHeader className={mergeClasses(styles.header, styles.headerCollapsed)}>
          <PrimnoxMark size={26} />
          {headerActions}
          {onToggleCollapsed && (
            <Tooltip content="Show sidebar" relationship="label">
              <Button appearance="subtle" icon={<PanelLeftExpand20Regular />} onClick={onToggleCollapsed} aria-label="Show sidebar" />
            </Tooltip>
          )}
        </NavDrawerHeader>
        <NavDrawerBody>
          <LiquidSelection selector={SELECTED} watch={activeView} />
          <div className={styles.collapsedActions}>
            <Tooltip content="New chat" relationship="label">
              <Button appearance="subtle" size="large" icon={<ChatAdd24Regular className={styles.newChatIcon} />} onClick={onNewChat} aria-label="New chat" />
            </Tooltip>
            {onSearch && (
              <Tooltip content="Search" relationship="label">
                <Button appearance="subtle" size="large" icon={<Search24Regular />} onClick={onSearch} aria-label="Search" />
              </Tooltip>
            )}
          </div>
          <NavDivider />
          {SECTIONS.flatMap((section) => section.items).map((d) => (
            <Tooltip key={d.view} content={d.label} relationship="label" positioning="after">
              <NavItem value={d.view} icon={d.icon} aria-label={d.label} className={styles.item} />
            </Tooltip>
          ))}
        </NavDrawerBody>
        <NavDrawerFooter className={mergeClasses(styles.footer, styles.footerCollapsed)}>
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
  }

  return (
    <NavDrawer
      type="inline"
      open
      className={mergeClasses('pnx-rail', styles.drawer)}
      selectedValue={activeView}
      onNavItemSelect={(_, data) => onNavigate(data.value as RailView)}
    >
      <NavDrawerHeader className={styles.header}>
        <PrimnoxMark size={30} />
        <span className={styles.wordmark}>Primnox</span>
        {headerActions}
        {onToggleCollapsed && (
          <Tooltip content="Collapse sidebar" relationship="label">
            <Button appearance="subtle" icon={<PanelLeftContract20Regular />} onClick={onToggleCollapsed} aria-label="Collapse sidebar" />
          </Tooltip>
        )}
      </NavDrawerHeader>

      <NavDrawerBody>
        {/* N1: one liquid blob under the selected place, stretching to the next. */}
        <LiquidSelection selector={SELECTED} watch={activeView} />
        <div className={styles.actions}>
          <Button
            appearance="subtle"
            icon={<ChatAdd24Regular className={styles.newChatIcon} />}
            onClick={onNewChat}
            className={mergeClasses('pnx-jelly', styles.action, styles.newChat)}
          >
            New chat
          </Button>
          {onSearch && (
            <Button appearance="subtle" icon={<Search24Regular />} onClick={onSearch} className={styles.action}>
              Search
            </Button>
          )}
        </div>

        {SECTIONS.map((section) => (
          <div key={section.heading}>
            <NavSectionHeader>{section.heading}</NavSectionHeader>
            {section.items.map((d) => (
              <NavItem key={d.view} value={d.view} icon={d.icon} className={styles.item}>
                {d.label}
              </NavItem>
            ))}
          </div>
        ))}

        <NavDivider />

        <div className={styles.recents}>{children}</div>
      </NavDrawerBody>

      <NavDrawerFooter className={styles.footer}>
        {accountMenu(
          <div className={styles.account} role="button" tabIndex={0} aria-label={`${name} — account menu`}>
            <Persona
              className={styles.persona}
              name={name}
              primaryText={{ className: styles.personaText }}
              secondaryText={{ children: connected ? 'Connected' : 'Offline', className: styles.personaText }}
              presence={{ status: connected ? 'available' : 'offline' }}
              avatar={{ color: 'colorful' }}
              size="large"
            />
            <ChevronDown20Regular />
          </div>,
        )}
      </NavDrawerFooter>
    </NavDrawer>
  );
}
