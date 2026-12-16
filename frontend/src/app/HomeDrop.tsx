import { useEffect, useState, type RefObject } from 'react';
import { Drop } from './Drop';
import { homeMood, type Mood } from './dropMood';

/* Left alone this long on Home, it finds something to do. */
export const BORED_MS = 75_000;
/* Away this long, it wakes up when you come back. */
export const AWAY_MS = 10 * 60_000;
const BIRTH_MS = 1800;

/* Once per opening of the app: after that it is simply there. */
let born = false;
/** It already woke up somewhere else (the sign-in film). */
export const wokeUp = () => {
  born = true;
};

/** The drop on Home: it wakes when you arrive, leans in while you type, sleeps late at night
 *  and gets bored on its own. */
export function HomeDrop({ root, className }: { root: RefObject<HTMLElement>; className?: string }) {
  const [moment, setMoment] = useState<Mood | null>(born ? null : 'birth');
  useEffect(() => {
    const area = root.current;
    if (!area) return undefined;
    let back = 0;
    let alone = 0;
    let left = 0;
    const show = (m: Mood, ms: number) => {
      window.clearTimeout(back);
      setMoment(m);
      back = window.setTimeout(() => setMoment(null), ms);
    };
    const here = () => {
      window.clearTimeout(alone);
      alone = window.setTimeout(() => setMoment('bored'), BORED_MS);
      setMoment((m) => (m === 'bored' ? null : m));
    };
    const seen = () => {
      if (document.hidden) {
        left = Date.now();
        return;
      }
      if (left && Date.now() - left > AWAY_MS) show('birth', BIRTH_MS);
      here();
    };
    const type = () => {
      here();
      show('listening', 1600);
    };
    if (!born) show('birth', BIRTH_MS);
    born = true;
    here();
    area.addEventListener('pointermove', here, { passive: true });
    area.addEventListener('pointerdown', here);
    area.addEventListener('input', type);
    document.addEventListener('visibilitychange', seen);
    return () => {
      window.clearTimeout(back);
      window.clearTimeout(alone);
      area.removeEventListener('pointermove', here);
      area.removeEventListener('pointerdown', here);
      area.removeEventListener('input', type);
      document.removeEventListener('visibilitychange', seen);
    };
  }, [root]);
  return <Drop root={root} mood={moment ?? homeMood()} className={className} />;
}
