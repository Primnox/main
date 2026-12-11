/* A retried reply is another version of the same answer, not a new exchange.
 * Versions sitting next to each other are shown one at a time, with arrows to
 * move between them, newest first shown. */

export type Versions = { key: string; ids: string[]; index: number };

type Picked = Record<string, { id: string; of: number }>;

export function retryVersions(
  turns: ReadonlyArray<{ id: string; retryOf?: string | null }>,
  picked: Picked,
): { hidden: Set<string>; versions: Map<string, Versions> } {
  const groups: string[][] = [];
  for (const t of turns) {
    const last = groups[groups.length - 1];
    if (t.retryOf && last?.includes(t.retryOf)) last.push(t.id);
    else groups.push([t.id]);
  }
  const hidden = new Set<string>();
  const versions = new Map<string, Versions>();
  for (const ids of groups) {
    if (ids.length < 2) continue;
    const key = ids[0];
    const choice = picked[key];
    // A new retry changes the count, which puts the newest back on screen.
    const at = choice && choice.of === ids.length ? ids.indexOf(choice.id) : -1;
    const index = at >= 0 ? at : ids.length - 1;
    ids.forEach((id, i) => { if (i !== index) hidden.add(id); });
    versions.set(ids[index], { key, ids, index });
  }
  return { hidden, versions };
}
