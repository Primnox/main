/* The nineteen looks (backend/primnox2/skills/standout-looks), for the web. One SKILL.md for what they share and a card for each:
 * the message brings the card it names. Shorter than on the desktop: nothing here can read another card or install a library, so
 * what is said about that stays out (skills/loader.py `_shorter`). A chunk of its own, fetched when it is wanted (skills.ts). */
import shared from '../../../backend/primnox2/skills/standout-looks/SKILL.md?raw';
import { MAKING, parse, says, type Skill } from './skills';

const files = import.meta.glob<string>('../../../backend/primnox2/skills/standout-looks/cards/*.md', { query: '?raw', import: 'default', eager: true });

export const CARDS: Skill[] = Object.entries(files)
  .map(([path, text]) => ({ ...parse(text), name: path.replace(/^.*\/|\.md$/g, '') }))
  .sort((a, b) => a.name.localeCompare(b.name));
const SHARED = parse(shared);

const without = (body: string, headings: string[]) =>
  body
    .split(/^(?=## )/m)
    .filter((part) => !part.startsWith('## ') || !headings.some((h) => part.slice(3).toLowerCase().startsWith(h)))
    .join('')
    .trim();

/** The look this message asks for, or null. With no card named ("make it unforgettable") it brings the table to choose from. */
export function lookFor(text: string): Skill | null {
  const low = text.toLowerCase();
  if (!MAKING.test(low)) return null;
  const longest = (s: Skill) => Math.max(0, ...s.triggers.filter((t) => says(low, t)).map((t) => t.length));
  const card = CARDS.map((c) => ({ c, n: longest(c) })).filter((x) => x.n > 0).sort((a, b) => b.n - a.n)[0]?.c;
  if (!card) return longest(SHARED) ? { ...SHARED, body: without(SHARED.body, ['another card', 'in a code session']) } : null;
  const recipe = without(card.body, ['in a code session']);
  const drop = ['in a code session', ...SHARED.spare, ...(recipe.includes('Looks.') ? [] : ['the kit'])];
  return { ...SHARED, triggers: [...SHARED.triggers, ...card.triggers], body: `${without(SHARED.body, drop)}\n\n---\n\n${recipe}` };
}
