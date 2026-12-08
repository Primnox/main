/* Which lines a new version added, removed or kept, for "Changes".
 *
 * A plain longest-common-subsequence over lines. Artifacts are small, but a
 * huge pair (over LIMIT cells) is compared by its common start and end only,
 * so the panel never stalls. */

export type DiffLine = { kind: 'same' | 'add' | 'del'; text: string };

const LIMIT = 4_000_000;

export function lineDiff(before: string, after: string): DiffLine[] {
  const a = before.split('\n');
  const b = after.split('\n');
  // Trim the shared start and end: most edits touch the middle.
  let start = 0;
  while (start < a.length && start < b.length && a[start] === b[start]) start++;
  let endA = a.length;
  let endB = b.length;
  while (endA > start && endB > start && a[endA - 1] === b[endB - 1]) {
    endA--;
    endB--;
  }
  const head: DiffLine[] = a.slice(0, start).map((text) => ({ kind: 'same', text }));
  const tail: DiffLine[] = a.slice(endA).map((text) => ({ kind: 'same', text }));
  const midA = a.slice(start, endA);
  const midB = b.slice(start, endB);

  let mid: DiffLine[];
  if ((midA.length + 1) * (midB.length + 1) > LIMIT) {
    mid = [...midA.map((text) => ({ kind: 'del' as const, text })), ...midB.map((text) => ({ kind: 'add' as const, text }))];
  } else {
    const n = midA.length;
    const m = midB.length;
    // lcs[i][j] = longest common run of midA[i..] and midB[j..]
    const lcs = Array.from({ length: n + 1 }, () => new Uint32Array(m + 1));
    for (let i = n - 1; i >= 0; i--)
      for (let j = m - 1; j >= 0; j--) lcs[i][j] = midA[i] === midB[j] ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1]);
    mid = [];
    let i = 0;
    let j = 0;
    while (i < n && j < m) {
      if (midA[i] === midB[j]) {
        mid.push({ kind: 'same', text: midA[i] });
        i++;
        j++;
      } else if (lcs[i + 1][j] >= lcs[i][j + 1]) mid.push({ kind: 'del', text: midA[i++] });
      else mid.push({ kind: 'add', text: midB[j++] });
    }
    while (i < n) mid.push({ kind: 'del', text: midA[i++] });
    while (j < m) mid.push({ kind: 'add', text: midB[j++] });
  }
  return [...head, ...mid, ...tail];
}

export function diffCounts(lines: DiffLine[]) {
  let added = 0;
  let removed = 0;
  for (const l of lines) {
    if (l.kind === 'add') added++;
    else if (l.kind === 'del') removed++;
  }
  return { added, removed };
}
