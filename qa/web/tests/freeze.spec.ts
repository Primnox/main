import { bot, expect, sev, test } from '../rig/fixtures';
// Real browsers give a sandboxed frame a process of its own; Playwright's Chromium doesn't unless told to, and freezes
// (checked: without these the test fails). It used to run in Edge, which not every computer has.
test.use({ launchOptions: { executablePath: process.env.CHROMIUM || undefined, args: ['--site-per-process', '--enable-features=IsolateSandboxedIframes'] } });
test('ART-003 an artifact that loops forever does not freeze the rest of Primnox', sev('S2'), async ({ app }) => {
  await app.send(`freeze ${bot('<artifact title="Loop" kind="html">\n<!doctype html><body>hi<script>for(;;){}</script></body>\n</artifact>')}`);
  await app.page.waitForTimeout(3000);
  expect(await Promise.race([app.page.evaluate(() => 1), new Promise((r) => setTimeout(() => r('frozen'), 8000))])).toBe(1);
});

const indented = (n: number) => Array.from({ length: n }, (_, i) => `${' '.repeat(i * 2)}- level ${i}`).join('\n');
const CIRCLES: Record<string, string> = {
  quotes: '>'.repeat(3000), 'spaced quotes': '> '.repeat(2500), lists: '1. '.repeat(2000), bold: '<b>'.repeat(3000),
  'just under the limits': `${'> '.repeat(59)}q\n\n${'<b>'.repeat(149)}t`, 'indented lists': indented(150),
  emphasis: '**a *b '.repeat(1200), links: '[a]('.repeat(1500), brackets: '['.repeat(5000), 'one word': 'a'.repeat(60_000), 'maths': '$a$ '.repeat(1000),
};
for (const [name, reply] of Object.entries(CIRCLES)) {
  // Found 2026-12-23: 2,000 ">" in a row took the whole window away, again at every opening of the chat.
  test(`ART-008 a reply that goes round in circles leaves the app standing: ${name}`, sev('S1'), async ({ app }) => {
    await app.send(`circles ${bot(reply)}`);
    await app.settled(60_000);
    await expect(app.page.getByText('Primnox ran into a problem')).toHaveCount(0);
    await expect(app.page.getByText('This page ran into a problem')).toHaveCount(0);
    await app.page.reload();
    await expect(app.page.getByRole('textbox').first()).toBeVisible({ timeout: 20_000 });
  });
}
