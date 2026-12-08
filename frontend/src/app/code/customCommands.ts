/* A project's own slash commands (.claude/commands, skills), filled in as
 * Claude Code fills them: $ARGUMENTS is everything after the name;
 * $ARGUMENTS[N] and $N are the Nth argument from 0 (quotes keep spaces). A
 * command that names no argument gets them appended, so nothing typed is lost. */

export type ProjectCommand = {
  name: string;
  description: string;
  argument_hint: string | null;
  body: string;
  source: string;
  kind: 'command' | 'skill';
};

export function splitArgs(text: string): string[] {
  const out: string[] = [];
  const re = /"([^"]*)"|'([^']*)'|(\S+)/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(text))) out.push(m[1] ?? m[2] ?? m[3]);
  return out;
}

export function expandCommand(body: string, args: string): string {
  const list = splitArgs(args);
  let used = false;
  const out = body
    .replace(/\$ARGUMENTS\[(\d+)\]/g, (_, n) => {
      used = true;
      return list[Number(n)] ?? '';
    })
    .replace(/\$ARGUMENTS\b/g, () => {
      used = true;
      return args.trim();
    })
    .replace(/\$(\d+)\b/g, (_, n) => {
      used = true;
      return list[Number(n)] ?? '';
    });
  return !used && args.trim() ? `${out}\n\nARGUMENTS: ${args.trim()}` : out;
}
