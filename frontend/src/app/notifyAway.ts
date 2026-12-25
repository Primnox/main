import { useEffect, useRef } from 'react';
import { readNotifyWhenReady } from './notifyPref';

/* The core both Code and Chat use (tracker 7.4): a turn moving to finished,
   failed or waiting-for-you, said while Primnox is in the background. What a
   conversation already held when it opened is not news. */
export function useNotifyOnChange(label: string, states: { id: string; state: string }[], app: string) {
  const seen = useRef<Map<string, string>>(new Map());
  const first = useRef(true);

  useEffect(() => {
    const restore = () => {
      if (document.title.startsWith('● ')) document.title = document.title.slice(2);
    };
    window.addEventListener('focus', restore);
    return () => window.removeEventListener('focus', restore);
  }, []);

  useEffect(() => {
    const events: string[] = [];
    for (const t of states) {
      const before = seen.current.get(t.id);
      if (before !== t.state) {
        seen.current.set(t.id, t.state);
        if (!first.current && before !== undefined) {
          if (t.state === 'completed') events.push('Finished');
          else if (t.state === 'failed') events.push('Stopped with an error');
          else if (t.state === 'waiting') events.push('Needs your approval');
        }
      }
    }
    first.current = false;
    if (events.length) notifyAway(events[events.length - 1], label, app);
  }, [states, label, app]);
}

/* Said only while Primnox is not in front: a system notification when
   allowed, and a mark in the window title until it is looked at again. */
function notifyAway(what: string, label: string, app = 'Primnox Code') {
  if (document.hasFocus() || !readNotifyWhenReady()) return;
  if (!document.title.startsWith('● ')) document.title = `● ${document.title}`;
  try {
    if ('Notification' in window && Notification.permission === 'granted') {
      new Notification(`${what} · ${label}`, { body: app, tag: `${app}-${label}` });
    }
  } catch {
    /* no notifications here: the title mark is enough */
  }
}

/* The same for sessions that are not open: the list knows when one of them
   stops to ask, fails, or finishes. The open one is left to
   useNotifyWhenDone, which sees its turns. */
export function useNotifyFromList(sessions: { id: string; title: string; activity?: string | null }[], openId: string | null) {
  const seen = useRef<Map<string, string | null>>(new Map());
  useEffect(() => {
    for (const x of sessions) {
      const now = x.activity ?? null;
      const before = seen.current.has(x.id) ? seen.current.get(x.id)! : undefined;
      seen.current.set(x.id, now);
      if (before === undefined || before === now || x.id === openId) continue;
      const label = x.title || 'Code session';
      if (now === 'waiting') notifyAway('Needs your approval', label);
      else if (now === 'failed') notifyAway('Stopped with an error', label);
      else if (now === null && before === 'working') notifyAway('Finished', label);
    }
  }, [sessions, openId]);
}

/* Asked once, when the person first sends something: a notification nobody
   asked for is worse than none. */
export function askToNotify() {
  try {
    if ('Notification' in window && Notification.permission === 'default') void Notification.requestPermission();
  } catch {
    /* unsupported */
  }
}
