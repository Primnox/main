/* The sidebar with what breaks it: long names, many chats, projects, Settings, a narrow window, and what moves under the pointer.
   SIDE=1 npx playwright test -c look.config.ts */
import { App, Person, bot, expect, test, wire } from './rig/fixtures';

const LONG = 'Website redesign for the bakery on the corner of the old market square';
const out = `out/${process.env.OUT ?? 'side'}`;

for (const light of [false, true])
  test(`sidebar-${light ? 'light' : 'dark'}`, async ({ browser }) => {
    test.setTimeout(90_000);
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, baseURL: 'http://localhost:5480' });
    await wire(ctx);
    const who = new Person(`side${light ? 'l' : 'd'}${Math.random().toString(36).slice(2, 5)}@rig.test`);
    await who.set({ script: {} });
    const p = await ctx.newPage();
    const app = new App(p, who);
    await app.signIn();
    if (light) {
      await app.settings('Appearance');
      await p.getByText('Light', { exact: true }).first().click();
    }
    await app.newChat();
    for (let i = 0; i < 9; i += 1) {
      await app.newChat();
      await app.ask(i === 2 ? `${bot('Yes.')} A chat whose first message goes on and on so that its name has to be cut somewhere in the middle of it` : `${bot('Yes.')} Question number ${i + 1}`);
    }
    // Two projects, by the route the app uses itself: one with a name as long as people write.
    const name = `${out}/${light ? 'light' : 'dark'}`;
    const project = async (n: string) => {
      await p.getByRole('button', { name: /^(List options|Chat list options|More|Chats options).*/ }).first().click().catch(() => undefined);
      const item = p.getByRole('menuitem', { name: /New project/ });
      if (!(await item.isVisible().catch(() => false))) return false;
      await item.click();
      await p.getByRole('dialog').getByRole('textbox').first().fill(n);
      await p.getByRole('dialog').getByRole('button', { name: /Create|Save|Add/ }).click();
      await expect(p.getByRole('dialog')).toHaveCount(0);
      return true;
    };
    console.log('projects', await project(LONG), await project('Tax'));
    await p.mouse.move(900, 400);
    await p.waitForTimeout(600);
    await p.screenshot({ path: `${name}-1.png` });
    // Every row's … button is inside the sidebar, and no row moves when it is pointed at.
    const rows = p.getByRole('row');
    const n = await rows.count();
    const moved: string[] = [];
    for (let i = 0; i < n; i += 1) {
      const row = rows.nth(i);
      if (!(await row.isVisible())) continue;
      const before = await rows.evaluateAll((all) => all.map((r) => Math.round(r.getBoundingClientRect().top)));
      await row.hover();
      await p.waitForTimeout(180);
      const after = await rows.evaluateAll((all) => all.map((r) => Math.round(r.getBoundingClientRect().top)));
      if (JSON.stringify(before) !== JSON.stringify(after)) moved.push(`row ${i}`);
      const button = row.getByRole('button', { name: /^Options for/ });
      if (await button.count()) {
        const [b, r] = [await button.first().boundingBox(), await row.boundingBox()];
        if (!b || !r || b.x + b.width > r.x + r.width + 1 || b.width < 20) moved.push(`row ${i}: its … is at ${b?.x}+${b?.width}, the row ends at ${r ? r.x + r.width : '?'}`);
      } else moved.push(`row ${i} has no …`);
      if (i === 1) await p.screenshot({ path: `${name}-2hover.png` });
    }
    console.log('rows', n, 'problems', JSON.stringify(moved));
    await p.mouse.move(900, 400);
    await app.settings();
    await p.waitForTimeout(700);
    await p.screenshot({ path: `${name}-3settings.png` });
    // In the strip, and at the very edge of the window, where a hand that wants the sidebar ends up.
    const out_ = p.getByTestId('rail-peek');
    for (const [where, x] of [['strip', 40], ['edge', 1]] as const) {
      await p.mouse.move(900, 400);
      await p.waitForTimeout(700);
      await p.mouse.move(x + 30, 500, { steps: 6 });
      await p.mouse.move(x, 500, { steps: 6 });
      await p.waitForTimeout(900);
      console.log('slides out in Settings from the', where, await out_.count());
      await p.screenshot({ path: `${name}-4settings-${where}.png` });
    }
    await p.mouse.move(900, 400);
    await p.keyboard.press('Escape');
    await p.goto('/');
    await app.ready();
    await app.chatsShown();
    await p.waitForTimeout(400);
    await p.screenshot({ path: `${name}-5home.png` });
    await p.getByRole('button', { name: 'Collapse sidebar' }).first().click().catch(() => undefined);
    await p.mouse.move(900, 400);
    await p.waitForTimeout(700);
    await p.screenshot({ path: `${name}-6collapsed.png` });
    await p.mouse.move(4, 300);
    await p.waitForTimeout(900);
    await p.screenshot({ path: `${name}-7edge.png` });
    await p.setViewportSize({ width: 760, height: 800 });
    await p.mouse.move(600, 400);
    await p.waitForTimeout(700);
    await p.screenshot({ path: `${name}-8narrow.png` });
    await ctx.close();
  });
