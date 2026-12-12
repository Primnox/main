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

/* Every chat in one Markdown file: each chat under its own title, newest
 * first, separated by a rule. Chats whose history cannot be read are listed at
 * the end instead of silently left out. */
export type ExportedChat = { title: string; turns: ReadonlyArray<ExportTurn> };

export function allChatsAsMarkdown(chats: ReadonlyArray<ExportedChat>, skipped: ReadonlyArray<string> = []): string {
  const body = chats.map((c) => chatAsMarkdown(c.title, c.turns).trimEnd()).join('\n\n---\n\n');
  const tail = skipped.length ? `\n\n---\n\nNot exported (could not be read): ${skipped.join(', ')}\n` : '\n';
  return `${body}${tail}`;
}
