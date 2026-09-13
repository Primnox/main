import {
  Avatar,
  Button,
  Menu,
  MenuItem,
  MenuList,
  MenuPopover,
  MenuTrigger,
  PresenceBadge,
  Text,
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
 * No "Chats" destination: Recents *is* the default view. The rewrite's
 * reference board (2026-09-12) shows exactly four real destinations —
 * Projects, Notes, Calendar, Library — plus New Chat/Search as actions on
 * Recents, not separate screens.
 *
 * The account row is a native Fluent `Menu`, built from scratch for this
 * rewrite rather than reusing the old CRT `AccountMenu`/`RowMenu` — this is
 * a full rewrite, not a restyle, so there's no reason to carry that
 * dependency forward. Fluent's `Menu` also auto-flips to open upward when
 * there's no room below, which the old anchor-positioned `RowMenu` didn't.
 */
const Folder = bundleIcon(FolderFilled, FolderRegular);
const Note = bundleIcon(NoteFilled, NoteRegular);
const CalendarLtr = bundleIcon(CalendarLtrFilled, CalendarLtrRegular);
const Book = bundleIcon(BookFilled, BookRegular);
const BrainCircuit = bundleIcon(BrainCircuitFilled, BrainCircuitRegular);

export type RailView = 'chats' | 'projects' | 'memory' | 'notes' | 'calendar' | 'library';

// Memory is a rail destination for browsing/managing what's remembered —
// distinct from Settings' Privacy tab, which holds the on/off preference for
// whether Primnox remembers at all. Same split a later reference board made
// explicit (2026-09-13): rail Memory = the data, Settings Privacy = the toggle.
const DESTINATIONS: { view: RailView; label: string; icon: React.ReactElement }[] = [
  { view: 'projects', label: 'Projects', icon: <Folder /> },
  { view: 'memory', label: 'Memory', icon: <BrainCircuit /> },
  { view: 'notes', label: 'Notes', icon: <Note /> },
  { view: 'calendar', label: 'Calendar', icon: <CalendarLtr /> },
  { view: 'library', label: 'Library', icon: <Book /> },
];

const useStyles = makeStyles({
  rail: {
    display: 'flex',
    flexDirection: 'column',
    width: '260px',
    flex: 'none',
    minWidth: 0,
    height: '100%',
    backgroundColor: tokens.colorNeutralBackground2,
    borderRight: `1px solid ${tokens.colorNeutralStroke1}`,
  },
  brand: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalM} ${tokens.spacingHorizontalM} ${tokens.spacingVerticalS}`,
  },
  brandText: {
    display: 'flex',
    flexDirection: 'column',
    lineHeight: '1.2',
  },
  brandName: {
    fontSize: tokens.fontSizeBase300,
    fontWeight: tokens.fontWeightSemibold,
    letterSpacing: '0.08em',
  },
  brandTagline: {
    fontSize: '9px',
    letterSpacing: '0.1em',
    textTransform: 'uppercase',
    color: tokens.colorNeutralForeground3,
  },
  actionRow: {
    display: 'flex',
    gap: tokens.spacingHorizontalXS,
    padding: tokens.spacingHorizontalS,
  },
  destinations: {
    display: 'flex',
    flexDirection: 'column',
    gap: '2px',
    padding: `0 ${tokens.spacingHorizontalS}`,
    paddingBottom: tokens.spacingVerticalS,
  },
  navItem: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalSNudge} ${tokens.spacingHorizontalS}`,
    borderRadius: tokens.borderRadiusMedium,
    fontSize: tokens.fontSizeBase300,
    color: tokens.colorNeutralForeground2,
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
  },
  navItemActive: {
    backgroundColor: tokens.colorBrandBackground2,
    color: tokens.colorBrandForeground2,
    ':hover': { backgroundColor: tokens.colorBrandBackground2Hover },
  },
  recents: {
    flex: 1,
    minHeight: 0,
    overflowY: 'auto',
    borderTop: `1px solid ${tokens.colorNeutralStroke2}`,
  },
  accountRow: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: tokens.spacingHorizontalS,
    borderTop: `1px solid ${tokens.colorNeutralStroke1}`,
    cursor: 'pointer',
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
  },
  accountAvatar: {
    position: 'relative',
  },
  accountPresence: {
    position: 'absolute',
    right: '-2px',
    bottom: '-2px',
  },
  accountName: {
    flex: 1,
    minWidth: 0,
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
  },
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
    <nav className={styles.rail} aria-label="Primnox">
      <div className={styles.brand}>
        <PrimnoxMark size={22} />
        <div className={styles.brandText}>
          <span className={styles.brandName}>PRIMNOX</span>
          <span className={styles.brandTagline}>Think · Create · Explore</span>
        </div>
      </div>

      <div className={styles.actionRow}>
        <Tooltip content="New chat" relationship="label">
          <Button appearance="subtle" icon={<ChatAddRegular />} onClick={onNewChat}>
            New chat
          </Button>
        </Tooltip>
        {onSearch && (
          <Tooltip content="Search chats" relationship="label">
            <Button appearance="subtle" icon={<SearchRegular />} onClick={onSearch} aria-label="Search chats" />
          </Tooltip>
        )}
      </div>

      <div className={styles.destinations}>
        {DESTINATIONS.map((d) => {
          const active = activeView === d.view;
          return (
            <button
              key={d.view}
              type="button"
              className={`${styles.navItem} ${active ? styles.navItemActive : ''}`}
              aria-current={active ? 'page' : undefined}
              onClick={() => onNavigate(d.view)}
            >
              {d.icon}
              {d.label}
            </button>
          );
        })}
      </div>

      <div className={styles.recents}>{children}</div>

      <Menu>
        <MenuTrigger disableButtonEnhancement>
          <div className={styles.accountRow} role="button" tabIndex={0}>
            <div className={styles.accountAvatar}>
              <Avatar name={accountName} size={28} />
              <PresenceBadge
                className={styles.accountPresence}
                status={connected ? 'available' : 'offline'}
                size="extra-small"
              />
            </div>
            <Text className={styles.accountName} weight="medium">
              {accountName ?? 'Account'}
            </Text>
          </div>
        </MenuTrigger>
        <MenuPopover>
          <MenuList>
            <MenuItem icon={<SettingsRegular />} onClick={onSettings}>
              Settings
            </MenuItem>
          </MenuList>
        </MenuPopover>
      </Menu>
    </nav>
  );
}
