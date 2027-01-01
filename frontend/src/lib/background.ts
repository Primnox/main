/* Primnox without its window (src-tauri/src/background.rs): only in the desktop app, and only on Windows. */
import { inTauri } from './updates';

export type Background = {
  /** This computer can: Windows, in the desktop app. */
  can: boolean;
  /** Closing the window leaves Primnox running. */
  keep: boolean;
  /** Primnox opens when Windows starts. */
  withWindows: boolean;
};
export const NONE: Background = { can: false, keep: false, withWindows: false };

const call = async <T>(name: string, args?: Record<string, unknown>): Promise<T> => (await import('@tauri-apps/api/core')).invoke<T>(name, args);

/** An app from before this has no such command, and a browser has no app around it. */
export const background = (): Promise<Background> => (inTauri() ? call<Background>('background_info').catch(() => NONE) : Promise.resolve(NONE));
export const setBackground = (change: { keep?: boolean; withWindows?: boolean }): Promise<Background> => call('background_set', change);
/** What × means from now on; null puts the question away unanswered. */
export const answerClose = (keep: boolean | null): Promise<void> => call('background_answer', { keep });
