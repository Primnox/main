import { useSyncExternalStore } from 'react';

/* Which face Primnox wears: the strip (strip.ts) or the drop it had before. Per device,
 * like the theme: a laptop that draws the strip well says nothing about a phone. */
export type FaceKind = 'strip' | 'drop';
export const FACES: FaceKind[] = ['strip', 'drop'];
const KEY = 'primnox.face';
const SOUND = 'primnox.faceSound';
const listeners = new Set<() => void>();
const changed = () => listeners.forEach((l) => l());

const read = (key: string) => {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
};
const write = (key: string, value: string | null) => {
  try {
    if (value === null) window.localStorage.removeItem(key);
    else window.localStorage.setItem(key, value);
  } catch {
    /* storage blocked: it holds until a reload */
  }
  memory[key] = value;
  changed();
};
const memory: Record<string, string | null> = {};
const now = (key: string) => (key in memory ? memory[key] : read(key));

export const readFace = (): FaceKind => (now(KEY) === 'drop' ? 'drop' : 'strip');
export const setFace = (f: FaceKind) => write(KEY, f === 'strip' ? null : f);
export const readFaceSound = () => now(SOUND) === 'on';
export const setFaceSound = (on: boolean) => write(SOUND, on ? 'on' : null);

const subscribe = (l: () => void) => {
  const other = (e: StorageEvent) => {
    if (e.key !== KEY && e.key !== SOUND && e.key !== null) return;
    for (const k of [KEY, SOUND]) delete memory[k];
    l();
  };
  listeners.add(l);
  window.addEventListener('storage', other);
  return () => {
    listeners.delete(l);
    window.removeEventListener('storage', other);
  };
};
export const useFace = () => useSyncExternalStore(subscribe, readFace);
export const useFaceSound = () => useSyncExternalStore(subscribe, readFaceSound);
