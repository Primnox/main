/* Where a moment sits on the loop: 0 is now, going backwards round it to the oldest chat.
 * Never less than a week, so three chats from this morning aren't spread over the whole loop. */
const WEEK = 7 * 86_400_000;
const FIRST = 0.04;
const LAST = 0.94;

export type Span = { now: number; ms: number };
export const spanOf = (times: number[], now: number): Span => ({ now, ms: Math.max(WEEK, ...times.map((t) => now - t)) });
/** Recent days get more room than old ones: that is where most chats are. */
export const placeInTime = (t: number, { now, ms }: Span) => FIRST + (LAST - FIRST) * Math.sqrt(Math.max(0, Math.min(1, (now - t) / ms)));
