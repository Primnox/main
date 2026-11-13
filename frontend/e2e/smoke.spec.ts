import { expect, test } from '@playwright/test';

/* The built app with no backend behind it. Nothing listens on 4109 here, so
 * every backend request fails, which is exactly what a cold start looks like
 * before the bundled backend is up. */
const BACKEND = /^https?:\/\/(127\.0\.0\.1|localhost):4109\//;
const WATCH_MS = 6_000;
/* The account gate backs off from 250 ms to 4 s: about six asks in six
   seconds. A loop that re-requests on every render makes hundreds. */
const MAX_BACKEND_REQUESTS = 25;

test('starts cleanly with no backend: a spinner, a few retries, nothing external', async ({ page }) => {
  const backend: string[] = [];
  const external: string[] = [];
  const errors: string[] = [];
  page.on('request', (r) => {
    const url = r.url();
    if (BACKEND.test(url)) backend.push(url);
    else if (!url.startsWith('http://127.0.0.1:4173') && !url.startsWith('data:') && !url.startsWith('blob:')) {
      external.push(url);
    }
  });
  page.on('pageerror', (e) => errors.push(String(e)));

  await page.goto('/');
  await expect(page.getByText('Starting Primnox…')).toBeVisible({ timeout: 15_000 });
  await page.waitForTimeout(WATCH_MS);

  expect(errors, 'uncaught errors in the page').toEqual([]);
  expect(external, 'requests to anything but the app and its backend').toEqual([]);
  expect(backend.length, `backend requests in ${WATCH_MS} ms: ${backend.length}`).toBeGreaterThan(0);
  expect(backend.length).toBeLessThanOrEqual(MAX_BACKEND_REQUESTS);
  // The sign-in screen is for "signed out", never for "not started yet".
  await expect(page.getByText(/sign in/i)).toHaveCount(0);
});
