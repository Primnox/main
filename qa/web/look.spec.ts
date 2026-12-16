/* Pictures of every main screen: npx playwright test -c look.config.ts
   OUT=before puts them in out/before instead, to compare. */
import { App, Person, bot, test, wire } from './rig/fixtures';

const MD = `Plants turn light into sugar in two stages.

## The two stages

1. **Light reactions** split water and store energy as ATP.
2. **The Calvin cycle** uses that energy to build glucose.

| Stage | Where | Makes |
|---|---|---|
| Light reactions | Thylakoid | ATP, NADPH, O₂ |
| Calvin cycle | Stroma | Glucose |

The overall reaction is $6CO_2 + 6H_2O \\rightarrow C_6H_{12}O_6 + 6O_2$.

\`\`\`python
def sugar(light, water, co2):
    atp = light * water  # stage one
    return atp * co2     # stage two
\`\`\`

> Both stages happen in the chloroplast, at the same time.

Want me to make a quiz on this?`;
const HABIT =
  'Here it is.\n\n```html\n<!doctype html><html><head><title>Habit tracker</title><style>body{font:16px system-ui;margin:0;padding:32px;background:#f6f5ff;color:#222}h1{margin:0 0 16px}.r{display:flex;gap:8px;margin:10px 0;align-items:center}.r b{width:110px}.d{width:26px;height:26px;border-radius:8px;background:#ddd9f7}.on{background:#6b70c9}</style></head><body><h1>Habit tracker</h1>' +
  ['Reading', 'Gym', 'Water'].map((h, i) => `<div class=r><b>${h}</b>${[0, 1, 2, 3, 4, 5, 6].map((d) => `<span class="d ${(d + i) % 3 ? 'on' : ''}"></span>`).join('')}</div>`).join('') +
  '</body></html>\n```\n\nTap a square to mark a day.';
const script = {
  'How does photosynthesis work?': bot(MD),
  'And what happens at night?': '[[slow:60,40]]',
  'Make me a habit tracker': bot(HABIT),
  'Plan a weekend in Goa': bot('Two days, one beach each. Want it hour by hour?'),
  'Why is my Python loop so slow?': bot('It copies the list on every pass. Build it once, outside the loop.'),
};
const out = `out/${process.env.OUT ?? 'look'}`;

for (const [name, w, h] of [['desk', 1280, 800], ['phone', 390, 844]] as const)
  for (const light of [false, true])
    test(`${name}-${light ? 'light' : 'dark'}`, async ({ browser }) => {
      test.setTimeout(120_000);
      const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, baseURL: 'http://localhost:5480' });
      await wire(ctx);
      const who = new Person(`maya${light ? 'l' : 'd'}${name[0]}${Math.random().toString(36).slice(2, 5)}@rig.test`);
      await who.set({ script });
      const p = await ctx.newPage();
      const app = new App(p, who);
      await app.signIn();
      if (light) {
        await app.settings('Appearance');
        await p.getByText('Light', { exact: true }).first().click();
        await p.waitForTimeout(600);
      }
      for (const q of ['Plan a weekend in Goa', 'Why is my Python loop so slow?']) {
        await app.newChat();
        await app.ask(q);
      }
      await app.newChat();
      await p.setViewportSize({ width: w, height: h });
      await p.waitForTimeout(800);
      const snap = async (n: string) => {
        await p.mouse.move(w - 3, h - 3);
        await p.waitForTimeout(350);
        await p.screenshot({ path: `${out}/${name}-${light ? 'light' : 'dark'}-${n}.png` });
      };
      await snap('1home');
      await app.send('How does photosynthesis work?');
      await app.settled();
      await p.waitForTimeout(900);
      await snap('2chat');
      await app.send('And what happens at night?');
      await p.waitForTimeout(1600);
      await snap('3streaming');
      await app.settled();
      await app.ask('Make me a habit tracker');
      await p.waitForTimeout(1200);
      await snap('4artifact');
      await p.getByRole('button', { name: 'Close artifact' }).click();
      await p.waitForTimeout(500);
      await snap('5asked');
      if (name === 'phone') {
        await p.getByRole('button', { name: /sidebar/i }).first().click();
        await p.waitForTimeout(600);
        await snap('6rail');
      } else {
        await p.getByRole('button', { name: 'Search', exact: true }).first().click();
        await p.waitForTimeout(500);
        await snap('6search');
        await p.keyboard.press('Escape');
        await p.waitForTimeout(300);
        await p.getByRole('button', { name: /account menu/ }).click();
        await p.waitForTimeout(400);
        await snap('7menu');
        await p.keyboard.press('Escape');
        await p.waitForTimeout(300);
      }
      await app.settings();
      for (const t of ['Account', 'General', 'Appearance', 'Models', 'Privacy & Security', 'About']) {
        await p.getByRole('tab', { name: t, exact: true }).click();
        await p.waitForTimeout(500);
        await snap(`8set-${t.split(' ')[0]!.toLowerCase()}`);
      }
      if (name === 'phone') await p.getByRole('button', { name: /sidebar/i }).first().click();
      await p.getByRole('button', { name: 'Library', exact: true }).first().click();
      await p.waitForTimeout(800);
      await snap('9library');
      await ctx.close();
    });
