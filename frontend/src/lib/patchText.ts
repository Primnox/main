/* Find-and-replace edits a model writes, so a small change to an artifact stays small.
 *
 * The desktop has had this as a tool (backend sandbox patching.py); on the web every change,
 * even one word, meant writing the whole page again: slow, costly, and parts nobody asked
 * about came back different. Same rule as there: exact first, then looser about spaces and
 * quotes, and an edit that fits two places is refused, never guessed. */

export type Edit = { old: string; new: string };

const plain = (s: string) => s.replace(/[“”]/g, '"').replace(/[‘’]/g, "'").replace(/ /g, ' ');
const LOOSE: ((line: string) => string)[] = [(l) => l.trim(), (l) => l.trim().replace(/\s+/g, ' '), (l) => plain(l).trim().replace(/\s+/g, ' ')];

/** Where `old` is in `text`, or why that can't be said. */
function spot(text: string, old: string): [number, number] | 'none' | 'many' {
  const at = text.indexOf(old);
  if (at >= 0) return text.indexOf(old, at + 1) >= 0 ? 'many' : [at, at + old.length];
  const want = old.replace(/^\s*\n|\n\s*$/g, '').split('\n');
  const lines = text.split('\n');
  const starts = [0];
  for (const l of lines) starts.push(starts[starts.length - 1]! + l.length + 1);
  for (const loose of LOOSE) {
    const w = want.map(loose);
    const found: number[] = [];
    for (let i = 0; i + w.length <= lines.length; i++) if (w.every((l, k) => loose(lines[i + k]!) === l)) found.push(i);
    if (found.length > 1) return 'many';
    if (found.length) return [starts[found[0]!]!, starts[found[0]! + w.length]! - 1];
  }
  return 'none';
}

/** The text with every edit made, or null when one of them doesn't fit (and then none is made). */
export function applyEdits(text: string, edits: Edit[]): string | null {
  let out = text.replace(/\r\n/g, '\n');
  for (const e of edits) {
    const [old, next] = [e.old, e.new].map((s) => s.replace(/\r\n/g, '\n')) as [string, string];
    if (old === next) continue;
    if (!old.trim()) return null;
    const at = spot(out, old);
    if (typeof at === 'string') return null;
    out = out.slice(0, at[0]) + next + out.slice(at[1]);
  }
  return out;
}

const EDIT = /<edit>\s*<old>\n?([\s\S]*?)\n?<\/old>\s*<new>\n?([\s\S]*?)\n?<\/new>\s*<\/edit>/gi;

/** The edits in an artifact block, or null when it is a whole artifact. Only a block that is
 *  nothing but edits counts: a page about editing may have these words in it. */
export function editsIn(content: string): Edit[] | null {
  if (!/^\s*<edit>/i.test(content)) return null;
  const edits = [...content.matchAll(EDIT)].map((m) => ({ old: m[1]!, new: m[2]! }));
  return edits.length && !content.replace(EDIT, '').trim() ? edits : [];
}
