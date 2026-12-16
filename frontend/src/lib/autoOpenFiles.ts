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
