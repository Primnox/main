import { useEffect, useRef, useState, type ReactNode, type RefObject } from 'react';
import { face } from './engine';
import { Face, useStrip } from './Face';
import { homeMood, type Mood } from './faceMood';

/* Four pokes in a second and a half (the sketch's hidden one). */
export function pokedTooMuch(times: number[], now: number): boolean {
  while (times.length && now - times[0] > 1600) times.shift();
  times.push(now);
  return times.length >= 4;
}

/* Left alone this long on Home, it finds something to do. */
export const BORED_MS = 75_000;
/* Away this long, it wakes up when you come back. */
export const AWAY_MS = 10 * 60_000;

/* Once per opening of the app: after that it is simply there. */
let born = false;
/** It already woke up somewhere else (the sign-in film). */
export const wokeUp = () => {
  born = true;
};

/** The strip on Home: it looks where you point, leans in while you type, and minds being poked. */
export function HomeFace({ root, incognito, narrow, fallback }: { root: RefObject<HTMLElement>; incognito: boolean; narrow: boolean; fallback: ReactNode }) {
  const on = useStrip();
  const [moment, setMoment] = useState<Mood | null>(born ? null : 'birth');
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!on) return undefined;
    born = true;
    const t = window.setTimeout(() => setMoment((m) => (m === 'birth' ? null : m)), 4200);
    return () => window.clearTimeout(t);
  }, [on]);

  useEffect(() => {
    const area = root.current;
    const el = box.current;
    if (!on || !area || !el) return undefined;
    let back = 0;
    const pokes: number[] = [];
    const for_ = (m: Mood, ms: number) => {
      window.clearTimeout(back);
      setMoment(m);
      back = window.setTimeout(() => setMoment(null), ms);
    };
    const move = (e: PointerEvent) => {
      here();
      if (e.pointerType === 'touch') return;
      const r = area.getBoundingClientRect();
      const b = el.getBoundingClientRect();
      face.look((e.clientX - (b.left + b.width / 2)) / r.width, (e.clientY - (b.top + b.height / 2)) / r.height);
    };
    const away = () => face.look(0, 0);
    let alone = 0;
    const here = () => {
      window.clearTimeout(alone);
      alone = window.setTimeout(() => setMoment('bored'), BORED_MS);
      setMoment((m) => (m === 'bored' ? null : m));
    };
    let left = 0;
    const seen = () => {
      if (document.hidden) left = Date.now();
      else {
        if (left && Date.now() - left > AWAY_MS) for_('birth', 4200);
        here();
      }
    };
    here();
    const type = () => {
      here();
      face.poke(0.25);
      for_('listening', 1600);
    };
    const press = () => {
      face.poke();
      if (pokedTooMuch(pokes, performance.now())) {
        pokes.length = 0;
        for_('cheeky', 4200);
      }
    };
    area.addEventListener('pointermove', move, { passive: true });
    area.addEventListener('pointerleave', away);
    document.addEventListener('visibilitychange', seen);
    area.addEventListener('input', type);
    el.addEventListener('pointerdown', press);
    return () => {
      window.clearTimeout(back);
      window.clearTimeout(alone);
      document.removeEventListener('visibilitychange', seen);
      area.removeEventListener('pointermove', move);
      area.removeEventListener('pointerleave', away);
      area.removeEventListener('input', type);
      el.removeEventListener('pointerdown', press);
    };
  }, [root, on]);

  return (
    <div ref={box} style={{ alignSelf: 'center', maxWidth: '100%' }} aria-hidden="true">
      <Face mood={incognito ? 'incognito' : moment ?? homeMood()} width={narrow ? 320 : 420} height={narrow ? 190 : 240} zoom={1.35} rank={1} style={{ marginBlock: narrow ? -14 : -18 }} fallback={fallback} />
    </div>
  );
}
