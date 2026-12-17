/* Docs, Sheets, Whiteboard, Slides, Design and Data: the files you make and edit beside a chat. */
import { bot, expect, test } from '../rig/fixtures';
import type { Page } from '@playwright/test';

const shot = (p: Page, name: string) => (process.env.SHOTS ? p.screenshot({ path: `${process.env.SHOTS}/${test.info().project.name}-${name}.png` }) : Promise.resolve());
const DOC = '# Trip to Hampi\n\nTwo days of **climbing**, then the river.\n\n* Ropes\n* Water\n\n- [ ] Book the bus\n- [x] Pack\n\n| Item | Cost |\n|:--|--:|\n| Bus | 1,200 |\n\n```mermaid\ngraph LR; A[Goa]-->B[Hampi]\n```\n\nEnd.\n';

test('WS-001 a document is typed on where it stands, and saves itself @core @phone', async ({ app }) => {
  const p = app.page;
  await app.ask(`write it ${bot(`<artifact title="Trip" kind="markdown">\n${DOC}</artifact>`)}`);
  const panel = p.getByRole('complementary', { name: /^Artifact panel/ });
  const page = panel.getByRole('textbox', { name: 'Trip' });
  await expect(page.locator('h1')).toHaveText('Trip to Hampi');
  await expect(page.locator('[data-island] svg .node').first()).toBeVisible({ timeout: 20_000 });
  await app.settled();
  await shot(p, 'doc-open');

  // Enter after a heading is plain words; Markdown as it is typed becomes what it means.
  await page.locator('h1').click();
  await p.keyboard.press('End');
  await p.keyboard.press('Enter');
  await p.keyboard.type('## Plan');
  await p.keyboard.press('Home');
  await expect(page.locator('h2')).toHaveText('Plan');
  await p.keyboard.press('End');
  await p.keyboard.press('Enter');
  await p.keyboard.type('- One');
  await p.keyboard.press('Enter');
  await p.keyboard.type('Two');
  await p.keyboard.press('Tab');
  await expect(page.locator('ul ul li')).toHaveText('Two');
  await p.keyboard.press('Enter');
  await p.keyboard.press('Enter');
  await p.keyboard.press('Enter');
  await expect(page.locator('h2 + ul + p')).toHaveCount(1);

  // "/" puts things in.
  await p.keyboard.type('/tab');
  await expect(p.getByRole('listbox', { name: 'Insert' }).getByRole('option')).toHaveText(['Table']);
  await shot(p, 'doc-slash');
  await p.keyboard.press('Enter');
  await p.keyboard.type('Day');
  await p.keyboard.press('Tab');
  await p.keyboard.type('Where');
  await expect(page.locator('table').first().locator('th')).toHaveText(['Day', 'Where', '']);
  await panel.getByRole('button', { name: 'Table', exact: true }).click();
  await p.getByRole('menuitem', { name: 'Delete column' }).click();
  await expect(page.locator('table').first().locator('tr').first().locator('th')).toHaveCount(2);
  await p.keyboard.press('Control+z');
  await expect(page.locator('table').first().locator('th')).toHaveText(['Day', 'Where', '']);

  // A box is ticked where it is drawn; bold is the button's.
  const todo = page.locator('li[data-task="false"]');
  const box = (await todo.boundingBox())!;
  await p.mouse.click(box.x - 16, box.y + 12);
  await expect(page.locator('li[data-task="true"]')).toHaveCount(2);
  await page.locator('p', { hasText: 'End.' }).dblclick({ position: { x: 12, y: 12 } });
  await panel.getByRole('button', { name: 'Bold' }).click();
  await expect(page.locator('p', { hasText: 'End' }).last().locator('b, strong')).toHaveText(/End/);
  await expect(panel.getByRole('status').filter({ hasText: 'Saved' })).toBeVisible();
  await shot(p, 'doc-typed');

  await panel.getByRole('button', { name: 'Mode: Editing' }).click();
  await p.getByRole('menuitemradio', { name: 'As text' }).click();
  const code = panel.getByLabel('Code of Trip');
  await expect(code).toContainText('# Trip to Hampi\n\n## Plan\n\n- One\n  - Two');
  // What nobody touched is as it was written.
  await expect(code).toContainText('* Ropes\n* Water');
  await expect(code).toContainText('```mermaid\ngraph LR; A[Goa]-->B[Hampi]\n```');
  await expect(code).toContainText('- [x] Book the bus');
  // One sitting is one version.
  await expect(panel.getByRole('button', { name: /^Version 2 of 2/ })).toBeVisible();
  await app.saved();
  await p.reload();
  await app.ready();
  await p.getByRole('button', { name: /^Open .*Trip/ }).first().click();
  await expect(page.locator('h2')).toHaveText('Plan', { timeout: 20_000 });
});

test('WS-002 a new file from +, named by its title, in a tab that is there when the chat is opened again @core @phone', async ({ app }) => {
  const p = app.page;
  await app.ask(`write it ${bot(`<artifact title="Trip" kind="markdown">\n${DOC}</artifact>`)}`);
  await app.settled();
  const panel = p.getByRole('complementary', { name: /^Artifact panel/ });
  const tabs = panel.getByRole('tablist', { name: 'Open files' }).getByRole('tab');
  await panel.getByRole('button', { name: 'Open or make a file' }).click();
  await shot(p, 'frame-new');
  await p.getByRole('menuitem', { name: 'Docs' }).click();
  await expect(tabs).toHaveText(['Trip', 'Untitled']);
  const page = panel.locator('.pnx-doc');
  await expect(page).toBeFocused();
  await shot(p, 'frame-blank');
  await p.keyboard.type('Packing list');
  await p.keyboard.press('Enter');
  await p.keyboard.type('[] Rope');
  await p.keyboard.press('Enter');
  await p.keyboard.type('Shoes');
  await expect(page.locator('li[data-task]')).toHaveText(['Rope', 'Shoes']);
  await expect(tabs).toHaveText(['Trip', 'Packing list']);
  await expect(page).toBeFocused();
  await p.keyboard.type(' and tape');
  await shot(p, 'frame-typed');
  await panel.getByRole('button', { name: 'Ask Primnox' }).click();
  await expect(panel.getByLabel('Ask for a change to this artifact')).toBeFocused();
  await shot(p, 'frame-ask');
  await p.keyboard.press('Escape');
  await expect(panel.getByRole('status').filter({ hasText: 'Saved' })).toBeVisible();
  await tabs.first().click();
  await expect(panel.getByRole('textbox', { name: 'Trip' })).toBeVisible();
  await app.saved();
  await p.reload();
  await app.ready();
  await p.getByRole('button', { name: /^Open .*Trip/ }).first().click();
  await expect(tabs).toHaveText(['Trip', 'Packing list'], { timeout: 20_000 });
  await tabs.last().click();
  await expect(page.locator('li[data-task]')).toHaveText(['Rope', 'Shoes and tape']);
  await panel.getByRole('button', { name: 'Options for Packing list' }).click();
  await p.getByRole('menuitem', { name: 'Delete' }).click();
  await p.getByRole('dialog').getByRole('button', { name: 'Delete' }).click();
  await expect(tabs).toHaveText(['Trip']);
});

test('WS-003 a diagram in the panel opens, closes and opens again @core', async ({ app }) => {
  const p = app.page;
  let crashed = false;
  p.on('crash', () => { crashed = true; });
  await app.ask(`w ${bot('<artifact title="Flow" kind="mermaid">\ngraph LR; A-->B\n</artifact>')}`);
  await app.settled();
  const panel = p.getByRole('complementary', { name: /^Artifact panel/ });
  for (let i = 0; i < 3; i++) {
    await expect(panel.locator('svg .node').first()).toBeVisible({ timeout: 20_000 });
    await panel.getByRole('button', { name: 'Close artifact' }).click();
    await expect(panel).toHaveCount(0);
    await p.getByRole('button', { name: /^Open .*Flow/ }).first().click();
  }
  await expect(panel.locator('svg .node').first()).toBeVisible({ timeout: 20_000 });
  expect(crashed).toBe(false);
});
