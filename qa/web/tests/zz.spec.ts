import { mkdirSync } from 'node:fs';
import { bot, test } from '../rig/fixtures';
test('moods', async ({ app }) => {
  test.setTimeout(400_000);
  mkdirSync('out/moods', { recursive: true });
  const p = app.page;
  p.on('pageerror', (e) => console.log('ERR', e.message));
  p.on('console', (m) => m.type() === 'error' && !/Failed to load/.test(m.text()) && console.log('C', m.text().slice(0, 300)));
  await app.ask('hi');
  await p.getByRole('button', { name: 'See Primnox’s face' }).click();
  await p.waitForTimeout(1500);
  const chips = p.getByRole('group', { name: 'Its moods' }).getByRole('button');
  const n = await chips.count();
  console.log('moods', n);
  for (let i = 0; i < n; i++) {
    await chips.nth(i).click();
    await p.waitForTimeout(2300);
    await p.screenshot({ path: `out/moods/m-${String(i).padStart(2, '0')}.png`, clip: { x: 290, y: 60, width: 700, height: 500 } });
  }
  await p.screenshot({ path: 'out/stage.png' });
  await p.getByRole('button', { name: 'Close' }).click();
  await app.composer.fill('more [[slow:30,150]]');
  await app.composer.press('Enter');
  await p.waitForTimeout(250);
  await p.screenshot({ path: 'out/c1.png', clip: { x: 430, y: 60, width: 400, height: 300 } });
  await p.waitForTimeout(2200);
  await p.screenshot({ path: 'out/c2.png', clip: { x: 430, y: 60, width: 400, height: 300 } });
  await app.settled();
  await p.waitForTimeout(5000);
  await p.screenshot({ path: 'out/c3.png', clip: { x: 430, y: 60, width: 400, height: 300 } });
});
