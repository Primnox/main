/* Break reminders and quiet hours. Both only remind: nothing here ever stops
 * Primnox working or locks anyone out. Kept on this computer (localStorage). */

export type Wellbeing = {
  /** Minutes of use before a break is suggested; 0 is off. */
  breakMinutes: number;
  quietOn: boolean;
  /** "HH:MM" on the 24-hour clock. A window that ends before it starts crosses midnight. */
  quietStart: string;
  quietEnd: string;
  /** 0 = Sunday ... 6 = Saturday. The day the window STARTS on. */
  quietDays: number[];
};

const KEY = 'primnox.wellbeing';

export const DEFAULT_WELLBEING: Wellbeing = {
  breakMinutes: 0,
  quietOn: false,
  quietStart: '22:00',
  quietEnd: '07:00',
  quietDays: [0, 1, 2, 3, 4, 5, 6],
};

const clock = /^([01]\d|2[0-3]):([0-5]\d)$/;

export function minutesOf(hhmm: string): number | null {
  const m = clock.exec(hhmm);
  return m ? Number(m[1]) * 60 + Number(m[2]) : null;
}

export function readWellbeing(): Wellbeing {
  try {
    const raw = JSON.parse(window.localStorage.getItem(KEY) ?? 'null');
    if (!raw || typeof raw !== 'object') return DEFAULT_WELLBEING;
    return {
      breakMinutes: Number.isFinite(raw.breakMinutes) && raw.breakMinutes > 0 ? Math.min(Math.round(raw.breakMinutes), 600) : 0,
      quietOn: raw.quietOn === true,
      quietStart: minutesOf(raw.quietStart) === null ? DEFAULT_WELLBEING.quietStart : raw.quietStart,
      quietEnd: minutesOf(raw.quietEnd) === null ? DEFAULT_WELLBEING.quietEnd : raw.quietEnd,
      quietDays: Array.isArray(raw.quietDays)
        ? raw.quietDays.filter((d: unknown) => Number.isInteger(d) && (d as number) >= 0 && (d as number) <= 6)
        : DEFAULT_WELLBEING.quietDays,
    };
  } catch {
    return DEFAULT_WELLBEING;
  }
}

/** Fired on `window` after a change, so the reminder picks it up without a reload. */
export const WELLBEING_CHANGED = 'primnox:wellbeing';

export function writeWellbeing(w: Wellbeing) {
  try {
    window.localStorage.setItem(KEY, JSON.stringify(w));
  } catch {
    /* storage blocked: it holds until a reload */
  }
  window.dispatchEvent(new Event(WELLBEING_CHANGED));
}

/** Is `now` inside the quiet window, and if so which day did that window start on? */
export function quietWindow(w: Wellbeing, now: Date): { day: number } | null {
  if (!w.quietOn) return null;
  const start = minutesOf(w.quietStart);
  const end = minutesOf(w.quietEnd);
  if (start === null || end === null || start === end) return null;
  const minute = now.getHours() * 60 + now.getMinutes();
  const today = now.getDay();
  if (start < end) {
    return minute >= start && minute < end && w.quietDays.includes(today) ? { day: today } : null;
  }
  // Crosses midnight: the evening part belongs to today, the morning part to yesterday.
  if (minute >= start) return w.quietDays.includes(today) ? { day: today } : null;
  if (minute < end) {
    const yesterday = (today + 6) % 7;
    return w.quietDays.includes(yesterday) ? { day: yesterday } : null;
  }
  return null;
}
