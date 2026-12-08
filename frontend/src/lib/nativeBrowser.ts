/* The Code tab's real browser in the desktop app: one child webview of the
   main window per tab, the shown one laid over the browser pane
   (frontend/src-tauri/src/browser.rs).
   Outside the desktop app `available()` is false and the pane uses an iframe. */
import { inTauri } from './updates';

export type Rect = { x: number; y: number; width: number; height: number };
export type Nav = { tab: string; url: string; loading: boolean };

export const available = () => inTauri();

async function invoke<T = void>(cmd: string, args?: Record<string, unknown>): Promise<T> {
  const { invoke: call } = await import('@tauri-apps/api/core');
  return call<T>(cmd, args);
}

/* Every call names a tab; showing one tab hides the others. */
export const open = (tab: string, url: string, r: Rect) => invoke('browser_open', { tab, url, ...r });
export const bounds = (tab: string, r: Rect, visible: boolean) => invoke('browser_bounds', { tab, ...r, visible });
export const go = (tab: string, action: 'back' | 'forward' | 'reload' | 'stop') => invoke('browser_go', { tab, action });
/** Run a capture script in a tab's page (lib/pageCapture.ts); the picture
 *  arrives through onCapture. */
export const capture = (tab: string, script: string) => invoke('browser_capture', { tab, script });
/** Close one tab's view, or with no tab all of them. */
export const close = (tab?: string) => invoke('browser_close', { tab: tab ?? null });

/* The views belong to the window, not to this page, so a reload (or a crash,
   or a hot update) would leave them floating over the app with no pane to
   manage them. So: any views left from before this page loaded are closed now,
   and this page closes its own when it unloads. */
if (available()) {
  void close().catch(() => undefined);
  window.addEventListener('pagehide', () => void close().catch(() => undefined));
}

/** Where the browser went; returns the unsubscribe. */
export async function onNav(cb: (nav: Nav) => void): Promise<() => void> {
  const { listen } = await import('@tauri-apps/api/event');
  return listen<Nav>('code-browser', (e) => cb(e.payload));
}

/** A tab's page title; returns the unsubscribe. */
export async function onTitle(cb: (t: { tab: string; title: string }) => void): Promise<() => void> {
  const { listen } = await import('@tauri-apps/api/event');
  return listen<{ tab: string; title: string }>('code-browser-title', (e) => cb(e.payload));
}

/** A page handing back a picture of itself; returns the unsubscribe. */
export async function onCapture(cb: (c: { tab: string; data: string }) => void): Promise<() => void> {
  const { listen } = await import('@tauri-apps/api/event');
  return listen<{ tab: string; data: string }>('code-browser-capture', (e) => cb(e.payload));
}
