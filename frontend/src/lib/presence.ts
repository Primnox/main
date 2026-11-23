/* The desktop window while Primnox controls another one: a compact panel that
   stays on top (frontend/src-tauri/src/presence.rs). Outside the desktop app
   every call here is a no-op, and the layout never changes size.
   Spec: .planning/specs/agent-presence-panel.md. */
import { inTauri } from './updates';

async function core() {
  return import('@tauri-apps/api/core');
}

/** This window's HWND, for the backend to hand the foreground back to. */
export async function shellWindow(): Promise<number | null> {
  if (!inTauri()) return null;
  try {
    const { invoke } = await core();
    return await invoke<number>('shell_window');
  } catch {
    return null;
  }
}

/** Into the on-top panel beside `targetHwnd`, or back to where the window was. */
export async function controlMode(on: boolean, targetHwnd?: number | null): Promise<boolean> {
  if (!inTauri()) return false;
  try {
    const { invoke } = await core();
    await invoke('control_mode', { on, target: targetHwnd ?? null });
    return true;
  } catch {
    return false;
  }
}

/** `win_<hwnd>_<pid>`, the handle every control session carries. */
export function hwndOf(handle: string): number | null {
  const m = /^win_(\d+)_\d+$/.exec(handle);
  return m ? Number(m[1]) : null;
}
