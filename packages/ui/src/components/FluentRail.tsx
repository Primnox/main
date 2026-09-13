import {
  AppItem,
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
  tokens,
} from '@fluentui/react-components';
import {
  BookFilled,
  BookRegular,
  BrainCircuitFilled,
  BrainCircuitRegular,
  CalendarLtrFilled,
  CalendarLtrRegular,
  ChatAddRegular,
  FolderFilled,
  FolderRegular,
  NoteFilled,
  NoteRegular,
  SearchRegular,
  SettingsRegular,
  bundleIcon,
} from '@fluentui/react-icons';
import { PrimnoxMark } from './PrimnoxMark';

/* The left shell: destinations + actions + user row. Recents (search,
 * pinned, folders, day-grouped conversation list) is passed in via
 * `children` — this component owns only the shell around it.
 *
 * Built on Fluent's own NavDrawer rather than hand-rolled buttons. That
 * matters beyond looks: NavItem carries the selected/hover treatment, the
 * indicator, roving focus and aria-current that a bare <button> only
 * approximates. An earlier version of this file reimplemented all of it and
 * the result read as "a dark app", not as Fluent.
 *
 * No "Chats" destination: Recents *is* the default view. New chat and Search
 * stay Buttons — they are actions, not places, so they should not sit in the
 * NavItem selection model.
 */
const Folder = bundleIcon(FolderFilled, FolderRegular);
const Note = bundleIcon(NoteFilled, NoteRegular);
const CalendarLtr = bundleIcon(CalendarLtrFilled, CalendarLtrRegular);
const Book = bundleIcon(BookFilled, BookRegular);
const BrainCircuit = bundleIcon(BrainCircuitFilled, BrainCircuitRegular);

export type RailView = 'chats' | 'projects' | 'memory' | 'notes' | 'calendar' | 'library';

/* Memory is a rail destination for browsing what's remembered — distinct from
 * Settings' Privacy tab, which holds the on/off preference for whether Primnox
 * remembers at all.
 *
 * Grouped rather than one flat list. The destinations split cleanly into
 * things you keep (Projects/Notes/Calendar/Library) and what Primnox keeps
 * about you (Memory); NavSectionHeader is Fluent's own component for saying
 * so. Flat, they read as five equivalent tabs. */
const SECTIONS: { heading: string; items: { view: RailView; label: string; icon: React.ReactElement }[] }[] = [
  {
    heading: 'Workspace',
    items: [
      { view: 'projects', label: 'Projects', icon: <Folder /> },
      { view: 'notes', label: 'Notes', icon: <Note /> },
      { view: 'calendar', label: 'Calendar', icon: <CalendarLtr /> },
      { view: 'library', label: 'Library', icon: <Book /> },
    ],
  },
  { heading: 'Personal', items: [{ view: 'memory', label: 'Memory', icon: <BrainCircuit /> }] },
];

const useStyles = makeStyles({
  drawer: { width: '260px', height: '100%' },
  actionRow: {
    display: 'flex',
    gap: tokens.spacingHorizontalXS,
    padding: `${tokens.spacingVerticalXS} 0 ${tokens.spacingVerticalS}`,
  },
  newChat: {
    flex: 1,
    justifyContent: 'flex-start',
    backgroundColor: tokens.colorNeutralBackground1,
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
  },
  newChatIcon: { color: tokens.colorBrandForeground1 },
  recents: {
    flex: 1,
    minHeight: 0,
    overflowY: 'auto',
    marginTop: tokens.spacingVerticalS,
  },
  account: { cursor: 'pointer', width: '100%' },
});

export function FluentRail({
  activeView,
  onNavigate,
  onNewChat,
  onSearch,
  accountName,
  connected,
  onSettings,
  children,
}: {
  activeView: RailView;
  onNavigate: (view: RailView) => void;
  onNewChat: () => void;
  onSearch?: () => void;
  accountName?: string;
  connected: boolean;
  onSettings: () => void;
  children?: React.ReactNode;
}) {
  const styles = useStyles();

  return (
    <NavDrawer
      type="inline"
      open
      className={styles.drawer}
      selectedValue={activeView}
      onNavItemSelect={(_, data) => onNavigate(data.value as RailView)}
    >
      <NavDrawerHeader>
        <AppItem icon={<PrimnoxMark size={26} />}>Primnox</AppItem>
      </NavDrawerHeader>

      <NavDrawerBody>
        <div className={styles.actionRow}>
          {/* Subtle surface with a brand-coloured icon, not a filled lavender
              block. A solid brand fill on a permanently-present control makes
              the accent the loudest thing on every screen; the accent should
              mark state, not furniture. */}
          <Button appearance="subtle" icon={<ChatAddRegular className={styles.newChatIcon} />} onClick={onNewChat} className={styles.newChat}>
            New chat
          </Button>
          {onSearch && (
            <Tooltip content="Search chats" relationship="label">
              <Button appearance="subtle" icon={<SearchRegular />} onClick={onSearch} aria-label="Search chats" />
            </Tooltip>
          )}
        </div>

        {SECTIONS.map((section) => (
          <div key={section.heading}>
            <NavSectionHeader>{section.heading}</NavSectionHeader>
            {section.items.map((d) => (
              <NavItem key={d.view} value={d.view} icon={d.icon}>
                {d.label}
              </NavItem>
            ))}
          </div>
        ))}

        <NavDivider />

        <div className={styles.recents}>{children}</div>
      </NavDrawerBody>

      <NavDrawerFooter>
        <Menu>
          <MenuTrigger disableButtonEnhancement>
            <Persona
              className={styles.account}
              name={accountName ?? 'Account'}
              secondaryText={connected ? 'Connected' : 'Offline'}
              presence={{ status: connected ? 'available' : 'offline' }}
              avatar={{ color: 'colorful' }}
              role="button"
              tabIndex={0}
            />
          </MenuTrigger>
          <MenuPopover>
            <MenuList>
              <MenuItem icon={<SettingsRegular />} onClick={onSettings}>
                Settings
              </MenuItem>
            </MenuList>
          </MenuPopover>
        </Menu>
      </NavDrawerFooter>
    </NavDrawer>
  );
}
