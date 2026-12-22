/* What isn't pinned is in pencil, and pencil fades: a drawing is as dark as the thing is recent, from
 * full for two days to under half after a month. What you pinned is in pen. Words never fade: they are
 * there to be read. */
const DAY = 86_400_000;
const FADE: readonly [days: number, ink: number][] = [[2, 1], [7, 0.78], [30, 0.5], [90, 0.38]];

export function inkOf(at: number, now = Date.now()): number {
  if (!at) return 1; // a starter, or the next event: not a thing with an age
  const days = Math.max(0, (now - at) / DAY);
  if (days <= FADE[0][0]) return 1;
  for (let i = 1; i < FADE.length; i += 1) {
    const [[d0, a], [d1, b]] = [FADE[i - 1], FADE[i]];
    if (days <= d1) return Math.round((a + ((b - a) * (days - d0)) / (d1 - d0)) * 100) / 100;
  }
  return FADE[FADE.length - 1][1];
}
