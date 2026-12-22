import { expect, sev, test, wire } from '../rig/fixtures';

test('ST-001 20 messages, then a reload: all there, in order @core', sev('S1'), async ({ app }) => {
  test.setTimeout(120_000);
  for (let i = 1; i <= 20; i++) await app.ask(`line ${i} end`);
  await app.saved();
  await app.page.reload();
  await app.ready();
  await app.openChat(/line 1 end/);
  await expect(app.asks).toHaveCount(20);
  expect((await app.asks.allTextContents()).map((t) => Number(t.match(/line (\d+)/)![1]))).toEqual(Array.from({ length: 20 }, (_, i) => i + 1));
  await expect(app.replies).toHaveCount(20);
});

test('ST-002 reload one second after the reply finished: nothing lost', sev('S1'), async ({ app }) => {
  await app.ask('quick save test');
  await app.page.waitForTimeout(1000);
  await app.page.reload();
  await app.ready();
  await app.openChat(/quick save test/);
  await expect(app.replies.last()).toContainText('Reply to: quick save test');
});

test('ST-002b reload the instant the reply finishes: nothing lost', sev('S2'), async ({ app }) => {
  await app.ask('instant save test');
  await app.page.reload();
  await app.ready();
  await app.openChat(/instant save test/);
  await expect(app.replies.last()).toContainText('Reply to: instant save test');
});

test('ST-003 refresh while it is answering: the question is kept and the chat says what happened', sev('S1'), async ({ app }) => {
  await app.send('mid-stream refresh [[slow:300,20]]');
  await expect(app.replies.last()).toContainText('w20');
  await app.page.reload();
  await app.ready();
  await app.openChat(/mid-stream refresh/);
  await expect(app.asks).toHaveCount(1);
  await app.page.waitForTimeout(4000);
  await expect(app.stop, 'nothing is running after a refresh, so it must not look like it is').toHaveCount(0);
  await expect(app.page.getByRole('button', { name: /Ask again|Retry/ }).first(), 'there must be a way to get an answer').toBeVisible();
});

test('ST-004 refresh while it is answering keeps the words already written', sev('S2'), async ({ app }) => {
  await app.send('partial words [[slow:300,20]]');
  await expect(app.replies.last()).toContainText('w40');
  await app.page.reload();
  await app.ready();
  await app.openChat(/partial words/);
  await expect(app.replies.last()).toContainText('w10', { timeout: 4000 });
});

test('ST-005 leave a chat mid-reply and come back: the reply finishes', sev('S1'), async ({ app }) => {
  await app.ask('other chat');
  await app.newChat();
  await app.send('background one [[slow:150,20]]');
  await expect(app.stop).toBeVisible();
  await app.openChat(/other chat/);
  await expect(app.replies.last()).toContainText('other chat');
  await app.page.waitForTimeout(4500);
  await app.openChat(/background one/);
  await expect(app.replies.last()).toContainText('w150');
  await expect(app.stop).toHaveCount(0);
});

test('ST-006 two tabs: a reply in one streams into the other', sev('S1'), async ({ app, open }) => {
  await app.ask('shared chat');
  await app.saved();
  const b = await open();
  await b.page.goto('/');
  await b.ready();
  await b.openChat(/shared chat/);
  await app.send('from tab one [[slow:80,20]]');
  await expect(b.asks).toHaveCount(2);
  await expect(b.replies.last()).toContainText('w80', { timeout: 15_000 });
  await expect(b.stop).toHaveCount(0);
});

test('ST-007 both tabs write to the same chat at once: no message is lost', sev('S1'), async ({ app, open }) => {
  await app.ask('tug of war');
  await app.saved();
  const b = await open();
  await b.page.goto('/');
  await b.ready();
  await b.openChat(/tug of war/);
  await expect(b.asks).toHaveCount(1);
  await Promise.all([app.send('one from A'), b.send('one from B')]);
  await app.settled();
  await b.settled();
  await app.saved();
  await app.page.reload();
  await app.ready();
  await app.openChat(/tug of war/);
  await expect(app.asks).toHaveCount(3);
  await expect(app.asks.filter({ hasText: 'one from A' })).toHaveCount(1);
  await expect(app.asks.filter({ hasText: 'one from B' })).toHaveCount(1);
});

test('ST-008 rename in one tab shows in the other; delete in one removes it from the other', sev('S2'), async ({ app, open }) => {
  await app.ask('sync title');
  await app.saved();
  const b = await open();
  await b.page.goto('/');
  await b.ready();
  await app.menu('sync title');
  await app.page.getByRole('menuitem', { name: 'Rename' }).click();
  const box = app.page.getByRole('textbox', { name: /rename|title|name/i }).first();
  await box.fill('new title here');
  await box.press('Enter');
  await b.chatsShown();
  await expect(b.chatRow(/new title here/)).toBeVisible();
  await b.openChat(/new title here/);
  await app.menu('new title here');
  await app.page.getByRole('menuitem', { name: 'Delete' }).click();
  const confirm = app.page.getByRole('dialog').getByRole('button', { name: /delete/i });
  if (await confirm.isVisible({ timeout: 1500 }).catch(() => false)) await confirm.click();
  await expect(b.chatRow(/new title here/)).toHaveCount(0);
  await expect(b.asks, 'the open copy of a deleted chat should go away too').toHaveCount(0, { timeout: 6000 });
});

test('ST-009 a second device signs in and sees every chat and the same model key', sev('S1'), async ({ app, open, browser }) => {
  await app.ask('from device one');
  await app.saved();
  const ctx = await browser.newContext({ baseURL: 'http://localhost:5480' });
  await wire(ctx);
  const b = await open(app.who, ctx);
  await b.signIn();
  await b.openChat(/from device one/);
  await expect(b.replies.last()).toContainText('Reply to: from device one');
  await b.ask('hello from device two');
  await expect(app.chatRow(/from device one/)).toBeVisible();
  await app.openChat(/from device one/);
  await expect(app.replies.last()).toContainText('hello from device two');
  await ctx.close();
});

test('ST-010 works with live sync down: the other tab catches up when looked at', sev('S2'), async ({ app, open }) => {
  await app.ask('no realtime');
  await app.saved();
  const b = await open();
  await b.page.goto('/');
  await b.ready();
  await b.openChat(/no realtime/);
  await app.page.route(/realtime/, (r) => r.abort());
  await app.who.kick();
  await app.ask('written while live was down');
  await app.saved();
  await b.page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
  await expect(b.asks).toHaveCount(2);
});

test('ST-011 Back and Forward move between chats and screens, and never leave the app @core', sev('S2'), async ({ app }) => {
  await app.ask('back one');
  await app.page.waitForTimeout(300);
  await app.newChat();
  await app.page.waitForTimeout(300);
  await app.ask('back two');
  await app.page.waitForTimeout(300);
  await app.page.getByRole('button', { name: 'Library', exact: true }).first().click();
  await app.page.waitForTimeout(300);
  await app.page.goBack();
  await expect(app.asks.first()).toContainText('back two');
  await app.page.goBack();
  await expect(app.asks).toHaveCount(0);
  await app.page.goBack();
  await expect(app.asks.first()).toContainText('back one');
  await app.page.goForward();
  await app.page.goForward();
  await expect(app.asks.first()).toContainText('back two');
});

test('ST-012 a chat can be linked to: its address is its own', sev('S3'), async ({ app }) => {
  await app.ask('link me');
  await app.page.waitForTimeout(300);
  const a = app.page.url();
  await app.newChat();
  await app.ask('link me two');
  await app.page.waitForTimeout(300);
  expect(app.page.url()).not.toBe(a);
  const other = await app.page.context().newPage();
  await other.goto(a);
  const asks = other.locator('.pnx-you, .pnx-cover');
  await expect(asks.first()).toContainText('link me', { timeout: 20_000 });
  await expect(asks).toHaveCount(1);
  expect((await asks.first().textContent())!.endsWith('link me')).toBe(true);
});

test('ST-030 a shortcut pressed while a screen is still opening is not undone', sev('S2'), async ({ app }) => {
  const p = app.page;
  // The browser holds a screen's change until it has a picture of the old one: usually a frame, here long enough to press in.
  await p.addInitScript(() => {
    (document as unknown as { startViewTransition: unknown }).startViewTransition = (update: () => void) => {
      setTimeout(update, 1500);
      return { ready: Promise.resolve(), finished: new Promise((r) => setTimeout(r, 1500)) };
    };
  });
  for (const [keys, there] of [['Control+Shift+o', app.composer], ['Control+,', p.getByRole('tab', { name: 'Account', exact: true })]] as const) {
    await p.goto('/#/library');
    await p.reload();
    await expect(p.locator('#root button').first()).toBeVisible();
    await p.keyboard.press(keys);
    await p.waitForTimeout(2500);
    await expect(there, `${keys} was undone`).toBeVisible();
  }
});
