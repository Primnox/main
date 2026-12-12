import { useEffect, useState } from 'react';
import { api } from '../../lib/crs';

/* Which chats have a reply waiting on the person (a permission to answer, a
 * question to reply to). Live events only cover the chat that is open, so the
 * sidebar asks the backend every few seconds while the window is visible; the
 * answer is a small local query. One poll shared by every list that shows it. */
const POLL_MS = 4000;
let current = new Set<string>();
const listeners = new Set<(s: Set<string>) => void>();
let timer: number | undefined;

async function poll() {
  if (document.visibilityState === 'visible') {
    try {
      const next = new Set((await api.waitingConversations()).waiting);
      const changed = next.size !== current.size || [...next].some((id) => !current.has(id));
      if (changed) {
        current = next;
        listeners.forEach((l) => l(current));
      }
    } catch {
      /* The backend is down or restarting: keep the last answer. */
    }
  }
  timer = window.setTimeout(poll, POLL_MS);
}

export function useWaitingChats(): Set<string> {
  const [waiting, setWaiting] = useState(current);
  useEffect(() => {
    listeners.add(setWaiting);
    if (timer === undefined) void poll();
    return () => {
      listeners.delete(setWaiting);
      if (!listeners.size && timer !== undefined) {
        window.clearTimeout(timer);
        timer = undefined;
      }
    };
  }, []);
  return waiting;
}
