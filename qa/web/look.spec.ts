/* Pictures of every main screen: npx playwright test -c look.config.ts */
import { bot, test } from './rig/fixtures';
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
for (const [name, w, h] of [['desk', 1280, 800], ['phone', 390, 844]] as const)
  for (const light of [false, true])
    test(`${name}-${light ? 'light' : 'dark'}`, async ({ app, person }) => {
      const p = app.page;
      await person.set();
      if (light) {
        await app.settings('Appearance');
        await p.getByText('Light', { exact: true }).first().click();
        await p.waitForTimeout(600);
        await p.getByRole('button', { name: 'New chat', exact: true }).first().click();
      }
      await p.setViewportSize({ width: w, height: h });
      await p.waitForTimeout(700);
      const snap = (n: string) => p.screenshot({ path: `out/look/${name}-${light ? 'light' : 'dark'}-${n}.png` });
      await snap('1home');
      await app.ask(`How does photosynthesis work? ${bot(MD)}`.replace('How', 'How'));
      await p.waitForTimeout(900);
      await p.mouse.move(5, h - 5);
      await snap('2chat');
      await app.send('And what happens at night? [[slow:60,40]]');
      await p.waitForTimeout(1600);
      await snap('3streaming');
      await app.settled();
      await app.ask(`Make me a habit tracker ${bot('Here it is.\n\n```html\n<!doctype html><html><head><title>Habit tracker</title><style>body{font:16px system-ui;margin:0;padding:32px;background:#f6f5ff;color:#222}h1{margin:0 0 16px}.r{display:flex;gap:8px;margin:10px 0;align-items:center}.r b{width:110px}.d{width:26px;height:26px;border-radius:8px;background:#ddd9f7}.on{background:#6b70c9}</style></head><body><h1>Habit tracker</h1>' + ['Reading', 'Gym', 'Water'].map((h, i) => `<div class=r><b>${h}</b>${[0, 1, 2, 3, 4, 5, 6].map((d) => `<span class="d ${(d + i) % 3 ? 'on' : ''}"></span>`).join('')}</div>`).join('') + '</body></html>\n```\n\nTap a square to mark a day.')}`);
      await p.waitForTimeout(1200);
      await snap('6artifact');
      if (name === 'desk') {
        await p.getByRole('button', { name: 'Close artifact' }).click();
        await app.settings('Account');
        await p.waitForTimeout(700);
        await snap('4settings');
        await p.getByRole('button', { name: 'Library', exact: true }).first().click();
        await p.waitForTimeout(700);
        await snap('5library');
      }
    });
