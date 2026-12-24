/* What a project's tile says and shows. All of it is read from the project and its chats: a project has a name,
 * instructions and a memory switch, and no description, so its line counts its chats and says when one last moved. */
import { ago } from '../../lib/ago';
import { drawingOf } from '../cardWords';
import { COLOURS } from '../desk/colours';
import { MOTIF_NAMES, type MotifName } from '../desk/Motif';
import type { SceneName } from '../desk/Scene';
import { readTile } from '../desk/tiles';
import { chatHasFiles } from '../workspace/tabs';

export type Folder = { id: string; name: string; instructions?: string; memory_off?: number | boolean; conversation_count?: number; created_at?: number };
export type Chat = { id: string; title: string; updated_at?: number | null; turn_count?: number; folder_id?: string | null; incognito?: number | boolean; tile?: unknown };
export type Project = Folder & {
  /** Newest first, without those nobody has written in. */
  chats: Chat[];
  count: number;
  /** When a chat in it last moved, or it was made. */
  at: number;
  used: number;
};

/** A chat nobody has written in isn't one to come back to: the sidebar doesn't list it either (RecentsPanel). */
const begun = (c: Chat) => (c.turn_count ?? 1) > 0 || chatHasFiles(c.id);

/** The one used last first. */
export function projectsOf(folders: readonly Folder[], conversations: readonly Chat[]): Project[] {
  const members = new Map<string, Chat[]>();
  for (const c of conversations) {
    if (!c.folder_id) continue;
    const had = members.get(c.folder_id);
    if (had) had.push(c);
    else members.set(c.folder_id, [c]);
  }
  return folders
    .map((f): Project => {
      const all = members.get(f.id) ?? [];
      const chats = all.filter(begun).sort((a, b) => (b.updated_at ?? 0) - (a.updated_at ?? 0));
      const used = chats[0]?.updated_at ?? 0;
      // The service counts every chat, also those past the end of the list the app holds.
      return { ...f, chats, count: Math.max(chats.length, (f.conversation_count ?? all.length) - (all.length - chats.length)), used, at: used || (f.created_at ?? 0) };
    })
    .sort((a, b) => b.at - a.at || a.name.localeCompare(b.name));
}

export const lineOf = (p: Project, now?: number): string =>
  p.count === 0 ? 'No chats yet' : `${p.count.toLocaleString()} ${p.count === 1 ? 'chat' : 'chats'}${p.used ? ` · used ${ago(p.used, now)}` : ''}`;

export const marksOf = (p: Folder): string[] => [...(p.memory_off ? ['Memory off'] : []), ...(p.instructions?.trim() ? ['Instructions'] : [])];

/* ── Its colour ─────────────────────────────────────────────────────────────
   Kept apart from the chats' (desk/colours.ts): that list lets go of its oldest after 400, and a project is there for
   years. By its id, so another name leaves it as it was. */
const KEY = 'primnox.projectColours';
const MOST = 1000;
let given: Record<string, number> | null = null;
const load = (): Record<string, number> => {
  if (given) return given;
  try {
    const got: unknown = JSON.parse(localStorage.getItem(KEY) ?? '{}');
    given = got && typeof got === 'object' && !Array.isArray(got) ? (got as Record<string, number>) : {};
  } catch {
    given = {};
  }
  return given;
};
/* Teal, lavender, amber, clay, bone; and round again from another place, or the sixth tile, which lies under the first,
   would wear the same colour as it. */
const ROUNDS = [[0, 1, 3, 4, 2], [1, 3, 0, 4, 2]];

/** A colour for each, in the order they lie on the wall. What has one keeps it; a new one takes the colour fewest wear. */
export function projectColours(ids: readonly string[]): Map<string, string> {
  const known = load();
  const ok = (id: string) => Number.isInteger(known[id]) && known[id] >= 0 && known[id] < COLOURS.length;
  const worn = COLOURS.map((_, c) => ids.filter((id) => ok(id) && known[id] === c).length);
  let changed = false;
  for (const id of ids) {
    if (ok(id)) continue;
    const least = Math.min(...worn);
    const c = ROUNDS[least % ROUNDS.length].find((x) => worn[x] === least)!;
    known[id] = c;
    worn[c] += 1;
    changed = true;
  }
  if (changed) {
    given = Object.fromEntries(Object.entries(known).slice(-MOST));
    try {
      localStorage.setItem(KEY, JSON.stringify(given));
    } catch {
      /* until the window closes */
    }
  }
  return new Map(ids.map((id) => [id, COLOURS[known[id]]]));
}
/** For tests. */
export const forgetProjectColours = () => { given = null; };

/* ── Its drawing ────────────────────────────────────────────────────────────
   What people call a project, besides what is a drawing's own name or already another name for one (cardWords.ts). */
const CALLED: Partial<Record<MotifName, string>> = {
  shopping: 'bakery,market,boutique,stall,gift,gifts',
  home: 'flat,apartment,kitchen,garden,landlord,furniture,renovation,interior',
  travel: 'holiday,holidays,vacation,vacations,hotel,itinerary,journey,tour,visa',
  study: 'course,class,semester,thesis,dissertation,homework,university,college,syllabus,lesson,revision,maths,math,physics,chemistry,biology,history',
  writing: 'blog,novel,story,stories,poem,journal,diary,article,newsletter',
  money: 'tax,invoice,saving,loan,insurance,salary,account,expense',
  people: 'wedding,kid,baby,anniversary',
  code: 'website,app,api,backend,frontend,bug,server',
  health: 'diet,therapy,hospital',
  fitness: 'yoga,marathon,cycling,swimming,training',
  food: 'recipes,menu,baking,cafe,café,bread',
  work: 'client,startup,interview,hiring,marketing,career',
  music: 'band,piano,album,playlist,singing',
  games: 'chess',
  slides: 'presentation,pitch',
};
const WORDS = new Map(Object.entries(CALLED).flatMap(([to, from]) => from.split(',').map((w) => [w, to as MotifName] as const)));
/* The places a word can name. Not the drawings for "nothing found" or "offline": a project called Nothing isn't empty. */
const PLACES = ['files', 'notes', 'calendar', 'memory', 'lessons', 'graph'] as const satisfies readonly SceneName[];
const DRAWN = [...MOTIF_NAMES, ...PLACES];
type Drawn = (typeof DRAWN)[number];

function named(name: string): Drawn | null {
  const words = name.toLowerCase().match(/\p{L}[\p{L}\p{M}]*/gu)?.slice(0, 12) ?? [];
  for (const w of words) {
    const one = w.length > 3 && w.endsWith('s') ? w.slice(0, -1) : w;
    const found = WORDS.get(w) ?? WORDS.get(one) ?? drawingOf(w, DRAWN) ?? drawingOf(one, DRAWN);
    if (found) return found;
  }
  return null;
}

/** Its name's picture; or the one most of its chats have, which the model that read them chose; or null for its colour's own pattern. */
export function drawingFor(p: Pick<Project, 'name' | 'chats'>): Drawn | null {
  const by = named(p.name);
  if (by) return by;
  const count = new Map<Drawn, number>();
  for (const c of p.chats) {
    const d = readTile(c.tile)?.drawing;
    const name = d && d !== 'none' ? ('motif' in d ? d.motif : 'scene' in d ? d.scene : null) : null;
    if (name && (DRAWN as readonly string[]).includes(name)) count.set(name as Drawn, (count.get(name as Drawn) ?? 0) + 1);
  }
  return [...count].sort((a, b) => b[1] - a[1])[0]?.[0] ?? null;
}
export const isPlace = (d: Drawn): d is (typeof PLACES)[number] => (PLACES as readonly string[]).includes(d);

/* ── Its name, large ────────────────────────────────────────────────────── */
/** How much there is to set. */
export const lengthOf = (name: string): 'short' | 'some' | 'long' | 'huge' => {
  const n = [...name].length;
  return n <= 16 ? 'short' : n <= 34 ? 'some' : n <= 64 ? 'long' : 'huge';
};
const WIDE = /[\p{Extended_Pictographic}\u1100-\u11ff\u2e80-\u9fff\uac00-\ud7af\uff00-\uff60]/u;
/** The width of its longest word, in ems of the tiles' letters: it is set so that word fits, and "Photosynthesis" isn't
 *  broken in two (styles/style-projects.css, --ems). A word no size could fit is broken there. */
export function widest(name: string): number {
  const em = (c: string) => (WIDE.test(c) ? 1.25 : /[\p{M}\u200d\ufe0f]/u.test(c) ? 0.1 : /[MWmw@%]/.test(c) ? 0.88 : /\p{Lu}/u.test(c) ? 0.68 : /[ijltfrI.,'’!]/.test(c) ? 0.34 : 0.56);
  const most = Math.max(...name.split(/[\s\-–—/]+/).map((w) => [...w].reduce((n, c) => n + em(c), 0)));
  return Math.round(Math.min(18, Math.max(3, most)) * 100) / 100;
}

/* ── The wall ───────────────────────────────────────────────────────────── */
/** As many as are tiles; the rest are listed under them. */
export const TILES = 13;
export type Place = { span: number; rows: number };
const at = (span: number, rows = 1): Place => ({ span, rows });
/** Where each lies, in twelfths of the wall. The first has the most room, and no row is left with a hole at its end. */
export function plan(n: number): Place[] {
  if (n <= 1) return n ? [at(12, 2)] : [];
  if (n === 2) return [at(7, 2), at(5, 2)];
  if (n === 3) return [at(7, 2), at(5), at(5)];
  if (n === 4) return [at(5, 2), at(7), at(3), at(4)];
  if (n === 6) return [at(5, 3), at(4), at(3), at(3), at(4), at(7)];
  const out = [at(5, 2), at(4), at(3), at(3), at(4)];
  let left = n - 5;
  while (left > 0) {
    const row = left === 2 ? 2 : left === 5 || left === 6 || left === 3 ? 3 : 4;
    for (let i = 0; i < row; i += 1) out.push(at(12 / row));
    left -= row;
  }
  return out;
}
