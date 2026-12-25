import { defineConfig } from '@playwright/test';
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';

/* The desktop app: the same interface over the real Python service, with the echo model and
   a data folder made for this run, so nobody's chats are touched.
     PY=<python with the backend's packages> npx playwright test -c desk.config.ts      */
const home = (process.env.DESK_HOME ??= mkdtempSync(path.join(tmpdir(), 'primnox-desk-')));
/* The app may be open on 5273 already: DESK_PORT puts this beside it. */
const port = process.env.DESK_PORT ?? '5273';
const root = path.resolve(import.meta.dirname, '../..');
const off = { PRIMNOX2_MEMORY_PROBE: '0', PRIMNOX2_MEMORY_EMBEDDINGS: '0', PRIMNOX2_MEMORY_EMBEDDINGS_SUPERSEDE: '0', PRIMNOX2_MEMORY_SEARCH_ENCODER: '0', PRIMNOX2_MEMORY_AGENT: '0', PRIMNOX2_DRIFT_CHAT_CHECKS: '0', PRIMNOX2_CHAT_SMART_TITLES: '0', PRIMNOX2_TOOL_RETRIEVAL_WARM: '0', OLLAMA_HOST: 'http://0.0.0.0:9', OMNIROUTE_HOST: 'http://0.0.0.0:9' };

export default defineConfig({
  testDir: '.',
  testMatch: process.env.VIEW ? 'view.look.spec.ts' : 'desk.spec.ts',
  outputDir: './out/evidence-desk',
  timeout: 180_000,
  expect: { timeout: 10_000 },
  workers: 1,
  reporter: 'list',
  use: { baseURL: `http://localhost:${port}`, screenshot: 'only-on-failure', trace: 'retain-on-failure', actionTimeout: 10_000, viewport: { width: 1280, height: 800 }, ...(process.env.CHROMIUM && { launchOptions: { executablePath: process.env.CHROMIUM, args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] } }) },
  webServer: [
    {
      command: `"${process.env.PY ?? 'python'}" -m uvicorn primnox2.app:app --host 127.0.0.1 --port 4199 --log-level warning`,
      cwd: path.join(root, 'backend'),
      url: 'http://127.0.0.1:4199/health',
      timeout: 90_000,
      env: { ...(process.env as Record<string, string>), ...off, PRIMNOX_PROVIDER: 'echo', PRIMNOX2_HOME: home, HOME: home, USERPROFILE: home, APPDATA: path.join(home, 'appdata'), LOCALAPPDATA: path.join(home, 'localappdata') },
    },
    {
      command: `npx vite --port ${port} --strictPort`,
      cwd: path.join(root, 'frontend'),
      url: `http://localhost:${port}`,
      timeout: 60_000,
      env: { ...(process.env as Record<string, string>), VITE_PRIMNOX_API: 'http://127.0.0.1:4199' },
    },
  ],
});
