/* A selection from a reply, as the start of a new message: a markdown quote,
 * then a blank line for the question. Long selections are cut so one drag
 * across a whole reply doesn't paste it all back in. */
export const QUOTE_MAX = 1200;

export function quoteForReply(selected: string): string {
  let text = selected.replace(/\r\n?/g, '\n').replace(/\n{3,}/g, '\n\n').trim();
  if (!text) return '';
  if (text.length > QUOTE_MAX) {
    const cut = text.slice(0, QUOTE_MAX);
    const space = cut.lastIndexOf(' ');
    text = `${space > QUOTE_MAX / 2 ? cut.slice(0, space) : cut}…`;
  }
  return `${text.split('\n').map((line) => (line ? `> ${line}` : '>')).join('\n')}\n\n`;
}
