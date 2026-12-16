/* Builds the real web app (frontend/, --mode web) pointed at the local rig. */
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
const here = path.dirname(fileURLToPath(import.meta.url));
const rig = process.env.RIG_URL ?? 'http://localhost:5480';
const r = spawnSync('npx', ['vite', 'build', '--mode', 'web', '--outDir', path.join(here, '.app'), '--emptyOutDir'], {
  cwd: path.join(here, '../../frontend'),
  shell: true,
  stdio: 'inherit',
  env: { ...process.env, VITE_SUPABASE_URL: `${rig}/sb`, VITE_SUPABASE_ANON_KEY: 'rig-anon', VITE_RENDER_API_BASE: `${rig}/api` },
});
process.exit(r.status ?? 1);
