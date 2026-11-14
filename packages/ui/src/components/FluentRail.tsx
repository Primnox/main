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
  Book20Filled,
  Book20Regular,
  BrainCircuit20Filled,
  BrainCircuit20Regular,
  CalendarLtr20Filled,
  CalendarLtr20Regular,
  ChatAdd20Regular,
  ChevronDown20Regular,
  Folder20Filled,
  Folder20Regular,
  HatGraduation20Filled,
  HatGraduation20Regular,
  Note20Filled,
  Note20Regular,
  PanelLeftContract20Regular,
  PanelLeftExpand20Regular,
  Search20Regular,
  SettingsRegular,
  TaskListLtr20Filled,
  TaskListLtr20Regular,
  bundleIcon,
} from '@fluentui/react-icons';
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
 * Icons are the sized 20px set. The unsized icons are 1em, so inside a NavItem
 * they took the text size and read as specks beside the button icons.
 */
const Folder = bundleIcon(Folder20Filled, Folder20Regular);
const Note = bundleIcon(Note20Filled, Note20Regular);
const CalendarLtr = bundleIcon(CalendarLtr20Filled, CalendarLtr20Regular);
const Book = bundleIcon(Book20Filled, Book20Regular);
const HatGraduation = bundleIcon(HatGraduation20Filled, HatGraduation20Regular);
const BrainCircuit = bundleIcon(BrainCircuit20Filled, BrainCircuit20Regular);
const TaskList = bundleIcon(TaskListLtr20Filled, TaskListLtr20Regular);

export type RailView = 'chats' | 'projects' | 'study' | 'memory' | 'notes' | 'tasks' | 'calendar' | 'library';

/* Grouped rather than one flat list: the destinations split cleanly into
 * things you keep (Projects/Notes/Tasks/Calendar/Library) and what Primnox keeps
 * about you (Memory). */
const SECTIONS: { heading: string; items: { view: RailView; label: string; icon: React.ReactElement }[] }[] = [
  {
    heading: 'Workspace',
    items: [
      { view: 'projects', label: 'Projects', icon: <Folder /> },
      { view: 'study', label: 'Study', icon: <HatGraduation /> },
      { view: 'notes', label: 'Notes', icon: <Note /> },
      { view: 'tasks', label: 'Tasks', icon: <TaskList /> },
      { view: 'calendar', label: 'Calendar', icon: <CalendarLtr /> },
      { view: 'library', label: 'Library', icon: <Book /> },
    ],
  },
  { heading: 'Personal', items: [{ view: 'memory', label: 'Memory', icon: <BrainCircuit /> }] },
];

const useStyles = makeStyles({
  /* Background2, the theme's "rail, side panels" plane. Fluent's NavDrawer
     paints Background4 by default, the raised/hover plane, which made the rail
     the brightest surface in the app, brighter than the cards. */
  drawer: { width: '272px', height: '100%', flexShrink: 0, backgroundColor: tokens.colorNeutralBackground2 },
  drawerCollapsed: { width: '60px' },
  // NavDrawerHeader lays its children out as a column by default.
  header: {
    display: 'flex',
    flexDirection: 'row',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    padding: `${tokens.spacingVerticalXL} ${tokens.spacingHorizontalM} ${tokens.spacingVerticalL} ${tokens.spacingHorizontalL}`,
  },
  headerCollapsed: { flexDirection: 'column', padding: `${tokens.spacingVerticalXL} 0 ${tokens.spacingVerticalM}` },
  /* The reference sets the name as a letter-spaced wordmark, not as a label. */
  wordmark: {
    flex: 1,
    fontSize: tokens.fontSizeBase300,
    fontWeight: tokens.fontWeightRegular,
    letterSpacing: '0.38em',
    textTransform: 'uppercase',
    color: tokens.colorNeutralForeground1,
    userSelect: 'none',
  },
  /* One row geometry for every item in the rail — NavItems and the action rows
     alike — so icons and labels form one column. */
  /* Fluent's own row (40px, 20px icon, 14px text). At 48/24/16 the rail
     outweighed the page it navigates, and left room for two or three chats. */
  item: {
    minHeight: '40px',
    fontSize: tokens.fontSizeBase300,
    /* NavItem paints Background4 at rest, the plane of the drawer it expects.
       On this rail (Background2) that turned every row into a lighter block,
       brighter than the cards, and the current page looked like the rest.
       Rows sit on the rail; pointing at one lifts it a step; the current page
       takes the selected surface as well as the indicator. */
    backgroundColor: 'transparent',
    ':hover': { backgroundColor: tokens.colorNeutralBackground2Hover },
    ':active': { backgroundColor: tokens.colorNeutralBackground2Pressed },
    '&[aria-current="page"]': { backgroundColor: tokens.colorNeutralBackground2Selected },
    '&[aria-current="page"]:hover': { backgroundColor: tokens.colorNeutralBackground2Selected },
  },
  action: {
    width: '100%',
    minHeight: '40px',
    justifyContent: 'flex-start',
    // NavItem's own inset (10px) less the button's 1px border.
    paddingLeft: `calc(${tokens.spacingHorizontalMNudge} - ${tokens.strokeWidthThin})`,
    fontSize: tokens.fontSizeBase300,
    fontWeight: tokens.fontWeightRegular,
    '& .fui-Button__icon': { marginRight: tokens.spacingHorizontalM, fontSize: '20px', width: '20px', height: '20px' },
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
  recents: {
    flex: 1,
    minHeight: 0,
    overflowY: 'auto',
    marginTop: tokens.spacingVerticalS,
  },
  account: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, width: '100%', cursor: 'pointer' },
  persona: { flex: 1, minWidth: 0 },
  footerCollapsed: { justifyContent: 'center' },
});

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
  children?: React.ReactNode;
}) {
  const styles = useStyles();
  const name = accountName ?? 'Account';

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
        className={mergeClasses(styles.drawer, styles.drawerCollapsed)}
        selectedValue={activeView}
        onNavItemSelect={(_, data) => onNavigate(data.value as RailView)}
      >
        <NavDrawerHeader className={mergeClasses(styles.header, styles.headerCollapsed)}>
          <PrimnoxMark size={24} />
          {onToggleCollapsed && (
            <Tooltip content="Show sidebar" relationship="label">
              <Button appearance="subtle" icon={<PanelLeftExpand20Regular />} onClick={onToggleCollapsed} aria-label="Show sidebar" />
            </Tooltip>
          )}
        </NavDrawerHeader>
        <NavDrawerBody>
          <div className={styles.collapsedActions}>
            <Tooltip content="New chat" relationship="label">
              <Button appearance="subtle" size="large" icon={<ChatAdd20Regular className={styles.newChatIcon} />} onClick={onNewChat} aria-label="New chat" />
            </Tooltip>
            {onSearch && (
              <Tooltip content="Search" relationship="label">
                <Button appearance="subtle" size="large" icon={<Search20Regular />} onClick={onSearch} aria-label="Search" />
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
        <NavDrawerFooter className={styles.footerCollapsed}>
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
      className={styles.drawer}
      selectedValue={activeView}
      onNavItemSelect={(_, data) => onNavigate(data.value as RailView)}
    >
      <NavDrawerHeader className={styles.header}>
        <PrimnoxMark size={26} />
        <span className={styles.wordmark}>Primnox</span>
        {onToggleCollapsed && (
          <Tooltip content="Collapse sidebar" relationship="label">
            <Button appearance="subtle" icon={<PanelLeftContract20Regular />} onClick={onToggleCollapsed} aria-label="Collapse sidebar" />
          </Tooltip>
        )}
      </NavDrawerHeader>

      <NavDrawerBody>
        <div className={styles.actions}>
          <Button
            appearance="subtle"
            icon={<ChatAdd20Regular className={styles.newChatIcon} />}
            onClick={onNewChat}
            className={mergeClasses(styles.action, styles.newChat)}
          >
            New chat
          </Button>
          {onSearch && (
            <Button appearance="subtle" icon={<Search20Regular />} onClick={onSearch} className={styles.action}>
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

      <NavDrawerFooter>
        {accountMenu(
          <div className={styles.account} role="button" tabIndex={0} aria-label={`${name} — account menu`}>
            <Persona
              className={styles.persona}
              name={name}
              secondaryText={connected ? 'Connected' : 'Offline'}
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
