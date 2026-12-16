import { chromium } from '@playwright/test';
import { mkdirSync } from 'node:fs';
import { App, Person, test, wire } from './rig/fixtures';
/* The strip up close, on the real graphics card: FACE=1 npx playwright test -c look.config.ts → out/face */
test('strip', async () => {
  test.setTimeout(300_000);
  mkdirSync('out/face', { recursive: true });
  const b = await chromium.launch({ channel: 'msedge', args: ['--enable-gpu', '--ignore-gpu-blocklist', '--use-angle=d3d11'] });
  for (const mode of ['dark', 'light']) {
    const ctx = await b.newContext({ baseURL: 'http://localhost:5480', viewport: { width: 1280, height: 800 }, deviceScaleFactor: 2 });
    await wire(ctx);
    await ctx.addInitScript((m) => localStorage.setItem('primnox.theme-mode', m), mode);
    const who = new Person(`f${Date.now().toString(36)}@rig.test`); await who.set();
    const p = await ctx.newPage(); const app = new App(p, who);
    p.on('pageerror', (e) => console.log('ERR', e.message));
    p.on('console', (m) => /shader|THREE|WebGL|primnox\]/i.test(m.text()) && console.log('C', m.text().slice(0, 900)));
    await app.signIn(); await p.waitForTimeout(6500);
    await p.screenshot({ path: `out/face/${mode}-00home.png` });
    if (process.env.FACE === '2') {
      await app.ask('hi'); await p.waitForTimeout(3500);
      await p.screenshot({ path: `out/face/${mode}-01chat.png` });
      await p.getByRole('button', { name: 'See Primnox’s face' }).click();
      const moods = p.getByRole('group', { name: 'Its moods' }).getByRole('button');
      for (let i = 0; i < (await moods.count()); i++) { if (mode === 'light' && i % 5) continue; await moods.nth(i).click(); await p.waitForTimeout(1900); await p.screenshot({ path: `out/face/${mode}-m${String(i).padStart(2, '0')}.png`, clip: { x: 290, y: 60, width: 700, height: 440 } }); }
    }
    await ctx.close();
  }
  await b.close();
});
