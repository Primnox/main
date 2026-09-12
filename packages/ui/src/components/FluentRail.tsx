import { Avatar, Button, Tooltip, makeStyles, tokens } from '@fluentui/react-components';
import {
  BookFilled,
  BookRegular,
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

/* The left shell: destinations + actions + user row. Recents (the existing
 * chat-list — search input, pinned, folders, day groups, drag-to-reorder)
 * stays exactly where its ~20 interdependent state variables already live,
 * in App.tsx — this component only wraps it via `children`. Extracting that
 * content into packages/ui too is future work, not this feature's job; the
 * risk of a state/behaviour regression wasn't worth it for a restyle.
 *
 * No "Chats" destination: Recents *is* the default view. The board this was
 * built from (2026-09-12) shows exactly four real destinations — Projects,
 * Notes, Calendar, Library — plus New Chat/Search as actions on Recents, not
 * separate screens, and an account row that already exists as
 * `overlay === 'settings'` in App.tsx and just needed a new entry point.
 */
const Folder = bundleIcon(FolderFilled, FolderRegular);
const Note = bundleIcon(NoteFilled, NoteRegular);
const CalendarLtr = bundleIcon(CalendarLtrFilled, CalendarLtrRegular);
const Book = bundleIcon(BookFilled, BookRegular);

export type RailView = 'chats' | 'projects' | 'notes' | 'calendar' | 'library';

const DESTINATIONS: { view: RailView; label: string; icon: React.ReactElement }[] = [
  { view: 'projects', label: 'Projects', icon: <Folder /> },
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
  userRow: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: tokens.spacingHorizontalS,
    borderTop: `1px solid ${tokens.colorNeutralStroke1}`,
    cursor: 'pointer',
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
  },
  userName: {
    fontSize: tokens.fontSizeBase200,
    fontWeight: tokens.fontWeightMedium,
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
  onAvatarClick,
  userName,
  children,
}: {
  activeView: RailView;
  onNavigate: (view: RailView) => void;
  onNewChat: () => void;
  onSearch?: () => void;
  onAvatarClick: () => void;
  userName?: string;
  children?: React.ReactNode;
}) {
  const styles = useStyles();

  return (
    <nav className={styles.rail} aria-label="Primnox">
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

      <button type="button" className={styles.userRow} onClick={onAvatarClick} aria-label="Settings">
        <Avatar name={userName} size={28} />
        <span className={styles.userName}>{userName ?? 'Account'}</span>
        <SettingsRegular fontSize={16} />
      </button>
    </nav>
  );
}
