/* Your own commands, tables you can use, changing a reply, carrying on elsewhere, the map, swipes and undo. */
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { App, bot, expect, test, wire } from '../rig/fixtures';
import type { Page } from '@playwright/test';

const shot = (p: Page, name: string) => (process.env.OUT ? p.screenshot({ path: `${process.env.OUT}/${name}.png` }) : Promise.resolve());
const TABLE = 'Here.\n\n| City | Days | Cost |\n|-|-:|-:|\n| Goa | 3 | $1,200 |\n| Agra | 1 | $90 |\n| Leh | 10 | $2,050 |';

test('EX-001 make a command from "/", use it, and it is there after a reload', async ({ app }) => {
  const p = app.page;
  await app.composer.fill('/');
  await p.getByRole('option', { name: /New command/ }).click();
  const box = p.getByRole('dialog', { name: 'New command' });
  await box.getByRole('textbox', { name: 'Name' }).fill('Stand Up');
  await box.getByRole('textbox', { name: 'What it writes' }).fill('Write my standup from: ');
  await expect(box.getByText('Type /stand-up in the message box to use it.')).toBeVisible();
  await shot(p, 'command-dialog');
  await box.getByRole('button', { name: 'Save' }).click();
  await expect(box).toHaveCount(0);
  await app.saved();
  await p.reload();
  await app.ready();
  await app.composer.fill('/sta');
  await expect(p.getByRole('option', { name: /stand-up/ })).toBeVisible();
  await shot(p, 'command-list');
  await app.composer.press('Enter');
  await expect(app.composer).toHaveValue('Write my standup from: ');
  await app.composer.fill('');
  await app.settings('General');
  await p.getByRole('button', { name: 'Delete /stand-up' }).scrollIntoViewIfNeeded();
  await shot(p, 'command-settings');
  await p.getByRole('button', { name: 'Delete /stand-up' }).click();
  await p.getByRole('button', { name: 'Undo', exact: true }).click();
  await expect(p.getByText('/stand-up', { exact: true })).toBeVisible();
});

test('EX-002 a table sorts, copies and saves as CSV', async ({ app }) => {
  const p = app.page;
  await app.ask(`costs ${bot(TABLE)}`);
  const first = () => app.replies.last().locator('tbody tr td:first-child').allTextContents();
  await p.getByRole('columnheader', { name: 'Cost' }).getByRole('button').click();
  expect(await first()).toEqual(['Agra', 'Goa', 'Leh']);
  await shot(p, 'table');
  const [file] = await Promise.all([p.waitForEvent('download'), p.getByRole('button', { name: 'Download as CSV' }).click()]);
  expect(file.suggestedFilename()).toBe('table.csv');
  expect(readFileSync(await file.path(), 'utf8').trim().split(/\r\n/)[1]).toBe('Agra,1,$90');
});

test('EX-003 a shorter reply is a new version, and the old one is an arrow away', async ({ app }) => {
  const p = app.page;
  await app.ask('tell me about tides');
  await p.getByRole('button', { name: 'Change this reply' }).click();
  await shot(p, 'change-menu');
  await p.getByRole('menuitem', { name: 'Shorter' }).click();
  await expect(p.getByLabel('Version 2 of 2')).toBeVisible();
  await app.settled();
  await p.getByRole('button', { name: 'Previous version' }).click();
  await expect(p.getByLabel('Version 1 of 2')).toBeVisible();
});

test('EX-004 carry on in a new chat from an older reply', async ({ app }) => {
  const p = app.page;
  for (const q of ['one', 'two', 'three']) await app.ask(q);
  await p.locator('.pnx-turn').nth(1).hover();
  await p.getByRole('button', { name: 'Continue in a new chat from here' }).nth(1).click();
  await expect(app.asks).toHaveCount(2);
  await expect(app.chatRow(/one \(continued\)/)).toBeVisible();
  await app.ask('a different three');
  await expect(app.asks).toHaveCount(3);
  await app.saved();
  await p.reload();
  await app.ready();
  await expect(app.asks).toHaveCount(3);
  await app.openChat(/^one$/);
  await expect(app.asks.last()).toContainText('three');
});

test('EX-005 the map goes to a question, and find opens from the menu', async ({ app }) => {
  const p = app.page;
  for (let i = 1; i <= 5; i++) await app.ask(`question ${i} ${bot(Array.from({ length: 14 }, (_, k) => `Line ${k} of ${i}`).join('\n\n'))}`);
  const map = p.getByRole('navigation', { name: 'Your messages in this chat' });
  await shot(p, 'map-rest');
  await map.hover();
  await p.waitForTimeout(400);
  await shot(p, 'map-open');
  await map.getByRole('button', { name: /question 2/ }).click();
  await expect(app.asks.nth(1)).toBeInViewport();
  await expect(map.locator('[aria-current]')).toContainText('question 2');
  await p.locator('main').getByRole('button', { name: /question 1/ }).first().click();
  await p.getByRole('menuitem', { name: 'Find in chat' }).click();
  await expect(p.getByRole('textbox', { name: 'Find in this conversation' })).toBeFocused();
  await p.keyboard.type('Line 3 of 4');
  await expect(p.getByText('1 of 1', { exact: true })).toBeVisible();
});

test('EX-006 archive can be undone', async ({ app }) => {
  const p = app.page;
  await app.ask('keep me');
  await app.menu('keep me');
  await p.getByRole('menuitem', { name: 'Archive' }).click();
  await expect(app.chatRow('keep me')).toHaveCount(0);
  await p.waitForTimeout(400);
  await shot(p, 'undo');
  await p.getByRole('button', { name: 'Undo', exact: true }).click();
  await expect(app.chatRow('keep me')).toBeVisible();
  await expect(app.asks).toHaveText(/keep me/);
});

test('EX-007 swipe opens and closes the sidebar, but not over a wide table @phone', async ({ app }, info) => {
  test.skip(info.project.name !== 'phone');
  const p = app.page;
  await app.ask(`wide ${bot('| a | b | c | d | e | f | g |\n|-|-|-|-|-|-|-|\n| 1000000 | 1000000 | 1000000 | 1000000 | 1000000 | 1000000 | 1000000 |\n\nAfter it.')}`);
  const cdp = await p.context().newCDPSession(p);
  const swipe = async (x0: number, x1: number, y: number) => {
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: x0, y }] });
    for (let i = 1; i <= 8; i++) {
      await cdp.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: x0 + ((x1 - x0) * i) / 8, y }] });
      await p.waitForTimeout(16);
    }
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
  };
  const bar = p.getByRole('dialog', { name: 'Sidebar' });
  const t = (await p.locator('table').boundingBox())!;
  await swipe(60, 260, t.y + t.height / 2);
  await p.waitForTimeout(300);
  await expect(bar).toHaveCount(0);
  await swipe(60, 260, 480);
  await expect(bar).toBeVisible();
  await swipe(250, 60, 480);
  await expect(bar).toHaveCount(0);
  await shot(p, 'phone-footer');
});

test('EX-008 your instructions for every chat reach the model', async ({ app }) => {
  const p = app.page;
  await app.settings('General');
  await p.getByRole('textbox', { name: 'Your instructions' }).fill('Always answer in verse.');
  await p.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(p.getByText('Saved. Used from your next message.')).toBeVisible();
  await p.getByRole('button', { name: 'New chat', exact: true }).first().click();
  const sent = p.waitForRequest((r) => r.url().includes('/chat/completions') && (r.postData() ?? '').includes('say hi there'));
  await app.send('say hi there');
  expect((await sent).postData()).toContain('Always answer in verse.');
});

test('EX-009 a chat you left shows it is replying, then that it has a new reply', async ({ app }) => {
  const p = app.page;
  await app.ask('first chat');
  await app.newChat();
  await app.send('slow one [[slow:40,90]]');
  await expect(app.stop).toBeVisible();
  await app.openChat('first chat');
  await expect(p.getByRole('img', { name: 'Replying' })).toBeVisible();
  await shot(p, 'replying');
  await expect(p.getByRole('img', { name: 'New reply' })).toBeVisible({ timeout: 20_000 });
  await app.openChat(/slow one/);
  await expect(p.getByRole('img', { name: 'New reply' })).toHaveCount(0);
});

test('EX-010 searching for words said in a chat lands on them', async ({ app }) => {
  const p = app.page;
  await app.ask(`long answer ${bot(Array.from({ length: 40 }, (_, i) => (i === 3 ? 'The purple heron nests here.' : `Paragraph ${i}`)).join('\n\n'))}`);
  await app.newChat();
  await app.ask('something else');
  await p.keyboard.press('Control+k');
  await p.getByRole('searchbox', { name: /^Search chats/ }).fill('purple heron');
  await p.getByRole('option', { name: /long answer/ }).click();
  await expect(p.getByRole('textbox', { name: 'Find in this conversation' })).toHaveValue('purple heron');
  await expect(p.getByText('The purple heron nests here.')).toBeInViewport();
  await p.waitForTimeout(600);
  await shot(p, 'search-land');
});

test('EX-011 a reply saved to the Library is there under its own title', async ({ app }) => {
  const p = app.page;
  await app.ask(`save this ${bot('## Packing list\n\n- socks\n- hat')}`);
  await p.getByRole('button', { name: 'Copy or save' }).click();
  await p.getByRole('menuitem', { name: 'Save to Library' }).click();
  await expect(p.getByRole('button', { name: 'Close artifact' })).toBeVisible();
  await app.saved();
  await p.reload();
  await app.ready();
  await p.getByRole('button', { name: 'Library', exact: true }).first().click();
  await p.getByRole('tab', { name: 'Artifacts' }).click();
  await expect(p.getByText('Packing list').first()).toBeVisible();
  await shot(p, 'saved');
});

test('EX-012 larger text: the chat grows, nothing spills, and it stays after a reload @phone', async ({ app }) => {
  const p = app.page;
  await app.ask(`size ${bot('## A heading\n\nSome words to read.\n\n| a | b |\n|-|-|\n| 1 | 2 |')}`);
  const px = () => app.replies.last().locator('p').first().evaluate((e) => parseFloat(getComputedStyle(e).fontSize));
  const td = () => p.locator('td').first().evaluate((e) => parseFloat(getComputedStyle(e).fontSize));
  const [normal, cell] = [await px(), await td()];
  expect(normal).toBeGreaterThanOrEqual(16);
  const side = p.getByRole('button', { name: 'Show sidebar' });
  if (await side.isVisible()) await side.click();
  await app.settings('Appearance');
  await p.getByRole('radio', { name: 'Larger' }).click();
  await shot(p, `text-size-${test.info().project.name}`);
  await p.goBack();
  await expect.poll(px).toBeCloseTo(normal * 1.3, 1);
  await p.reload();
  await app.ready();
  await expect.poll(px).toBeCloseTo(normal * 1.3, 1);
  expect(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
  expect(await td()).toBeCloseTo(cell * 1.3, 1);
  await shot(p, `text-larger-${test.info().project.name}`);
});

test('EX-013 double-click renames, several archive at once and come back, files light up the chat', async ({ app }) => {
  const p = app.page;
  await app.ask('alpha');
  await app.newChat();
  await app.ask('beta');
  await app.chatsShown();
  await app.chatRow('alpha').dblclick();
  const d = p.getByRole('dialog', { name: 'Rename chat' });
  await d.getByRole('textbox').fill('Alpha renamed');
  await d.getByRole('button', { name: 'Save' }).click();
  await expect(app.chatRow('Alpha renamed')).toBeVisible();
  await p.getByRole('button', { name: 'Chat list options' }).click();
  await p.getByRole('menuitem', { name: 'Select chats' }).click();
  await p.getByRole('button', { name: 'Select all' }).click();
  await shot(p, 'select');
  await p.getByRole('toolbar', { name: 'Selected chats' }).getByRole('button', { name: 'Archive' }).click();
  await expect(p.getByText('2 chats archived.')).toBeVisible();
  await p.getByRole('button', { name: 'Undo', exact: true }).click();
  await app.chatsShown();
  await expect(app.chatRow('Alpha renamed')).toBeVisible();
  await expect(app.chatRow('beta')).toBeVisible();
  await app.openChat('beta');
  const drag = (type: string) =>
    p.evaluate((type) => {
      const t = new DataTransfer();
      t.items.add(new File(['hello'], 'dropped.txt', { type: 'text/plain' }));
      document.querySelector('.pnx-composer')!.dispatchEvent(new DragEvent(type, { bubbles: true, cancelable: true, dataTransfer: t }));
    }, type);
  await drag('dragover');
  await expect(p.getByText('Drop to attach')).toBeVisible();
  await p.waitForTimeout(300);
  await shot(p, 'drop');
  await drag('drop');
  await expect(p.getByText('Drop to attach')).toHaveCount(0);
  await expect(p.getByText('dropped.txt').first()).toBeVisible();
});

test('EX-014 projects: make one, drag a chat in, its instructions are sent, a new chat starts inside', async ({ app }) => {
  const p = app.page;
  await app.ask('notes about joins');
  await p.getByRole('button', { name: 'Chat list options' }).click();
  await p.getByRole('menuitem', { name: 'New project' }).click();
  const d = p.getByRole('dialog', { name: 'New project' });
  await d.getByRole('textbox').fill('Exam prep');
  await d.getByRole('button', { name: 'Create' }).click();
  const toggle = p.getByRole('button', { name: /Exam prep/ }).first();
  await expect(toggle).toBeVisible();
  await app.chatRow('notes about joins').dragTo(toggle);
  await expect(toggle).toContainText('1');
  await shot(p, 'project');
  await p.getByRole('button', { name: 'Options for project Exam prep' }).click();
  await p.getByRole('menuitem', { name: 'Instructions' }).click();
  await p.getByRole('textbox', { name: /Every chat in this project/ }).fill('Answer like a DBMS tutor.');
  await p.getByRole('button', { name: 'Save', exact: true }).click();
  await p.getByRole('button', { name: 'Options for project Exam prep' }).click();
  await p.getByRole('menuitem', { name: 'New chat in this project' }).click();
  await expect(p.getByText('New chat in Exam prep')).toBeVisible();
  await p.waitForTimeout(500);
  await shot(p, 'project-home');
  const sent = p.waitForRequest((r) => r.url().includes('/chat/completions') && (r.postData() ?? '').includes('what is a key'));
  await app.send('what is a key');
  expect((await sent).postData()).toContain('Answer like a DBMS tutor.');
  await app.settled();
  await expect(toggle).toContainText('2');
  await app.newChat();
  await expect(p.getByText('New chat in Exam prep')).toHaveCount(0);
  await app.ask('outside');
  await expect(toggle).toContainText('2');
  await app.saved();
  await p.reload();
  await app.ready();
  await expect(toggle).toContainText('2');
});

test('EX-015 a project made on one device shows on the other, and neither undoes the other', async ({ app, browser, person }) => {
  const p = app.page;
  await app.ask('shared chat');
  await app.saved();
  const ctx = await browser.newContext();
  await wire(ctx);
  const b = new App(await ctx.newPage(), person);
  await b.signIn();
  await b.chatsShown();
  const make = async (a: App, name: string) => {
    await a.page.getByRole('button', { name: 'Chat list options' }).click();
    await a.page.getByRole('menuitem', { name: 'New project' }).click();
    const d = a.page.getByRole('dialog', { name: 'New project' });
    await d.getByRole('textbox').fill(name);
    await d.getByRole('button', { name: 'Create' }).click();
    await expect(d).toHaveCount(0);
  };
  await make(app, 'Alpha');
  await expect(b.page.getByRole('button', { name: /^Alpha/ }).first()).toBeVisible();
  await make(b, 'Beta');
  await expect(p.getByRole('button', { name: /^Beta/ }).first()).toBeVisible();
  // Both at once.
  await Promise.all([make(app, 'Gamma'), make(b, 'Delta')]);
  await app.saved();
  await p.reload();
  await app.ready();
  for (const n of ['Alpha', 'Beta', 'Gamma', 'Delta']) await expect(p.getByRole('button', { name: new RegExp(`^${n}`) }).first()).toBeVisible();
  await ctx.close();
});

test('EX-016 it can be installed as an app @phone', async ({ app }) => {
  const p = app.page;
  const cdp = await p.context().newCDPSession(p);
  const m = (await cdp.send('Page.getAppManifest')) as { errors: unknown[]; data?: string };
  expect(m.errors).toEqual([]);
  expect(JSON.parse(m.data!).name).toBe('Primnox');
  const { installabilityErrors } = (await cdp.send('Page.getInstallabilityErrors')) as { installabilityErrors: { errorId: string }[] };
  expect(installabilityErrors.map((e) => e.errorId).filter((e) => e !== 'in-incognito')).toEqual([]);
  // What Chrome sends when it is ready to ask.
  await p.evaluate(() => {
    const e = Object.assign(new Event('beforeinstallprompt', { cancelable: true }), { prompt: async () => { (window as any).asked = true; }, userChoice: Promise.resolve({ outcome: 'accepted' }) });
    window.dispatchEvent(e);
  });
  const side = p.getByRole('button', { name: 'Show sidebar' });
  if (await side.isVisible()) await side.click();
  await app.settings('About');
  await shot(p, `install-${test.info().project.name}`);
  await p.getByRole('button', { name: 'Install', exact: true }).click();
  await expect(p.getByRole('button', { name: 'Install', exact: true })).toHaveCount(0);
  expect(await p.evaluate(() => (window as any).asked)).toBe(true);
});

test('EX-017 a long chat: opens at its end, its first message is there, search finds it, and your place is kept', async ({ app }) => {
  const p = app.page;
  for (let i = 0; i < 22; i++) await app.ask(i === 1 ? `q1 ${bot('The rare okapi lives here.\n\n' + 'More words. '.repeat(120))}` : `q${i} ${bot('Words. '.repeat(150))}`);
  await app.newChat();
  await app.ask('other chat');
  await app.openChat(/^q0/);
  await expect(app.asks.last()).toContainText('q21');
  await expect(app.asks.last()).toBeInViewport();
  await expect(app.asks).toHaveCount(22);
  await expect(app.asks.last()).toBeInViewport();
  await p.locator('.pnx-turn').nth(5).scrollIntoViewIfNeeded();
  await p.mouse.move(700, 400);
  await p.mouse.wheel(0, -50);
  await p.waitForTimeout(400);
  const at = () => p.locator('.pnx-fade-edges').evaluate((e) => Math.round(e.scrollTop));
  const was = await at();
  await app.openChat('other chat');
  await expect(app.asks).toHaveCount(1);
  await app.openChat(/^q0/);
  await expect(app.asks).toHaveCount(22);
  await expect.poll(at).toBeGreaterThan(was - 400);
  expect(await at()).toBeLessThan(was + 400);
  await app.openChat('other chat');
  await p.keyboard.press('Control+k');
  await p.getByRole('searchbox', { name: /^Search chats/ }).fill('okapi');
  await p.getByRole('option', { name: /q0/ }).click();
  await expect(p.getByText('The rare okapi lives here.')).toBeInViewport();
});

test('EX-018 a screen change cut short by the keyboard or a turn of the phone is no error @phone', async ({ app }) => {
  const p = app.page;
  const bad: string[] = [];
  p.on('pageerror', (e) => bad.push(e.message));
  await app.ask('hi');
  const size = p.viewportSize()!;
  for (let i = 0; i < 5; i++) {
    await p.keyboard.press('Control+Shift+o');
    await p.setViewportSize({ width: size.width, height: size.height - (i % 2 ? 0 : 300) });
    await p.waitForTimeout(250);
    await p.keyboard.press('Control+,');
    await p.setViewportSize(i % 2 ? size : { width: size.height, height: size.width });
    await p.waitForTimeout(250);
  }
  expect(bad).toEqual([]);
});

test('EX-022 signing in: a new account says so, a wrong password is explained and forgotten as you retype, and the app opens @phone', async ({ browser, person }) => {
  const ctx = await browser.newContext({ baseURL: 'http://localhost:5480', viewport: test.info().project.use.viewport });
  await wire(ctx);
  const p = await ctx.newPage();
  const bad: string[] = [];
  p.on('pageerror', (e) => bad.push(e.message));
  const t0 = Date.now();
  await p.goto('/');
  const email = p.getByPlaceholder('email address');
  await expect(email).toBeFocused();
  expect(Date.now() - t0).toBeLessThan(4000);
  await p.getByRole('button', { name: /New here/ }).click();
  await expect(p.getByRole('heading', { name: 'Nice to meet you.' })).toBeVisible();
  await p.getByRole('button', { name: /Have an account/ }).click();
  await expect(p.getByRole('heading', { name: 'Who are you?' })).toBeVisible();
  await email.fill('nonsense');
  await p.getByRole('button', { name: 'Continue' }).click();
  await expect(p.getByRole('alert')).toContainText('doesn’t look like an email');
  await email.fill(person.email);
  await expect(p.getByRole('alert')).toHaveCount(0);
  await p.keyboard.press('Enter');
  await expect(p.getByText(person.email)).toBeVisible();
  const pass = p.getByLabel('Password', { exact: true });
  await pass.fill('wrong-one');
  await p.keyboard.press('Enter');
  await expect(p.getByRole('alert')).toContainText('don’t match');
  await pass.fill('c');
  await expect(p.getByRole('alert')).toHaveCount(0);
  await expect(pass).toHaveAttribute('type', 'password');
  await p.getByRole('button', { name: 'Show password' }).click();
  await expect(pass).toHaveAttribute('type', 'text');
  await p.getByRole('button', { name: 'Use another email' }).click();
  await expect(email).toHaveValue(person.email);
  await expect(email).toBeFocused();
  await p.keyboard.press('Enter');
  await pass.fill(person.password);
  await p.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(p.getByRole('textbox', { name: /message|ask/i }).last()).toBeVisible({ timeout: 15_000 });
  await expect(p.locator('.cine')).toHaveCount(0);
  expect(bad).toEqual([]);
  await ctx.close();
});

test('EX-023 the newest reply keeps its buttons in view, and Settings marks nothing else as open', async ({ app }) => {
  const p = app.page;
  await app.ask('one');
  await app.ask('two');
  await p.mouse.move(5, 5);
  const row = p.locator('.pnx-turn-footer');
  await expect(row.last()).toHaveCSS('opacity', '1');
  await expect(row.first()).toHaveCSS('opacity', '0');
  await p.getByRole('button', { name: 'Library', exact: true }).first().click();
  await app.settings('General');
  await expect(p.getByRole('navigation', { name: 'Sidebar' }).locator('[aria-current]:not([aria-current=false])')).toHaveCount(0);
});

test('EX-024 the drop can be pulled, lets a piece go, and takes it back', async ({ app }) => {
  const p = app.page;
  const drop = p.locator('.pnx-pdrop-wrap').first();
  const skin = drop.locator('.skin');
  await expect(drop).toHaveAttribute('data-mood', /home|night/, { timeout: 15_000 });
  const b = (await drop.boundingBox())!;
  const at = { x: b.x + b.width / 2, y: b.y + b.height / 2 };
  const wide = async () => (await skin.boundingBox())!.width;
  const rest = await wide();
  await p.mouse.move(at.x + 8, at.y);
  await p.mouse.down();
  await p.mouse.move(at.x + 85, at.y, { steps: 8 });
  await expect.poll(wide).toBeGreaterThan(rest + 18);
  await p.mouse.move(at.x + 170, at.y, { steps: 8 });
  const bits = () => drop.locator('circle').evaluateAll((all) => all.slice(3).filter((c) => Number(c.getAttribute('r')) > 0).length);
  await expect.poll(bits).toBe(1);
  await p.mouse.up();
  await expect.poll(bits).toBe(0);
  // It minds what you type, and the message box still has the keyboard.
  await app.composer.fill('hello');
  await expect(drop).toHaveAttribute('data-mood', 'listening');
  await app.ask('hi');
  await expect(p.locator('.pnx-chat-drop')).toHaveAttribute('data-mood', 'idle', { timeout: 15_000 });
});

test('EX-025 with the sidebar folded, a chat can still be renamed and deleted', async ({ app }) => {
  const p = app.page;
  await app.ask('first chat');
  await p.getByRole('button', { name: 'Collapse sidebar' }).click();
  const peek = async () => {
    await p.getByTestId('rail-strip').hover();
    await expect(p.getByTestId('rail-peek')).toBeVisible();
  };
  await peek();
  await app.menu('first chat');
  await p.getByRole('menuitem', { name: 'Rename' }).click();
  const d = p.getByRole('dialog', { name: 'Rename chat' });
  await expect(d).toBeVisible();
  await p.mouse.move(900, 500);
  await p.waitForTimeout(1200); // longer than the sidebar waits before it goes
  await d.getByRole('textbox').fill('My own name');
  await d.getByRole('button', { name: 'Save' }).click();
  await expect(d).toHaveCount(0);
  await expect(p.getByTestId('rail-peek')).toHaveCount(0);
  await expect(p.locator('main').getByRole('button', { name: /My own name/ }).first()).toBeVisible();
  await peek();
  await app.menu('My own name');
  await p.getByRole('menuitem', { name: 'Delete' }).click();
  await p.mouse.move(900, 500);
  await p.waitForTimeout(1200);
  await p.getByRole('button', { name: 'Delete', exact: true }).click();
  await expect(p.getByRole('heading', { name: /^Good / })).toBeVisible();
});

test('EX-026 the end of a chat stays in view as the message box grows', async ({ app }) => {
  const p = app.page;
  for (let i = 0; i < 6; i++) await app.ask(`question ${i}`);
  const gap = () => p.evaluate(() => {
    let s: HTMLElement | null = document.querySelector<HTMLElement>('.pnx-chat-drop');
    while (s && !(s.scrollHeight > s.clientHeight + 4 && /auto|scroll/.test(getComputedStyle(s).overflowY))) s = s.parentElement;
    return s ? Math.round(s.scrollHeight - s.scrollTop - s.clientHeight) : -1;
  });
  await expect.poll(gap).toBeLessThanOrEqual(1);
  await app.composer.fill('one\ntwo\nthree\nfour\nfive\nsix\nseven');
  await p.waitForTimeout(400);
  expect(await gap()).toBeLessThanOrEqual(1);
});

const TWEAK_PAGE = bot('<artifact title="Counter" kind="html">\n<!doctype html><html><head><title>Counter</title><style>:root{--a:#6b70c9}button{background:var(--a);border-radius:10px;border:0;padding:12px}</style></head><body><button id="b" onclick="this.textContent=++n">0</button><script>let n=0</script></body></html>\n</artifact>');

test('EX-027 a page is tweaked while it runs, and the tweak is saved as a version', async ({ app }) => {
  const p = app.page;
  await app.ask(`tweak me ${TWEAK_PAGE}`);
  const panel = p.getByRole('complementary', { name: /^Artifact panel/ });
  await expect(panel).toBeVisible();
  const b = panel.frameLocator('iframe').locator('#b');
  await b.click();
  await b.click();
  await expect(b).toHaveText('2');
  await panel.getByRole('button', { name: 'Tweaks', exact: true }).click();
  await panel.getByLabel(/^Colour 1/).fill('#1f9d6b');
  await panel.getByRole('tab', { name: 'Square' }).click();
  await expect(b).toHaveCSS('background-color', 'rgb(31, 157, 107)');
  await expect(b).toHaveCSS('border-radius', '0px');
  // It never started again: what was done in the page is still there.
  await expect(b).toHaveText('2');
  await panel.getByRole('button', { name: 'Reset' }).click();
  await expect(b).toHaveCSS('background-color', 'rgb(107, 112, 201)');
  await panel.getByLabel(/^Colour 1/).fill('#1f9d6b');
  await panel.getByRole('button', { name: 'Save as new version' }).click();
  await expect(panel.getByRole('button', { name: /^Version 2 of 2/ })).toBeVisible();
  await expect(b).toHaveCSS('background-color', 'rgb(31, 157, 107)');
  await panel.getByRole('button', { name: 'Undo' }).click();
  await expect(b).toHaveCSS('background-color', 'rgb(107, 112, 201)');
});

test('EX-028 a page at phone size, code edited by hand, and a diagram that zooms', async ({ app }) => {
  const p = app.page;
  await app.ask(`size me ${TWEAK_PAGE}`);
  const panel = p.getByRole('complementary', { name: /^Artifact panel/ });
  const frame = panel.frameLocator('iframe');
  await panel.getByRole('button', { name: /^Size:/ }).click();
  await p.getByRole('menuitemradio', { name: /Phone/ }).click();
  await expect.poll(() => frame.locator('body').evaluate(() => innerWidth)).toBe(390);
  await panel.getByRole('button', { name: 'Edit code' }).click();
  const box = panel.getByRole('textbox', { name: 'Edit Counter' });
  await box.fill((await box.inputValue()).replace('>0<', '>start<'));
  await expect(frame.locator('#b')).toHaveText('start');
  await box.press('Control+s');
  await expect(panel.getByRole('button', { name: /^Version 2 of 2/ })).toBeVisible();

  await app.ask(`draw ${bot('<artifact title="Flow" kind="mermaid">\ngraph TD; A[Start] --> B[End]\n</artifact>')}`);
  await expect(panel.locator('svg .node').first()).toBeVisible({ timeout: 20_000 });
  const stage = panel.getByRole('group', { name: /^Flow\. Drag to move/ });
  const node = panel.locator('svg .node').first();
  const before = (await node.boundingBox())!;
  await panel.getByRole('button', { name: 'Zoom in' }).click();
  await expect.poll(async () => (await node.boundingBox())!.width).toBeGreaterThan(before.width * 1.15);
  await stage.press('0');
  await expect(panel.getByRole('button', { name: /^Zoom 100%/ })).toBeVisible();
});

test('EX-029 a pinned artifact opens on its own, comes back after a reload, and can be asked about', async ({ app }) => {
  const p = app.page;
  await app.ask(`pin me ${TWEAK_PAGE}`);
  const panel = p.getByRole('complementary', { name: /^Artifact panel/ });
  await panel.getByRole('button', { name: 'Options for Counter' }).click();
  await p.getByRole('menuitem', { name: 'Pin to the sidebar' }).click();
  const pins = p.getByRole('region', { name: 'Pinned artifacts' });
  await pins.getByRole('button', { name: 'Counter, Web page' }).click();
  await expect(app.composer).toHaveCount(0);
  await expect(panel.frameLocator('iframe').locator('#b')).toHaveText('0');
  await expect(p).toHaveURL(/#\/artifact\/art_/);
  await app.saved();
  await p.reload();
  await expect(panel.frameLocator('iframe').locator('#b')).toHaveText('0', { timeout: 20_000 });
  await panel.getByRole('button', { name: 'Ask Primnox' }).click();
  await panel.getByLabel('Ask for a change to this artifact').fill('make it blue');
  await panel.getByRole('button', { name: 'Send this change' }).click();
  await expect(app.asks.last()).toContainText('In the artifact "Counter": make it blue', { timeout: 15_000 });
  await expect(panel).toBeVisible();
  await app.settled();
  await pins.getByRole('button', { name: 'Options for Counter' }).click();
  await p.getByRole('menuitem', { name: 'Unpin' }).click();
  await expect(pins).toHaveCount(0);
});

test('EX-030 the timeline shows each version as a picture and goes back to one', async ({ app }) => {
  const p = app.page;
  await app.ask(`time me ${TWEAK_PAGE}`);
  const panel = p.getByRole('complementary', { name: /^Artifact panel/ });
  const b = panel.locator('iframe[title="Counter"]').contentFrame().locator('#b');
  await expect(panel.getByRole('button', { name: 'Timeline' })).toHaveCount(0);
  for (const c of ['#1f9d6b', '#c0392b']) {
    await panel.getByRole('button', { name: 'Tweaks', exact: true }).click();
    await panel.getByLabel(/^Colour 1/).fill(c);
    await panel.getByRole('button', { name: 'Save as new version' }).click();
    await expect(panel.getByRole('region', { name: 'Tweaks' })).toHaveCount(0);
  }
  await panel.getByRole('button', { name: 'Timeline' }).click();
  const line = panel.getByRole('radiogroup', { name: 'Versions of Counter' });
  await expect(line.getByRole('radio')).toHaveCount(3);
  await line.getByRole('radio', { name: /^Version 1\./ }).click();
  await expect(b).toHaveCSS('background-color', 'rgb(107, 112, 201)');
  await p.keyboard.press('ArrowRight');
  await expect(b).toHaveCSS('background-color', 'rgb(31, 157, 107)');
  await panel.getByRole('button', { name: 'Restore this version' }).click();
  await expect(line.getByRole('radio')).toHaveCount(4);
  await expect(line.getByRole('radio', { name: /the latest\. Went back to version 2/ })).toBeChecked();
});

test('EX-031 the design rules go with a page, and not with a question', async ({ app }) => {
  const said = async () => JSON.stringify((await app.who.state()).completions.at(-1)!.messages);
  await app.ask('build a calculator for tips');
  expect(await said()).toContain('Designing a screen');
  await app.ask('what is the capital of Peru');
  expect(await said()).not.toContain('Designing a screen');
  await app.ask(`a page ${TWEAK_PAGE}`);
  const panel = app.page.getByRole('complementary', { name: /^Artifact panel/ });
  await panel.getByRole('button', { name: 'Ask Primnox' }).click();
  await panel.getByRole('button', { name: 'Quick edits' }).click();
  await app.page.getByRole('menuitem', { name: 'Polish the design' }).click();
  await expect(app.asks.last()).toContainText('Polish the design');
  await app.settled();
  expect(await said()).toContain('Designing a screen');
});

const OFFICE = path.resolve('../../frontend/tests/fixtures/office');
test('EX-032 Word, Excel, PowerPoint and PDF files open as they look, and their words reach the model @core @phone', async ({ app }) => {
  const { page } = app;
  const viewer = page.getByRole('dialog').first();
  await page.locator('input[type=file]').first().setInputFiles(['real.pptx', 'trip.xlsx', 'notes.docx'].map((f) => path.join(OFFICE, f)));
  await expect(page.getByText('notes.docx').first()).toBeVisible();
  await app.ask('What do these say?');
  const said = JSON.stringify((await app.who.state()).completions.at(-1)!.messages);
  for (const words of ['Speaker notes: Welcome everyone.', '₹2,800', 'These words sit inside a content control']) expect(said).toContain(words);

  const phone = (page.viewportSize()?.width ?? 1280) < 700;
  if (phone) await page.getByRole('button', { name: 'Show sidebar' }).first().click();
  await page.getByRole('button', { name: 'Library', exact: true }).first().click();
  const open = async (name: string) => {
    await page.getByText(name, { exact: true }).first().click();
    await expect(viewer).toBeVisible();
  };
  const shut = async () => {
    await page.keyboard.press('Escape');
    await expect(page.getByRole('dialog')).toHaveCount(0);
  };
  await open('real.pptx');
  await expect(viewer.getByRole('heading', { name: 'Quarterly review' })).toBeVisible();
  for (let i = 2; i <= 5; i++) await viewer.getByRole('button', { name: 'Next slide' }).click();
  await expect(viewer.getByText('5 of 5')).toBeVisible();
  // The button at the end is off, and the keys still work.
  if (!phone) {
    await page.keyboard.press('Home');
    await expect(viewer.getByText('1 of 5')).toBeVisible();
  }
  await shut();
  await open('trip.xlsx');
  await viewer.getByRole('tab', { name: 'Costs' }).click();
  await viewer.locator('[data-at="4-4"]').click();
  await expect(viewer.getByText('=C5-D5')).toBeVisible();
  await shut();
  await open('notes.docx');
  await viewer.getByRole('searchbox', { name: 'Find in this document' }).fill('control');
  await expect(viewer.getByText('1 of 2')).toBeVisible();
});

test('EX-033 a PDF is drawn by the app: pages, find, and a word for what can’t be opened @core @phone', async ({ app }) => {
  const { page } = app;
  // Three pages of Helvetica, written by hand: nothing to install and nothing to keep.
  const parts = ['<</Type/Catalog/Pages 2 0 R>>', '<</Type/Pages/Kids[3 0 R 4 0 R 5 0 R]/Count 3>>', ...[6, 7, 8].map((c) => `<</Type/Page/Parent 2 0 R/MediaBox[0 0 400 560]/Contents ${c} 0 R/Resources<</Font<</F 9 0 R>>>>>>`),
    ...['one', 'two', 'three'].map((w) => { const t = `BT /F 24 Tf 40 480 Td (Page ${w} of the book) Tj ET`; return `<</Length ${t.length}>>stream\n${t}\nendstream`; }), '<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>'];
  let pdf = '%PDF-1.4\n';
  const at = parts.map((x, i) => { const o = pdf.length; pdf += `${i + 1} 0 obj${x}endobj\n`; return o; });
  const x = pdf.length;
  pdf += `xref\n0 ${parts.length + 1}\n0000000000 65535 f \n${at.map((o) => `${String(o).padStart(10, '0')} 00000 n \n`).join('')}trailer<</Size ${parts.length + 1}/Root 1 0 R>>\nstartxref\n${x}\n%%EOF`;
  if ((page.viewportSize()?.width ?? 1280) < 700) await page.getByRole('button', { name: 'Show sidebar' }).first().click();
  await page.getByRole('button', { name: 'Library', exact: true }).first().click();
  await expect(page.getByRole('tab', { name: 'Artifacts' })).toBeVisible();
  await page.getByRole('main').locator('input[type=file]').last().setInputFiles([{ name: 'book.pdf', mimeType: 'application/pdf', buffer: Buffer.from(pdf) }, { name: 'bad.docx', mimeType: '', buffer: Buffer.from('only words') }]);
  await page.getByText('book.pdf', { exact: true }).first().click();
  const viewer = page.getByRole('dialog').first();
  await expect(viewer.getByText('Page 1 of 3')).toBeVisible({ timeout: 20_000 });
  await expect(viewer.getByText('Page one of the book')).toBeAttached();
  await viewer.getByRole('searchbox', { name: 'Find in this PDF' }).fill('three');
  await expect(viewer.getByText('1 of 1', { exact: true })).toBeVisible();
  await expect(viewer.getByText(/Page [23] of 3/)).toBeVisible();
  await viewer.getByRole('button', { name: 'Close' }).first().click();
  await page.getByText('bad.docx', { exact: true }).first().click();
  await expect(viewer.getByText(/won’t open here\. It is damaged/)).toBeVisible();
});

const POINT_PAGE = bot(`Here.\n<artifact title="Trip" kind="html">\n<!doctype html><html><head><title>Trip</title></head><body><h1>Coast</h1><p>Two days.</p><ul><li>Sand</li><li>Sea</li></ul><button onclick="this.textContent='Pressed'">Go</button></body></html>\n</artifact>`);
test('EX-034 point at part of a page and change it by hand, then compare with how it was @core @phone', async ({ app }) => {
  const panel = app.page.getByRole('complementary', { name: /^Artifact panel/ });
  const page = panel.frameLocator('iframe').first();
  await app.ask(`a page ${POINT_PAGE}`);
  await panel.getByRole('button', { name: 'Point and change' }).click();
  // Pointing at a button chooses it; it doesn't press it.
  await page.getByRole('button', { name: 'Go' }).click();
  await expect(panel.getByText('Button: \u201cGo\u201d')).toBeVisible();
  await page.getByRole('heading', { name: 'Coast' }).click();
  await expect(panel.getByLabel('Its words')).toHaveValue('Coast');
  await panel.getByLabel('Its words').fill('The coast');
  await expect(page.getByRole('heading', { name: 'The coast' })).toBeVisible();
  // The bar grew, so the page under it moved: Chrome ignores clicks in a frame that has just moved.
  await app.page.waitForTimeout(700);
  await page.getByText('Sea').click();
  await panel.getByRole('button', { name: 'Move it up' }).click();
  await panel.getByRole('button', { name: 'Remove it' }).click();
  await expect(page.getByText('Sea')).toHaveCount(0);
  await panel.getByRole('button', { name: 'Undo the last change' }).click();
  await expect(page.getByText('Sea')).toBeVisible();
  await panel.getByRole('button', { name: 'Save as new version' }).click();
  await expect(panel.getByText(/Updated to version 2/)).toBeVisible();
  await expect(page.getByRole('listitem')).toHaveText(['Sea', 'Sand']);
  await panel.getByRole('tab', { name: 'Code' }).click();
  await expect(panel.getByText(/<h1>The coast<\/h1>/)).toBeVisible();
  await expect(panel.getByText(/data-pnx/)).toHaveCount(0);
  await panel.getByRole('tab', { name: 'Preview' }).click();

  await panel.getByRole('button', { name: 'Compare two versions' }).click();
  await panel.getByRole('tab', { name: 'Slide between' }).click();
  await expect(panel.frameLocator('iframe[title="Trip, version 1"]').getByRole('heading', { name: 'Coast', exact: true })).toBeVisible();
  await expect(panel.frameLocator('iframe[title="Trip, version 2"]').getByRole('heading', { name: 'The coast' })).toBeAttached();
  await panel.getByRole('slider').press('Home');
  await expect(panel.getByRole('slider')).toHaveAttribute('aria-valuenow', '0');
  await panel.getByRole('button', { name: 'Keep version 1' }).click();
  await expect(page.getByRole('heading', { name: 'Coast', exact: true })).toBeVisible();
});

test('EX-035 a page that breaks as it opens is sent back once, unless told not to @core', async ({ app }, info) => {
  const broken = (t: string) => bot(`Here.\n<artifact title="${t}" kind="html">\n<!doctype html><html><head><title>${t}</title></head><body>\n<p>Hi</p>\n<script>nope()</script></body></html>\n</artifact>`);
  const panel = app.page.getByRole('complementary', { name: /^Artifact panel/ });
  await app.ask(`a page ${broken('Jar')}`);
  await expect(panel.getByText(/Primnox will fix it in/)).toBeVisible();
  await expect(app.asks).toHaveCount(2, { timeout: 15_000 });
  await expect(app.asks.last()).toContainText('The artifact "Jar" (version 1) shows this error');
  // Safari says only that something broke.
  await expect(app.asks.last()).toContainText(info.project.name === 'webkit' ? 'stopped with an error' : '(line 3)');
  await app.settled();
  await app.page.waitForTimeout(7000);
  await expect(app.asks).toHaveCount(2);
  await app.ask(`another ${broken('Cup')}`);
  await panel.getByRole('button', { name: 'Don\u2019t fix' }).click();
  await app.page.waitForTimeout(7000);
  await expect(app.asks).toHaveCount(3);
  await expect(panel.getByRole('button', { name: 'Try fixing' })).toBeVisible();
});

test('EX-036 a small change to a page sends only the change', async ({ app }) => {
  const panel = app.page.getByRole('complementary', { name: /^Artifact panel/ });
  await app.ask(`a page ${POINT_PAGE}`);
  const id = /artifact id=\\?"(art_[0-9a-f]+)/;
  await app.ask('what is in it');
  const art = id.exec(JSON.stringify((await app.who.state()).completions.at(-1)!.messages))![1];
  await app.ask(`bigger ${bot(`Done.\n<artifact id="${art}" summary="three days">\n<edit>\n<old><p>Two days.</p></old>\n<new><p>Three days.</p></new>\n</edit>\n</artifact>`)}`);
  await expect(panel.frameLocator('iframe').getByText('Three days.')).toBeVisible();
  await expect(panel.frameLocator('iframe').getByRole('heading', { name: 'Coast' })).toBeVisible();
});

test('EX-037 menus grow from their button, dialogs leave quickly, and a shortcut is not kept waiting @core', async ({ app }) => {
  const p = app.page;
  // Where a thing grows from, and what is moving on it, the first time it is there to ask.
  const firstSeen = (selector: string) => p.evaluate((sel) => new Promise<{ origin: string; w: number; h: number; moving: number }>((ok) => {
    const look = () => {
      const el = document.querySelector<HTMLElement>(sel);
      if (!el?.offsetWidth || !el.getAttribute('data-popper-placement')) return requestAnimationFrame(look);
      requestAnimationFrame(() => ok({ origin: getComputedStyle(el).transformOrigin, w: el.offsetWidth, h: el.offsetHeight, moving: el.getAnimations().filter((a) => a.playState === 'running').length }));
    };
    look();
  }), selector);
  await app.ask('hello there');
  const menu = firstSeen('.fui-MenuPopover');
  await p.getByRole('main').getByRole('button', { name: /hello there/ }).first().click();
  const m = await menu;
  const [x, y] = m.origin.split(' ').map(parseFloat);
  // A corner or an edge, never the middle.
  expect(x < 2 || Math.abs(x - m.w) < 2 || y < 2 || Math.abs(y - m.h) < 2).toBe(true);
  expect(Math.abs(y - m.h / 2)).toBeGreaterThan(2);
  await p.keyboard.press('Escape');
  await expect(p.locator('.fui-MenuPopover')).toHaveCount(0);

  // Moving along a row of buttons: the second tooltip is simply there.
  const row = p.locator('.pnx-turn-footer').last().getByRole('button');
  await row.nth(0).hover();
  await expect(p.locator('.fui-Tooltip__content')).toBeVisible();
  const tip = p.evaluate(() => new Promise<number>((ok) => {
    const before = document.querySelector('.fui-Tooltip__content');
    const look = () => {
      const now = [...document.querySelectorAll<HTMLElement>('.fui-Tooltip__content')].find((t) => t !== before && t.offsetWidth);
      if (!now) return requestAnimationFrame(look);
      requestAnimationFrame(() => ok(now.getAnimations().filter((a) => a.playState === 'running').length));
    };
    look();
  }));
  await row.nth(1).hover();
  await row.nth(2).hover();
  expect(await tip).toBe(0);
});

test('EX-038 a dialog opened with the pointer arrives, one opened by shortcut is there, and both go quickly', async ({ app }) => {
  const p = app.page;
  await app.ask('hello there');
  // How long the box itself is moving for, from the browser's own record of it.
  const opening = () => p.evaluate(() => new Promise<number>((ok) => {
    const look = () => {
      const el = document.querySelector<HTMLElement>('.fui-DialogSurface');
      const a = el?.getAnimations().find((x) => (x.effect as KeyframeEffect).getKeyframes().some((k) => 'scale' in k));
      if (!a) return requestAnimationFrame(look);
      ok(Number(a.effect!.getTiming().duration));
    };
    look();
  }));
  const gone = () => p.evaluate(() => new Promise<number>((ok) => {
    const t = performance.now();
    document.addEventListener('keydown', () => undefined, { once: true });
    const look = () => (document.querySelector('.fui-DialogSurface') ? requestAnimationFrame(look) : ok(performance.now() - t));
    look();
  }));
  const slow = opening();
  await p.getByRole('navigation').getByRole('button', { name: 'Search' }).first().click();
  expect(await slow).toBe(220);
  await p.waitForTimeout(300);
  const left = gone();
  await p.keyboard.press('Escape');
  expect(await left).toBeLessThan(450);
  const quick = opening();
  await p.keyboard.press('Control+k');
  expect(await quick).toBe(80);
});

test('EX-039 Word, Excel and PowerPoint files are changed by hand, saved as a version, and the model reads the change @core @phone', async ({ app }) => {
  test.setTimeout(120_000);
  const { page } = app;
  const viewer = page.getByRole('dialog').first();
  const phone = (page.viewportSize()?.width ?? 1280) < 700;
  const pics = process.env.SHOTS;
  const snap = async (n: string) => { if (pics) await page.screenshot({ path: `${pics}/${phone ? 'phone' : 'desk'}-${n}.png` }); };
  await page.locator('input[type=file]').first().setInputFiles(['plan.docx', 'list.xlsx', 'plan.pptx'].map((f) => path.join(OFFICE, f)));
  await expect(page.getByText('plan.pptx').first()).toBeVisible();
  await app.ask('What do these say?');
  if (phone) await page.getByRole('button', { name: 'Show sidebar' }).first().click();
  await page.getByRole('button', { name: 'Library', exact: true }).first().click();
  const edit = async (name: string) => {
    await page.getByText(name, { exact: true }).first().click();
    await viewer.getByRole('button', { name: /^Edit/ }).click();
    await expect(viewer.getByRole('toolbar', { name: 'Editing' })).toBeVisible();
  };
  const save = async () => {
    await viewer.getByRole('button', { name: 'Save', exact: true }).click();
    await expect(viewer.getByText(/Saved\. The version before/)).toBeVisible();
  };
  const shut = async () => {
    await page.keyboard.press('Escape');
    await expect(page.getByRole('dialog')).toHaveCount(0);
  };

  // Word: a word changed, a bullet added with Enter, one made bold, one taken back.
  await edit('plan.docx');
  const line = viewer.getByRole('textbox').filter({ hasText: /^Water$/ });
  await line.click();
  await page.keyboard.press('End');
  await page.keyboard.type(' bottles');
  await page.keyboard.press('Enter');
  await page.keyboard.type('Torch');
  await expect(viewer.getByRole('listitem').filter({ hasText: 'Torch' })).toBeVisible();
  await page.keyboard.press('Enter');
  await page.keyboard.press('Backspace');
  await expect(viewer.getByRole('listitem')).toHaveCount(4);
  await page.keyboard.press('Shift+Home');
  await viewer.getByRole('button', { name: /^Bold/ }).click();
  await expect(viewer.getByRole('textbox').filter({ hasText: /^Torch$/ }).locator('span')).toHaveCSS('font-weight', '600');
  await snap('word');
  await save();
  await expect(viewer.getByText('Water bottles')).toBeVisible();
  await expect(viewer.getByRole('button', { name: /Versions \(2\)/ })).toBeVisible();
  await shut();

  // Excel: a price typed over, and its total follows while it is open.
  await edit('list.xlsx');
  const cell = (at: string) => viewer.locator(`[data-at="${at}"]`);
  if (phone) {
    await cell('1-1').click();
    await viewer.getByRole('textbox', { name: 'What is in this cell' }).fill('2000');
    await page.keyboard.press('Enter');
  } else {
    await cell('1-1').click();
    await page.keyboard.type('2000');
    await page.keyboard.press('Enter');
    await expect(cell('2-1')).toBeVisible();
  }
  await expect(cell('5-3')).toHaveText('4342');
  await cell('7-0').click();
  await viewer.getByRole('textbox', { name: 'What is in this cell' }).fill('=SUM(D2:D4');
  await page.keyboard.press('Enter');
  await expect(viewer.getByText(/isn’t finished/)).toBeVisible();
  await viewer.getByRole('textbox', { name: 'What is in this cell' }).fill('=SUM(D2:D4)');
  await page.keyboard.press('Enter');
  await expect(cell('7-0')).toHaveText('4342');
  await snap('excel');
  await save();
  await shut();

  // PowerPoint: a title changed and the other slide put first.
  await edit('plan.pptx');
  await viewer.getByRole('textbox', { name: 'Slide text' }).first().click();
  await page.keyboard.press('ControlOrMeta+a');
  await page.keyboard.type('Two days in Hampi');
  await page.waitForTimeout(500);
  await snap('slides');
  await viewer.getByRole('button', { name: 'Move this slide later' }).click();
  await expect(viewer.getByText('2 of 2')).toBeVisible();
  // Closed without Save: what was typed is kept.
  await viewer.getByRole('button', { name: 'Close' }).or(viewer.getByRole('button', { name: 'Save', exact: true })).first().click();
  if (!phone) await shut();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await page.getByText('plan.pptx', { exact: true }).first().click();
  await expect(viewer.getByRole('button', { name: /Slide 2: Two days in Hampi/ })).toBeVisible();
  await page.keyboard.press('Escape');

  // The model is given the files as they are now.
  if (phone) await page.getByRole('button', { name: 'Show sidebar' }).first().click();
  await app.openChat('What do these say?');
  await expect(app.asks).toHaveCount(1);
  await app.ask('and now?');
  const said = JSON.stringify((await app.who.state()).completions.at(-1)!.messages);
  for (const w of ['Water bottles', 'Torch', '4342', 'Two days in Hampi']) expect(said).toContain(w);
});
