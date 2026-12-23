import { defineConfig, devices } from '@playwright/test';

const url = 'http://localhost:5480';
export default defineConfig({
  globalSetup: './rig/fresh.ts',
  testDir: './tests',
  outputDir: './out/evidence',
  timeout: 60_000,
  expect: { timeout: 10_000 },
  fullyParallel: true,
  workers: Number(process.env.WORKERS ?? 4),
  retries: 0,
  reporter: [['list'], ['json', { outputFile: process.env.RESULTS ?? 'out/results.json' }]],
  use: { baseURL: url, screenshot: 'only-on-failure', trace: 'retain-on-failure', actionTimeout: 10_000, viewport: { width: 1280, height: 800 }, ...(process.env.CHROMIUM && { launchOptions: { executablePath: process.env.CHROMIUM } }) },
  webServer: { command: 'npx tsx rig/server.ts', stdout: 'pipe', stderr: 'pipe', url, reuseExistingServer: true, timeout: 30_000 },
  projects: [
    { name: 'chromium', use: { browserName: 'chromium' } },
    { name: 'firefox', use: { browserName: 'firefox' }, grep: /@core/ },
    { name: 'webkit', use: { browserName: 'webkit' }, grep: /@core/ },
    { name: 'phone', use: { ...devices['Pixel 7'] }, grep: /@phone/ },
  ],
});
