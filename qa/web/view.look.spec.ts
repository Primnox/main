import { expect, test } from '@playwright/test';
import { mkdirSync, readFileSync } from 'node:fs';
import path from 'node:path';

/* The file viewers over real files: VIEW=<folder of samples> npx playwright test -c desk.config.ts → out/view */
const API = 'http://127.0.0.1:4199';
for (const [tag, width, height, theme] of [['desk', 1280, 800, 'dark'], ['light', 1280, 800, 'light'], ['phone', 390, 844, 'dark']] as const)
  test(`viewers ${tag}`, async ({ browser, request }) => {
    mkdirSync('out/view', { recursive: true });
    const p = await (await browser.newContext({ viewport: { width, height }, hasTouch: tag === 'phone', isMobile: tag === 'phone', baseURL: 'http://localhost:5273' })).newPage();
    p.on('pageerror', (e) => console.log('ERR', tag, e.message));
    p.on('console', (m) => m.type() === 'error' && console.log('LOG', tag, m.text().slice(0, 200)));
    await p.addInitScript((m) => localStorage.setItem('primnox.theme-mode', m), theme);
    const names = ['hampi.pptx', 'plain.pptx', 'trip.xlsx', 'guide.docx', 'guide.pdf', 'real.pptx', 'long.pdf'];
    if (tag === 'desk') for (const n of names) {
      const r = await request.post(`${API}/assets`, { multipart: { file: { name: n, mimeType: 'application/octet-stream', buffer: readFileSync(path.join(process.env.VIEW!, n)) } } });
      expect(r.ok()).toBeTruthy();
    }
    await p.goto('/?guest=1');
    await expect(p.getByRole('textbox', { name: 'Message' })).toBeEnabled({ timeout: 60_000 });
    if (tag === 'phone') await p.getByRole('button', { name: 'Show sidebar' }).first().click();
    await p.getByRole('button', { name: 'Library', exact: true }).first().click();
    let n = 0;
    const snap = async (name: string) => { await p.waitForTimeout(900); await p.screenshot({ path: `out/view/${tag}-${String(n++).padStart(2, '0')}${name}.png` }); };
    const open = async (name: string) => {
      await p.getByText(name, { exact: true }).first().click();
      await expect(p.getByRole('dialog')).toBeVisible();
    };
    const shut = async () => { await p.keyboard.press('Escape'); await expect(p.getByRole('dialog')).toHaveCount(0); };
    const step = async (what: string, go: () => Promise<unknown>) => { try { await go(); } catch (e) { console.log('COULD NOT', tag, what, String(e).split('\n').slice(0, 3).join(' ')); await snap(`bad-${what}`); } };
    await step('deck', async () => {
      await open('hampi.pptx');
      await snap('deck1');
      for (let i = 2; i <= 9; i++) { await p.keyboard.press('ArrowRight'); if (tag === 'desk' || i === 3) await snap(`deck${i}`); }
      if (tag === 'desk') { await p.getByRole('button', { name: 'Present', exact: true }).click(); await snap('present'); await p.keyboard.press('Escape'); await p.waitForTimeout(400); }
      await shut();
    });
    await step('plain', async () => { if (tag !== 'desk') return; await open('plain.pptx'); await p.waitForTimeout(900); await p.keyboard.press('End'); await snap('plain'); await shut(); });
    await step('sheet', async () => {
      await open('trip.xlsx'); await snap('sheet-summary');
      await p.getByRole('tab', { name: 'Costs' }).click(); await p.locator('[data-at="5-4"]').click(); await snap('sheet-costs');
      await p.getByRole('tab', { name: 'Packing' }).click(); await p.getByLabel('Find in this sheet').fill('water'); await snap('sheet-packing'); await shut();
    });
    await step('real', async () => { await open('real.pptx'); for (let i = 2; i <= 4; i++) { await p.keyboard.press('ArrowRight'); await snap(`real${i}`); } await shut(); });
    await step('pdf', async () => { await open('guide.pdf'); await snap('pdf'); await shut(); await open('long.pdf'); await expect(p.getByText('Page 1 of 40')).toBeVisible(); await p.getByRole('searchbox', { name: 'Find in this PDF' }).fill('chapter 17'); await snap('pdf-find'); await p.getByRole('button', { name: 'Close' }).first().click(); });
    await step('doc', async () => { await open('guide.docx'); await snap('doc'); await p.getByRole('region', { name: 'Document' }).evaluate((e) => e.scrollTo(0, 600)); await snap('doc2'); await shut(); });
  });
