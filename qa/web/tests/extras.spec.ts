/* Your own commands, tables you can use, changing a reply, carrying on elsewhere, the map, swipes and undo. */
import { readFileSync } from 'node:fs';
import { bot, expect, test } from '../rig/fixtures';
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
