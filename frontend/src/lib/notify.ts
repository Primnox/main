/* A notification outside the window, for a reminder that goes off while
 * Primnox is minimised or behind another app.
 *
 * In the desktop app it goes through the shell's own `notify` command
 * (frontend/src-tauri/src/notify.rs), because the webview's Notification API
 * is not something every platform's webview grants. In a browser tab (dev, or
 * the frontend opened without the shell) the web Notification API is used,
 * asking for permission the first time. Never throws: the in-app card is shown
 * either way, so a notification that cannot be shown is not an error.
 */
import { inTauri } from './updates';

export async function notifyDesktop(title: string, body: string): Promise<boolean> {
  if (inTauri()) {
    try {
      const { invoke } = await import('@tauri-apps/api/core');
      await invoke('notify', { title, body });
      return true;
    } catch {
      return false;
    }
  }
  try {
    if (typeof Notification === 'undefined') return false;
    if (Notification.permission === 'default') await Notification.requestPermission();
    if (Notification.permission !== 'granted') return false;
    new Notification(title, { body });
    return true;
  } catch {
    return false;
  }
}
