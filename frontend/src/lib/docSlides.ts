/* A document as slides, and a few facts about it. */

const FENCE = /^\s*(```|~~~)/;

/** Where a document turns to a new slide: at its rules (---) if it has any between words,
 *  otherwise at each # and ## heading. Never inside a code block. */
export function slidesOf(markdown: string): string[] {
  const lines = markdown.replace(/\r\n/g, '\n').split('\n');
  const split = (starts: (line: string, before: string) => 'drop' | 'keep' | null) => {
    const out: string[][] = [[]];
    let fenced = false;
    lines.forEach((line, i) => {
      if (FENCE.test(line)) fenced = !fenced;
      const how = fenced ? null : starts(line, lines[i - 1] ?? '');
      if (how) out.push([]);
      if (how !== 'drop') out[out.length - 1].push(line);
    });
    return out.map((s) => s.join('\n').trim()).filter(Boolean);
  };
  // A --- straight under words makes them a heading; it is a rule only after a blank line.
  const ruled = split((line, before) => (/^\s{0,3}(-{3,}|\*{3,}|_{3,})\s*$/.test(line) && !before.trim() ? 'drop' : null));
  if (ruled.length > 1) return ruled;
  return split((line) => (/^#{1,2}\s/.test(line) ? 'keep' : null));
}

/** Words, leaving out code blocks and the marks of Markdown. */
export function wordCount(markdown: string): number {
  return (markdown.replace(/(```|~~~)[\s\S]*?\1/g, ' ').match(/[\p{L}\p{N}][\p{L}\p{N}'’-]*/gu) ?? []).length;
}

/** "3 min read", at 220 words a minute. */
export const readingTime = (words: number) => `${Math.max(1, Math.round(words / 220))} min read`;
