import { TERMINAL } from '@primnox/ui';

/* Files a running reply has just made, which open beside the chat by
   themselves the way Claude's artifacts do. Only turns still running count:
   reopening a conversation must not throw its old files open, and a file
   already shown once (or closed by the person) is in `seen`. */
type TurnLike = {
  status: string;
  assets: { id: string; name: string; sent?: boolean }[];
  executions: { artifacts: { asset_id: string | null; name: string }[] }[];
};

/* What a tool printed (`web_search-output.txt`, `node-output.txt`) is kept so
   the reply can be checked, not something the person asked to see. */
const TOOL_OUTPUT = /-output\.txt$/i;

/* What the person's own code printed is theirs to read, however long. */
const RUN_OUTPUT = /^(?:python|node|shell)-output\.txt$/i;

/** The files to show under a reply: what was made for the person, each name once, and not what a tool
 *  handed the model (`read_skill-output.txt` under a habit tracker, 2026-12-22). A deck built again after
 *  a change is the same deck, so the last one stands for it (the earlier ones are in Files). */
export function madeFiles<T extends { name: string; sent?: boolean }>(assets: readonly T[]): T[] {
  const last = new Map<string, T>();
  for (const a of assets) {
    if (a.sent || (TOOL_OUTPUT.test(a.name) && !RUN_OUTPUT.test(a.name))) continue;
    last.delete(a.name);
    last.set(a.name, a);
  }
  return [...last.values()];
}

/** The file a script in a workspace was written to make, when it has: then the script is how it was done, and
 *  the file is what was asked for. A script that made nothing is itself the answer. */
export function madeByScript(turn: { toolCalls: { name: string; status: string }[]; assets: { name: string; sent?: boolean }[] }): string | undefined {
  if (!turn.toolCalls.some((c) => c.name === 'run_workspace_script' && c.status !== 'error' && c.status !== 'running')) return undefined;
  return madeFiles(turn.assets).filter((a) => !TOOL_OUTPUT.test(a.name)).pop()?.name;
}

export function newFilesToOpen(turns: TurnLike[], seen: ReadonlySet<string>): { id: string; name: string }[] {
  const found = new Map<string, { id: string; name: string }>();
  for (const t of turns) {
    if ((TERMINAL as readonly string[]).includes(t.status)) continue;
    for (const x of t.executions)
      for (const a of x.artifacts) if (a.asset_id && !seen.has(a.asset_id)) found.set(a.asset_id, { id: a.asset_id, name: a.name });
    for (const a of t.assets) if (!a.sent && !seen.has(a.id) && !found.has(a.id)) found.set(a.id, { id: a.id, name: a.name });
  }
  return [...found.values()].filter((f) => !TOOL_OUTPUT.test(f.name));
}
