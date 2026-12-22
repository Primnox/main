import { bot, expect, sev, test } from '../rig/fixtures';
// Real browsers give a sandboxed frame a process of its own; Playwright's Chromium doesn't unless told to, and freezes
// (checked: without these the test fails). It used to run in Edge, which not every computer has.
test.use({ launchOptions: { executablePath: process.env.CHROMIUM || undefined, args: ['--site-per-process', '--enable-features=IsolateSandboxedIframes'] } });
test('ART-003 an artifact that loops forever does not freeze the rest of Primnox', sev('S2'), async ({ app }) => {
  await app.send(`freeze ${bot('<artifact title="Loop" kind="html">\n<!doctype html><body>hi<script>for(;;){}</script></body>\n</artifact>')}`);
  await app.page.waitForTimeout(3000);
  expect(await Promise.race([app.page.evaluate(() => 1), new Promise((r) => setTimeout(() => r('frozen'), 8000))])).toBe(1);
});
