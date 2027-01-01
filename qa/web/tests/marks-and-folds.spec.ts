/* What is folded away is found, and what is marked reaches the model (frontend/src/app/useFold.ts, markers.ts, web/marked.ts). */
import { App, Person, bot, expect, test, wire } from '../rig/fixtures';
test('ctrl+f opens the fold, and a mark reaches the model', async ({ browser }) => {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, baseURL: 'http://localhost:5480' });
  await wire(ctx);
  const who = new Person(`find${Math.random().toString(36).slice(2, 7)}@rig.test`);
  const long = `${Array.from({ length: 40 }, (_, i) => `Line ${i + 1} of what I pasted into the chat.`).join('\n')}\nThe word is marmalade.`;
  await who.set({ script: { [long]: bot('Take the **overnight** train. It costs 3,200.') } });
  const p = await ctx.newPage();
  const app = new App(p, who);
  await app.signIn();
  await app.newChat();
  await app.ask(long);
  const all = p.getByRole('button', { name: 'Show all' });
  await expect(all).toBeVisible();
  // Searched for, the words in the fold are on the screen.
  await p.keyboard.press('Control+f');
  await p.keyboard.type('marmalade');
  await expect(p.getByRole('button', { name: 'Show less' })).toBeVisible();
  await p.waitForTimeout(900);
  const y = await p.evaluate(() => {
    const words = [...document.querySelectorAll('.pnx-you-words')].at(-1)!;
    const t = document.createTreeWalker(words, NodeFilter.SHOW_TEXT).nextNode() as Text;
    const r = document.createRange();
    const at = t.data.indexOf('marmalade');
    r.setStart(t, at);
    r.setEnd(t, at + 9);
    return r.getBoundingClientRect().top;
  });
  expect(y).toBeGreaterThan(50);
  expect(y).toBeLessThan(700);
  await p.keyboard.press('Escape');
  // Mark a word in the reply, and ask: the model is told.
  await p.locator('[data-reply] strong').dblclick();
  await p.getByRole('button', { name: 'Mark', exact: true }).click();
  await p.waitForTimeout(600);
  await app.ask('What did I mark?');
  const sent = (await who.state()).completions.filter((c) => JSON.stringify(c.messages).includes('What did I mark?'));
  const last = JSON.stringify(sent.at(-1)!.messages.at(-1));
  expect(last).toContain('overnight');
  expect(last).toContain('they have marked these words');
  await ctx.close();
});
