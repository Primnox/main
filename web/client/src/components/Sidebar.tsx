import { PenSquare, Pin, Search, X } from 'lucide-react';
import { AccountMenu, ChatRow, ListSkeleton, groupByDay } from '@primnox/ui';
import type { ConversationMeta } from '../ui/conversations';

export type Section = 'chat' | 'settings';

/* Mirrors the desktop shell's new sidebar (frontend/, after AppRail was
   removed): one permanent column — a borderless "New chat" row, a filled
   search field, the day-grouped conversation list, and an AccountMenu anchored
   at the foot. The conversation list is the app's only navigation surface. */
export function Sidebar({
  onSection,
  userName,
  connected,
  synced,
  vaultUnlocked,
  chatQuery,
  onChatQuery,
  onNewChat,
  pinned,
  loose,
  matches,
}: {
  section: Section;
  onSection: (s: Section) => void;
  userName: string;
  connected: boolean;
  synced: boolean;
  vaultUnlocked: boolean;
  chatQuery: string;
  onChatQuery: (q: string) => void;
  onNewChat: () => void;
  pinned: ConversationMeta[];
  loose: ConversationMeta[];
  matches: ConversationMeta[] | null;
}) {
  const empty = pinned.length === 0 && loose.length === 0;

  return (
    <aside
      aria-label="Conversations"
      className="flex w-[280px] shrink-0 flex-col border-r border-on-surface/[0.07] bg-[var(--nav-bg)]"
    >
      {/* New chat + search — borderless, icon-led, so the block reads as the
          first rows of the list rather than a toolbar above it. */}
      <div className="sticky top-0 z-10 space-y-0.5 bg-[var(--nav-bg)] px-2 pb-2 pt-3">
        <button
          onClick={onNewChat}
          className="px-interactive flex w-full items-center gap-2.5 rounded-lg px-3 py-2.5
                     text-[13px] text-on-surface/85 hover:bg-on-surface/[0.06]"
        >
          <PenSquare size={15} aria-hidden="true" className="shrink-0 opacity-70" />
          New chat
        </button>

        <label htmlFor="chat-search" className="sr-only">
          Search chats
        </label>
        <div className="!mt-2 flex items-center gap-2.5 rounded-lg bg-on-surface/[0.05] px-3 py-2 focus-within:bg-on-surface/[0.08]">
          <Search size={13} className="shrink-0 text-on-surface/45" aria-hidden="true" />
          <input
            id="chat-search"
            type="search"
            value={chatQuery}
            onChange={(e) => onChatQuery(e.target.value)}
            placeholder="Search chats"
            className="min-w-0 flex-1 bg-transparent text-[13px] outline-none placeholder:text-on-surface/45"
          />
          {chatQuery && (
            <button
              type="button"
              onClick={() => onChatQuery('')}
              aria-label="Clear search"
              className="px-interactive shrink-0 text-on-surface/45 hover:text-on-surface"
            >
              <X size={13} aria-hidden="true" />
            </button>
          )}
        </div>
      </div>

      <nav className="flex-1 overflow-y-auto px-2 pb-3 custom-scrollbar">
        {matches !== null ? (
          <>
            <p className="px-3 pb-1.5 pt-2 text-[11px] font-medium text-on-surface/40">
              {matches.length} {matches.length === 1 ? 'match' : 'matches'}
            </p>
            {matches.map((c) => (
              <ChatRow key={c.id} c={c} />
            ))}
            {matches.length === 0 && (
              <p className="px-3 py-4 text-xs text-on-surface/50">
                Nothing matches “{chatQuery.trim()}”.
              </p>
            )}
          </>
        ) : !vaultUnlocked ? (
          <ListSkeleton count={5} lines={1} />
        ) : (
          <>
            {pinned.length > 0 && (
              <>
                <p className="flex items-center gap-1.5 px-3 pb-1.5 pt-2 text-[11px] font-medium text-on-surface/40">
                  <Pin size={9} aria-hidden="true" /> Pinned
                </p>
                {pinned.map((c) => (
                  <ChatRow key={c.id} c={c} />
                ))}
                {loose.length > 0 && (
                  <div className="mx-3 mb-1 mt-2 border-t border-on-surface/[0.07]" />
                )}
              </>
            )}
            {groupByDay(loose).map(([label, group]) => (
              <div key={label}>
                {label && (
                  <p className="px-3 pb-1.5 pt-3 text-[11px] font-medium text-on-surface/40">{label}</p>
                )}
                {(group as ConversationMeta[]).map((c) => (
                  <ChatRow key={c.id} c={c} />
                ))}
              </div>
            ))}
            {empty && <p className="px-3 py-4 text-xs text-on-surface/50">Nothing yet</p>}
          </>
        )}
      </nav>

      <AccountMenu
        name={userName}
        connected={connected}
        synced={synced}
        onSettings={() => onSection('settings')}
      />
    </aside>
  );
}
