/* The desktop shell's update commands (frontend/src-tauri/src/updater.rs).
 *
 * Only the packaged app has them. In a browser tab — dev at :5273, or anyone
 * opening the frontend without the shell — `inTauri()` is false and nothing
 * here is called. Checked per call, not once at import, so a test can decide.
 */

export interface UpdateInfo {
  currentVersion: string;
  /** Why this build can't update itself; null when it can. */
  unavailable: string | null;
}

export interface AvailableUpdate {
  version: string;
  currentVersion: string;
  notes: string | null;
  date: string | null;
  /** Already downloaded in this run of the app. */
  downloaded: boolean;
}

export type DownloadProgress =
  | { event: 'chunk'; downloaded: number; total: number | null }
  | { event: 'finished' };

export const inTauri = (): boolean => typeof window !== 'undefined' && '__TAURI_INTERNALS__' in window;

async function core() {
  return import('@tauri-apps/api/core');
}

/* The shell rejects with a plain sentence (updater.rs `describe`). */
function asError(e: unknown): Error {
  if (e instanceof Error) return e;
  return new Error(typeof e === 'string' ? e : 'The update failed.');
}

export async function updateInfo(): Promise<UpdateInfo> {
  const { invoke } = await core();
  return invoke<UpdateInfo>('update_info');
}

export async function checkForUpdate(): Promise<AvailableUpdate | null> {
  const { invoke } = await core();
  try {
    return await invoke<AvailableUpdate | null>('update_check');
  } catch (e) {
    throw asError(e);
  }
}

export async function downloadUpdate(onProgress: (p: DownloadProgress) => void): Promise<void> {
  const { invoke, Channel } = await core();
  const channel = new Channel<DownloadProgress>();
  channel.onmessage = onProgress;
  try {
    await invoke('update_download', { onProgress: channel });
  } catch (e) {
    throw asError(e);
  }
}

/** Stops the backend and starts the app again (src-tauri backend.rs
    `restart_app`). Desktop shell only: check `inTauri()` first. */
export async function restartApp(): Promise<void> {
  const { invoke } = await core();
  try {
    await invoke('restart_app');
  } catch (e) {
    throw asError(e);
  }
}

/** Stops the backend and runs the installer; on Windows the app then exits. */
export async function installUpdate(): Promise<void> {
  const { invoke } = await core();
  try {
    await invoke('update_install');
  } catch (e) {
    throw asError(e);
  }
}
