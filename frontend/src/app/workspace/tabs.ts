/* Which files are open beside a chat, so they are still there when it is opened again.
 * Only ids are kept here: on a shared computer a title would say what was being worked on. */
import { useCallback, useEffect, useState, useSyncExternalStore } from 'react';

const KEY = 'pnx.tabs';
const CHATS = 40;
type Kept = Record<string, string[]>;

const read = (): Kept => {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? '{}');
    return v && typeof v === 'object' ? v : {};
  } catch {
    return {};
  }
};
const write = (chat: string, ids: string[]) => {
  const { [chat]: _was, ...rest } = read();
  // The newest chats are kept; an object remembers the order its names were added in.
  const next = Object.fromEntries([...Object.entries(rest).slice(-(CHATS - 1)), ...(ids.length ? [[chat, ids]] : [])]);
  try {
    localStorage.setItem(KEY, JSON.stringify(next));
  } catch {
    /* Storage is full or off: the tabs last until the chat is closed. */
  }
  for (const go of watching) go();
};
const watching = new Set<() => void>();
/** The file to open again with a chat that has nothing else to show. */
export const lastFileOf = (chat: string): string | null => read()[chat]?.slice(-1)[0] ?? null;
/** Draws again when a chat gets its first file or loses its last. */
export const useTabsChanged = () => useSyncExternalStore((go) => { watching.add(go); return () => void watching.delete(go); }, () => { try { return localStorage.getItem(KEY); } catch { return null; } });

/** A chat with files in it isn't an empty one, though nothing has been said in it yet. */
export const chatHasFiles = (chat: string | null | undefined) => !!chat && (read()[chat]?.length ?? 0) > 0;

/** The open files of a chat. The one being looked at is always among them. */
export function useTabs(chat: string | null, active: string) {
  const [ids, setIds] = useState<string[]>(() => [active]);
  useEffect(() => {
    if (!chat) return;
    const kept = read()[chat] ?? [];
    const next = kept.includes(active) ? kept : [...kept, active];
    if (next !== kept) write(chat, next);
    setIds(next);
  }, [chat, active]);
  /** Closes one, and says which to look at next: null when it was the last. */
  const close = useCallback((id: string): string | null => {
    const at = ids.indexOf(id);
    const next = ids.filter((x) => x !== id);
    setIds(next);
    if (chat) write(chat, next);
    return next[Math.min(Math.max(at, 0), next.length - 1)] ?? null;
  }, [chat, ids]);
  return { ids: ids.includes(active) ? ids : [...ids, active], close };
}
