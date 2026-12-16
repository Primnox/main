import { useSyncExternalStore } from 'react';

/* Putting Primnox Web on the home screen or the taskbar. Chrome and Edge hand the page a
 * prompt to show when it asks; Safari has none, only its own Share menu, so there the
 * person is told where to look. Listened for from the start: the browser says it once. */
type InstallPrompt = Event & { prompt(): Promise<void>; userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }> };

let waiting: InstallPrompt | null = null;
const listeners = new Set<() => void>();
const changed = () => listeners.forEach((l) => l());

if (typeof window !== 'undefined') {
  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault(); // no banner of the browser's own: Settings has the button
    waiting = e as InstallPrompt;
    changed();
  });
  window.addEventListener('appinstalled', () => {
    waiting = null;
    changed();
  });
}

/** Opened from its own icon already. */
export const installed = () =>
  !!window.matchMedia?.('(display-mode: standalone)').matches || (navigator as { standalone?: boolean }).standalone === true;

export const onApple = (ua = navigator.userAgent, touch = navigator.maxTouchPoints) =>
  /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && touch > 1);

/** 'ready': a button can install it. 'share': Safari on an iPhone or iPad. 'none': nothing to offer. */
export function installWay(): 'ready' | 'share' | 'none' {
  if (installed()) return 'none';
  if (waiting) return 'ready';
  return onApple() ? 'share' : 'none';
}

export async function install(): Promise<void> {
  const ask = waiting;
  if (!ask) return;
  await ask.prompt();
  await ask.userChoice;
  waiting = null; // good for one use
  changed();
}

export const useInstallWay = () =>
  useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    installWay,
  );
