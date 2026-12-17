/* Which of OpenRouter's suppliers to pass over for a model, because their replies arrive blank.
   The desktop's rules (backend/primnox2/models/suppliers.py, where the measurements are): one blank
   passes a supplier over for ten minutes, a second within a week for that week. Kept in this browser. */

const KNOWN: [start: string, names: string[]][] = [['deepseek/deepseek-v4.1-flash', ['relace', 'pearl-research', 'sail-research']]];
/* OpenRouter's short names that are not the long one in lower case (its /providers list, 2026-12-17). */
const SLUGS: Record<string, string> = {
  google: 'google-vertex',
  'moonshot ai': 'moonshotai',
  inferencenet: 'inference-net',
  atlascloud: 'atlas-cloud',
  openinference: 'open-inference',
  aionlabs: 'aion-labs',
  paretoalpha: 'pareto-alpha',
  'mancer 2': 'mancer',
  'thinking machines': 'thinkingmachines',
  'sakana ai': 'sakana',
  'ant digital': 'antdigital',
  'claude platform on aws': 'claude-on-aws',
  'voyageai by mongodb': 'voyageai',
};
const SOON_MS = 10 * 60_000;
const LONG_MS = 7 * 24 * 3_600_000;
const MOST = 6;
const KEY = 'pnx.openrouter.blank';
type Seen = Record<string, Record<string, number[]>>;
let here: Seen = {};

const slug = (name: string): string => {
  const low = name.trim().toLowerCase().replace(/\s+/g, ' ');
  return SLUGS[low] ?? low.replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
};

function seen(): Seen {
  try {
    const kept: unknown = JSON.parse(localStorage.getItem(KEY) ?? 'null');
    if (kept && typeof kept === 'object') here = kept as Seen;
  } catch {
    /* no storage, or not ours: what this page has seen */
  }
  return here;
}

const recent = (times: unknown, now: number): number[] =>
  Array.isArray(times) ? times.filter((t): t is number => typeof t === 'number' && now - t < LONG_MS) : [];

/** This supplier's reply for `model` arrived with nothing in it. */
export function blankReply(model: string, supplier: string | null, now = Date.now()): void {
  const who = slug(supplier ?? '');
  if (!who || !model) return;
  const all = seen();
  const mine = { ...all[model], [who]: [...recent(all[model]?.[who], now), now].slice(-5) };
  here = Object.fromEntries(Object.entries({ ...all, [model]: mine }).slice(-50));
  try {
    localStorage.setItem(KEY, JSON.stringify(here));
  } catch {
    /* kept for this page only */
  }
}

/** The suppliers to pass over, the latest to fail first. */
export function suppliersToSkip(model: string, now = Date.now()): string[] {
  const name = model.toLowerCase().replace(/^~/, '');
  const known = KNOWN.filter(([start]) => name.startsWith(start)).flatMap(([, names]) => names);
  const learned = Object.entries(seen()[model] ?? {})
    .map(([who, times]) => ({ who, times: recent(times, now) }))
    .filter(({ times }) => times.length > 1 || (times.length === 1 && now - times[0]! < SOON_MS))
    .sort((a, b) => b.times[b.times.length - 1]! - a.times[a.times.length - 1]!)
    .map(({ who }) => who);
  return [...new Set([...learned, ...known])].slice(0, MOST);
}
