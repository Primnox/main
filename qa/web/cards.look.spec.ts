/* Pictures of the cards a model designs, on Primnox Web: CARDS=1 npx playwright test -c look.config.ts
   Safari's engine for the phone, since that is where a layout breaks first. */
import { devices, expect } from '@playwright/test';
import { App, Person, bot, test, wire } from './rig/fixtures';

const fence = (cards: unknown) => '```cards\n' + JSON.stringify(cards) + '\n```';
const script = {
  'When should I leave for my flight?': bot(
    fence([
      { title: 'Domestic flight', big: '3:30 pm', text: 'At the airport around 4:30, two hours before.', rows: [['Flight', '6:40 pm, Friday'], ['Drive', '45 min']], colour: 'teal', buttons: ['It is international'] },
      { title: 'International flight', big: '2:30 pm', text: 'Three hours before.', colour: 'lavender' },
    ]),
  ),
  'It is international': bot('Then leave by 2:30 pm.'),
  'Plan my Saturday': bot(
    fence([
      { title: 'Saturday in the old city', colour: 'amber', drawing: 'calendar', rows: [['7:30', 'Golconda Fort, before the sun gets strong'], ['12:30', 'Lunch near Charminar, then walk to the four bazaars behind it'], ['17:30', 'Salar Jung Museum']] },
      { title: 'Where it goes', colour: 'bone', bars: [['Food', 900, '₹900'], ['Tickets', 250, '₹250'], ['Autos', 400, '₹400']] },
      { title: 'Before you go', colour: 'clay', list: [{ text: 'Charge the phone', done: true }, { text: 'Carry cash for autos', done: false }] },
    ]),
  ),
  'How did I do in my exams?': bot('Good overall.\n\n' + fence({ title: 'Your average', big: '78.75%', text: 'English and physics carry you. Chemistry pulls it down.', colour: 'lavender', drawing: 'lessons', buttons: ['Help me with chemistry', 'Show each subject'] })),
};

const { defaultBrowserType: _, ...iphone } = devices['iPhone 15'];
for (const [name, use] of [['desk', { viewport: { width: 1280, height: 860 } }], ['iphone', iphone]] as const)
  for (const light of [false, true])
    test(`${name}-${light ? 'light' : 'dark'}`, async ({ playwright }) => {
      test.setTimeout(120_000);
      const browser = await playwright[name === 'iphone' ? 'webkit' : 'chromium'].launch();
      const ctx = await browser.newContext({ ...use, viewport: { width: 1280, height: 860 }, baseURL: 'http://localhost:5480' });
      await wire(ctx);
      const who = new Person(`cards${light ? 'l' : 'd'}${name[0]}${Math.random().toString(36).slice(2, 5)}@rig.test`);
      await who.set({ script });
      const p = await ctx.newPage();
      const errors: string[] = [];
      p.on('pageerror', (e) => errors.push(e.message));
      const app = new App(p, who);
      await app.signIn();
      if (light) {
        await app.settings('Appearance');
        await p.getByText('Light', { exact: true }).first().click();
        await p.waitForTimeout(500);
      }
      let n = 0;
      for (const q of ['When should I leave for my flight?', 'Plan my Saturday', 'How did I do in my exams?']) {
        await p.setViewportSize({ width: 1280, height: 860 });
        await app.newChat();
        await app.ask(q);
        await expect(p.locator('.pnx-card').first()).toBeVisible();
        await p.setViewportSize(use.viewport);
        await p.waitForTimeout(1400);
        await p.locator('.pnx-cards').scrollIntoViewIfNeeded();
        // Nothing may reach past the screen, or be cut inside its tile.
        const over = await p.evaluate(() => {
          const out = [document.documentElement.scrollWidth > innerWidth + 1 ? 'page' : ''];
          for (const e of document.querySelectorAll('.pnx-card-words, .pnx-card-words *')) if (e.scrollWidth > e.clientWidth + 2 && getComputedStyle(e).display !== 'inline' && !e.matches('.pnx-hidden-words')) out.push(`${e.className || e.tagName}: ${e.textContent?.slice(0, 30)}`);
          return out.filter(Boolean);
        });
        expect.soft(over, q).toEqual([]);
        const small = await p.evaluate(() => [...document.querySelectorAll('.pnx-card-do button')].filter((b) => b.getBoundingClientRect().height < 38).map((b) => b.textContent));
        expect.soft(small, 'large enough to press').toEqual([]);
        await p.screenshot({ path: `out/cards/${name}-${light ? 'light' : 'dark'}-${++n}.png` });
      }
      await p.setViewportSize({ width: 1280, height: 860 });
      await app.newChat();
      await app.ask('When should I leave for my flight?');
      await p.setViewportSize(use.viewport);
      await p.getByRole('button', { name: 'It is international' }).last().click();
      await expect(p.getByText('Then leave by 2:30 pm.')).toBeVisible();
      expect(errors).toEqual([]);
      await browser.close();
    });
