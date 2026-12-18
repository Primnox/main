/* A chat's tile as the model designed it (backend chat/tiles.py): a headline, a colour, a drawing, and
 * at times one figure to read from across the room. Data only, read again here before it is drawn:
 * names off these lists, short strings, nothing else. The lists are the backend's, kept equal by
 * tests/desk-tiles.test.tsx. */
import { api } from '../../lib/crs';
import { IS_WEB } from '../../lib/platform';
import { MOTIF_NAMES, type MotifName } from './Motif';
import { SCENE_NAMES, type SceneName } from './Scene';

export const TILE_COLOURS = ['teal', 'lavender', 'bone', 'amber', 'clay'] as const;
export const TILE_MOTIFS = ['travel', 'sleep', 'money', 'code', 'study', 'food', 'music', 'health', 'fitness', 'shopping', 'weather', 'writing', 'slides', 'chat', 'idea', 'home', 'games', 'work', 'people'] as const;
export const TILE_SCENES = ['files', 'made', 'notes', 'projects', 'calendar', 'memory', 'lessons', 'graph'] as const;
/* In the order of DeskArt's drawings. */
export const TILE_PATTERNS = ['hills', 'orbits', 'steps', 'petals', 'tide', 'bars'] as const;

export type DeskTile = {
  headline: string;
  /** An index into COLOURS (colours.ts). */
  colour?: number;
  drawing?: { motif: MotifName } | { scene: SceneName } | { pattern: number } | 'none';
  big?: string;
  line?: string;
};

const say = (v: unknown, most: number): string => {
  const s = typeof v === 'string' ? v.replace(/\s+/g, ' ').trim() : '';
  return s.length <= most ? s : `${s.slice(0, most - 1).replace(/\s+\S*$/, '')}…`;
};

/** What the chat list says about a chat's tile, or undefined when there is nothing to draw. */
export function readTile(raw: unknown): DeskTile | undefined {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return undefined;
  const t = raw as Record<string, unknown>;
  const headline = say(t.headline, 48);
  if (headline.length < 2) return undefined;
  const tile: DeskTile = { headline };
  const colour = (TILE_COLOURS as readonly string[]).indexOf(say(t.colour, 20));
  if (colour >= 0) tile.colour = colour;
  const drawing = say(t.drawing, 20);
  if (drawing === 'none') tile.drawing = 'none';
  else if ((TILE_MOTIFS as readonly string[]).includes(drawing) && (MOTIF_NAMES as readonly string[]).includes(drawing)) tile.drawing = { motif: drawing as MotifName };
  else if ((TILE_SCENES as readonly string[]).includes(drawing) && (SCENE_NAMES as readonly string[]).includes(drawing)) tile.drawing = { scene: drawing as SceneName };
  else if ((TILE_PATTERNS as readonly string[]).includes(drawing)) tile.drawing = { pattern: (TILE_PATTERNS as readonly string[]).indexOf(drawing) };
  const big = say(t.big, 12);
  if (big) tile.big = big;
  const line = say(t.line, 60);
  if (line) tile.line = line;
  return tile;
}

// Asked once a session each: a chat the model couldn't design keeps the desk's own look until next time.
const asked = new Set<string>();

/** Ask the model to design the tiles of chats on the desk that have none yet (chats from before tiles
 *  were designed). One at a time, so a desk of five old chats isn't five calls at once. The app hears
 *  of each new tile as `conversation.titled`, re-reads its chats, and the desk redraws. */
export async function designMissing(ids: string[], design: (id: string) => Promise<unknown> = (id) => api.designTile(id)): Promise<void> {
  if (IS_WEB) return; // Primnox Web names its chats in the browser, without tiles yet.
  for (const id of ids) {
    if (asked.has(id)) continue;
    asked.add(id);
    try {
      await design(id);
    } catch {
      /* the desk's own look stays */
    }
  }
}

/** For tests: forget which chats were asked about. */
export const forgetAsked = () => asked.clear();
