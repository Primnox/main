import { mkdirSync } from 'node:fs';
import { App, Person, bot, test, wire } from './rig/fixtures';

/* Pinned artifacts and the version timeline: PIN=1 npx playwright test -c look.config.ts → out/pin */
const page = (t: string, c: string, rows: string[]) => bot(`<artifact title="${t}" kind="html">\n<!doctype html><html><head><title>${t}</title><style>body{font:16px system-ui;margin:0;padding:24px;background:#f6f5ff;color:#24243a}h1{font-size:26px;margin:0 0 14px}.c{background:#fff;border-radius:12px;padding:14px;margin:8px 0;border-left:6px solid ${c}}button{background:${c};color:#fff;border:0;border-radius:10px;padding:10px 16px}</style></head><body><h1>${t}</h1>${rows.map((r) => `<div class="c">${r}</div>`).join('')}<button>Add</button></body></html>\n</artifact>`);
for (const [tag, width, height, theme, phone] of [['desk-dark', 1280, 800, 'dark', false], ['desk-light', 1280, 800, 'light', false], ['phone-dark', 390, 844, 'dark', true]] as const) {
  test(`pins ${tag}`, async ({ browser }) => {
    test.setTimeout(160_000);
    mkdirSync('out/pin', { recursive: true });
    const ctx = await browser.newContext({ baseURL: 'http://localhost:5480', viewport: { width, height }, hasTouch: phone, isMobile: phone });
    await wire(ctx);
    await ctx.addInitScript((m) => { if (window.top === window) localStorage.setItem('primnox.theme-mode', m); }, theme);
    const who = new Person(`pin.${tag}.${Date.now().toString(36)}@rig.test`);
    await who.set({ script: { 'Make a habit tracker': page('Habit tracker', '#6b70c9', ['Reading', 'Gym', 'Water']), 'Make a trip budget': page('Trip budget', '#d2691e', ['Stay ₹2,800', 'Food ₹1,900']), 'Write a reading list': bot('<artifact title="Reading list" kind="markdown">\n# Reading list\n\n- The Overstory\n- Sapiens\n- Piranesi\n</artifact>') } });
    const p = await ctx.newPage();
    p.setDefaultTimeout(8000);
    p.on('pageerror', (e) => console.log('ERR', tag, e.message));
    const app = new App(p, who);
    await app.signIn();
    let n = 0;
    const step = async (name: string, go: () => Promise<unknown>) => {
      try { await go(); } catch (e) { console.log('COULD NOT', tag, name, String(e).split('\n').slice(0, 3).join(' ')); }
      await p.waitForTimeout(1000);
      await p.screenshot({ path: `out/pin/${tag}-${n++}${name}.png` });
    };
    const panel = p.getByRole('complementary', { name: /^Artifact panel/ });
    for (const q of ['Write a reading list', 'Make a trip budget', 'Make a habit tracker']) {
      await app.newChat().catch(() => undefined);
      await app.ask(q);
      if (phone) {
        await panel.getByRole('button', { name: 'More ways to save' }).click();
        await p.getByRole('menuitem', { name: 'Pin to the sidebar' }).click();
      } else await panel.getByRole('button', { name: 'Pin to the sidebar' }).click();
      if (q !== 'Make a habit tracker') await panel.getByRole('button', { name: 'Close artifact' }).or(panel.getByRole('button', { name: 'Close (Esc)' })).first().click();
    }
    for (const [c, shape] of [['#1f9d6b', 'Round'], ['#c0392b', 'Square'], ['#e0a458', 'Rounder']] as const) {
      await panel.getByRole('button', { name: 'Tweaks', exact: true }).click();
      await panel.getByLabel(/^Colour 1/).fill(c);
      await panel.getByRole('tab', { name: shape, exact: true }).click();
      await panel.getByRole('button', { name: 'Save as new version' }).click();
      await p.waitForTimeout(500);
    }
    await step('timeline', () => panel.getByRole('button', { name: 'Timeline' }).click());
    await step('older', () => panel.getByRole('radio', { name: /^Version 2\./ }).click());
    const rail = async () => { if (phone) { await panel.getByRole('button', { name: 'Close artifact' }).or(panel.getByRole('button', { name: 'Close (Esc)' })).first().click().catch(() => undefined); await p.getByRole('button', { name: 'Show sidebar' }).first().click(); } };
    await step('rail', rail);
    await step('alone', () => p.getByRole('button', { name: 'Trip budget, Web page' }).click());
    await step('alonedoc', async () => { if (phone) await p.getByRole('button', { name: 'Show sidebar' }).first().click(); await p.getByRole('button', { name: 'Reading list, Document' }).click(); });
    await step('library', async () => { if (phone) await p.getByRole('button', { name: 'Show sidebar' }).first().click(); await p.getByRole('button', { name: 'Library', exact: true }).first().click(); await p.getByRole('tab', { name: 'Artifacts' }).click(); if (!phone) await p.getByRole('button', { name: 'Open Trip budget', exact: true }).hover(); });
    await ctx.close();
  });
}
