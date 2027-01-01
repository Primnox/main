import { useRef, useSyncExternalStore } from 'react';
import { api } from '../lib/crs';
import { failed } from '../lib/notice';

/* "Auto rename", and a name that changes where it stands. Names come by themselves too, a second or two after a chat begins
 * (backend chat/titles.py, web/naming.ts), and one that was there and is suddenly another was missed. */

const asking = new Set<string>();
const listeners = new Set<() => void>();
let now = 0;
const tell = () => {
  now += 1;
  listeners.forEach((l) => l());
};

/** Its model names the chat now, whoever gave the name it has. */
export async function autoRename(id: string, after: () => Promise<unknown> | void): Promise<void> {
  if (asking.has(id)) return;
  asking.add(id);
  tell();
  try {
    await api.nameConversation(id);
    await after();
  } catch (e) {
    failed('Could not rename that chat.')(e);
  } finally {
    asking.delete(id);
    tell();
  }
}

/** A chat's name in a list or a bar: dimmed while another is asked for, and written in when it comes. */
export function ChatName({ id, text }: { id: string | null | undefined; text: string }) {
  useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    () => now,
  );
  const first = useRef({ id, text });
  if (first.current.id !== id) first.current = { id, text };
  const busy = !!id && asking.has(id);
  return (
    <span key={text} className={busy ? 'pnx-naming' : text !== first.current.text ? 'pnx-named' : undefined} aria-busy={busy || undefined}>
      {text}
    </span>
  );
}
