/* Primnox's own skills, for the web: the same files the desktop gives its model
 * (backend/primnox2/skills), so there is one set of rules. Only those that need no
 * tools: the web's model writes a reply and has nothing to run code with. */
import apple from '../../../backend/primnox2/skills/apple-style/SKILL.md?raw';
import article from '../../../backend/primnox2/skills/write-an-article/SKILL.md?raw';
import apps from '../../../backend/primnox2/skills/interactive-apps/SKILL.md?raw';
import backend from '../../../backend/primnox2/skills/backend-building/SKILL.md?raw';
import design from '../../../backend/primnox2/skills/ui-design/SKILL.md?raw';
import diagrams from '../../../backend/primnox2/skills/diagrams/SKILL.md?raw';
import feel from '../../../backend/primnox2/skills/ui-feel/SKILL.md?raw';

/** `along` always comes with it; `pairs` only when the message matched that one too. */
export type Skill = { name: string; triggers: string[]; along: string[]; pairs: string[]; spare: string[]; body: string };

export function parse(text: string): Skill {
  const m = /^---\s*\n([\s\S]*?)\n---\s*\n([\s\S]*)$/.exec(text.replace(/\r\n/g, '\n'));
  const fields: Record<string, string> = {};
  for (const line of (m?.[1] ?? '').split('\n')) {
    const at = line.indexOf(':');
    if (at > 0) fields[line.slice(0, at).trim().toLowerCase()] = line.slice(at + 1).trim();
  }
  const list = (v = '') => v.split(',').map((x) => x.trim().toLowerCase()).filter(Boolean);
  return { name: fields.name ?? '', triggers: list(fields.triggers), along: list(fields.with), pairs: list(fields.pairs), spare: list(fields.spare), body: (m?.[2] ?? '').trim() };
}

const DESIGN = parse(design);
// "Build a calculator" is the app skill's, whose steps are the desktop's tools. What it
// needs here is the design one: how to make an artifact is already in the prompt.
DESIGN.triggers.push(...parse(apps).triggers);
export const SKILLS = [DESIGN, parse(feel), parse(apple), parse(backend), parse(diagrams), parse(article)];

/** As whole words, plurals allowed: "explain" is not "plan" (skills/loader.py). */
export const says = (text: string, trigger: string) => new RegExp(`(?<![a-z0-9])${trigger.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?:s|es)?(?![a-z0-9])`).test(text);

/** What asks for something made, judged or changed (skills/loader.py `_MAKING`): "why are clouds white?" wants an answer. */
export const MAKING =
  /^\s*(?:an?|some)\s|^\s*(?!(?:what|why|how|who|when|where|which|is|are|was|do|does|did|can|could|explain|tell|define|history|meaning|difference|compare|best|learn|about)\b)(?:[\w-]+\s+){0,3}(?:art|sketch|cutaway|scene|figure|diagram|model)\b(?![^?]*\?)|\b(?:make|making|build|building|create|creating|design|designing|draw|drawing|generate|write|add|give|turn|put|use|using|want|need|try|show|animate|recreate|code|fix|change|redo|rework|improve|polish|critique|review|audit|unslop|de-?slop|look|looks|looking|feel|feels|style|page|site|website|app|game|poster|cover|logo|hero|banner|background|header|intro|animation|illustration|portfolio|screen|landing|readme)\b/i;

const withCompanions = (best: Skill, matched: Skill[] = []): Skill[] => [
  best,
  ...SKILLS.filter((s) => s !== best && best.along.includes(s.name)),
  ...matched.filter((s) => best.pairs.includes(s.name) && !best.along.includes(s.name)),
];

/** The closest match by its longest trigger, and the one it pairs with when that matched too.
 *  `look`: the nineteen looks, already down to the one this message names (looks.ts). */
export function pick(text: string, look?: Skill | null): Skill[] {
  const low = text.toLowerCase();
  const scored = [...(look ? [look] : []), ...SKILLS].map((s) => ({ s, n: Math.max(0, ...s.triggers.filter((t) => says(low, t)).map((t) => t.length)) }))
    .filter((x) => x.n > 0)
    .sort((a, b) => b.n - a.n);
  const best = scored[0]?.s;
  return best ? withCompanions(best, scored.slice(1).map((x) => x.s)) : [];
}

/** What to add to the system prompt for this message. `making`: the person wants a thing made. */
export async function skillPrompt(text: string, making = false): Promise<string> {
  // The looks are 110 KB of words, so they come only when something is to be made. Without them (offline, or a new version is out
  // and this page is an old one) the design rules do.
  const look = MAKING.test(text) ? await import('./looks').then((m) => m.lookFor(text), () => null) : null;
  const chosen = pick(text, look);
  // "Something to track my water" names no kind of page; what comes back is one all the same.
  if (!chosen.length && making && /\b(?:app|tool|page|site|track|game|quiz|form|planner|timer|screen|button|colou?r|layout|dashboard)/i.test(text)) chosen.push(...withCompanions(DESIGN));
  return chosen.length ? `\n\nHow to do this well:\n\n${chosen.map((s) => s.body).join('\n\n')}` : '';
}
