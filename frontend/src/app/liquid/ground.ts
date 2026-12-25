/* What the drawings stand on. A graphics driver that restarts (an update, a laptop waking up) takes the pictures with
 * it: this number goes up when there is something to draw with again, or when there is no more, and whoever has a
 * picture draws it again, or is flat. Apart from engine.ts, which knows when. */
import { useSyncExternalStore } from 'react';

let turn = 0;
const listeners = new Set<() => void>();
export function newGround() {
  turn++;
  listeners.forEach((f) => f());
}
const listen = (f: () => void) => {
  listeners.add(f);
  return () => void listeners.delete(f);
};
const now = () => turn;
export const useGround = () => useSyncExternalStore(listen, now, now);
