/* What one request changed, file by file, from its edit steps: the card at the
 * end of a turn ("2 files changed +4 −2"), like Codex's summary of a task.
 * Counts come from each step's summary ("+3 −1"); a write with no counts is
 * still listed. Denied and failed edits changed nothing, so they are left out. */

import type { Item } from './codeFold';

export type FileChange = { path: string; added: number; removed: number; made?: boolean };

/** "3 lines added, 1 removed": what "+3 −1" says to who knows it. */
export function changeSaid(f: FileChange): string {
  if (f.made) return 'New';
  const lines = (n: number) => `${n} line${n === 1 ? '' : 's'}`;
  if (f.added && f.removed) return `${lines(f.added)} added, ${f.removed} removed`;
  return f.added ? `${lines(f.added)} added` : f.removed ? `${lines(f.removed)} removed` : 'Changed';
}

/** Lines a diff adds and removes. A write's summary ("Wrote 24 lines") has no
 *  "+3 −1", so a new file counted +0 −0 on its row and in the card. */
export function diffCounts(diff: string | undefined | null): { added: number; removed: number } | null {
  if (!diff) return null;
  let added = 0;
  let removed = 0;
  for (const l of diff.split('\n')) {
    if (l.startsWith('+++') || l.startsWith('---')) continue;
    if (l[0] === '+') added++;
    else if (l[0] === '-') removed++;
  }
  return added || removed ? { added, removed } : null;
}

export function turnChanges(items: Item[]): { files: FileChange[]; added: number; removed: number } {
  const byPath = new Map<string, FileChange>();
  for (const it of items) {
    if (it.k !== 'tool' || (it.name !== 'code_edit' && it.name !== 'code_write') || it.status !== 'success') continue;
    if (it.summary === 'no changes') continue;
    const path = String(it.args?.path ?? it.path ?? '').replace(/\\/g, '/');
    if (!path) continue;
    const m = it.summary?.match(/\+(\d+)\s*[−-](\d+)/);
    const d = m ? { added: Number(m[1]), removed: Number(m[2]) } : diffCounts(it.diff);
    const f = byPath.get(path) ?? { path, added: 0, removed: 0 };
    if (d) {
      f.added += d.added;
      f.removed += d.removed;
    }
    if (/^Created\b/.test(it.summary ?? '')) f.made = true;
    byPath.set(path, f);
  }
  // The biggest change first: it is the one to look at.
  const files = [...byPath.values()].sort((a, b) => b.added + b.removed - (a.added + a.removed));
  return {
    files,
    added: files.reduce((n, f) => n + f.added, 0),
    removed: files.reduce((n, f) => n + f.removed, 0),
  };
}

/** The web page among these files that somebody would want to see: the front page, else the one nearest the top.
 *  Templates are not pages: what fills them in is not running. */
export function pageOf(files: FileChange[]): string | null {
  const pages = files.map((f) => f.path).filter((p) => /\.html?$/i.test(p) && !/(^|\/)(templates?|node_modules|tests?|\.[^/]+)\//i.test(p));
  const rank = (p: string) => p.split('/').length * 2 + (/(^|\/)index\.html?$/i.test(p) ? 0 : 1);
  return pages.sort((a, b) => rank(a) - rank(b) || a.localeCompare(b))[0] ?? null;
}

/** Part of a page, so a change to it is a change to how the page looks. */
export const partOfAPage = (path: string): boolean => /\.(html?|css|m?js|json|svg|png|jpe?g|gif|webp|avif|woff2?)$/i.test(path);
