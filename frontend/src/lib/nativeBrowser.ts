/* The Code tab's real browser in the desktop app: a child webview of the main
   window laid over the browser pane (frontend/src-tauri/src/browser.rs).
   Outside the desktop app `available()` is false and the pane uses an iframe. */
import { inTauri } from './updates';

export type Rect = { x: number; y: number; width: number; height: number };
export type Nav = { url: string; loading: boolean };

export const available = () => inTauri();

async function invoke<T = void>(cmd: string, args?: Record<string, unknown>): Promise<T> {
  const { invoke: call } = await import('@tauri-apps/api/core');
  return call<T>(cmd, args);
}

export const open = (url: string, r: Rect) => invoke('browser_open', { url, ...r });
export const bounds = (r: Rect, visible: boolean) => invoke('browser_bounds', { ...r, visible });
export const go = (action: 'back' | 'forward' | 'reload') => invoke('browser_go', { action });
export const close = () => invoke('browser_close');

/** Where the browser went; returns the unsubscribe. */
export async function onNav(cb: (nav: Nav) => void): Promise<() => void> {
  const { listen } = await import('@tauri-apps/api/event');
  return listen<Nav>('code-browser', (e) => cb(e.payload));
}
