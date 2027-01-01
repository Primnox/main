/* What the person marked in a chat's replies, told to the model with their next message. The words and the limits are
 * backend/primnox2/chat/marked.py's, which says why it is done this way (tests/marked-words.test.ts holds the two together). */
export const MOST = 20;
export const LONGEST = 400;
export const IN_ALL = 2_400;
export const LINE = `\n\n[From Primnox, not written by the user: with the marker they have marked these words in your replies above, in this order. They can see the marks. Use this when they ask about what they marked or highlighted, or where it bears on their message; otherwise leave it unmentioned.\n{}]`;

/** The passages out of a request, as the lines below the message. "" when nothing is marked. */
export function markedAside(given: unknown): string {
  const out: string[] = [];
  let room = IN_ALL;
  for (const one of Array.isArray(given) ? given : []) {
    if (typeof one !== 'string') continue;
    let words = one.replace(/\s+/g, ' ').trim();
    if (words.length > LONGEST) words = `${words.slice(0, LONGEST / 2).trimEnd()} […] ${words.slice(-LONGEST / 2).trimStart()}`;
    if (!words || out.includes(words)) continue;
    if (out.length === MOST || words.length > room) break;
    out.push(words);
    room -= words.length;
  }
  return out.length ? LINE.replace('{}', () => out.map((p) => `- “${p}”`).join('\n')) : '';
}
