/* The drop being played with, in out/film/drop.webm: FILM=1 npx playwright test -c look.config.ts drop */
import { chromium } from '@playwright/test';
import { App, Person, test, wire } from './rig/fixtures';

test('drop film', async () => {
  test.setTimeout(120_000);
  const b = await chromium.launch({ channel: 'msedge', args: ['--enable-gpu', '--ignore-gpu-blocklist', '--use-angle=d3d11'] });
  const view = { baseURL: 'http://localhost:5480', viewport: { width: 1000, height: 640 } };
  const who = new Person(`maya.${Math.random().toString(36).slice(2, 6)}@rig.test`);
  await who.set({ script: { 'Tell me something': '[[slow:60,70]]' } });
  const c1 = await b.newContext(view);
  await wire(c1);
  const a1 = new App(await c1.newPage(), who);
  await a1.signIn();
  await a1.saved();
  const storageState = await c1.storageState({ indexedDB: true });
  await c1.close();
  const ctx = await b.newContext({ ...view, storageState, recordVideo: { dir: 'out/film', size: view.viewport } });
  await wire(ctx);
  // A hand to see: the film has no pointer of its own.
  await ctx.addInitScript(() => {
    addEventListener('DOMContentLoaded', () => {
      const d = document.createElement('div');
      d.style.cssText = 'position:fixed;z-index:99999;left:0;top:0;width:18px;height:18px;margin:-9px;border-radius:50%;background:#fff6;border:1.5px solid #fff;pointer-events:none';
      document.documentElement.append(d);
      addEventListener('pointermove', (e) => (d.style.translate = `${e.clientX}px ${e.clientY}px`), true);
      addEventListener('pointerdown', () => (d.style.scale = '0.7'), true);
      addEventListener('pointerup', () => (d.style.scale = '1'), true);
    });
  });
  const p = await ctx.newPage();
  const drop = p.locator('.pnx-pdrop-wrap').first();
  await p.goto('/');
  await drop.waitFor({ timeout: 30_000 });
  await p.waitForTimeout(2600);
  const r = (await drop.boundingBox())!;
  const x = r.x + r.width / 2;
  const y = r.y + r.height / 2;
  const to = (dx: number, dy: number, steps: number) => p.mouse.move(x + dx, y + dy, { steps });
  await to(-150, 60, 20);
  await to(-60, 10, 30);
  await to(0, -60, 30);
  await to(62, 0, 30);
  await to(6, 4, 20);
  await p.mouse.down();
  await p.waitForTimeout(500);
  await to(70, -20, 40);
  await to(60, 40, 40);
  await to(-70, 20, 60);
  await p.mouse.up();
  await p.waitForTimeout(900);
  await to(-6, 0, 20);
  await p.mouse.down();
  await to(95, -10, 40);
  await to(150, -30, 25);
  await to(120, -70, 40);
  await p.mouse.up();
  await p.waitForTimeout(2200);
  await to(4, 0, 25);
  for (let i = 0; i < 5; i++) {
    await p.mouse.click(x + 4, y);
    await p.waitForTimeout(170);
  }
  await p.waitForTimeout(3200);
  await p.getByRole('textbox', { name: 'Message' }).pressSequentially('Tell me something', { delay: 90 });
  await p.waitForTimeout(500);
  await p.keyboard.press('Enter');
  await p.waitForTimeout(9000);
  await p.close();
  await p.video()!.saveAs('out/film/drop.webm');
  await b.close();
});
