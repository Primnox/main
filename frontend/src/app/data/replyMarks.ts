import { useSyncExternalStore } from 'react';
import type { CrsEvent } from '../../lib/crs';

/* Which chats are writing a reply, and which finished one you haven't looked at.
 * Read off the live events every window already gets, so nothing is asked for and
 * nothing is stored: a fresh start begins with none. */
export type ReplyMark = 'writing' | 'new';

let marks: ReadonlyMap<string, ReplyMark> = new Map();
const listeners = new Set<() => void>();

function set(id: string, mark: ReplyMark | null) {
  if ((marks.get(id) ?? null) === mark) return;
  const next = new Map(marks);
  if (mark) next.set(id, mark);
  else next.delete(id);
  marks = next;
  listeners.forEach((l) => l());
}

/** `openId` is the chat on screen: its replies are being read as they come. */
export function noteReplyEvent(e: Pick<CrsEvent, 'kind' | 'conversation_id'>, openId: string | null) {
  const id = e.conversation_id;
  if (!id) return;
  if (e.kind === 'turn.created' || e.kind === 'turn.status' || e.kind === 'token') set(id, 'writing');
  // A reply that failed is news too: the chat wants looking at. One you stopped isn't.
  else if (e.kind === 'turn.completed' || e.kind === 'turn.failed') set(id, id === openId ? null : 'new');
  else if (e.kind === 'turn.cancelled') set(id, null);
}

/** The person opened this chat, and this is whether anything in it is still writing.
 *  Asked rather than remembered: the event that said it had ended may have been missed
 *  (a lost connection), and its mark would have gone on breathing for good. */
export function seenReply(id: string | null, writing: boolean) {
  if (id) set(id, writing ? 'writing' : null);
}

export function resetReplyMarks() {
  marks = new Map();
  listeners.forEach((l) => l());
}

export const useReplyMarks = () =>
  useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    () => marks,
  );
