import type { ReminderFired } from '../../lib/crs';

/* The socket lives in useChat, and a reminder going off is not chat state:
 * this hands `reminder.fired` events to whoever shows them (ReminderAlerts,
 * the Tasks page) without threading a callback through the chat fold. */
type Listener = (fired: ReminderFired) => void;
const listeners = new Set<Listener>();

export function onReminderFired(fn: Listener): () => void {
  listeners.add(fn);
  return () => {
    listeners.delete(fn);
  };
}

export function emitReminderFired(fired: ReminderFired): void {
  for (const fn of [...listeners]) {
    try {
      fn(fired);
    } catch {
      /* one broken listener must not stop the others */
    }
  }
}
