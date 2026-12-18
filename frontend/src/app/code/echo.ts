/* A model reading its own tool results sometimes writes them back as its
 * reply: "User: Tool code_write completed successfully. / Summary: Created
 * src/components/TrackList.tsx (200 lines) / If the task needs another step,
 * send the next" stood in a FREQUENCY session as if Primnox had said it to
 * you. Those are the words Primnox wraps a tool result in (tools/runtime.py,
 * _tool_message); they are never an answer, so they are not shown. */

const TOOL_LINE = /^\s*(?:user:\s*)?tool [\w.-]+ (?:completed successfully|failed|returned the content you asked to read)\b.*$/i;
const FOLLOW = [
  /^\s*if the task needs another step, send the next\b.*$/i,
  /^\s*to retry, send another <tool\b.*$/i,
  /^\s*do not write a result you were not given\b.*$/i,
  /^\s*full output stored as asset\b.*$/i,
];

export function stripToolEcho(text: string): string {
  if (!/tool [\w.-]+ (?:completed successfully|failed|returned)|send the next|send another <tool/i.test(text)) return text;
  const out: string[] = [];
  let afterTool = false;
  for (const line of text.split('\n')) {
    if (TOOL_LINE.test(line)) {
      afterTool = true;
      continue;
    }
    if (afterTool && /^\s*summary:/i.test(line)) continue;
    if (FOLLOW.some((re) => re.test(line))) continue;
    afterTool = false;
    out.push(line);
  }
  return out.join('\n').replace(/\n{3,}/g, '\n\n').trim();
}
