import { mkdirSync } from 'node:fs';
import { App, Person, bot, expect, test, wire } from './rig/fixtures';

/* Point and change, comparing versions, a broken page sent back: POINT=1 npx playwright test -c look.config.ts → out/point */
const PAGE = `<!doctype html><html><head><title>Coastal weekend</title><style>body{font:16px system-ui;margin:0;background:#fbf6ee;color:#23302f}header{padding:48px 28px;background:linear-gradient(135deg,#0f766e,#134e4a);color:#fff}h1{font-size:38px;margin:0 0 8px}main{padding:24px 28px;display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(180px,1fr))}.c{background:#fff;border-radius:14px;padding:18px}h3{margin:0 0 6px}button{background:#e07a3f;color:#fff;border:0;border-radius:10px;padding:12px 18px;font:inherit}footer{padding:28px;min-height:700px}</style></head><body><header><h1>Coastal weekend</h1><p>Two days, three beaches.</p><button>Plan my trip</button></header><main><div class="c"><h3>Gokarna</h3><p>Quiet mornings.</p></div><div class="c"><h3>Om beach</h3><p>Good for a swim.</p></div><div class="c"><h3>Kudle</h3><p>Sunset and food.</p></div></main><footer>Pack light.</footer><script>document.querySelector('footer').insertAdjacentHTML('beforeend','<p>Drawn by the page</p>')</script></body></html>`;
const BROKEN = '<!doctype html><html><head><title>Tip jar</title></head><body><h1>Tip jar</h1><script>startJar()</script></body></html>';
for (const [tag, width, height, theme, phone] of [['desk-dark', 1280, 800, 'dark', false], ['desk-light', 1280, 800, 'light', false], ['phone-dark', 390, 844, 'dark', true]] as const) {
  test(`point ${tag}`, async ({ browser }) => {
    test.setTimeout(160_000);
    mkdirSync('out/point', { recursive: true });
    const ctx = await browser.newContext({ baseURL: 'http://localhost:5480', viewport: { width, height }, hasTouch: phone, isMobile: phone });
    await wire(ctx);
    await ctx.addInitScript((m) => { if (window.top === window) localStorage.setItem('primnox.theme-mode', m); }, theme);
    const who = new Person(`point.${tag}.${Date.now().toString(36)}@rig.test`);
    await who.set({ script: { 'Make a trip page': bot(`Here it is.\n<artifact title="Coastal weekend" kind="html">\n${PAGE}\n</artifact>`), 'Make a tip jar': bot(`Here.\n<artifact title="Tip jar" kind="html">\n${BROKEN}\n</artifact>`) } });
    const p = await ctx.newPage();
    p.setDefaultTimeout(8000);
    p.on('pageerror', (e) => console.log('ERR', tag, e.message));
    const app = new App(p, who);
    await app.signIn();
    let n = 0;
    const step = async (name: string, go: () => Promise<unknown>) => {
      try { await go(); } catch (e) { console.log('COULD NOT', tag, name, String(e).split('\n').slice(0, 4).join(' ')); }
      await p.waitForTimeout(700);
      await p.screenshot({ path: `out/point/${tag}-${n++}${name}.png` });
    };
    const panel = p.getByRole('complementary', { name: /^Artifact panel/ });
    const page = panel.frameLocator('iframe');
    await app.ask('Make a trip page');
    await step('choose', async () => { await panel.getByRole('button', { name: 'Point and change' }).click(); await page.getByRole('heading', { name: 'Coastal weekend' }).click(); await expect(panel.getByLabel('Text', { exact: true })).toHaveValue('Coastal weekend'); });
    await step('changed', async () => {
      await panel.getByLabel('Text', { exact: true }).fill('A slow weekend by the sea');
      await page.getByRole('button', { name: 'Plan my trip' }).click();
      await panel.getByLabel('Fill colour').fill('#4f46e5');
      await panel.getByRole('button', { name: 'Larger', exact: true }).click();
      await page.getByText('Om beach').click();
      await panel.getByRole('button', { name: 'Choose the larger part around it' }).click();
      await panel.getByRole('button', { name: 'Move it up' }).click();
    });
    await step('copied', async () => { await panel.getByRole('button', { name: 'Make a copy of it' }).click(); await expect(page.getByText('Om beach')).toHaveCount(2); });
    await step('scripted', () => page.getByText('Drawn by the page').click());
    await step('saved', async () => { await panel.getByRole('button', { name: 'Save as new version' }).click(); await expect(panel.getByRole('button', { name: 'Compare two versions' })).toBeVisible(); await panel.getByRole('button', { name: 'Stop choosing' }).click(); });
    await step('compare', async () => { if (!phone) await panel.getByRole('button', { name: 'Full screen' }).click(); await panel.getByRole('button', { name: 'Compare two versions' }).click(); await expect(panel.locator('iframe')).toHaveCount(2); });
    await step('slide', async () => { await panel.getByRole('tab', { name: 'Slide between' }).click(); const b = (await panel.getByRole('slider').boundingBox())!; await p.mouse.move(b.x + 22, b.y + b.height / 2); await p.mouse.down(); await p.mouse.move(b.x + (phone ? -60 : 180), b.y + b.height / 2, { steps: 6 }); await p.mouse.up(); });
    await step('scrolled', async () => { await panel.getByRole('tab', { name: 'Side by side' }).click(); await panel.frameLocator('iframe').first().locator('body').evaluate(() => scrollTo(0, 200)); });
    await step('broken', async () => { if (!phone) await p.keyboard.press('Escape'); await p.keyboard.press('Escape'); if (!phone) await panel.getByRole('button', { name: 'Exit full screen' }).click(); await panel.getByRole('button', { name: /^Close/ }).first().click(); await app.ask('Make a tip jar'); await expect(panel.getByText(/Primnox will fix it in/)).toBeVisible(); });
    await step('fixing', async () => { await expect(app.asks).toHaveCount(3, { timeout: 12_000 }); await app.settled(); });
    await step('settings', async () => { await p.goto('/#/settings'); });
    await ctx.close();
  });
}
