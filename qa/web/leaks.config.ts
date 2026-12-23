import { defineConfig } from '@playwright/test';

/* What a page a model wrote can send out, and that such pages still work: no server, no app, only the frame.
 * motion-kit.spec.ts: the motion kit draws whatever a model gives it.
 * `npx playwright test -c leaks.config.ts` */
export default defineConfig({
  globalSetup: './rig/fresh.ts',
  testDir: '.',
  testMatch: ['leaks.spec.ts', 'motion-kit.spec.ts'],
  outputDir: './out/leaks',
  timeout: 180_000,
  // One listener hears everything, so the tests take turns.
  workers: 1,
  reporter: [['list']],
  use: { browserName: 'chromium', launchOptions: { args: ['--host-resolver-rules=MAP * 127.0.0.1'], ...(process.env.CHROMIUM && { executablePath: process.env.CHROMIUM }) } },
});
