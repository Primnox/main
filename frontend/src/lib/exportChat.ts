/* A chat as one Markdown file, to keep or share. What was said, not the
 * machinery: tool calls and thinking stay out. */

type ExportTurn = { userText: string; assistantText: string };

export function chatAsMarkdown(title: string, turns: ReadonlyArray<ExportTurn>): string {
  const parts = [`# ${title.trim() || 'Chat'}`];
  for (const t of turns) {
    if (t.userText.trim()) parts.push(`## You\n\n${t.userText.trim()}`);
    if (t.assistantText.trim()) parts.push(`## Primnox\n\n${t.assistantText.trim()}`);
  }
  return `${parts.join('\n\n')}\n`;
}
