/* Primnox's own skills, for the web: the same files the desktop gives its model
 * (backend/primnox2/skills), so there is one set of rules. Only those that need no
 * tools: the web's model writes a reply and has nothing to run code with. */
import apple from '../../../backend/primnox2/skills/apple-style/SKILL.md?raw';
import apps from '../../../backend/primnox2/skills/interactive-apps/SKILL.md?raw';
import backend from '../../../backend/primnox2/skills/backend-building/SKILL.md?raw';
import design from '../../../backend/primnox2/skills/ui-design/SKILL.md?raw';
import diagrams from '../../../backend/primnox2/skills/diagrams/SKILL.md?raw';
import feel from '../../../backend/primnox2/skills/ui-feel/SKILL.md?raw';

/** `along` always comes with it; `pairs` only when the message matched that one too. */
type Skill = { name: string; triggers: string[]; along: string[]; pairs: string[]; body: string };

export function parse(text: string): Skill {
  const m = /^---\s*\n([\s\S]*?)\n---\s*\n([\s\S]*)$/.exec(text.replace(/\r\n/g, '\n'));
  const fields: Record<string, string> = {};
  for (const line of (m?.[1] ?? '').split('\n')) {
    const at = line.indexOf(':');
    if (at > 0) fields[line.slice(0, at).trim().toLowerCase()] = line.slice(at + 1).trim();
  }
  const list = (v = '') => v.split(',').map((x) => x.trim().toLowerCase()).filter(Boolean);
  return { name: fields.name ?? '', triggers: list(fields.triggers), along: list(fields.with), pairs: list(fields.pairs), body: (m?.[2] ?? '').trim() };
}

const DESIGN = parse(design);
// "Build a calculator" is the app skill's, whose steps are the desktop's tools. What it
// needs here is the design one: how to make an artifact is already in the prompt.
DESIGN.triggers.push(...parse(apps).triggers);
export const SKILLS = [DESIGN, parse(feel), parse(apple), parse(backend), parse(diagrams)];

/** As whole words, plurals allowed: "explain" is not "plan" (skills/loader.py). */
const says = (text: string, trigger: string) => new RegExp(`(?<![a-z0-9])${trigger.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?:s|es)?(?![a-z0-9])`).test(text);

const withCompanions = (best: Skill, matched: Skill[] = []): Skill[] => [
  best,
  ...SKILLS.filter((s) => s !== best && best.along.includes(s.name)),
  ...matched.filter((s) => best.pairs.includes(s.name) && !best.along.includes(s.name)),
];

/** The closest match by its longest trigger, and the one it pairs with when that matched too. */
export function pick(text: string): Skill[] {
  const low = text.toLowerCase();
  const scored = SKILLS.map((s) => ({ s, n: Math.max(0, ...s.triggers.filter((t) => says(low, t)).map((t) => t.length)) }))
    .filter((x) => x.n > 0)
    .sort((a, b) => b.n - a.n);
  const best = scored[0]?.s;
  return best ? withCompanions(best, scored.slice(1).map((x) => x.s)) : [];
}

/** What to add to the system prompt for this message. `making`: Jev judged that the person wants a thing made. */
export function skillPrompt(text: string, making = false): string {
  const chosen = pick(text);
  // "Something to track my water" names no kind of page; what comes back is one all the same.
  if (!chosen.length && making && /\b(?:app|tool|page|site|track|game|quiz|form|planner|timer|screen|button|colou?r|layout|dashboard)/i.test(text)) chosen.push(...withCompanions(DESIGN));
  return chosen.length ? `\n\nHow to do this well:\n\n${chosen.map((s) => s.body).join('\n\n')}` : '';
}
