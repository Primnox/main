/* How the learner studies, from timestamps the backend recorded (UTC ms).
 * Days and hours are the learner's local ones, so this runs here, not on the
 * server. Each function returns null, or says how little there is, when the
 * data is too thin to claim anything. */

export const SESSION_GAP_MS = 30 * 60 * 1000;
export const DAY_MS = 86400000;
// Below these, the screen says there isn't enough yet rather than a number.
export const TREND_MIN_PER_WEEK = 3;
export const PART_MIN_ANSWERS = 4;
export const SESSIONS_MIN = 3;

export type Answer = { at: number; correct: boolean; first: boolean };
export type Session = { start: number; end: number; events: number };

/* Runs of activity with no gap longer than SESSION_GAP_MS. */
export function sessions(times: number[], gap = SESSION_GAP_MS): Session[] {
  const out: Session[] = [];
  for (const t of [...times].sort((a, b) => a - b)) {
    const last = out[out.length - 1];
    if (last && t - last.end <= gap) {
      last.end = t;
      last.events += 1;
    } else {
      out.push({ start: t, end: t, events: 1 });
    }
  }
  return out;
}

/* The typical session, in minutes: the median of sessions that have a length
   (one event alone has none). Null when there are too few to say. */
export function typicalSessionMinutes(all: Session[]): { minutes: number; counted: number } | null {
  const timed = all.filter((x) => x.events > 1 && x.end > x.start).map((x) => x.end - x.start).sort((a, b) => a - b);
  if (timed.length < SESSIONS_MIN) return null;
  const mid = Math.floor(timed.length / 2);
  const median = timed.length % 2 ? timed[mid] : (timed[mid - 1] + timed[mid]) / 2;
  return { minutes: Math.max(1, Math.round(median / 60000)), counted: timed.length };
}

const dayStart = (t: number) => { const d = new Date(t); d.setHours(0, 0, 0, 0); return d.getTime(); };
const nextDay = (t: number) => { const d = new Date(t); d.setDate(d.getDate() + 1); return dayStart(d.getTime()); };

/* Days in a row with any study, ending today or yesterday (a streak isn't
   broken until a whole day is missed), and the longest run ever. */
export function streak(times: number[], now = Date.now()): { current: number; longest: number; lastDay: number | null } {
  const days = Array.from(new Set(times.map(dayStart))).sort((a, b) => a - b);
  if (!days.length) return { current: 0, longest: 0, lastDay: null };
  let longest = 1;
  let run = 1;
  for (let i = 1; i < days.length; i++) {
    run = nextDay(days[i - 1]) === days[i] ? run + 1 : 1;
    longest = Math.max(longest, run);
  }
  const today = dayStart(now);
  const last = days[days.length - 1];
  const alive = last === today || nextDay(last) === today;
  return { current: alive ? run : 0, longest, lastDay: last };
}

/* First answers per week (weeks end today), oldest first. */
export function weeklyAccuracy(answers: Answer[], now = Date.now(), weeks = 8): { start: number; right: number; total: number }[] {
  const end = nextDay(now);
  const out = [];
  for (let i = weeks - 1; i >= 0; i--) {
    const to = new Date(end);
    to.setDate(to.getDate() - 7 * i);
    const from = new Date(to);
    from.setDate(from.getDate() - 7);
    const inWeek = answers.filter((a) => a.first && a.at >= from.getTime() && a.at < to.getTime());
    out.push({ start: from.getTime(), right: inWeek.filter((a) => a.correct).length, total: inWeek.length });
  }
  return out;
}

/* This week against the last week that had enough answers to compare. */
export function accuracyTrend(weeks: { right: number; total: number }[]): { now: number; before: number | null; answers: number } | null {
  const last = weeks[weeks.length - 1];
  if (!last || last.total < TREND_MIN_PER_WEEK) return null;
  const earlier = [...weeks.slice(0, -1)].reverse().find((w) => w.total >= TREND_MIN_PER_WEEK);
  return {
    now: Math.round((last.right / last.total) * 100),
    before: earlier ? Math.round((earlier.right / earlier.total) * 100) : null,
    answers: last.total,
  };
}

export type Part = 'morning' | 'afternoon' | 'evening' | 'night';
export const PART_LABEL: Record<Part, string> = {
  morning: 'in the morning', afternoon: 'in the afternoon', evening: 'in the evening', night: 'late at night',
};
const partOf = (t: number): Part => {
  const h = new Date(t).getHours();
  return h >= 5 && h < 12 ? 'morning' : h >= 12 && h < 17 ? 'afternoon' : h >= 17 && h < 22 ? 'evening' : 'night';
};

/* First-answer accuracy by part of the day, for parts with enough answers. */
export function byPartOfDay(answers: Answer[]): { part: Part; right: number; total: number; pct: number }[] {
  const tally = new Map<Part, { right: number; total: number }>();
  for (const a of answers) {
    if (!a.first) continue;
    const p = partOf(a.at);
    const t = tally.get(p) ?? { right: 0, total: 0 };
    t.total += 1;
    t.right += a.correct ? 1 : 0;
    tally.set(p, t);
  }
  return [...tally.entries()]
    .filter(([, t]) => t.total >= PART_MIN_ANSWERS)
    .map(([part, t]) => ({ part, ...t, pct: Math.round((t.right / t.total) * 100) }))
    .sort((a, b) => b.pct - a.pct || b.total - a.total);
}

/* Total time in sessions, for reference: an answer alone counts as nothing. */
export function minutesStudied(all: Session[]): number {
  return Math.round(all.reduce((n, x) => n + (x.end - x.start), 0) / 60000);
}
