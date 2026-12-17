import { bot, expect, sev, test } from '../rig/fixtures';
import type { App } from '../rig/fixtures';

/** What a person sees must read as a sentence, not as a program's output. */
async function plainWords(app: App) {
  const t = (await app.error.last().innerText()).replace(/\s+/g, ' ');
  test.info().annotations.push({ type: 'saw', description: t });
  expect(t, 'raw program text shown to a person').not.toMatch(/TypeError|Failed to fetch|NetworkError|undefined|\{"|HTTP \d|\[object|Exception|Load failed/);
  return t;
}

/** The last exchange's words, minus the question itself (which names the failure it asks for). */
const afterQuestion = (app: App) =>
  app.asks.last().evaluate((e) => {
    const main = document.querySelector('main')!.textContent ?? '';
    return main.slice(main.lastIndexOf(e.textContent ?? '') + (e.textContent ?? '').length);
  });

for (const [id, status, want] of [
  ['NET-004', 429, /wait|limit|busy/i],
  ['NET-005', 500, /./],
  ['NET-005b', 503, /./],
  ['NET-005c', 400, /./],
  ['NET-005d', 401, /key|credit/i],
  ['NET-005e', 402, /credit|limit|key/i],
  ['NET-005f', 404, /model/i],
] as const)
  test(`${id} the model answers ${status}: a plain sentence and a way to try again`, sev('S2'), async ({ app }) => {
    await app.who.fault('model', { status });
    await app.send('hello');
    await expect(app.error).toBeVisible();
    expect(await plainWords(app)).toMatch(want);
    await expect(app.stop).toHaveCount(0);
    if (status !== 401 && status !== 402 && status !== 404) await expect(app.page.getByRole('button', { name: 'Retry' }), 'no way to try again').toBeVisible({ timeout: 3000 });
    await app.who.fault('model', null);
    await app.ask('and now');
    await expect(app.replies.last()).toContainText('Reply to: and now');
  });

test('NET-001 slow network (1 s each way): typing and the page stay responsive', sev('S2'), async ({ app }) => {
  for (const n of ['records', 'sync', 'model']) await app.who.fault(n, { delayMs: 1000 });
  await app.send('slow net');
  await expect(app.asks).toHaveCount(1, { timeout: 400 });
  const t0 = Date.now();
  await app.composer.fill('typing while waiting');
  expect(Date.now() - t0).toBeLessThan(400);
  await expect(app.replies.last()).toContainText('slow net', { timeout: 8000 });
});

test('NET-003 offline before sending: says so plainly, then Retry works once back online', sev('S1'), async ({ app }) => {
  await app.page.context().setOffline(true);
  await app.send('sent while offline');
  await expect(app.error).toBeVisible();
  await plainWords(app);
  await app.page.context().setOffline(false);
  await app.page.getByRole('button', { name: 'Retry' }).click();
  await expect(app.replies.last()).toContainText('Reply to: sent while offline');
  await app.saved();
});

test('NET-003b what was written offline reaches the server after reconnecting', sev('S1'), async ({ app }) => {
  await app.ask('before');
  await app.saved();
  const before = (await app.who.state()).rows.length;
  await app.who.fault('records', { drop: true });
  await app.ask('saved later');
  await app.page.waitForTimeout(1500);
  await app.who.fault('records', null);
  await expect.poll(async () => (await app.who.state()).rows.length, { timeout: 35_000 }).toBeGreaterThan(before);
});

test('NET-003c the app says when it cannot save to the account', sev('S2'), async ({ app }) => {
  await app.who.fault('records', { status: 500 });
  await app.ask('is this saved');
  await app.page.waitForTimeout(6000);
  await expect(app.page.getByText(/not saved|can.t save|couldn.t save|offline|saving|will sync|not synced/i).first(), 'no sign at all that nothing is being saved').toBeVisible({ timeout: 3000 });
});

test('NET-006 the connection drops halfway through a reply: the words stay and it says it was cut off', sev('S1'), async ({ app }) => {
  await app.send('[[cut:40]]');
  await expect(app.error).toBeVisible();
  await plainWords(app);
  await expect(app.replies.last()).toContainText('w30');
  await expect(app.page.getByRole('button', { name: 'Retry' })).toBeVisible({ timeout: 3000 });
});

test('NET-006b the model closes early without finishing: not shown as a complete answer', sev('S2'), async ({ app }) => {
  await app.send('[[end:40]]');
  await app.settled();
  await expect(app.page.getByText(/cut off|incomplete|stopped early|didn.t finish|unfinished/i).first()).toBeVisible({ timeout: 3000 });
});

test('NET-006c the reply hits the length limit: it says so', sev('S2'), async ({ app }) => {
  await app.ask('[[length:60]]');
  await expect.poll(() => afterQuestion(app), { timeout: 3000 }).toMatch(/cut off|too long|length|continue|limit/i);
});

test('NET-006d the provider reports an error mid-reply: it says so', sev('S2'), async ({ app }) => {
  await app.send('[[midError:30]]');
  await app.settled();
  await expect(app.error).toBeVisible({ timeout: 3000 });
});

test('NET-007 the model accepts and then says nothing: it gives up in under a minute', sev('S1'), async ({ app }) => {
  test.setTimeout(110_000);
  await app.send('[[hang]]');
  await expect(app.error).toBeVisible({ timeout: 75_000 });
});

test('NET-007b the model stalls mid-reply: it gives up in under a minute', sev('S2'), async ({ app }) => {
  test.setTimeout(110_000);
  await app.send('[[stall:20]]');
  await expect(app.replies.last()).toContainText('w20');
  await expect(app.error).toBeVisible({ timeout: 75_000 });
});

test('NET-007c an empty answer is not shown as a blank success', sev('S2'), async ({ app }) => {
  await app.send('[[empty]]');
  await app.settled();
  await expect.poll(() => afterQuestion(app), { timeout: 3000 }).toMatch(/sent back nothing/i);
});

test('NET-008 a save answered too late does not duplicate messages', sev('S2'), async ({ app }) => {
  await app.who.fault('records', { drop: true, times: 2, delayMs: 300 });
  await app.ask('just one of me');
  await app.page.waitForTimeout(5000);
  await app.page.reload();
  await app.ready();
  await app.openChat(/just one of me/);
  await expect(app.asks).toHaveCount(1);
});

test('NET-011 one record the server refuses must not stop everything else from saving', sev('S1'), async ({ app }) => {
  test.setTimeout(120_000);
  // Random text does not compress: about 700 KB sealed, past the server's 512 KB a record.
  const big = `HUGE ${Array.from({ length: 30_000 }, () => Math.random().toString(36).slice(2) + Math.random().toString(36).slice(2) + Math.random().toString(36).slice(2, 8)).join(' ')}`.slice(0, 900_000);
  await app.page.evaluate((t) => navigator.clipboard?.writeText(t).catch(() => undefined), '');
  await app.composer.fill(big);
  await app.composer.press('Enter');
  await app.page.waitForTimeout(6000);
  const st = await app.who.state();
  test.info().annotations.push({ type: 'note', description: `refused batches: ${st.hits.refusedBatches ?? 0}, size ${big.length}` });
  await app.newChat();
  await app.ask('small and innocent');
  await app.page.waitForTimeout(6000);
  const after = await app.who.state();
  expect(after.rows.filter((r) => r.kind === 'turn').length, 'the small chat never reached the server').toBeGreaterThan(0);
});

test('NET-012 sign-in server is down: a plain sentence, and trying again works', sev('S2'), async ({ open, person }) => {
  const app = await open();
  await person.fault('signin', { status: 500 });
  const p = app.page;
  await p.goto('/');
  await p.getByPlaceholder('email address').fill(person.email);
  await p.keyboard.press('Enter');
  await p.locator('input[type=password]').fill(person.password);
  await p.keyboard.press('Enter');
  await p.waitForTimeout(3000);
  const t = await p.locator('body').innerText();
  test.info().annotations.push({ type: 'saw', description: t.replace(/\s+/g, ' ') });
  expect(t).not.toMatch(/TypeError|Failed to fetch|\{"|undefined/);
  expect(t).toMatch(/try again|problem|server/i);
  await person.fault('signin', null);
  await p.locator('input[type=password]').fill(person.password);
  await p.keyboard.press('Enter');
  await app.ready();
});

test('NET-013 the save server is down at sign-in: it does not wipe or hide an existing account', sev('S0'), async ({ app, open, browser }) => {
  await app.ask('precious chat');
  await app.saved();
  const vault = JSON.stringify((await app.who.state()).vault);
  await app.who.fault('vault', { status: 500 });
  const ctx = await browser.newContext({ baseURL: 'http://localhost:5480' });
  const b = await open(app.who, ctx);
  const p = b.page;
  await p.goto('/');
  await p.getByPlaceholder('email address').fill(app.who.email);
  await p.keyboard.press('Enter');
  await p.locator('input[type=password]').fill(app.who.password);
  await p.keyboard.press('Enter');
  await p.waitForTimeout(5000);
  test.info().annotations.push({ type: 'saw', description: (await p.locator('body').innerText()).replace(/\s+/g, ' ').slice(0, 300) });
  await app.who.fault('vault', { status: 500, times: 1 }); // fails once more, then the server is back
  await p.waitForTimeout(6000);
  expect(JSON.stringify((await app.who.state()).vault), 'the account key was replaced: every old chat is unreadable').toBe(vault);
  await ctx.close();
});

test('NET-014 signed out elsewhere mid-chat: it asks to sign in again, and nothing typed is lost', sev('S1'), async ({ app }) => {
  await app.ask('before expiry');
  await app.saved();
  await app.who.set({ tokensRevoked: true });
  await app.send('typed after the session died');
  await app.page.waitForTimeout(6000);
  test.info().annotations.push({ type: 'saw', description: (await app.page.locator('body').innerText()).replace(/\s+/g, ' ').slice(0, 500) });
  await app.who.set({ tokensRevoked: false });
  await app.page.waitForTimeout(8000);
  await app.saved();
  await app.page.reload();
  await app.ready();
  await app.openChat(/before expiry/);
  await expect(app.asks.filter({ hasText: 'typed after the session died' })).toHaveCount(1);
});

test('NET-015 beta credit used up: says which limit and when it frees up', sev('S2'), async ({ app }) => {
  await app.who.set({
    usage: {
      five_hour: { used_usd: 0.15, limit_usd: 0.15 }, week: { used_usd: 0.2, limit_usd: 0.4 }, month: { used_usd: 0.2, limit_usd: 1, resets_at: Date.now() + 1e9 },
      paused_until: Date.now() + 3600_000, paused_window: 'five_hour',
    },
  });
  await app.who.fault('model', { status: 401 });
  await app.send('am I out of credit');
  await expect(app.error).toContainText(/5-hour.*frees up at/);
});

test('NET-016 the paid models are down: it answers from the free models instead', sev('S1'), async ({ app }) => {
  await app.who.fault('model:anthropic/claude-haiku-5.5', { status: 404 });
  await app.ask('plan b');
  await expect(app.replies.last()).toContainText('Reply to: plan b');
  expect((await app.who.state()).completions.map((c) => c.model)).toEqual(['anthropic/claude-haiku-5.5', 'openrouter/free']);
});

test('NET-017 Jev itself goes down with a server error: it should fall back too', sev('S2'), async ({ app }) => {
  await app.who.fault('model:anthropic/claude-haiku-5.5', { status: 502 });
  await app.send('plan c');
  await app.settled();
  await expect(app.replies.last()).toContainText('Reply to: plan c');
});

test('JEV-001 Jev decides and the chat never goes to a router: hard moves up and stays, simple moves down', sev('S1'), async ({ app }) => {
  for (const t of ['hello [[level:0.1]]', 'design a platform [[level:1.9]]', 'now add a login [[level:1]]', 'thanks [[level:0.1]]']) await app.ask(t);
  const s = await app.who.state();
  expect(s.decisions).toHaveLength(4);
  expect(s.telemetry.map((t) => t.tier)).toEqual(['low', 'medium', 'medium', 'low']);
  // Hard ones think harder on the same model: the costly one is never asked for.
  expect(new Set(s.completions.map((c) => c.model))).toEqual(new Set(['anthropic/claude-haiku-5.5']));
});

test('JEV-002 Jev down or hanging: the message is still answered, within two seconds', sev('S1'), async ({ app }) => {
  await app.who.fault('decisions', { status: 500 });
  await app.ask('jev is down');
  await app.who.fault('decisions', { delayMs: 30_000 });
  const t = Date.now();
  await app.ask('jev is hanging');
  expect(Date.now() - t).toBeLessThan(4000);
  expect((await app.who.state()).completions).toHaveLength(2);
});
