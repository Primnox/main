import { defineConfig, devices } from '@playwright/test';

/* The E2E smoke test CI runs after the production build (`npm run test:e2e`).
 * It drives the BUILT app, served by `vite preview`, with no backend running:
 * the state a user sees for the first seconds of every launch, and the one that
 * once hid a request storm against the backend and a call to Google Fonts. */
export default defineConfig({
  testDir: './e2e',
  timeout: 30_000,
  retries: 0,
  reporter: 'list',
  use: {
    baseURL: 'http://127.0.0.1:4173',
    trace: 'off',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: {
    command: 'npx vite preview --host 127.0.0.1 --port 4173 --strictPort',
    url: 'http://127.0.0.1:4173',
    reuseExistingServer: !process.env.CI,
    timeout: 60_000,
  },
});
