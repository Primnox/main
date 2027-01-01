import { defineConfig, devices } from '@playwright/test';

const url = 'http://localhost:5480';
export default defineConfig({
  globalSetup: './rig/fresh.ts',
  testDir: '.', testMatch: process.env.SIDE ? 'side.look.spec.ts' : process.env.READ ? 'read.look.spec.ts' : process.env.CARDS ? 'cards.look.spec.ts' : process.env.POINT ? 'point.look.spec.ts' : process.env.FILES ? 'files.look.spec.ts' : process.env.PIN ? 'pin.look.spec.ts' : process.env.ART ? 'art.look.spec.ts' : process.env.DROP ? 'drop.look.spec.ts' : process.env.MONKEY ? 'monkey.spec.ts' : process.env.PROF ? 'prof.spec.ts' : process.env.FILM ? /film\.spec\.ts/ : process.env.STATES ? 'states.spec.ts' : 'look.spec.ts',
  outputDir: './out/evidence',
  timeout: 240_000,
  expect: { timeout: 10_000 },
  fullyParallel: true,
  workers: Number(process.env.WORKERS ?? 4),
  retries: 0,
  reporter: [['list'], ['json', { outputFile: process.env.RESULTS ?? 'out/look.json' }]],
  use: { baseURL: url, screenshot: 'only-on-failure', trace: 'retain-on-failure', actionTimeout: 10_000, viewport: { width: 1280, height: 800 }, ...(process.env.CHROMIUM && { launchOptions: { executablePath: process.env.CHROMIUM } }) },
  webServer: { command: 'npx tsx rig/server.ts', stdout: 'pipe', stderr: 'pipe', url, reuseExistingServer: true, timeout: 30_000 },
  projects: [
    { name: 'chromium', use: { browserName: (process.env.BROWSER_NAME ?? 'chromium') as 'chromium' } },
  ],
});
