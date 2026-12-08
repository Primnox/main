/* A request that a slash command wrote, shown the way it was asked:
 * "/review · commit 2df0b70" rather than the paragraph it sent, as Claude Code
 * shows "/review" in its transcript. The full text stays one click away. */

import { COMMANDS } from './CodeComposer';

export type CommandLabel = { name: string; detail: string };

export function commandLabel(text: string): CommandLabel | null {
  const t = text.trim();
  // /review's targets (code/reviewPrompt.ts).
  let m = /^Review commit ([0-9a-f]{4,40})/.exec(t);
  if (m) return { name: 'review', detail: `commit ${m[1].slice(0, 7)}` };
  m = /^Review the changes this branch makes against (\S+?)[,:]/.exec(t);
  if (m) return { name: 'review', detail: `against ${m[1]}` };
  if (/^Review the uncommitted changes in this repository: staged/.test(t)) return { name: 'review', detail: 'uncommitted changes' };
  m = /^Review this project's code with these instructions: ([\s\S]*?)\n\nLook for bugs/.exec(t);
  if (m) return { name: 'review', detail: m[1].trim() };
  for (const c of COMMANDS) {
    if (c.prompt && t.startsWith(c.prompt)) return { name: c.name, detail: t.slice(c.prompt.length).trim() };
  }
  return null;
}
