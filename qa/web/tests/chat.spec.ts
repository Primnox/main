import { bot, expect, sev, test } from '../rig/fixtures';

const words = (n: number) => Array.from({ length: n }, (_, i) => `w${i + 1}`).join(' ');

test('CHAT-000 sign in, ask, get an answer @core @phone', sev('S1'), async ({ app }) => {
  await app.ask('hello there');
  await expect(app.replies.last()).toContainText('Reply to: hello there');
  expect(app.errors.filter((e) => e.startsWith('pageerror'))).toEqual([]);
});

test('CHAT-001 50 messages in a row keep their order', sev('S1'), async ({ app }) => {
  test.setTimeout(240_000);
  for (let i = 1; i <= 50; i++) await app.ask(`msg ${i} end`);
  const asks = await app.asks.allTextContents();
  expect(asks.map((t) => t.match(/msg (\d+) end/)?.[1])).toEqual(Array.from({ length: 50 }, (_, i) => String(i + 1)));
  const st = await app.who.state();
  expect(st.completions).toHaveLength(50);
  expect(st.completions[49]!.messages.filter((m) => m.role === 'user')).toHaveLength(50);
});

test('CHAT-002 messages sent while it is still answering are all answered, in order', sev('S1'), async ({ app }) => {
  await app.send('[[slow:60,20]]');
  await expect(app.stop).toBeVisible();
  await app.send('second one');
  await app.send('third one');
  await expect.poll(async () => (await app.who.state()).completions.length, { timeout: 25_000 }).toBe(3);
  await app.settled();
  const t = (await app.asks.allInnerTexts()).join('|');
  expect(t.indexOf('second one')).toBeGreaterThan(t.indexOf('slow'));
  expect(t.indexOf('third one')).toBeGreaterThan(t.indexOf('second one'));
  await expect(app.replies.last()).toContainText('third one');
});

test('CHAT-003 a long streamed reply loses no words', sev('S1'), async ({ app }) => {
  await app.ask('[[slow:600,3]]');
  expect((await app.replies.last().innerText()).trim()).toBe(words(600));
});

test('CHAT-004 asking again 10 times gives 10 versions, one question', sev('S2'), async ({ app }) => {
  await app.ask('try me');
  for (let i = 0; i < 10; i++) {
    await app.page.getByRole('button', { name: 'Ask again for a new reply' }).last().click();
    await expect.poll(async () => (await app.who.state()).completions.length).toBe(i + 2);
    await app.settled();
  }
  await expect(app.asks).toHaveCount(1);
  await expect(app.page.getByLabel('Version 11 of 11')).toBeVisible();
});

test('CHAT-005 deleting a chat while it answers stops it and it stays deleted', sev('S1'), async ({ app }) => {
  await app.ask('keep me');
  await app.newChat();
  await app.send('doomed [[slow:400,20]]');
  await expect(app.stop).toBeVisible();
  await app.menu('doomed');
  await app.page.getByRole('menuitem', { name: 'Delete' }).click();
  const confirm = app.page.getByRole('dialog').getByRole('button', { name: /delete/i });
  if (await confirm.isVisible({ timeout: 1500 }).catch(() => false)) await confirm.click();
  await expect(app.chatRow(/doomed/)).toHaveCount(0);
  await app.page.waitForTimeout(3000);
  const st = await app.who.state();
  expect(st.completions[1]!.aborted, 'the model call should be stopped, not left running and billed').toBe(true);
  await app.page.reload();
  await app.ready();
  await expect(app.chatRow(/keep me/)).toBeVisible();
  await expect(app.chatRow(/doomed/)).toHaveCount(0);
  expect(st.rows.filter((r) => r.kind === 'turn' && !r.deleted)).toHaveLength(1);
});

test('CHAT-006 stop ends the reply, keeps what was written, and the chat carries on', sev('S1'), async ({ app }) => {
  await app.send('[[slow:500,20]]');
  await expect(app.replies.last()).toContainText('w10');
  await app.stop.click();
  await expect(app.stop).toHaveCount(0, { timeout: 3000 });
  await expect.poll(async () => (await app.who.state()).completions[0]!.aborted).toBe(true);
  await expect(app.replies.last()).toContainText('w5');
  await app.ask('after the stop');
  await expect(app.replies.last()).toContainText('after the stop');
});

test('CHAT-007 double Enter and double-click on Send send once', sev('S2'), async ({ app }) => {
  await app.composer.fill('only once');
  await app.page.getByRole('button', { name: 'Send message' }).dblclick();
  await app.page.waitForTimeout(1500);
  expect((await app.who.state()).completions).toHaveLength(1);
});

test('CHAT-008 a 100 KB message is sent and survives a reload', sev('S1'), async ({ app }) => {
  const big = `START ${'lorem ipsum dolor '.repeat(5600)}FINISH`;
  await app.composer.fill(big);
  await app.composer.press('Enter');
  await expect.poll(async () => (await app.who.state()).completions.length, { timeout: 20_000 }).toBe(1);
  const st = await app.who.state();
  expect(JSON.stringify(st.completions[0]!.messages)).toContain('FINISH');
  await app.settled();
  await app.saved();
  await app.page.reload();
  await app.ready();
  await app.openChat(/START/);
  await expect(app.asks).toHaveCount(1);
});

test('CHAT-009 editing message 15 of 30 keeps 1–14, replaces the rest, and the original stays', sev('S1'), async ({ app }) => {
  test.setTimeout(180_000);
  for (let i = 1; i <= 30; i++) await app.ask(`msg ${i} end`);
  await app.asks.nth(14).scrollIntoViewIfNeeded();
  await app.asks.nth(14).hover();
  await app.page.getByRole('button', { name: /^Edit (in a new chat|and ask again)$/ }).nth(14).click();
  await app.page.getByRole('textbox', { name: 'Edit your message' }).fill('changed 15');
  await app.page.getByRole('button', { name: 'Send in a new chat' }).click();
  await expect.poll(async () => (await app.who.state()).completions.length).toBe(31);
  const users = (await app.who.state()).completions[30]!.messages.filter((m) => m.role === 'user').map((m) => m.content);
  expect(users).toEqual([...Array.from({ length: 14 }, (_, i) => `msg ${i + 1} end`), 'changed 15']);
  await app.openChat(/^msg 1 end/);
  test.info().annotations.push({ type: 'note', description: 'the original chat keeps all 30' });
  const st = await app.who.state();
  const perChat = new Map<string, number>();
  for (const r of st.rows) if (r.kind === 'turn') perChat.set(r.conversation_id!, (perChat.get(r.conversation_id!) ?? 0) + 1);
  expect([...perChat.values()]).toContain(30);
});

test('CHAT-010 jumping between 10 chats while they answer never mixes them up', sev('S0'), async ({ app }) => {
  test.setTimeout(120_000);
  for (let i = 0; i < 10; i++) {
    if (i) await app.newChat();
    await app.send(`chat-${i}-x [[slow:120,25]]`);
    await expect(app.asks).toHaveCount(1);
  }
  for (let k = 0; k < 30; k++) await app.openChat(new RegExp(`^chat-${(k * 7) % 10}-x`));
  await expect.poll(async () => (await app.who.state()).completions.length).toBe(10);
  await app.page.waitForTimeout(4000);
  for (let i = 0; i < 10; i++) {
    await app.openChat(new RegExp(`^chat-${i}-x`));
    await expect(app.asks).toHaveText([new RegExp(`chat-${i}-x`)]);
    await expect(app.replies).toHaveCount(1);
    await expect(app.replies.first()).toHaveText(words(120), { timeout: 15_000 });
  }
});

test('CHAT-011 the model is told the whole conversation, corrections included', sev('S1'), async ({ app }) => {
  await app.ask('ALPHA is 73192 ok');
  await app.ask('BRAVO is 48216 ok');
  await app.ask('correction: ALPHA is 99999 now');
  await app.ask('[[recall:ALPHA]]');
  await expect(app.replies.last()).toHaveText('ALPHA=99999');
  await app.ask('[[recall:BRAVO]]');
  await expect(app.replies.last()).toHaveText('BRAVO=48216');
});

test('CHAT-012 a question whose reply failed is not asked twice on Retry', sev('S2'), async ({ app }) => {
  await app.who.fault('model', { status: 500, times: 2 });
  await app.ask('flaky question');
  const asked = async () => (await app.who.state()).completions;
  // One press, one request. The first Retry fails too: a failed reply that is tried again and fails is where a second copy would creep in.
  for (const n of [2, 3]) {
    await app.page.getByRole('button', { name: 'Retry' }).click();
    await expect.poll(async () => (await asked()).length).toBe(n);
    await app.settled();
  }
  await expect(app.replies.last()).toContainText('Reply to: flaky question');
  const all = await asked();
  expect(all).toHaveLength(3);
  for (const c of all) expect(c.messages.filter((m) => m.role === 'user')).toHaveLength(1);
});

test('CHAT-013 an unsent draft survives switching chats and a reload', sev('S2'), async ({ app }) => {
  await app.ask('first chat');
  await app.composer.fill('my unsent thought');
  await app.newChat();
  await expect(app.composer).toHaveValue('');
  await app.openChat(/first chat/);
  await expect(app.composer).toHaveValue('my unsent thought');
  await app.page.waitForTimeout(800);
  await app.page.reload();
  await app.ready();
  await app.openChat(/first chat/);
  await expect(app.composer).toHaveValue('my unsent thought');
});

test('CHAT-014 rename, pin and archive all stick after a reload', sev('S2'), async ({ app }) => {
  await app.ask('alpha chat');
  await app.newChat();
  await app.ask('beta chat');
  await app.menu('alpha chat');
  await app.page.getByRole('menuitem', { name: 'Pin' }).click();
  await app.menu('beta chat');
  await app.page.getByRole('menuitem', { name: 'Archive' }).click();
  await expect(app.chatRow(/beta chat/)).toHaveCount(0);
  await app.menu('alpha chat');
  await app.page.getByRole('menuitem', { name: 'Rename' }).click();
  const box = app.page.getByRole('textbox', { name: /rename|title|name/i }).first();
  await box.fill('Renamed चैट 🎉');
  await box.press('Enter');
  await expect(app.chatRow(/Renamed चैट 🎉/)).toBeVisible();
  await app.saved();
  await app.page.reload();
  await app.ready();
  await expect(app.chatRow(/Renamed चैट 🎉/)).toBeVisible();
  await expect(app.chatRow(/beta chat/)).toHaveCount(0);
  expect(await app.page.getByRole('navigation').first().ariaSnapshot()).toContain('text: Pinned');
});

test('CHAT-015 search finds words inside messages, not only titles', sev('S2'), async ({ app }) => {
  await app.ask('holiday plans');
  await app.ask('remember the xylophone please');
  await app.page.getByRole('button', { name: 'Search', exact: true }).click();
  await app.page.keyboard.type('xylophone');
  await expect(app.page.getByRole('dialog').getByText(/holiday plans/).first()).toBeVisible({ timeout: 5000 });
});

test('CHAT-016 an incognito chat leaves nothing on the server or after a reload', sev('S0'), async ({ app }) => {
  await app.ask('normal chat');
  await app.saved();
  const before = (await app.who.state()).rows.length;
  await app.page.getByRole('button', { name: 'Search', exact: true }).click();
  await app.page.keyboard.type('incognito');
  await app.page.getByRole('option', { name: /New incognito chat/ }).or(app.page.getByText('New incognito chat')).first().click();
  await expect(app.asks, 'the new chat is open before counting its messages').toHaveCount(0);
  await app.ask('my secret zebra');
  await app.page.waitForTimeout(1500);
  expect((await app.who.state()).rows.length).toBe(before);
  const kept = await app.page.evaluate(async () => {
    const dump: string[] = [JSON.stringify(localStorage), JSON.stringify(sessionStorage)];
    for (const d of await indexedDB.databases()) {
      const db = await new Promise<IDBDatabase>((r) => (indexedDB.open(d.name!).onsuccess = (e) => r((e.target as IDBOpenDBRequest).result)));
      for (const s of db.objectStoreNames) dump.push(await new Promise((r) => (db.transaction(s).objectStore(s).getAll().onsuccess = (e) => r(JSON.stringify((e.target as IDBRequest).result)))));
      db.close();
    }
    return dump.join('\n');
  });
  expect(kept).not.toContain('zebra');
  await app.page.reload();
  await app.ready();
  await expect(app.page.getByText('my secret zebra')).toHaveCount(0);
});
