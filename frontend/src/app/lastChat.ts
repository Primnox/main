/* Launch reopens the chat you last had open (tracker 5.5), not just the one
 * with the newest activity: reading an older chat when you quit used to
 * restart into a different one.
 *
 * Only the id is kept, in localStorage: it says nothing of what the chat
 * contains. Incognito chats are never remembered: they end when Primnox does,
 * and their id alone would mark that one existed.
 */
const KEY = 'primnox.last-chat';

export function rememberChat(id: string | null | undefined, incognito: boolean): void {
  if (!id || incognito) return;
  try {
    localStorage.setItem(KEY, id);
  } catch {
    /* storage blocked: launch falls back to the newest chat */
  }
}

export function rememberedChat(): string | null {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null;
  }
}

type Row = { id: string; incognito?: boolean; updated_at?: number | null };

/** The chat to open on launch: the remembered one if it is still in the
 *  list (not deleted, archived or incognito), else the newest. */
export function chatToOpen<T extends Row>(conversations: T[], remembered: string | null): T | undefined {
  const open = conversations.filter((c) => !c.incognito);
  return (
    (remembered ? open.find((c) => c.id === remembered) : undefined) ??
    [...open].sort((a, b) => (b.updated_at ?? 0) - (a.updated_at ?? 0))[0]
  );
}
