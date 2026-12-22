import { useEffect, useState } from 'react';

/* The light in the room, by the clock: pitch black at night, a little rose at dawn, cool in the
 * morning, plain at midday, amber towards evening. For the "Follows the day" background
 * (lib/backdrop.tsx), which is a choice and never the default.
 *
 * It is the ground that takes the light, by a few points; text and accents are never touched. */

/** A quarter of an hour: a change too small to see happen. */
const STEP_MIN = 15;
export const daySteps = (24 * 60) / STEP_MIN;
export const daylightStep = (now = new Date()): number => Math.floor((now.getHours() * 60 + now.getMinutes()) / STEP_MIN);

export type Daylight = {
  /** 0 is the black ground, 1 the charcoal one. */
  lift: number;
  tint: readonly [number, number, number];
  /** How much of the tint is in the ground. */
  amount: number;
};

const HOURS: readonly [hour: number, lift: number, tint: Daylight['tint'], amount: number][] = [
  [0, 0, [138, 90, 62], 0],
  [5, 0, [154, 95, 105], 0],
  [7, 0.35, [160, 98, 104], 0.045],
  [10, 0.6, [95, 122, 158], 0.04],
  [14, 0.7, [124, 132, 148], 0.03],
  [17.5, 0.55, [176, 116, 58], 0.05],
  [19.5, 0.35, [176, 96, 58], 0.055],
  [22, 0, [138, 90, 62], 0],
  [24, 0, [138, 90, 62], 0],
];

export function daylight(step: number): Daylight {
  const hour = ((((step % daySteps) + daySteps) % daySteps) * STEP_MIN) / 60;
  const i = Math.max(1, HOURS.findIndex(([h]) => h > hour));
  const [a, b] = [HOURS[i - 1], HOURS[i]];
  const t = (hour - a[0]) / (b[0] - a[0]);
  const go = (x: number, y: number) => x + (y - x) * t;
  return { lift: go(a[1], b[1]), tint: [0, 1, 2].map((k) => go(a[2][k], b[2][k])) as unknown as Daylight['tint'], amount: go(a[3], b[3]) };
}

/** The step it is now, told again as it changes. Nothing runs while the window is hidden. */
export function useDaylightStep(on: boolean): number {
  const [step, setStep] = useState(() => daylightStep());
  useEffect(() => {
    if (!on) return undefined;
    let timer = 0;
    const tell = () => {
      window.clearTimeout(timer);
      if (document.hidden) return;
      setStep(daylightStep());
      const ms = STEP_MIN * 60_000;
      timer = window.setTimeout(tell, ms - (Date.now() % ms) + 50);
    };
    tell();
    document.addEventListener('visibilitychange', tell);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener('visibilitychange', tell);
    };
  }, [on]);
  return step;
}
