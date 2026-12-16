import { mkdirSync } from 'node:fs';
import path from 'node:path';
import { App, Person, expect, test, wire } from './rig/fixtures';

/* The file viewers on the web, over real files: FILES=<folder of samples> npx playwright test -c look.config.ts → out/view2 */
const names = ['real.pptx', 'dark.pptx', 'orders.xlsx', 'notes.docx', 'long.pdf', 'locked.pdf', 'sales.csv', 'readme.md', 'page.html', 'tool.py'];
for (const [tag, width, height, theme, phone] of [['desk', 1280, 800, 'dark', false], ['light', 1280, 800, 'light', false], ['phone', 390, 844, 'dark', true]] as const) {
  test(`files ${tag}`, async ({ browser }) => {
    test.setTimeout(230_000);
    mkdirSync('out/view2', { recursive: true });
    const ctx = await browser.newContext({ baseURL: 'http://localhost:5480', viewport: { width, height }, hasTouch: phone, isMobile: phone, deviceScaleFactor: phone ? 2 : 1 });
    await wire(ctx);
    await ctx.addInitScript((m) => { if (window.top === window) localStorage.setItem('primnox.theme-mode', m); }, theme);
    const p = await ctx.newPage();
    p.setDefaultTimeout(8000);
    p.on('pageerror', (e) => console.log('ERR', tag, e.message));
    p.on('console', (m) => ['error', 'warning'].includes(m.type()) && console.log('LOG', tag, m.text().slice(0, 240)));
    const who = new Person(`files.${tag}.${Date.now().toString(36)}@rig.test`);
    await who.set({ script: {} });
    await new App(p, who).signIn();
    if (phone) await p.getByRole('button', { name: 'Show sidebar' }).first().click();
    await p.getByRole('button', { name: 'Library', exact: true }).first().click();
    await expect(p.getByRole('tab', { name: 'Artifacts' })).toBeVisible();
    await p.waitForTimeout(600);
    await p.locator('input[type=file]').last().setInputFiles(names.map((n) => path.join(process.env.FILES!, n)));
    await expect(p.getByText('tool.py', { exact: true }).first()).toBeVisible({ timeout: 20_000 });
    let n = 0;
    const snap = async (name: string, wait = 700) => { await p.waitForTimeout(wait); await p.screenshot({ path: `out/view2/${tag}-${String(n++).padStart(2, '0')}${name}.png` }); };
    const step = async (what: string, go: () => Promise<unknown>) => {
      try { await go(); } catch (e) { console.log('COULD NOT', tag, what, String(e).split('\n').slice(0, 4).join(' ')); await snap(`bad-${what}`); }
      await p.keyboard.press('Escape');
      if (await p.getByRole('dialog').count()) await p.keyboard.press('Escape');
      await expect(p.getByRole('dialog')).toHaveCount(0);
    };
    const dialog = p.getByRole('dialog').first();
    const open = async (name: string) => { await p.getByText(name, { exact: true }).first().click(); await expect(dialog).toBeVisible(); };
    await snap('library');
    await step('real', async () => { await open('real.pptx'); await snap('real1', 1200); for (let i = 2; i <= 5; i++) { if (phone) await dialog.getByRole('button', { name: 'Next slide' }).click(); else await p.keyboard.press('ArrowRight'); await snap(`real${i}`); } });
    await step('dark', async () => { await open('dark.pptx'); await snap('dark'); });
    await step('orders', async () => {
      await open('orders.xlsx'); await snap('orders');
      const sheet = dialog.getByRole('region', { name: /^Sheet/ });
      await sheet.locator('[data-at="2-2"]').click(); await p.keyboard.down('Shift'); await sheet.locator('[data-at="9-2"]').click(); await p.keyboard.up('Shift'); await snap('orders-sum');
      await dialog.getByRole('searchbox', { name: 'Find in this sheet' }).fill('customer 88'); await snap('orders-find'); await p.keyboard.press('Enter'); await p.keyboard.press('Enter'); await snap('orders-next');
      await sheet.evaluate((e) => e.scrollTo(0, e.scrollHeight)); await snap('orders-end');
      await dialog.getByRole('tab', { name: 'Summary' }).click(); await snap('summary');
    });
    await step('notes', async () => { await open('notes.docx'); await snap('notes'); await dialog.getByRole('searchbox', { name: 'Find in this document' }).fill('con'); await snap('notes-find'); await p.keyboard.press('Enter'); await snap('notes-next'); await dialog.getByRole('button', { name: 'Larger text' }).click(); await snap('notes-large'); });
    await step('pdf', async () => {
      await open('long.pdf'); await expect(dialog.getByText('Page 1 of 40')).toBeVisible({ timeout: 15_000 }); await snap('pdf', 1500);
      await dialog.getByRole('searchbox', { name: 'Find in this PDF' }).fill('chapter 17'); await snap('pdf-find', 1800); await dialog.getByRole('button', { name: 'Zoom in' }).click(); await snap('pdf-zoom', 1500);
      await dialog.getByRole('button', { name: 'Zoom out' }).click(); await dialog.getByRole('region', { name: /^Pages/ }).evaluate((e) => e.scrollTo(0, 0)); await p.waitForTimeout(900); await dialog.getByRole('link', { name: 'Go to page 30' }).click(); await snap('pdf-link', 1500);
    });
    await step('locked', async () => { await open('locked.pdf'); await snap('locked', 1500); await dialog.getByLabel('Password').fill('wrong'); await p.keyboard.press('Enter'); await snap('locked-wrong'); await dialog.getByLabel('Password').fill('open'); await p.keyboard.press('Enter'); await snap('unlocked', 1200); });
    for (const f of ['sales.csv', 'readme.md', 'page.html', 'tool.py']) await step(f, async () => { await open(f); await snap(f); });
    await ctx.close();
  });
}
