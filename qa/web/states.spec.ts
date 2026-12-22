/* Every menu, dialog and state on its own picture, measured as it goes:
     STATES=1 npx playwright test -c look.config.ts     → out/states/*.png and findings-*.json
   What it measures: things to press that are too small, words too faint, too small or cut off
   with no way to read the rest, anything past the edge of the screen, odd corner sizes. */
import AxeBuilder from '@axe-core/playwright';
import { mkdirSync, writeFileSync } from 'node:fs';
import { App, Person, bot, test, wire } from './rig/fixtures';
import type { Page } from '@playwright/test';

const PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==', 'base64');
const PAGE = (t: string) => `Here it is.\n\n\`\`\`html\n<!doctype html><html><head><title>${t}</title><style>body{font:16px system-ui;padding:32px;background:#f6f5ff;color:#222}</style></head><body><h1>${t}</h1><p>${'A little page to look at. '.repeat(30)}</p></body></html>\n\`\`\``;
const script = {
  'Make me a habit tracker': bot(PAGE('Habit tracker')),
  'Make a packing list page': bot(PAGE('Packing list for a long weekend in the mountains')),
  'Write code': bot('Here:\n\n```python\n' + Array.from({ length: 30 }, (_, i) => `row_${i} = compute_something_with_a_long_name(${i}, other=${i * 7}, flag=True)  # line ${i}`).join('\n') + '\n```\n\nAnd a list:\n\n- one\n  - two\n    - three\n\n1. first\n2. second\n\n[A link](https://example.com) and `inline code`.\n\n| A | B | C | D | E | F | G |\n|---|---|---|---|---|---|---|\n| 1000000 | 2000000 | 3000000 | 4000000 | 5000000 | 6000000 | 7000000 |'),
};

const measure = (p: Page, touch: boolean) =>
  p.evaluate((touch) => {
    const out: string[] = [];
    const name = (e: Element) => {
      const t = (e.getAttribute('aria-label') || (e as HTMLElement).innerText || e.className || e.tagName).toString().trim().replace(/\s+/g, ' ').slice(0, 50);
      return `${e.tagName.toLowerCase()}${e.getAttribute('role') ? `[${e.getAttribute('role')}]` : ''} "${t}"`;
    };
    const seen = (e: Element) => {
      const r = e.getBoundingClientRect();
      const c = getComputedStyle(e);
      if (!r.width || !r.height || c.visibility === 'hidden' || Number(c.opacity) < 0.05) return null;
      if (r.bottom < 0 || r.top > innerHeight || r.right < 0 || r.left > innerWidth) return null;
      const at = document.elementFromPoint(Math.min(innerWidth - 1, Math.max(0, r.left + r.width / 2)), Math.min(innerHeight - 1, Math.max(0, r.top + r.height / 2)));
      return at && (e.contains(at) || at.contains(e)) ? r : null;
    };
    const min = touch ? 40 : 24;
    for (const e of document.querySelectorAll('button, a[href], [role=button], [role=menuitem], [role=tab], [role=switch], input, select, textarea, [role=option], [role=radio]')) {
      const r = seen(e);
      if (!r) continue;
      if (r.height < min - 0.5 || (r.width < min - 0.5 && !['checkbox', 'radio'].includes((e as HTMLInputElement).type))) out.push(`small ${Math.round(r.width)}x${Math.round(r.height)} ${name(e)}`);
      const label = e.getAttribute('aria-label') || e.getAttribute('aria-labelledby') || (e as HTMLElement).innerText?.trim() || e.getAttribute('title') || (e as HTMLInputElement).labels?.length || e.getAttribute('placeholder');
      if (!label) out.push(`unnamed ${name(e)}`);
      if (r.right > innerWidth + 1 || r.left < -1) out.push(`offscreen ${name(e)}`);
    }
    const radii = new Set(['0px', '2px', '4px', '6px', '8px', '12px', '16px', '24px', '50%', '99px', '999px', '9999px', '10000px', '100%']);
    for (const e of document.querySelectorAll('body *')) {
      const own = [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent!.trim());
      const c = getComputedStyle(e);
      if (own && !e.closest('[aria-hidden=true], svg, .katex, iframe')) {
        const r = seen(e);
        if (r) {
          if (parseFloat(c.fontSize) < 12) out.push(`tiny ${c.fontSize} ${name(e)}`);
          if (e.scrollWidth > e.clientWidth + 1 && c.overflow !== 'visible' && c.textOverflow !== 'ellipsis' && e.clientWidth > 1 && c.overflowX !== 'auto' && c.overflowX !== 'scroll') out.push(`clipped ${name(e)}`);
        }
      }
      if (c.borderRadius && !c.borderRadius.includes(' ') && !c.borderRadius.includes('/') && !radii.has(c.borderRadius) && !c.borderRadius.includes('%') && parseFloat(c.borderRadius) < 100 && (c.borderWidth !== '0px' || c.backgroundColor !== 'rgba(0, 0, 0, 0)') && seen(e)) out.push(`radius ${c.borderRadius} ${name(e).slice(0, 60)}`);
    }
    if (document.documentElement.scrollWidth > innerWidth + 1) out.push('sideways page');
    return [...new Set(out)];
  }, touch);

for (const [name, w, h, light] of [['desk', 1280, 800, false], ['desk', 1280, 800, true], ['phone', 390, 844, false], ['tablet', 820, 1100, true]] as const)
  test(`${name}-${light ? 'light' : 'dark'}`, async ({ browser }) => {
    test.setTimeout(240_000);
    const tag = `${name}-${light ? 'light' : 'dark'}`;
    const touch = name === 'phone';
    mkdirSync('out/states', { recursive: true });
    const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, baseURL: 'http://localhost:5480', hasTouch: w < 900, isMobile: w < 900 });
    await wire(ctx);
    const who = new Person(`maya.${name}${light ? 'l' : 'd'}${Math.random().toString(36).slice(2, 5)}@rig.test`);
    await who.set({ script });
    const p = await ctx.newPage();
    p.setDefaultTimeout(5000);
    const app = new App(p, who);
    const found: Record<string, string[]> = {};
    const snap = async (n: string) => {
      await p.waitForTimeout(650);
      await p.screenshot({ path: `out/states/${tag}-${n}.png` });
      const axe = await new AxeBuilder({ page: p }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa', 'best-practice']).analyze().catch(() => null);
      found[n] = [...(await measure(p, touch)), ...(axe?.violations ?? []).flatMap((v) => v.nodes.slice(0, 4).map((x) => `axe ${v.id} ${x.html.slice(0, 110)}`))];
    };
    const step = async (n: string, go: () => Promise<unknown>, after?: () => Promise<unknown>) => {
      try {
        await go();
        await snap(n);
      } catch (e) {
        found[n] = [`COULD NOT: ${String(e).split('\n')[0]}`];
      }
      await (after ? after() : p.keyboard.press('Escape')).catch(() => undefined);
      await p.waitForTimeout(250);
    };
    const rail = async () => {
      // The icon strip has no chat list: the whole sidebar back first.
      const strip = p.getByTestId('rail-strip');
      if (await strip.count()) { await strip.hover().catch(() => undefined); await p.waitForTimeout(500); }
      const show = p.getByRole('button', { name: 'Show sidebar' });
      if ((await show.count()) && !(await p.getByRole('dialog', { name: 'Sidebar' }).count())) await show.first().click().catch(() => undefined);
      await p.waitForTimeout(300);
    };
    await p.setViewportSize({ width: w, height: h });
    await p.goto('/');
    await p.waitForTimeout(2500);
    await snap('00gate');
    await p.setViewportSize({ width: 1280, height: 800 });
    await app.signIn();
    if (light) {
      await app.settings('Appearance');
      await p.getByText('Light', { exact: true }).first().click();
      await p.waitForTimeout(500);
    }
    for (const q of ['A question with a much longer name than the sidebar has any room to show in full', 'Write code', 'Make a packing list page', 'Make me a habit tracker']) {
      await app.newChat();
      await app.ask(q);
    }
    const close = p.getByRole('button', { name: 'Close artifact' });
    if (await close.count()) await close.click();
    await p.setViewportSize({ width: w, height: h });
    await p.waitForTimeout(500);

    await step('01plus', () => p.getByRole('button', { name: 'Attach files' }).click({ noWaitAfter: true }));
    await step('02model', () => p.locator('.pnx-composer').getByRole('button', { name: /DeepSeek|model/i }).first().click());
    await step('03slash', () => app.composer.fill('/'), async () => app.composer.fill(''));
    await step('04typed', () => app.composer.fill('A message long enough to wrap onto a second and even a third line of the box, so the box has to grow to hold all of it without hiding any words.'), async () => app.composer.fill(''));
    await step('05title', () => p.locator('main').getByRole('button', { name: /Make me a habit tracker/ }).first().click());
    await step('06context', () => p.getByRole('button', { name: 'Show context panel' }).click(), async () => p.getByRole('button', { name: /^Close( context panel)?$/ }).first().click());
    await step('07copymenu', () => p.locator('.pnx-turn-footer').last().getByRole('button').nth(1).click());
    await step('08artifact', () => p.getByText('Web page', { exact: true }).last().click(), async () => undefined);
    await step('09artcode', () => p.getByRole('tab', { name: 'Code' }).or(p.getByRole('radio', { name: 'Code' })).first().click(), async () => undefined);
    await step('10artmore', () => p.getByRole('button', { name: 'Options for Habit tracker' }).click());
    await step('11artclose', () => p.getByRole('button', { name: 'Close artifact' }).click());
    await step('12user', () => app.asks.last().hover());
    await rail();
    await step('20options', () => p.getByRole('button', { name: 'Chat list options' }).click());
    await rail();
    await step('21row', () => app.menu('A question with'));
    await rail();
    await step('22rename', async () => { await app.menu('A question with'); await p.getByRole('menuitem', { name: 'Rename' }).click(); });
    await rail();
    await step('23delete', async () => { await app.menu('A question with'); await p.getByRole('menuitem', { name: 'Delete' }).click(); });
    await rail();
    await step('24select', async () => { await p.getByRole('button', { name: 'Chat list options' }).click(); await p.getByRole('menuitem', { name: 'Select chats' }).click(); await p.getByRole('checkbox').first().click(); }, async () => p.getByRole('toolbar').getByRole('button', { name: 'Cancel' }).click());
    await rail();
    await step('25archived', async () => { await p.getByRole('button', { name: 'Chat list options' }).click(); await p.getByRole('menuitem', { name: /archived/i }).click(); });
    await rail();
    // last(): the open sidebar's own, not the icon strip's under it.
    await step('27search', async () => { await p.getByRole('button', { name: 'Search', exact: true }).last().click(); await p.waitForTimeout(300); await p.keyboard.type('pack'); });
    await rail();
    await step('28nothing', async () => { await p.getByRole('button', { name: 'Search', exact: true }).last().click(); await p.waitForTimeout(300); await p.keyboard.type('zzzqqq'); });
    await rail();
    await step('29keys', async () => { await p.getByRole('button', { name: /account menu/ }).click(); await p.getByRole('menuitem', { name: /shortcuts/i }).click(); });
    await rail();
    await step('30code', () => app.openChat('Write code'), async () => undefined);
    await step('31slow', async () => { await app.send('[[hang]]'); await p.waitForTimeout(1500); }, async () => app.stop.click());
    await step('32stopped', async () => undefined, async () => undefined);
    await step('33failed', async () => { await app.send('[[status:500]]'); await p.waitForTimeout(6000); }, async () => undefined);
    await step('34file', async () => {
      const chooser = p.waitForEvent('filechooser');
      await p.getByRole('button', { name: 'Attach files' }).click();
      const item = p.getByRole('menuitem').first();
      if (await item.isVisible({ timeout: 700 }).catch(() => false)) await item.click();
      await (await chooser).setFiles([{ name: 'holiday.png', mimeType: 'image/png', buffer: PNG }, { name: 'a rather long file name for the notes of the meeting on tuesday.txt', mimeType: 'text/plain', buffer: Buffer.from('hello') }]);
      await p.waitForTimeout(1200);
    }, async () => undefined);
    await step('35sentfile', async () => { await app.send('what is in these'); await p.waitForTimeout(2500); }, async () => undefined);
    await rail();
    await step('40library', () => p.getByRole('button', { name: 'Library', exact: true }).first().click(), async () => undefined);
    await step('41artifacts', () => p.getByRole('tab', { name: 'Artifacts' }).click(), async () => undefined);
    await step('42artopen', () => p.locator('main').getByText('Habit tracker', { exact: true }).first().click(), async () => { const c = p.getByRole('button', { name: 'Close artifact' }); if (await c.count()) await c.click(); });
    await step('43preview', async () => { await p.getByRole('tab', { name: 'All', exact: true }).click(); await p.locator('main').getByText('holiday.png').first().click(); });
    await rail();
    await step('44incognito', async () => { await p.getByRole('button', { name: 'Chat list options' }).click(); await p.getByRole('menuitem', { name: /incognito/i }).click(); }, async () => undefined);
    await rail();
    await app.settings().catch(() => undefined);
    await step('50addmodel', async () => { await p.getByRole('tab', { name: 'Models', exact: true }).click(); await p.getByRole('button', { name: 'Add provider' }).click(); });
    await step('51passphrase', async () => { await p.getByRole('tab', { name: 'Privacy & Security', exact: true }).click(); await p.getByRole('button', { name: 'Turn on' }).click(); }, async () => undefined);
    await step('52quiet', async () => { await p.getByRole('tab', { name: 'General', exact: true }).click(); await p.getByRole('switch', { name: 'Turn on quiet hours' }).click(); await p.getByRole('switch', { name: 'Remind me to take a break' }).click(); await p.getByRole('switch', { name: 'Remind me to take a break' }).scrollIntoViewIfNeeded(); }, async () => undefined);
    await step('53appearance', async () => { await p.getByRole('tab', { name: 'Appearance', exact: true }).click(); await p.getByRole('switch', { name: 'Reduce motion' }).scrollIntoViewIfNeeded(); }, async () => undefined);
    await step('54about', () => p.getByRole('tab', { name: 'About', exact: true }).click(), async () => undefined);
    await step('55find', async () => { await p.getByPlaceholder('Find a setting').fill('dark'); }, async () => p.getByPlaceholder('Find a setting').fill(''));
    await step('56signout', async () => { await p.getByRole('tab', { name: 'Account', exact: true }).click(); await p.getByRole('button', { name: 'Sign out' }).click(); });
    writeFileSync(`out/states/findings-${tag}.json`, JSON.stringify(found, null, 1));
    await ctx.close();
  });
