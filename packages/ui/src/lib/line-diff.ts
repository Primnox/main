/* A line diff for comparing two versions of a document.
 *
 * The backend's workspace diff reports which files changed between versions,
 * not what changed inside them — right for a multi-file workspace, too coarse
 * for "what did this revision do to my essay". Documents are small, so a plain
 * longest-common-subsequence table is fine and keeps an insertion reported as
 * an insertion instead of as every following line being rewritten.
 */

export type DiffRow = {
  type: 'same' | 'added' | 'removed';
  text: string;
  oldLine: number | null;
  newLine: number | null;
};

/* Past this many cells the quadratic table stops being cheap; fall back to
   showing the whole old text removed and the new text added. */
const MAX_CELLS = 4_000_000;

const split = (text: string) => (text === '' ? [] : text.replace(/\r\n/g, '\n').split('\n'));

export function diffLines(before: string, after: string): DiffRow[] {
  const a = split(before);
  const b = split(after);

  if (a.length * b.length > MAX_CELLS) {
    return [
      ...a.map((text, i) => ({ type: 'removed' as const, text, oldLine: i + 1, newLine: null })),
      ...b.map((text, i) => ({ type: 'added' as const, text, oldLine: null, newLine: i + 1 })),
    ];
  }

  // lcs[i][j] = length of the LCS of a[i..] and b[j..]
  const lcs: number[][] = Array.from({ length: a.length + 1 }, () => new Array<number>(b.length + 1).fill(0));
  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      lcs[i][j] = a[i] === b[j] ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1]);
    }
  }

  const rows: DiffRow[] = [];
  let i = 0;
  let j = 0;
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) {
      rows.push({ type: 'same', text: a[i], oldLine: i + 1, newLine: j + 1 });
      i++;
      j++;
    } else if (lcs[i + 1][j] >= lcs[i][j + 1]) {
      rows.push({ type: 'removed', text: a[i], oldLine: i + 1, newLine: null });
      i++;
    } else {
      rows.push({ type: 'added', text: b[j], oldLine: null, newLine: j + 1 });
      j++;
    }
  }
  while (i < a.length) {
    rows.push({ type: 'removed', text: a[i], oldLine: i + 1, newLine: null });
    i++;
  }
  while (j < b.length) {
    rows.push({ type: 'added', text: b[j], oldLine: null, newLine: j + 1 });
    j++;
  }
  return rows;
}

export function diffStats(rows: DiffRow[]): { added: number; removed: number } {
  let added = 0;
  let removed = 0;
  for (const r of rows) {
    if (r.type === 'added') added++;
    else if (r.type === 'removed') removed++;
  }
  return { added, removed };
}
