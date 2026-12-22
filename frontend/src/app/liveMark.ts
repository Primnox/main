/* The mark in the sidebar shows what is so (styles/motion.css, "The mark's own motion"): its flag moves
 * while something is being written or worked on anywhere, hangs when the background service can't be
 * reached, and is half furled late at night. Facts only, like the drop's moods (dropMood.ts); it nods
 * at a finished reply as it always has. */
import { useEffect } from 'react';
import { useReplyMarks } from './data/replyMarks';
import { useMinute } from '../lib/useMinute';

export type MarkState = 'offline' | 'working' | 'night' | null;
export const markState = ({ connected, writing, hour }: { connected: boolean; writing: boolean; hour: number }): MarkState =>
  !connected ? 'offline' : writing ? 'working' : hour >= 23 || hour < 5 ? 'night' : null;

/** A blink of the connection is not news. */
const GRACE_MS = 2000;

export function useLiveMark(connected: boolean): void {
  const writing = [...useReplyMarks().values()].includes('writing');
  const hour = new Date(useMinute()).getHours();
  useEffect(() => {
    const root = document.documentElement;
    const now = markState({ connected, writing, hour });
    const show = () => {
      if (now) root.dataset.pnxMark = now;
      else delete root.dataset.pnxMark;
    };
    if (now !== 'offline') {
      show();
      return undefined;
    }
    const t = window.setTimeout(show, GRACE_MS);
    return () => window.clearTimeout(t);
  }, [connected, writing, hour]);
}
