/* A thing on the desk keeps its colour: the tile, and the head of the chat it opens into, are the
 * same one. Five, the app's own palettes' main tones; each is at least 6:1 under the ink. */
export const INK = '#0c0c14';
export const COLOURS = ['#3FB8AE', '#8E95E1', '#E4E2DC', '#E0A85C', '#D9826C'] as const;

const KEY = 'primnox.deskColours';
const MAX = 400;
let map: Record<string, number> | null = null;

function load(): Record<string, number> {
  if (map) return map;
  try {
    const got: unknown = JSON.parse(localStorage.getItem(KEY) ?? '{}');
    map = got && typeof got === 'object' ? (got as Record<string, number>) : {};
  } catch {
    map = {};
  }
  return map;
}

const listeners = new Set<() => void>();
let told = false;
/** Hear when a thing is given its colour. After the drawing that gave it, never in the middle of one. */
export const onColours = (f: () => void) => {
  listeners.add(f);
  return () => void listeners.delete(f);
};

function save() {
  if (!told) {
    told = true;
    queueMicrotask(() => {
      told = false;
      listeners.forEach((f) => f());
    });
  }
  map = Object.fromEntries(Object.entries(map ?? {}).slice(-MAX));
  try {
    localStorage.setItem(KEY, JSON.stringify(map));
  } catch {
    /* colours are then chosen afresh next time */
  }
}

/** The colour of one thing. A new one takes the colour after the last one given, so the newest five,
 *  which are what the desk shows, are five different ones. */
export function colourOf(key: string): string {
  const known = load();
  if (known[key] === undefined) {
    const given = Object.values(known);
    known[key] = worn.has(key) ? own(key) : given.length ? (given[given.length - 1] + 1) % COLOURS.length : 0;
    save();
  }
  return COLOURS[known[key]] ?? COLOURS[0];
}

/** The colour a thing has been given, if it has been: asking gives it none, so a long list of old
 *  chats doesn't use up the turns that keep the newest five different. */
export const knownColour = (key: string): string | undefined => COLOURS[load()[key]];

/* A list shows every thing in a colour. One that was never given any has its own, by its id, which uses up no turn; and when it is opened it keeps
 * the one it was seen in. */
const worn = new Set<string>();
const own = (key: string): number => {
  let n = 0;
  for (const c of key) n = (n * 31 + c.codePointAt(0)!) >>> 0;
  return n % COLOURS.length;
};
export function listColour(key: string): string {
  const known = load()[key];
  if (known !== undefined) return COLOURS[known] ?? COLOURS[0];
  worn.add(key);
  return COLOURS[own(key)];
}

/** The colour the model chose for a thing's tile (tiles.ts). Kept like any other, so the chat it
 *  opens into wears it too (Cover.tsx); a neighbour that already wears it still moves it on (dress). */
export function prefer(key: string, colour: number): void {
  const known = load();
  if (colour < 0 || colour >= COLOURS.length || known[key] === colour) return;
  // Re-added at the end: the next new thing then takes the colour after this one.
  delete known[key];
  known[key] = colour;
  save();
}

/** Colours for a desk: what has one keeps it, unless a neighbour already wears it. */
export function dress(keys: string[], keep: (key: string) => boolean = () => true): string[] {
  const known = load();
  const used = new Set<number>();
  let changed = false;
  const out = keys.map((k) => {
    const had = known[k] ?? (worn.has(k) ? own(k) : undefined);
    if (had === undefined || used.has(had)) return -1;
    if (known[k] === undefined && keep(k)) {
      known[k] = had;
      changed = true;
    }
    used.add(had);
    return had;
  });
  let next = 0;
  out.forEach((c, i) => {
    if (c >= 0) return;
    while (used.has(next) && next < COLOURS.length) next += 1;
    out[i] = next % COLOURS.length;
    used.add(out[i]);
    if (keep(keys[i])) {
      known[keys[i]] = out[i];
      changed = true;
    }
  });
  if (changed) save();
  return out.map((i) => COLOURS[i]);
}
