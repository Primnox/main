import { useEffect, useSyncExternalStore } from 'react';
import { api, type ArtifactRow } from '../../lib/crs';

/* The artifacts kept in the sidebar. One list for the whole app, since the panel, the Library
 * and the sidebar all show or change it. */
let pins: ArtifactRow[] = [];
let asked = 0;
const listeners = new Set<() => void>();
const tell = (next: ArtifactRow[]) => {
  pins = next;
  listeners.forEach((f) => f());
};
const inOrder = (rows: ArtifactRow[]) => [...rows].sort((a, b) => (a.pinned_at ?? 0) - (b.pinned_at ?? 0));

/** Read them again: after one was renamed, changed or deleted. A failure keeps what is shown. */
export async function refreshPins(): Promise<void> {
  const mine = ++asked;
  try {
    const { artifacts } = await api.artifacts({ pinned: true });
    if (mine === asked) tell(inOrder((artifacts ?? []).filter((a) => a.pinned_at)));
  } catch {
    /* the sidebar keeps the last list it had */
  }
}

/** Shown at once, and put back if it could not be saved. */
export async function setPinned(a: Pick<ArtifactRow, 'id'> & Partial<ArtifactRow>, on: boolean): Promise<void> {
  const before = pins;
  asked += 1; // a list read before this would undo it
  tell(on ? inOrder([...pins.filter((p) => p.id !== a.id), { ...(a as ArtifactRow), pinned_at: Date.now() }]) : pins.filter((p) => p.id !== a.id));
  try {
    await api.pinArtifact(a.id, on);
  } catch (e) {
    tell(before);
    throw e;
  }
  await refreshPins();
}

export function usePins(): ArtifactRow[] {
  return useSyncExternalStore((f) => {
    listeners.add(f);
    return () => void listeners.delete(f);
  }, () => pins);
}

/** Keeps them current while the app is open. `when` changes as chats come and go. */
export function useLivePins(ready: boolean, when: unknown): void {
  useEffect(() => {
    if (ready) void refreshPins();
  }, [ready, when]);
}

/** For tests: start with none. */
export const forgetPins = () => tell([]);
