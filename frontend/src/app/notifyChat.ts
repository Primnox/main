import { useMemo } from 'react';
import type { Turn } from '@primnox/ui';
import { useNotifyOnChange } from './code/SessionExtras';

/* A chat reply that finishes, fails, or stops to ask while Primnox is in the
 * background says so (tracker 7.4), the way Code sessions already did: a
 * system notification when allowed, and a ● in the window title until the
 * window is looked at again.
 *
 * Only the chat's title goes in the notification, never the reply: it can
 * show on a lock screen. An incognito chat isn't named at all.
 */
export function chatTurnStates(turns: Turn[]): { id: string; state: string }[] {
  return turns.map((t) => ({
    id: t.id,
    state:
      t.permissions.some((p) => !p.resolved && !p.auto) || t.questions.some((q) => !q.answered)
        ? 'waiting'
        : t.status,
  }));
}

export function chatNotifyLabel(title: string, incognito: boolean): string {
  if (incognito) return 'Incognito chat';
  return title.trim() || 'Chat';
}

export function useNotifyChat(title: string, incognito: boolean, turns: Turn[]) {
  const states = useMemo(() => chatTurnStates(turns), [turns]);
  useNotifyOnChange(chatNotifyLabel(title, incognito), states, 'Primnox');
}
