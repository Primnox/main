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
  Book20Filled,
  Book20Regular,
  BrainCircuit20Filled,
  BrainCircuit20Regular,
  CalendarLtr20Filled,
  CalendarLtr20Regular,
  ChatAdd20Regular,
  Folder20Filled,
  Folder20Regular,
  Note20Filled,
  Note20Regular,
  Search20Regular,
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
/* The sized 20px set, as Fluent's own Nav examples use. The unsized icons are
   1em, so inside a NavItem they took the 14px text size and rendered as faint
   specks beside the 20px icons on the buttons around them. */
const Folder = bundleIcon(Folder20Filled, Folder20Regular);
const Note = bundleIcon(Note20Filled, Note20Regular);
const CalendarLtr = bundleIcon(CalendarLtr20Filled, CalendarLtr20Regular);
const Book = bundleIcon(Book20Filled, Book20Regular);
const BrainCircuit = bundleIcon(BrainCircuit20Filled, BrainCircuit20Regular);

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
    // Same inset and icon gap as the NavItems below, so the column of icons
    // starts at the top of the rail rather than a few pixels to the right.
    paddingLeft: `calc(${tokens.spacingHorizontalMNudge} - ${tokens.strokeWidthThin})`,
    '& .fui-Button__icon': { marginRight: tokens.spacingHorizontalL },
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
          <Button appearance="subtle" icon={<ChatAdd20Regular className={styles.newChatIcon} />} onClick={onNewChat} className={styles.newChat}>
            New chat
          </Button>
          {onSearch && (
            <Tooltip content="Search chats" relationship="label">
              <Button appearance="subtle" icon={<Search20Regular />} onClick={onSearch} aria-label="Search chats" />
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
