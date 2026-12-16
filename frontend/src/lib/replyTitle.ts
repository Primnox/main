/** What to call a reply kept in the Library: its own first heading, else the question. */
export function replyTitle(reply: string, question: string): string {
  const heading = /^#{1,3}\s+(.+?)\s*#*$/m.exec(reply.replace(/```[\s\S]*?(```|$)/g, ''))?.[1];
  const words = (heading ?? question).replace(/[*_`~[\]]/g, '').replace(/\s+/g, ' ').trim();
  return words.length > 80 ? `${words.slice(0, 79).trimEnd()}…` : words || 'Saved reply';
}
