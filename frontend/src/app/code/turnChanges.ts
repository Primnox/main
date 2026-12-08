/* What one request changed, file by file, from its edit steps: the card at the
 * end of a turn ("2 files changed +4 −2"), like Codex's summary of a task.
 * Counts come from each step's summary ("+3 −1"); a write with no counts is
 * still listed. Denied and failed edits changed nothing, so they are left out. */

import type { Item } from './codeFold';

export type FileChange = { path: string; added: number; removed: number };

export function turnChanges(items: Item[]): { files: FileChange[]; added: number; removed: number } {
  const byPath = new Map<string, FileChange>();
  for (const it of items) {
    if (it.k !== 'tool' || (it.name !== 'code_edit' && it.name !== 'code_write') || it.status !== 'success') continue;
    if (it.summary === 'no changes') continue;
    const path = String(it.args?.path ?? it.path ?? '').replace(/\\/g, '/');
    if (!path) continue;
    const m = it.summary?.match(/\+(\d+)\s*[−-](\d+)/);
    const f = byPath.get(path) ?? { path, added: 0, removed: 0 };
    if (m) {
      f.added += Number(m[1]);
      f.removed += Number(m[2]);
    }
    byPath.set(path, f);
  }
  const files = [...byPath.values()];
  return {
    files,
    added: files.reduce((n, f) => n + f.added, 0),
    removed: files.reduce((n, f) => n + f.removed, 0),
  };
}
