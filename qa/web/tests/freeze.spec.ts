import { bot, expect, sev, test } from '../rig/fixtures';
// Playwright's own Chromium runs sandboxed frames in the page's process, so it freezes where real browsers don't.
test.use({ channel: 'msedge' });
test('ART-003 an artifact that loops forever does not freeze the rest of Primnox (real Edge)', sev('S2'), async ({ app }) => {
  await app.send(`freeze ${bot('<artifact title="Loop" kind="html">\n<!doctype html><body>hi<script>for(;;){}</script></body>\n</artifact>')}`);
  await app.page.waitForTimeout(3000);
  expect(await Promise.race([app.page.evaluate(() => 1), new Promise((r) => setTimeout(() => r('frozen'), 8000))])).toBe(1);
});
