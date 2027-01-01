import { chatHasFiles, useTabsChanged } from './workspace/tabs';
import { useLayoutEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react';
import {
  Button,
  Checkbox,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  List,
  ListItem,
  Menu,
  MenuDivider,
  MenuGroup,
  MenuGroupHeader,
  MenuItem,
  MenuItemRadio,
  MenuList,
  MenuPopover,
  MenuTrigger,
  Text,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { Dialog } from './Dialog';
import { PnxArchive, PnxArchive20, PnxBoard, PnxChevronRight, PnxDelete, PnxEyeOff, PnxEyeOff20, PnxFolder, PnxFolderAdd20, PnxList, PnxMore, PnxPin, PnxPinFilled, PnxPinOff, PnxPrimnox, PnxRefresh, PnxRename, RailListSkeleton } from '@primnox/ui';
import { listColour, onColours } from './desk/colours';
import { PLACES, placeOf, putOnDesk, takeOffDesk, useDeskPins } from './desk/pins';
import { useWaitingChats } from './data/waitingChats';
import { useReplyMarks } from './data/replyMarks';
import { api } from '../lib/crs';
import { prefersReducedMotion } from '../lib/motionPrefs';
import { IS_WEB } from '../lib/platform';
import { RANGE_LABEL, readRecentsRange, withinRange, writeRecentsRange, type RecentsRange } from './recentsRange';
import type { ChatApi } from './data/useChat';
import { ArchivedChatsDialog } from './ArchivedChatsDialog';
import { offerUndo } from './undo';
import { autoRename, ChatName } from './chatNames';
import { NameDialog } from './NameDialog';
import { ProjectMenu } from './ProjectMenu';
import { OverflowText } from './OverflowTooltip';
import { failed, notice } from '../lib/notice';

/* The backend names an untitled chat "New Chat" and retitles it from its
   first message (chat/turns.py DEFAULT_TITLE), so that value is a marker and
   stays as it is. It reads like every other label in the app: sentence case. */
export const shownTitle = (title: string) => (title === 'New Chat' ? 'New chat' : title);

const useStyles = makeStyles({
  /* No horizontal padding of its own: the drawer body already insets its
     children, and adding more pushed these rows' icons out of line with the
     NavItems above them. */
  selectBar: { flexWrap: 'wrap', display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXS, padding: `0 ${tokens.spacingHorizontalS}` },
  /* The count and Cancel on one line, what to do with them on the next. */
  selectBreak: { flexBasis: '100%' },
  selectCount: { flex: 1, fontSize: tokens.fontSizeBase200, color: tokens.colorNeutralForeground3 },
  root: {
    isolation: 'isolate',
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalXS,
    padding: `${tokens.spacingVerticalS} 0`,
  },
  /* Actions in the rail read as rows of the same list as the destinations:
     same icon column, same regular weight, full width. A Button's default
     semibold label made them louder than the places they sit under. */
  row: {
    justifyContent: 'flex-start',
    width: '100%',
    minHeight: '40px',
    // NavItem's own geometry (10px inset, 16px icon gap), read from the
    // rendered component, so icons and labels line up down the whole rail.
    paddingLeft: `calc(${tokens.spacingHorizontalMNudge} - ${tokens.strokeWidthThin})`,
    fontWeight: tokens.fontWeightRegular,
    '& .fui-Button__icon': { marginRight: tokens.spacingHorizontalL },
  },
  groupLabel: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalXS,
    padding: `${tokens.spacingVerticalL} ${tokens.spacingHorizontalMNudge} ${tokens.spacingVerticalXS}`,
    fontSize: tokens.fontSizeBase300,
    fontWeight: tokens.fontWeightRegular,
    color: tokens.colorNeutralForeground3,
  },
  /* The space above is the row's and not the word's, so the … is level with the word whatever its size: on a phone it is larger, and stood
     8 px above. */
  header: {
    display: 'flex',
    alignItems: 'center',
    paddingTop: tokens.spacingVerticalM,
    justifyContent: 'space-between',
    // As a chat's row has, so that every … stands on one line (FluentRail `toggle`).
    paddingRight: tokens.spacingHorizontalXXS,
    // "Chats" then "Today" 44px apart read as two empty headings.
    '& + * > :first-child, & + div': { paddingTop: tokens.spacingVerticalXS },
  },
  headerLabel: { padding: `0 ${tokens.spacingHorizontalMNudge}` },
  folder: { borderRadius: tokens.borderRadiusXLarge, transition: 'background-color 160ms, box-shadow 160ms' },
  folderOver: { backgroundColor: 'color-mix(in srgb, var(--pnx-main, #8e95e1) 12%, transparent)', boxShadow: 'inset 0 0 0 1.5px var(--pnx-main, #8e95e1)' },
  /* Lit as a whole, its … too, as a chat's row is. */
  folderRow: {
    display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXXS, paddingRight: tokens.spacingHorizontalXXS,
    borderRadius: tokens.borderRadiusLarge, transition: 'background-color 160ms var(--pnx-ease-out)',
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
  },
  folderToggle: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    // What is left beside the …, and never more: a long name pushed the … out of the sidebar (2027-01-01).
    flex: 1,
    minWidth: 0,
    minHeight: '38px',
    padding: `0 0 0 ${tokens.spacingHorizontalMNudge}`,
    borderRadius: tokens.borderRadiusLarge,
    textAlign: 'left',
    fontSize: tokens.fontSizeBase300,
    color: tokens.colorNeutralForeground2,
  },
  folderName: { flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  chevron: { flexShrink: 0, transition: 'transform 0.28s var(--pnx-ease-spring)' },
  chevronOpen: { transform: 'rotate(90deg)' },
  folderCount: { color: tokens.colorNeutralForeground3, fontSize: tokens.fontSizeBase200 },
  /* A project's chats stand under it: their squares under its folder, their names under its name. */
  nested: { paddingLeft: '24px' },
  nestedEmpty: { paddingLeft: '30px' },
  // So that the row pointed at and the open one beside it are two.
  list: { display: 'flex', flexDirection: 'column', rowGap: '1px' },
  convoRow: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalXXS,
    minHeight: '32px',
    padding: `0 ${tokens.spacingHorizontalXXS} 0 ${tokens.spacingHorizontalMNudge}`,
    borderRadius: tokens.borderRadiusLarge,
    // The rail's own size (FluentRail): chats are a list, not headings.
    fontSize: tokens.fontSizeBase300,
    transition: 'background-color 160ms var(--pnx-ease-out)',
    color: tokens.colorNeutralForeground1,
    cursor: 'pointer',
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
    // The row menu stays out of the way until the row is pointed at or focused.
    '& .row-more': { opacity: 0 },
    ':hover .row-more': { opacity: 1 },
    ':focus-within .row-more': { opacity: 1 },
  },
  convoRowActive: { position: 'relative', color: tokens.colorNeutralForeground1, ':hover': { backgroundColor: 'transparent' } },
  /* Behind every row's words (the list is its own layer, below), so it can slide past them. */
  plate: {
    position: 'absolute',
    inset: 0,
    zIndex: -1,
    borderRadius: tokens.borderRadiusLarge,
    // What is lifted off the sidebar, as the rail's own selection is. Fluent's selected grey was, in light mode, two
    // steps from the sidebar's (#ebebeb on #e9e9ee), and the open chat looked like the others.
    backgroundColor: 'var(--pnx-desk-up)',
    pointerEvents: 'none',
  },
  needsYou: {
    flex: 'none', marginLeft: tokens.spacingHorizontalXS, padding: '0 6px', borderRadius: '999px',
    fontSize: tokens.fontSizeBase200, lineHeight: '18px', fontWeight: tokens.fontWeightSemibold,
    color: tokens.colorBrandForeground1, backgroundColor: tokens.colorBrandBackground2,
  },
  convoTitle: {
    flex: 1,
    minWidth: 0,
    display: 'block',
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
    padding: `${tokens.spacingVerticalXXS} 0`,
  },
  replyCell: { flex: 'none', display: 'flex', alignItems: 'center', justifyContent: 'center', width: '18px' },
  convoCell: { display: 'flex', flex: 'none', alignItems: 'center' },
  // The chat's title is quoted in the dialog; an unbroken one ran out of it.
  dialogText: { overflowWrap: 'anywhere' },
  listError: { display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: tokens.spacingVerticalXXS },
  empty: {
    // Its words begin where the names of the rows around it do.
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalMNudge}`,
    color: tokens.colorNeutralForeground3,
    fontSize: tokens.fontSizeBase200,
  },
});

/* By calendar day, not by elapsed hours. "Less than 24 hours ago" filed a
   chat from 11:47 last night under Today at 6:30 this evening. */
/* Twenty pins show; the rest sit behind "Show more" so pins never push the
   chat list off the screen. */
const PINNED_MAX = 20;

export function dayGroup(updatedAt: string | number, now = new Date()): string {
  const ms = typeof updatedAt === 'number' ? updatedAt : new Date(updatedAt).getTime();
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const day = 86_400_000;
  if (ms >= startOfToday) return 'Today';
  if (ms >= startOfToday - day) return 'Yesterday';
  if (ms >= startOfToday - 6 * day) return 'This week';
  return 'Older';
}

/* A cut-off title's full text opens just past the row's … glyph. Right after
   the text it covered the … button, and a click meant for the menu landed on
   the tooltip. It cannot open beside the sidebar instead: Fluent hides a
   tooltip that has left its anchor's scroll area entirely (the list ends 2 px
   after the button). */
const ROW_TIP = { position: 'after', offset: { mainAxis: 22 } } as const;

/** Real backend shape (see api.listConversations in lib/crs.ts) — snake_case,
 *  matching what the Python backend actually sends over the wire. */
interface Conversation {
  id: string;
  title: string;
  updated_at: string | number;
  pinned_at?: string | number | null;
  folder_id?: string | null;
  incognito?: number | boolean;
  turn_count?: number;
}

interface Folder {
  id: string;
  name: string;
  instructions?: string;
  memory_off?: number | boolean;
  conversation_count?: number;
}

/* The chat's tile on the desk, very small, before its name: a thing keeps its colour wherever it is
   shown. A square, not a dot: the round drop at the row's end already means a reply. Every chat has one: grey until it had
   been opened, a list was mostly rows of what looked like empty tick boxes (2027-01-01). */
function ChatTile({ id }: { id: string }) {
  const colour = useSyncExternalStore(onColours, () => listColour(id));
  return <i className="pnx-mini-tile" aria-hidden="true" style={{ backgroundColor: colour }} />;
}

/* The open chat's plate: one plate that slides to the chat you pick, as the rail's
   own selection does, instead of one going out and another coming on. It belongs to
   its row, so it is always in the right place whatever the list does meanwhile. */
let plateWas: number | null = null;
function OpenPlate({ className }: { className: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const top = el.getBoundingClientRect().top;
    const moved = plateWas === null ? 0 : plateWas - top;
    plateWas = top;
    if (!moved || Math.abs(moved) > 900 || prefersReducedMotion()) return;
    el.animate?.([{ translate: `0 ${moved}px` }, { translate: '0 0' }], { duration: 360, easing: 'cubic-bezier(0.23, 1, 0.32, 1)' });
  }, []);
  return <span ref={ref} className={className} aria-hidden="true" />;
}

type RowActions = {
  folders: Folder[];
  onRename: (c: Conversation) => void;
  onAutoRename: (c: Conversation) => void;
  onPin: (c: Conversation) => void;
  onMove: (c: Conversation, folderId: string | null) => void;
  onArchive: (c: Conversation) => void;
  onDelete: (c: Conversation) => void;
  selected: Set<string> | null;
  onToggle: (id: string) => void;
};

/* The conversation list in the rail.
 *
 * Conversations filed in a folder are listed under that folder. They used to
 * be filtered out of the day groups and never drawn anywhere else, so filing
 * a chat made it disappear from the sidebar entirely.
 */
const PAGE = 100;
/** A chat being dragged; its own type, so a project takes nothing else. */
export const CHAT_DRAG = 'application/x-primnox-chat';

export function RecentsPanel({
  chat,
  activeConversationId,
  onOpen,
  onIncognito,
  onNewChatIn,
}: {
  /** A new chat that belongs to this project. */
  onNewChatIn?: (folderId: string) => void;
  chat: ChatApi;
  activeConversationId: string;
  onOpen: (id: string) => void;
  onIncognito: () => void;
}) {
  const styles = useStyles();
  const { conversations, folders, conversationsLoaded: loaded } = chat;
  useTabsChanged();
  const [dropOn, setDropOn] = useState<string | null>(null);
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  const [allPinned, setAllPinned] = useState(false);
  const [creatingFolder, setCreatingFolder] = useState(false);
  const [renaming, setRenaming] = useState<Conversation | null>(null);
  const [deleting, setDeleting] = useState<Conversation | null>(null);
  const [archivedOpen, setArchivedOpen] = useState(false);
  // Chats ticked for deleting together; null when not selecting.
  const [selected, setSelected] = useState<Set<string> | null>(null);
  const [confirmMany, setConfirmMany] = useState(false);
  const [shown, setShown] = useState(PAGE);
  const [range, setRange] = useState<RecentsRange>(readRecentsRange);

  /* A chat nobody has written in is not listed: New chat reuses it, so a row for
     it is only ever an empty "New Chat". The open one joins the list when its
     first message names it, a moment before its turn is counted. */
  const filtered = (conversations as Conversation[]).filter(
    (c) => (c.turn_count ?? 1) > 0 || chatHasFiles(c.id) || (c.id === activeConversationId && c.title !== 'New Chat'),
  );

  const pinned = filtered.filter((c) => c.pinned_at);
  const inFolder = (id: string) => filtered.filter((c) => !c.pinned_at && c.folder_id === id);
  const loose = filtered.filter((c) => !c.pinned_at && !c.folder_id && withinRange(c.updated_at, range));
  const groups = useMemo(() => {
    const byGroup = new Map<string, Conversation[]>();
    // Drawn a page at a time: hundreds of rows make every click in the rail slow.
    for (const c of loose.slice(0, shown)) {
      const g = dayGroup(c.updated_at);
      byGroup.set(g, [...(byGroup.get(g) ?? []), c]);
    }
    return byGroup;
  }, [loose, shown]);

  const actions: RowActions = {
    folders,
    onRename: setRenaming,
    onAutoRename: (c) => void autoRename(c.id, chat.refreshList),
    onPin: (c) => chat.setPinned(c.id, !c.pinned_at).catch(failed(c.pinned_at ? 'Could not unpin that chat.' : 'Could not pin that chat.')),
    onMove: (c, folderId) => chat.moveToFolder(c.id, folderId).catch(failed('Could not move that chat.')),
    onArchive: (c) => {
      const open = c.id === activeConversationId;
      chat.archiveConversation(c.id).then(
        () => offerUndo('Chat archived.', async () => {
          await api.updateConversation(c.id, { archived: false });
          await chat.refreshList();
          if (open) onOpen(c.id);
        }),
        () => undefined,
      );
    },
    onDelete: setDeleting,
    selected,
    onToggle: (id) =>
      setSelected((s) => {
        const next = new Set(s);
        if (next.has(id)) next.delete(id);
        else next.add(id);
        return next;
      }),
  };

  const deleteSelected = async () => {
    const ids = [...(selected ?? [])];
    setConfirmMany(false);
    setSelected(null);
    // One at a time: a failure leaves that chat listed and does not stop the rest,
    // and is said at the end (it was silent: a chat still listed looked missed).
    let missed = 0;
    for (const id of ids) await Promise.resolve(chat.deleteConversation(id)).catch(() => (missed += 1));
    if (missed) notice(`Could not delete ${missed} of the ${ids.length} chats; they are still listed.`);
  };

  const archiveSelected = async () => {
    const ids = [...(selected ?? [])];
    setSelected(null);
    const done: string[] = [];
    for (const id of ids) await Promise.resolve(chat.archiveConversation(id)).then(() => done.push(id), () => undefined);
    if (done.length < ids.length) notice(`Could not archive ${ids.length - done.length} of the ${ids.length} chats; they are still listed.`);
    if (!done.length) return;
    offerUndo(`${done.length} ${done.length === 1 ? 'chat' : 'chats'} archived.`, async () => {
      for (const id of done) await api.updateConversation(id, { archived: false });
      await chat.refreshList();
    });
  };

  const toggleFolder = (id: string) =>
    setCollapsed((s) => {
      const next = new Set(s);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  return (
    <div className={styles.root}>
      {/* The reference's rail is a plain list of chats. The less frequent
          actions live one click away rather than as three permanent rows above
          it; searching chats is the rail's Search, which covers them. */}
      <div className={styles.header}>
        <Text className={mergeClasses(styles.groupLabel, styles.headerLabel)}>Chats</Text>
        <Menu>
          <MenuTrigger disableButtonEnhancement>
            <Button appearance="subtle" size="small" icon={<PnxMore />} aria-label="Chat list options" />
          </MenuTrigger>
          <MenuPopover>
            <MenuList
              checkedValues={{ range: [range] }}
              onCheckedValueChange={(_, d) => {
                const next = (d.checkedItems[0] ?? 'all') as RecentsRange;
                setRange(next);
                setShown(PAGE);
                writeRecentsRange(next);
              }}
            >
              <MenuGroup>
                <MenuGroupHeader>Show</MenuGroupHeader>
                {(Object.keys(RANGE_LABEL) as RecentsRange[]).map((r) => (
                  <MenuItemRadio key={r} name="range" value={r}>
                    {RANGE_LABEL[r]}
                  </MenuItemRadio>
                ))}
              </MenuGroup>
              <MenuDivider />
              <MenuItem icon={<PnxEyeOff20 />} onClick={onIncognito}>
                New incognito chat
              </MenuItem>
              <MenuItem icon={<PnxFolderAdd20 />} onClick={() => setCreatingFolder(true)}>
                New project
              </MenuItem>
              <MenuItem icon={<PnxArchive20 />} onClick={() => setArchivedOpen(true)}>
                Archived chats
              </MenuItem>
              <MenuItem icon={<PnxList />} disabled={filtered.length === 0} onClick={() => setSelected(new Set())}>
                Select chats
              </MenuItem>
            </MenuList>
          </MenuPopover>
        </Menu>
      </div>

      {selected && (
        <div className={styles.selectBar} role="toolbar" aria-label="Selected chats">
          <Text className={styles.selectCount} aria-live="polite">{selected.size} selected</Text>
          <Button size="small" appearance="subtle" onClick={() => setSelected(null)}>
            Cancel
          </Button>
          <span className={styles.selectBreak} />
          <Button
            size="small"
            appearance="subtle"
            onClick={() => setSelected(selected.size === filtered.length ? new Set() : new Set(filtered.map((c) => c.id)))}
          >
            {selected.size === filtered.length && filtered.length > 0 ? 'Select none' : 'Select all'}
          </Button>
          <Button size="small" appearance="subtle" disabled={selected.size === 0} onClick={() => void archiveSelected()}>
            Archive
          </Button>
          <Button size="small" appearance="subtle" disabled={selected.size === 0} onClick={() => setConfirmMany(true)}>
            Delete
          </Button>
        </div>
      )}

      {folders.map((f: Folder) => {
        const rows = inFolder(f.id);
        const open = !collapsed.has(f.id);
        return (
          <div
            key={f.id}
            // A chat dragged onto a project goes into it.
            onDragOver={(e) => {
              if (!e.dataTransfer.types.includes(CHAT_DRAG)) return;
              e.preventDefault();
              e.dataTransfer.dropEffect = 'move';
              if (dropOn !== f.id) setDropOn(f.id);
            }}
            onDragLeave={(e) => !e.currentTarget.contains(e.relatedTarget as Node | null) && setDropOn(null)}
            onDrop={(e) => {
              setDropOn(null);
              const id = e.dataTransfer.getData(CHAT_DRAG);
              if (!id) return;
              e.preventDefault();
              if (!rows.some((c) => c.id === id)) chat.moveToFolder(id, f.id).catch(failed('Could not move that chat into the folder.'));
            }}
            className={mergeClasses(styles.folder, dropOn === f.id && styles.folderOver)}
          >
            <div className={styles.folderRow}>
            <button type="button" className={styles.folderToggle} onClick={() => toggleFolder(f.id)} aria-expanded={open}>
              {/* One chevron that turns, rather than two that swap. */}
              <PnxChevronRight fontSize={12} className={mergeClasses(styles.chevron, open && styles.chevronOpen)} />
              <PnxFolder fontSize={16} />
              <OverflowText className={styles.folderName} text={f.name} positioning={ROW_TIP} />
              <span key={rows.length} className={mergeClasses('pnx-bump', styles.folderCount)}>{rows.length}</span>
            </button>
              <ProjectMenu
                project={f}
                onRename={(name) => chat.renameFolder(f.id, name)}
                onInstructions={(text) => chat.setFolderInstructions(f.id, text)}
                onMemoryOff={IS_WEB ? undefined : (off) => chat.setFolderMemoryOff(f.id, off)}
                onNewChat={onNewChatIn && (() => onNewChatIn(f.id))}
                onDelete={() => chat.deleteFolder(f.id)}
              />
            </div>
            {open && (
              <div className={styles.nested}>
                {rows.length === 0 ? (
                  <Text className={mergeClasses(styles.empty, styles.nestedEmpty)}>No chats yet</Text>
                ) : (
                  <ConvoList rows={rows} activeConversationId={activeConversationId} onOpen={onOpen} actions={actions} />
                )}
              </div>
            )}
          </div>
        );
      })}

      {pinned.length > 0 && (
        <>
          <Text className={styles.groupLabel}>
            <PnxPinFilled fontSize={10} /> Pinned
          </Text>
          <ConvoList rows={allPinned ? pinned : pinned.slice(0, PINNED_MAX)} activeConversationId={activeConversationId} onOpen={onOpen} actions={actions} />
          {pinned.length > PINNED_MAX && (
            <Button size="small" appearance="subtle" onClick={() => setAllPinned((v) => !v)}>
              {allPinned ? 'Show fewer' : `Show more (${pinned.length - PINNED_MAX})`}
            </Button>
          )}
        </>
      )}

      {[...groups.entries()].map(([label, rows]) => (
        <div key={label}>
          <Text className={styles.groupLabel}>{label}</Text>
          <ConvoList rows={rows} activeConversationId={activeConversationId} onOpen={onOpen} actions={actions} />
        </div>
      ))}

      {loose.length > shown && (
        <Button size="small" appearance="subtle" onClick={() => setShown((n) => n + PAGE)}>
          Show older chats ({loose.length - shown})
        </Button>
      )}

      {loaded && filtered.length === 0 && <Text className={styles.empty}>Nothing yet</Text>}
      {!loaded && !chat.listError && <RailListSkeleton label="Loading your chats…" rows={6} groups={2} />}
      {/* The list never arrived. The rail used to sit blank under "Chats",
          indistinguishable from still loading. */}
      {!loaded && chat.listError && (
        <div className={styles.listError} role="alert">
          <Text className={styles.empty}>Couldn't load your chats.</Text>
          <Button size="small" appearance="subtle" icon={<PnxRefresh />} onClick={() => chat.refreshList().catch(failed('Could not load the chats again.'))}>
            Try again
          </Button>
        </div>
      )}
      <ArchivedChatsDialog
        open={archivedOpen}
        onClose={() => setArchivedOpen(false)}
        onRestored={() => chat.refreshList().catch(failed('The chat is back, but the list could not be loaded again.'))}
        onOpen={onOpen}
      />

      <NameDialog
        open={creatingFolder}
        title="New project"
        label="Name"
        submitLabel="Create"
        onSubmit={(name) => chat.createFolder(name)}
        onClose={() => setCreatingFolder(false)}
      />
      <NameDialog
        open={!!renaming}
        title="Rename chat"
        label="Title"
        initial={renaming?.title}
        onSubmit={(title) => chat.renameConversation(renaming!.id, title)}
        onClose={() => setRenaming(null)}
      />
      <Dialog open={confirmMany} onOpenChange={(_, d) => setConfirmMany(d.open)}>
        <DialogSurface>
          <DialogBody>
            <DialogTitle>Delete {selected?.size} {selected?.size === 1 ? 'chat' : 'chats'}?</DialogTitle>
            <DialogContent className={styles.dialogText}>
              Their messages are deleted permanently, and so are the artifacts made in them. Other files stay in the Library{IS_WEB ? '.' : ', and anything remembered from them stays in Memory.'}
            </DialogContent>
            <DialogActions>
              <Button appearance="secondary" onClick={() => setConfirmMany(false)}>
                Cancel
              </Button>
              <Button appearance="primary" className="pnx-danger" onClick={deleteSelected}>
                Delete
              </Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
      <Dialog open={!!deleting} onOpenChange={(_, d) => !d.open && setDeleting(null)}>
        <DialogSurface>
          <DialogBody>
            <DialogTitle>Delete this chat?</DialogTitle>
            <DialogContent className={styles.dialogText}>
              “{deleting?.title}” and its messages will be deleted permanently, and so will the artifacts made in it. Other files stay in the Library{IS_WEB ? '. ' : ', and anything Primnox remembered from it stays in Memory. '}
              To hide it but keep it, archive it instead.
            </DialogContent>
            <DialogActions>
              <Button appearance="secondary" onClick={() => setDeleting(null)}>
                Cancel
              </Button>
              <Button
                appearance="primary"
                className="pnx-danger" onClick={() => {
                  const target = deleting;
                  setDeleting(null);
                  if (target) chat.deleteConversation(target.id).catch(failed('Could not delete that chat.'));
                }}
              >
                Delete
              </Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
    </div>
  );
}

/* Fluent's List/ListItem: roving focus, listitem semantics and Enter/Space
 * activation come from the component. `composite` navigation, because each
 * row also holds its own menu button, which arrow keys must be able to reach. */
function ConvoList({
  rows,
  activeConversationId,
  onOpen,
  actions,
}: {
  rows: Conversation[];
  activeConversationId: string;
  onOpen: (id: string) => void;
  actions: RowActions;
}) {
  const styles = useStyles();
  // A right-click opens the row's own menu at the pointer, so the list
  // has one menu per row however it was asked for.
  const [menuAt, setMenuAt] = useState<{ id: string; x: number; y: number } | null>(null);
  const waiting = useWaitingChats();
  const replies = useReplyMarks();
  return (
    <List navigationMode="composite" className={styles.list}>
      {rows.map((c) => (
        <ListItem
          key={c.id}
          value={c.id}
          onPointerEnter={() => api.prefetchHistory(c.id)}
          onAction={() => (actions.selected ? actions.onToggle(c.id) : onOpen(c.id))}
          aria-current={c.id === activeConversationId ? 'page' : undefined}
          // As in a file manager: twice on a name, or F2, changes it.
          draggable={!c.incognito && !actions.selected && actions.folders.length > 0}
          onDragStart={(e: React.DragEvent) => {
            e.dataTransfer.setData(CHAT_DRAG, c.id);
            e.dataTransfer.effectAllowed = 'move';
          }}
          onDoubleClick={() => !actions.selected && actions.onRename(c)}
          onKeyDown={(e: React.KeyboardEvent) => {
            if (e.key !== 'F2') return;
            e.preventDefault();
            actions.onRename(c);
          }}
          onContextMenu={(e) => {
            e.preventDefault();
            // The context-menu key gives no pointer: open under the row.
            const r = e.currentTarget.getBoundingClientRect();
            const fromKey = e.clientX === 0 && e.clientY === 0;
            setMenuAt({ id: c.id, x: fromKey ? r.left : e.clientX, y: fromKey ? r.bottom : e.clientY });
          }}
          className={mergeClasses(styles.convoRow, c.id === activeConversationId && styles.convoRowActive)}
        >
          {c.id === activeConversationId && <OpenPlate className={styles.plate} />}
          {/* A composite List is a grid, and a grid row holds cells. Without
              them Fluent logged a warning per row on every render (82+) and a
              screen reader heard rows with nothing in them. */}
          <OverflowText role="gridcell" className={styles.convoTitle} dir="auto" text={shownTitle(c.title)} positioning={ROW_TIP} suppressed={menuAt?.id === c.id}>
            {c.incognito ? <PnxEyeOff fontSize={12} /> : <ChatTile id={c.id} />} <ChatName id={c.id} text={shownTitle(c.title)} />
          </OverflowText>
          {/* Waiting on you here, a permission or a question, while you
              were in another chat. Said in words, not only a dot. */}
          {waiting.has(c.id) && c.id !== activeConversationId && (
            <span role="gridcell" className={styles.needsYou}>Needs you</span>
          )}
          {/* Writing in a chat you left, or done there and not looked at yet. */}
          {replies.has(c.id) && c.id !== activeConversationId && !waiting.has(c.id) && (
            <span role="gridcell" className={styles.replyCell}>
              <span
                role="img"
                aria-label={replies.get(c.id) === 'writing' ? 'Replying' : 'New reply'}
                title={replies.get(c.id) === 'writing' ? 'Replying' : 'New reply'}
                className="pnx-reply-mark"
                data-mark={replies.get(c.id)}
              />
            </span>
          )}
          <span role="gridcell" className={styles.convoCell}>
            {actions.selected ? (
              <Checkbox
                checked={actions.selected.has(c.id)}
                aria-label={`Select ${shownTitle(c.title)}`}
                // The row's own click would toggle it a second time.
                onClick={(e) => e.stopPropagation()}
                onChange={() => actions.onToggle(c.id)}
              />
            ) : (
              <RowMenu
                conversation={c}
                actions={actions}
                at={menuAt?.id === c.id ? menuAt : null}
                onClosed={() => setMenuAt(null)}
              />
            )}
          </span>
        </ListItem>
      ))}
    </List>
  );
}

function RowMenu({
  conversation: c,
  actions,
  at,
  onClosed,
}: {
  conversation: Conversation;
  actions: RowActions;
  at: { x: number; y: number } | null;
  onClosed: () => void;
}) {
  const [open, setOpen] = useState(false);
  const { pins } = useDeskPins();
  const onDesk = placeOf(pins, c.id) !== undefined;
  const deskFull = !onDesk && Object.keys(pins).length >= PLACES;
  // A zero-size box at the pointer for the popover to sit against.
  const point = useMemo(
    () =>
      at && {
        getBoundingClientRect: () =>
          ({ x: at.x, y: at.y, left: at.x, top: at.y, right: at.x, bottom: at.y, width: 0, height: 0 }) as DOMRect,
      },
    [at],
  );
  return (
    <Menu
      open={open || !!at}
      onOpenChange={(_, d) => {
        setOpen(d.open);
        if (!d.open) onClosed();
      }}
      positioning={point ? { target: point, position: 'below', align: 'start' } : undefined}
    >
      <MenuTrigger disableButtonEnhancement>
        <Button
          className="row-more"
          appearance="transparent"
          size="small"
          icon={<PnxMore />}
          aria-label={`Options for ${c.title}`}
          onClick={(e) => e.stopPropagation()}
        />
      </MenuTrigger>
      {/* Events from the portal still bubble to the ListItem in React's tree,
          which would open the chat as a side effect of choosing "Rename". */}
      <MenuPopover onClick={(e) => e.stopPropagation()}>
        <MenuList>
          <MenuItem icon={<PnxRename />} onClick={() => actions.onRename(c)}>
            Rename
          </MenuItem>
          {!c.incognito && (c.turn_count ?? 0) > 0 && (
            <MenuItem icon={<PnxPrimnox />} onClick={() => actions.onAutoRename(c)}>
              Auto rename
            </MenuItem>
          )}
          <MenuItem icon={c.pinned_at ? <PnxPinOff /> : <PnxPin />} onClick={() => actions.onPin(c)}>
            {c.pinned_at ? 'Unpin' : 'Pin'}
          </MenuItem>
          {/* Home's tiles (desk/pins.ts). Not for an incognito chat, or one with nothing in it: neither is ever a tile. */}
          {!c.incognito && ((c.turn_count ?? 0) > 0 || chatHasFiles(c.id)) && (
            <MenuItem icon={<PnxBoard />} disabled={deskFull} secondaryContent={deskFull ? 'All Home tiles are pinned' : undefined} onClick={() => (onDesk ? takeOffDesk(c.id) : putOnDesk(c.id))}>
              {onDesk ? 'Unpin from Home' : 'Pin to Home'}
            </MenuItem>
          )}
          {!c.incognito && (
            <Menu>
              <MenuTrigger disableButtonEnhancement>
                <MenuItem icon={<PnxFolder />}>Move to project</MenuItem>
              </MenuTrigger>
              <MenuPopover onClick={(e) => e.stopPropagation()}>
                <MenuList>
                  {actions.folders.length === 0 && <MenuItem disabled>No projects yet</MenuItem>}
                  {actions.folders.map((f) => (
                    <MenuItem key={f.id} disabled={c.folder_id === f.id} onClick={() => actions.onMove(c, f.id)}>
                      {f.name}
                    </MenuItem>
                  ))}
                  {c.folder_id && (
                    <>
                      <MenuDivider />
                      <MenuItem onClick={() => actions.onMove(c, null)}>Remove from project</MenuItem>
                    </>
                  )}
                </MenuList>
              </MenuPopover>
            </Menu>
          )}
          <MenuItem icon={<PnxArchive />} onClick={() => actions.onArchive(c)}>
            Archive
          </MenuItem>
          <MenuDivider />
          <MenuItem className="pnx-danger" icon={<PnxDelete />} onClick={() => actions.onDelete(c)}>
            Delete
          </MenuItem>
        </MenuList>
      </MenuPopover>
    </Menu>
  );
}
