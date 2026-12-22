/* The sign-in, filmed: FILM=1 npx playwright test -c look.config.ts signin.film  → out/film/signin.webm */
import { copyFileSync, mkdirSync } from 'node:fs';
import { Person, test, wire } from './rig/fixtures';

test('film of signing in', async ({ browser }) => {
  test.setTimeout(90_000);
  mkdirSync('out/film', { recursive: true });
  const size = { width: 1280, height: 800 };
  const ctx = await browser.newContext({ baseURL: 'http://localhost:5480', viewport: size, recordVideo: { dir: 'out/film/raw', size } });
  await wire(ctx);
  const who = new Person(`maya.${Date.now().toString(36).slice(-3)}@rig.test`);
  await who.set();
  const p = await ctx.newPage();
  await p.goto('/');
  await p.waitForTimeout(4800);
  await p.keyboard.type(who.email, { delay: 70 });
  await p.waitForTimeout(500);
  await p.keyboard.press('Tab');
  await p.waitForTimeout(500);
  await p.keyboard.type('not this', { delay: 70 });
  await p.keyboard.press('Enter');
  await p.waitForTimeout(2300);
  await p.getByLabel('Password', { exact: true }).focus();
  await p.keyboard.type(who.password, { delay: 70 });
  await p.waitForTimeout(400);
  await p.keyboard.press('Enter');
  await p.waitForTimeout(6500);
  const video = p.video()!;
  await ctx.close();
  copyFileSync(await video.path(), 'out/film/signin.webm');
});
