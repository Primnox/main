/* The guides are files wrapped at a column by hand. A reply's own line breaks are kept when it
 * is drawn, so a guide's were too, and its sentences stopped half way across the page. */
const OWN_LINE = /^\s*(?:[-*+]\s|\d+[.)]\s|#{1,6}\s|>|\||```|~~~|(?:[-*_]\s*){3,}$)/;

/** Markdown with the breaks inside a paragraph or list item made into spaces. */
export function joinSoftBreaks(md: string): string {
  const out: string[] = [];
  let fenced = false;
  let open = false; // the last line can be carried on
  for (const line of md.split(/\r?\n/)) {
    const fence = /^\s*(```|~~~)/.test(line);
    if (fence) fenced = !fenced;
    if (open && !fenced && !fence && line.trim() && !OWN_LINE.test(line)) {
      out[out.length - 1] = `${out[out.length - 1].trimEnd()} ${line.trim()}`;
    } else {
      out.push(line);
    }
    // Two spaces at the end are a break someone meant.
    open = !fenced && !fence && !!line.trim() && !/^\s*(#{1,6}\s|\|)/.test(line) && !/ {2}$/.test(line);
  }
  return out.join('\n');
}
