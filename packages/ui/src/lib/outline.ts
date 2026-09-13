/* Deriving structure from what the model actually wrote.
 *
 * "The interface rearranges itself around the user's intent" needs an intent
 * signal. There is no intent field on the wire — lib/crs.ts carries turns of
 * text — so rather than invent a classifier, this reads the signal already
 * present in the reply: a request like "teach me everything for my exam"
 * produces a long, multi-section markdown answer, and a chat reply does not.
 * Sections are therefore the evidence, not a proxy invented for the demo.
 */

export interface OutlineItem {
  id: string;
  level: number;
  text: string;
}

/** Below this a reply is prose that happens to have a heading, not a plan. */
export const OUTLINE_MIN_SECTIONS = 3;

/* Derived from the heading's own text, not from its position.
 *
 * This used to be `s-${turnId}-${index}` with the renderer counting headings
 * as it drew them. That broke: React re-renders (StrictMode among them) reran
 * the markdown children against a single closure, so the counter kept
 * climbing and the fourth heading emitted index 7 while the outline still
 * pointed at 3 — every jump target silently missed. A pure function of the
 * text cannot drift between the two call sites, because neither one counts.
 *
 * Repeated headings within one reply collapse to the same id and the jump
 * lands on the first. That is a real limit, and a much smaller one than ids
 * that depend on how many times React happened to render.
 */
export function slugForHeading(turnId: string, text: string): string {
  const slug = text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');
  return `s-${turnId}-${slug || 'section'}`;
}

/* Fenced code is stripped first: a "# comment" inside a python block is a
 * comment, not a section, and would otherwise show up in the outline.
 */
export function extractOutline(text: string, turnId: string): OutlineItem[] {
  const withoutFences = text.replace(/```[\s\S]*?(?:```|$)/g, '\n');
  const items: OutlineItem[] = [];

  for (const line of withoutFences.split('\n')) {
    const m = /^(#{1,3})\s+(.+?)\s*#*\s*$/.exec(line);
    if (!m) continue;
    const heading = m[2].replace(/\*\*|__|`/g, '').trim();
    if (!heading) continue;
    items.push({ id: slugForHeading(turnId, heading), level: m[1].length, text: heading });
  }

  return items;
}

export function hasStructure(items: OutlineItem[]): boolean {
  return items.length >= OUTLINE_MIN_SECTIONS;
}
