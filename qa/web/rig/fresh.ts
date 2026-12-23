/* These tests run on a built copy of the app (.app). Built before the last change, they tested yesterday's app and
 * passed: 234 of them, for a change none of them had seen (2026-12-23). So a stale copy is built again first. */
import { spawnSync } from 'node:child_process';
import { readdirSync, statSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const at = (p: string) => fileURLToPath(new URL(p, import.meta.url));
const when = (p: string) => statSync(p, { throwIfNoEntry: false })?.mtimeMs ?? 0;
const newest = (dir: string): number =>
  Math.max(0, ...readdirSync(dir, { withFileTypes: true, recursive: true }).filter((f) => f.isFile()).map((f) => when(`${f.parentPath}/${f.name}`)));

export default function fresh() {
  const changed = Math.max(...['../../../frontend/src', '../../../frontend/public', '../../../packages/ui/src', '../../../web/client/src'].map((d) => newest(at(d))), when(at('../../../frontend/index.html')), when(at('../../../frontend/vite.config.ts')));
  if (when(at('../.app/index.html')) > changed) return;
  console.log('The app changed since it was built for these tests: building it again.');
  const r = spawnSync(process.execPath, [at('../build-app.mjs')], { stdio: ['ignore', 'ignore', 'inherit'] });
  if (r.status !== 0) throw new Error('The app could not be built. Run `npm run build:app` to see why.');
}
