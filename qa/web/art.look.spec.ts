import { mkdirSync } from 'node:fs';
import { App, Person, bot, test, wire } from './rig/fixtures';

/* Artifacts and everything on their floating bar: ART=1 npx playwright test -c look.config.ts → out/art */
const PAGE = '```html\n<!doctype html><html><head><title>Trip budget</title><style>:root{--accent:#6b70c9;--soft:#ecebff}*{box-sizing:border-box}body{font:16px system-ui;margin:0;padding:28px;background:#f6f5ff;color:#24243a}h1{margin:0 0 16px;font-size:28px}.row{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}.card{background:#fff;border-radius:12px;padding:16px;box-shadow:0 1px 4px #0001}.card b{display:block;font-size:24px;color:#6b70c9}button{margin-top:16px;border:0;border-radius:10px;background:#6b70c9;color:#fff;padding:10px 16px;font:inherit}.bar{height:10px;border-radius:999px;background:var(--soft);margin-top:16px}.bar i{display:block;height:100%;width:62%;border-radius:999px;background:var(--accent)}</style></head><body><h1>Hampi trip</h1><div class="row"><div class="card">Stay<b>₹2,800</b></div><div class="card">Food<b>₹1,900</b></div><div class="card">Travel<b>₹1,500</b></div></div><div class="bar"><i></i></div><button>Add a cost</button></body></html>\n```';
const SVG = '<artifact title="Two shapes" kind="svg">\n<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 260"><rect width="400" height="260" fill="#eef"/><circle cx="130" cy="130" r="70" fill="#6b70c9"/><path d="M220 200 L290 70 L360 200 Z" fill="#e0a458"/><text x="200" y="245" text-anchor="middle" font-family="system-ui" font-size="16">Two shapes</text></svg>\n</artifact>';
const DOC = '<artifact title="Hampi guide" kind="markdown">\n# Hampi in three days\n\nA short plan for a first visit, with an early start each day to miss the heat.\n\n## Day one: the river side\n\n- Virupaksha temple at sunrise\n- Breakfast on the main street\n- Vittala temple and the stone chariot\n\n## Day two: the hills\n\nClimb Matanga hill before six. Rest in the afternoon.\n\n| What | Cost |\n|-|-|\n| Coracle | ₹100 |\n| Bicycle | ₹150 |\n\n## Day three: the far bank\n\nCross the river, ride to Anegundi, and be back for the evening train.\n</artifact>';

for (const [tag, width, height, theme, phone] of [['desk-dark', 1440, 900, 'dark', false], ['desk-light', 1440, 900, 'light', false], ['phone-dark', 390, 844, 'dark', true]] as const) {
  test(`artifacts ${tag}`, async ({ browser }) => {
    test.setTimeout(200_000);
    mkdirSync('out/art', { recursive: true });
    const ctx = await browser.newContext({ baseURL: 'http://localhost:5480', viewport: { width, height }, hasTouch: phone, isMobile: phone });
    await wire(ctx);
    await ctx.addInitScript((m) => { if (window.top === window) localStorage.setItem('primnox.theme-mode', m); }, theme);
    const who = new Person(`art.${tag}.${Date.now().toString(36)}@rig.test`);
    await who.set({ script: { 'Make a trip budget page': bot(PAGE), 'Draw two shapes': bot(SVG), 'Write a Hampi guide': bot(DOC), 'In the artifact': '[[slow:60,90]]' } });
    const p = await ctx.newPage();
    p.setDefaultTimeout(7000);
    p.on('pageerror', (e) => console.log('ERR', tag, e.message));
    const app = new App(p, who);
    await app.signIn();
    let n = 0;
    const step = async (name: string, go: () => Promise<unknown>) => {
      try { await go(); } catch (e) { console.log('COULD NOT', tag, name, String(e).split('\n').slice(0, 3).join(' ')); }
      await p.waitForTimeout(900);
      await p.screenshot({ path: `out/art/${tag}-${String(n++).padStart(2, '0')}${name}.png` });
    };
    const btn = (name: string | RegExp) => p.getByRole('button', { name, exact: typeof name === 'string' });
    const open = async (q: string) => {
      await app.ask(q);
      await p.waitForTimeout(700);
      if (!(await p.getByRole('complementary', { name: /^Artifact panel/ }).count())) await p.locator('.pnx-turn').last().getByRole('button', { name: /^Open/ }).first().click();
      await p.getByRole('group', { name: 'Artifact tools' }).waitFor();
    };
    const close = async () => btn('Close (Esc)').or(btn('Close artifact')).first().click();
    await step('page', () => open('Make a trip budget page'));
    await step('tweaks', () => btn('Tweaks').click());
    await step('tweaked', async () => {
      const c = p.getByLabel(/^Colour \d/);
      await c.nth(0).fill('#1f9d6b');
      await p.getByRole('tab', { name: 'Rounder' }).click();
      await p.getByRole('tab', { name: 'Serif' }).click();
    });
    await step('saved', () => btn('Save as new version').click());
    await step('phone', async () => { await btn(/^Size:/).click(); await p.getByRole('menuitemradio', { name: /Phone/ }).click(); });
    await step('tablet', async () => { await btn(/^Size:/).click(); await p.getByRole('menuitemradio', { name: /Tablet/ }).click(); });
    await step('edit', async () => { await btn(/^Size:/).click(); await p.getByRole('menuitemradio', { name: /Fill/ }).click(); await btn('Edit code').click(); const box = p.getByRole('textbox', { name: 'Edit Trip budget' }); await box.fill((await box.inputValue()).replace('Hampi trip', 'Goa trip')); });
    await step('asking', async () => { await btn(/Discard/).click(); await p.getByLabel('Ask for a change to this artifact').fill('Add a row for tickets'); await btn('Send this change').click(); if (phone) await p.waitForTimeout(300); });
    await app.settled(30_000).catch(() => undefined);
    await close().catch(() => undefined);
    await step('picture', () => open('Draw two shapes'));
    await step('zoomed', async () => { await btn('Zoom in').click(); await btn('Zoom in').click(); await btn('Zoom in').click(); });
    await close().catch(() => undefined);
    await step('doc', () => open('Write a Hampi guide'));
    await step('outline', () => btn('Outline').click());
    await p.keyboard.press('Escape');
    await step('present', () => btn('Present').click());
    await step('present2', async () => { await p.keyboard.press('ArrowRight'); await p.keyboard.press('ArrowRight'); });
    await step('docedit', async () => { await p.keyboard.press('Escape'); await btn('Edit text').click(); });
    if (!phone) await step('docfull', () => btn('Full screen').click());
    await ctx.close();
  });
}
