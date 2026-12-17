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

test('WS-004 a sheet: type, total, format, fill, chart, sort, and save as Excel @core @phone', async ({ app }) => {
  const p = app.page;
  await app.ask(`write it ${bot('<artifact title="Trip" kind="markdown">\n# Trip\n</artifact>')}`);
  await app.settled();
  const panel = p.getByRole('complementary', { name: /^Artifact panel/ });
  await panel.getByRole('button', { name: 'Open or make a file' }).click();
  await p.getByRole('menuitem', { name: 'Sheets' }).click();
  const grid = panel.getByRole('grid');
  const at = (r: number, c: number) => grid.locator(`[aria-rowindex="${r}"] [aria-colindex="${c}"]`);
  await expect(at(1, 1)).toBeVisible();
  await shot(p, 'sheet-blank');
  await at(1, 1).click();
  for (const row of [['Item', 'Cost'], ['Bus', '₹1,200'], ['Rope', '₹2,500'], ['Food', '₹800']]) {
    await p.keyboard.type(row[0]!);
    await p.keyboard.press('Tab');
    await p.keyboard.press('F2'); // the rig has no ₹ key: the cell's own box takes it
    await p.keyboard.type(row[1]!);
    await p.keyboard.press('Enter');
    await p.keyboard.press('ArrowLeft');
  }
  await p.keyboard.type('Total');
  await p.keyboard.press('Tab');
  // A formula is pointed at: the cells that are dragged over write their own names.
  await p.keyboard.type('=sum(');
  const [a, b] = [(await at(2, 2).boundingBox())!, (await at(4, 2).boundingBox())!];
  await p.mouse.move(a.x + 20, a.y + 10);
  await p.mouse.down();
  await p.mouse.move(b.x + 20, b.y + 10, { steps: 4 });
  await p.mouse.up();
  await expect(panel.getByLabel('Cell B5')).toHaveValue('=sum(B2:B4');
  await p.keyboard.press('Enter');
  await expect(at(5, 2)).toHaveText('₹4,500');
  await at(4, 2).click();
  await p.keyboard.type('1000');
  await p.keyboard.press('Enter');
  await expect(at(5, 2)).toHaveText('₹4,700');
  await expect(at(4, 2)).toHaveText('₹1,000');

  await panel.getByLabel('Cell', { exact: true }).fill('A1:B1');
  await p.keyboard.press('Enter');
  await panel.getByRole('button', { name: 'Bold' }).click();
  await panel.getByRole('button', { name: 'Fill colour' }).click();
  await p.getByRole('button', { name: '#d9dbf7' }).click();
  await expect(at(1, 1)).toHaveCSS('background-color', 'rgb(217, 219, 247)');

  await panel.getByLabel('Cell', { exact: true }).fill('A1:B4');
  await p.keyboard.press('Enter');
  await expect(panel.getByText(/^Sum 4,700/)).toBeVisible();
  await panel.getByRole('button', { name: 'Insert', exact: true }).click();
  await p.getByRole('menuitem', { name: 'Chart' }).click();
  await p.getByRole('menuitem', { name: 'Columns' }).click();
  await expect(panel.getByRole('group', { name: 'Chart of A1:B4' }).locator('svg').last()).toBeVisible();

  await at(2, 3).click();
  await panel.getByRole('button', { name: 'Insert', exact: true }).click();
  await p.getByRole('menuitem', { name: 'Checkbox' }).click();
  await at(2, 3).locator('.tick').click();
  await expect(at(2, 3)).toHaveAttribute('aria-label', 'Ticked');
  expect((await panel.boundingBox())!.x).toBeGreaterThanOrEqual(0);
  await shot(p, 'sheet-typed');

  await at(2, 2).click();
  await panel.getByRole('button', { name: 'More for this sheet' }).click();
  await p.getByRole('menuitem', { name: 'Insert row above' }).click();
  await expect(at(6, 2)).toHaveText('₹4,700');
  await expect(grid).toBeFocused();
  await p.keyboard.press('Control+z');
  await expect(at(5, 2)).toHaveText('₹4,700');

  await panel.getByRole('button', { name: 'Add a sheet' }).click();
  await at(1, 1).click();
  await p.keyboard.type('=Sheet1!B5*2');
  await p.keyboard.press('Enter');
  await expect(at(1, 1)).toHaveText('₹9,400');
  await expect(panel.getByText('Saved', { exact: true })).toBeVisible();

  const file = p.waitForEvent('download');
  await panel.getByRole('button', { name: 'Share' }).click();
  await p.getByRole('menuitem', { name: /Excel workbook/ }).click();
  await (await file).saveAs(`out/office/${test.info().project.name}-sheet.xlsx`);
  await app.saved();
  await p.reload();
  await app.ready();
  await p.getByRole('button', { name: /^Open .*Trip/ }).first().click();
  await panel.getByRole('tab', { name: 'Untitled' }).click();
  await expect(at(5, 2)).toHaveText('₹4,700', { timeout: 20_000 });
});

test('WS-005 a whiteboard: notes, shapes, connectors, pen, undo, templates, and saved as a picture @core @phone', async ({ app }) => {
  const p = app.page;
  const phone = test.info().project.name === 'phone';
  await app.ask(`write it ${bot('<artifact title="Trip" kind="markdown">\n# Trip\n</artifact>')}`);
  await app.settled();
  const panel = p.getByRole('complementary', { name: /^Artifact panel/ });
  await panel.getByRole('button', { name: 'Open or make a file' }).click();
  await p.getByRole('menuitem', { name: 'Whiteboard' }).click();
  const board = panel.getByRole('application');
  await expect(panel.getByText('Nothing here yet')).toBeVisible();
  await shot(p, 'board-blank');
  const box = (await board.boundingBox())!;
  const tool = (name: string) => panel.getByRole('button', { name, exact: true }).click();
  const note = (t: string) => board.locator('.ci.note', { hasText: t });

  // A note, typed on straight away.
  await tool('Sticky note');
  await p.mouse.click(box.x + box.width * 0.3, box.y + 130);
  await p.keyboard.type('Book the bus');
  await p.keyboard.press('Escape');
  await expect(note('Book the bus')).toBeVisible();
  await expect(note('Book the bus')).toHaveCSS('background-color', 'rgb(255, 224, 102)');

  // A shape, dragged out to a size.
  await tool('Shapes');
  await p.getByRole('menuitemradio', { name: 'Rectangle' }).click();
  await p.mouse.move(box.x + box.width * 0.55, box.y + 290);
  await p.mouse.down();
  await p.mouse.move(box.x + box.width * 0.55 + 130, box.y + 370, { steps: 5 });
  await p.mouse.up();
  const rect = board.locator('.ci.rect');
  await expect(rect).toBeVisible();
  await p.keyboard.press('Enter');
  await p.keyboard.type('Go');
  await p.keyboard.press('Escape');
  await expect(rect).toHaveText('Go');

  // Joined by an arrow that follows when one of them is moved.
  const mid = async (l: typeof rect) => { const b = (await l.boundingBox())!; return [b.x + b.width / 2, b.y + b.height / 2] as const; };
  await tool('Connector');
  const [ax, ay] = await mid(note('Book the bus'));
  const [bx, by] = await mid(rect);
  await p.mouse.move(ax, ay);
  await p.mouse.down();
  await p.mouse.move(bx, by, { steps: 6 });
  await p.mouse.up();
  const line = board.locator('svg.cl path').nth(1);
  const before = await line.getAttribute('d');
  await p.mouse.move(bx, by);
  await p.mouse.down();
  await p.mouse.move(bx - 30, by + 60, { steps: 6 });
  await p.mouse.up();
  await expect(line).not.toHaveAttribute('d', before!);
  await p.keyboard.press('Control+z');
  await expect(line).toHaveAttribute('d', before!);

  await tool('Pen');
  await p.mouse.move(box.x + 40, box.y + 330);
  await p.mouse.down();
  for (let i = 1; i < 20; i++) await p.mouse.move(box.x + 40 + i * 5, box.y + 330 + Math.sin(i / 2) * 18);
  await p.mouse.up();
  await expect(board.locator('.ci.pen')).toHaveCount(1);
  await tool('Select');

  // Picked: its own bar, with colour and size.
  await p.mouse.click(ax, ay);
  const its = panel.getByRole('toolbar', { name: 'What is picked' });
  await its.getByRole('button', { name: 'Fill' }).click();
  await p.getByRole('button', { name: 'Green' }).click();
  await expect(note('Book the bus')).toHaveCSS('background-color', 'rgb(134, 217, 146)');
  await shot(p, 'board-made');

  await p.keyboard.press('Control+d');
  await expect(board.locator('.ci.note')).toHaveCount(2);
  await p.keyboard.press('Delete');
  await expect(board.locator('.ci.note')).toHaveCount(1);

  // Zoomed where the pointer is, and back.
  await p.mouse.move(box.x + 100, box.y + 200);
  await p.keyboard.down('Control');
  await p.mouse.wheel(0, -240);
  await p.keyboard.up('Control');
  if (!phone) await expect(panel.getByRole('button', { name: /^Zoom (1[1-9]\d|[2-9]\d\d)%/ })).toBeVisible();

  await panel.getByRole('button', { name: 'Page 1' }).click();
  await p.getByRole('menuitem', { name: 'Add a page' }).click();
  await expect(panel.getByText('Nothing here yet')).toBeVisible();
  await panel.getByRole('button', { name: 'Retro' }).click();
  await expect(board.locator('.ci.frame .label')).toHaveText(['Went well', 'To improve', 'Actions']);
  await shot(p, 'board-retro');
  if (!phone) {
    const f = board.locator('.ci.frame').first();
    // The view is still moving to show the whole new board.
    let at = '';
    await expect.poll(async () => { const was = at; at = JSON.stringify(await note('Demo').boundingBox()); return was === at; }, { intervals: [250] }).toBe(true);
    const had = (await note('Demo').boundingBox())!;
    const fb = (await f.boundingBox())!;
    await p.mouse.move(fb.x + fb.width / 2, fb.y + fb.height - 20);
    await p.mouse.down();
    await p.mouse.move(fb.x + fb.width / 2, fb.y + fb.height + 20, { steps: 5 });
    await p.mouse.up();
    expect((await note('Demo').boundingBox())!.y).toBeGreaterThan(had.y + 25);
  }
  await expect(panel.getByText('Saved', { exact: true })).toBeVisible();
  expect((await panel.boundingBox())!.x).toBeGreaterThanOrEqual(0);

  const file = p.waitForEvent('download');
  await panel.getByRole('button', { name: 'Share' }).click();
  await p.getByRole('menuitem', { name: /as a PNG/ }).click();
  await (await file).saveAs(`out/ws/${test.info().project.name}-board.png`);
  await app.saved();
  await p.reload();
  await app.ready();
  await p.getByRole('button', { name: /^Open .*Trip/ }).first().click();
  await panel.getByRole('tab', { name: 'Untitled' }).click();
  await expect(note('Book the bus')).toBeVisible({ timeout: 20_000 });
});

test('WS-006 a file is started from an empty chat, and the chat is in the list with it @core @phone', async ({ app }) => {
  const p = app.page;
  await p.getByRole('button', { name: 'New file' }).click();
  await p.getByRole('menuitem', { name: 'Docs' }).click();
  const panel = p.getByRole('complementary', { name: /^Artifact panel/ });
  await expect(panel.locator('.pnx-doc')).toBeFocused();
  await p.keyboard.type('Plan');
  await expect(panel.getByRole('tab', { name: 'Plan' })).toBeVisible();
  await shot(p, 'home-file');
  await expect(panel.getByText('Saved', { exact: true })).toBeVisible();
  await panel.getByRole('button', { name: 'Close artifact' }).click();
  await app.ask('hello');
  await p.getByRole('button', { name: 'New file' }).click();
  await p.getByRole('menuitem', { name: 'Whiteboard' }).click();
  await expect(panel.getByRole('tab')).toHaveText(['Plan', 'Untitled']);
});

test('WS-007 slides: first slide, words, theme, order, notes, presenting, and PowerPoint @core @phone', async ({ app }) => {
  const p = app.page;
  await p.getByRole('button', { name: 'New file' }).click();
  await p.getByRole('menuitem', { name: 'Slides' }).click();
  const panel = p.getByRole('complementary', { name: /^Artifact panel/ });
  await expect(panel.getByText('Choose a first slide.')).toBeVisible();
  await shot(p, 'slides-blank');
  await panel.getByRole('button', { name: 'Title', exact: true }).click();
  const board = panel.getByRole('application');
  const title = board.locator('.ci.text', { hasText: 'Presentation title' });
  await title.dblclick();
  await p.keyboard.type('Trip to Hampi');
  await p.keyboard.press('Escape');
  await expect(board.locator('.ci.text', { hasText: 'Trip to Hampi' })).toBeVisible();
  const slides = panel.getByRole('tablist', { name: 'Slides' }).getByRole('tab');
  await expect(slides).toHaveCount(1);
  await panel.getByRole('button', { name: 'Add a slide' }).click();
  await p.getByRole('menuitem', { name: 'Bullets' }).click();
  await expect(slides).toHaveCount(2);
  await expect(slides.nth(1)).toHaveAttribute('aria-selected', 'true');
  // Typing in a list goes on with bullets.
  await board.locator('.ci.text', { hasText: 'First point' }).dblclick();
  await p.keyboard.type('• Bus');
  await p.keyboard.press('Enter');
  await p.keyboard.type('Ropes & tape');
  await p.keyboard.press('Escape');
  await expect(board.locator('.ci.text', { hasText: 'Ropes' })).toHaveText('• Bus\n• Ropes & tape');
  await panel.getByRole('button', { name: 'Theme' }).click();
  await p.getByRole('menuitemradio', { name: 'Night' }).click();
  await expect(board.locator('.pnx-sheet-page')).toHaveCSS('background-color', 'rgb(12, 12, 16)');
  await panel.getByRole('button', { name: 'Speaker notes' }).click();
  await panel.getByLabel('Notes for this slide').fill('Say why.');
  await shot(p, 'slides-made');
  await panel.getByRole('button', { name: 'Present', exact: true }).click();
  const show = p.getByRole('dialog', { name: /^Presenting/ });
  await expect(show.getByText('2 of 2')).toBeVisible();
  await p.keyboard.press('n');
  await expect(show.getByText('Say why.')).toBeVisible();
  await p.keyboard.press('ArrowLeft');
  await expect(show.getByText('1 of 2')).toBeVisible();
  await shot(p, 'slides-show');
  await p.keyboard.press('Escape');
  await expect(show).toHaveCount(0);
  await expect(panel.getByText('Saved', { exact: true })).toBeVisible();
  const file = p.waitForEvent('download');
  await panel.getByRole('button', { name: 'Share' }).click();
  await p.getByRole('menuitem', { name: /PowerPoint slides/ }).click();
  await (await file).saveAs(`out/office/${test.info().project.name}-slides.pptx`);
});

test('WS-008 a design: artboards, layers, lining up, and an artboard as a picture @core @phone', async ({ app }) => {
  const p = app.page;
  await p.getByRole('button', { name: 'New file' }).click();
  await p.getByRole('menuitem', { name: 'Design' }).click();
  const panel = p.getByRole('complementary', { name: /^Artifact panel/ });
  await expect(panel.getByText('Choose a first artboard.')).toBeVisible();
  await shot(p, 'design-blank');
  await panel.getByRole('button', { name: 'Phone', exact: true }).click();
  const board = panel.getByRole('application');
  await expect(board.locator('.ci.frame')).toHaveCSS('background-color', 'rgb(255, 255, 255)');
  await board.locator('.ci.rect', { hasText: 'Continue' }).click();
  const its = panel.getByRole('toolbar', { name: 'What is picked' });
  await its.getByRole('button', { name: 'Fill' }).click();
  await p.getByRole('button', { name: 'Accent', exact: true }).click();
  await expect(board.locator('.ci.rect', { hasText: 'Continue' })).toHaveCSS('background-color', 'rgb(91, 98, 214)');
  await panel.getByRole('button', { name: 'Layers' }).click();
  const layers = panel.getByRole('listbox', { name: 'Layers' });
  await expect(layers.getByRole('option')).toHaveCount(4);
  await shot(p, 'design-made');
  await layers.getByRole('option', { name: /Heading/ }).hover();
  await layers.getByRole('option', { name: /Heading/ }).getByRole('button', { name: 'Hide' }).click();
  await expect(board.locator('.ci.text', { hasText: 'Heading' })).toHaveCount(0);
  await p.keyboard.press('Control+z');
  await expect(board.locator('.ci.text', { hasText: 'Heading' })).toHaveCount(1);
  await expect(panel.getByText('Saved', { exact: true })).toBeVisible();
  const file = p.waitForEvent('download');
  await panel.getByRole('button', { name: 'Share' }).click();
  await p.getByRole('menuitem', { name: /^Phone/ }).click();
  await (await file).saveAs(`out/ws/${test.info().project.name}-artboard.png`);
});

test('WS-009 data: a format, some rows, and Primnox is asked to build it @core @phone', async ({ app }) => {
  const p = app.page;
  await p.getByRole('button', { name: 'New file' }).click();
  await p.getByRole('menuitem', { name: 'Data' }).click();
  const panel = p.getByRole('complementary', { name: /^Artifact panel/ });
  await panel.getByRole('radio', { name: 'Visual analysis' }).click();
  await shot(p, 'data-blank');
  await expect(panel.getByRole('button', { name: 'Build it' })).toBeDisabled();
  await panel.getByLabel('Your data').fill('Month,Sales\nJan,10\nFeb,14');
  await panel.getByLabel('Choose a data file').setInputFiles({ name: 'more.csv', mimeType: 'text/csv', buffer: Buffer.from('City,Days\nGoa,3\n') });
  await expect(panel.getByText('more.csv, 2 lines')).toBeVisible();
  await panel.getByRole('button', { name: 'Build it' }).click();
  await expect(app.asks.last()).toContainText('build a visual analysis from the data below', { timeout: 15_000 });
  await expect(app.asks.last()).toContainText('Goa,3');
  await app.settled();
});

test('WS-010 the model makes slides, a board and a sheet, and they open to be worked on @core', async ({ app }) => {
  const p = app.page;
  const panel = p.getByRole('complementary', { name: /^Artifact panel/ });
  const make = (kind: string, title: string, body: unknown) => app.ask(`make ${bot(`<artifact title="${title}" kind="${kind}">\n${JSON.stringify(body)}\n</artifact>`)}`);
  await make('slides', 'Deck', { theme: 'Night', pages: [{ name: 'One', items: [{ k: 'text', x: 92, y: 72, w: 1000, t: 'Hello deck', fs: 60, b: 1 }] }, { name: 'Two', items: [] }] });
  await expect(panel.getByRole('application').locator('.ci.text')).toHaveText('Hello deck');
  await expect(panel.getByRole('tablist', { name: 'Slides' }).getByRole('tab')).toHaveCount(2);
  await make('board', 'Ideas', { pages: [{ items: [{ id: 'a', k: 'note', x: 0, y: 0, t: 'First' }, { id: 'b', k: 'note', x: 300, y: 0, t: 'Second', c: 'blue' }, { k: 'line', from: 'a', to: 'b' }] }] });
  await expect(panel.getByRole('application').locator('.ci.note')).toHaveCount(2);
  await make('sheet', 'Money', { sheets: [{ name: 'Costs', rows: [['Item', 'Cost'], ['Bus', 1200], ['Total', '=SUM(B2:B2)']] }] });
  await expect(panel.getByRole('grid').locator('[aria-rowindex="3"] [aria-colindex="2"]')).toHaveText('1200');
  await expect(panel.getByRole('tablist', { name: 'Open files' }).getByRole('tab')).toHaveText(['Deck', 'Ideas', 'Money']);
  await shot(p, 'model-made');
});

test('WS-011 comments: on words, on a cell, on a note; reply, resolve, and still there after a reload @core @phone', async ({ app }) => {
  const p = app.page;
  const panel = p.getByRole('complementary', { name: /^Artifact panel/ });
  const side = panel.getByRole('complementary', { name: 'Comments' });
  const fresh = side.getByLabel('New comment');
  await p.getByRole('button', { name: 'New file' }).click();
  await p.getByRole('menuitem', { name: 'Docs' }).click();
  await expect(panel.locator('.pnx-doc')).toBeFocused();
  await p.keyboard.type('Trip');
  await p.keyboard.press('Enter');
  await p.keyboard.type('We leave at six sharp.');
  await expect(panel.getByText('Saved', { exact: true })).toBeAttached();
  await panel.locator('.pnx-doc p').first().evaluate((el) => {
    const r = document.createRange();
    r.setStart(el.firstChild!, 3);
    r.setEnd(el.firstChild!, 15);
    getSelection()!.removeAllRanges();
    getSelection()!.addRange(r);
  });
  await p.keyboard.press('Control+Alt+m');
  await expect(fresh).toBeFocused();
  await expect(side.locator('.new .about')).toHaveText('leave at six');
  await p.keyboard.type('Too early?');
  await p.keyboard.press('Enter');
  const card = side.getByRole('group', { name: 'Comment: Too early?' });
  await card.getByLabel('Reply').fill('Seven then');
  await card.getByLabel('Reply').press('Enter');
  await expect(card.getByText('Seven then')).toBeVisible();
  // The words are tinted by the browser; the document itself has nothing new in it.
  if (await p.evaluate(() => 'highlights' in CSS)) await expect.poll(() => p.evaluate(() => [...((CSS as unknown as { highlights: Map<string, Set<Range>> }).highlights.get('pnx-remark-on') ?? [])].map(String).join())).toBe('leave at six');
  await shot(p, 'comments-doc');
  await card.getByRole('button', { name: 'Resolve' }).click();
  await expect(card).toHaveCount(0);
  await side.getByRole('button', { name: 'Close comments' }).click();

  await panel.getByRole('button', { name: 'Open or make a file' }).click();
  await p.getByRole('menuitem', { name: 'Sheets' }).click();
  const cell = panel.getByRole('grid').locator('[aria-rowindex="3"] [aria-colindex="2"]');
  await cell.click();
  await p.keyboard.type('1200');
  await p.keyboard.press('Enter');
  await cell.click({ button: 'right' });
  await p.getByRole('menuitem', { name: 'Comment' }).click();
  await fresh.fill('Is this per person?');
  await fresh.press('Enter');
  await expect(side.getByRole('button', { name: 'B3' }).first()).toBeVisible();
  await side.getByRole('button', { name: 'Close comments' }).click();
  await expect(cell).toHaveClass(/said/);

  await panel.getByRole('button', { name: 'Open or make a file' }).click();
  await p.getByRole('menuitem', { name: 'Whiteboard' }).click();
  const board = panel.getByRole('application');
  await panel.getByRole('button', { name: 'Kanban' }).click();
  await panel.getByRole('button', { name: 'Comments' }).click();
  await fresh.fill('Who owns this?');
  await fresh.press('Enter');
  await expect(side.getByText('The whole file')).toBeVisible();
  await side.getByRole('button', { name: 'Close comments' }).click();
  const note = board.locator('.ci.rect', { hasText: 'First task' });
  await note.click({ button: 'right' });
  await p.getByRole('menuitem', { name: 'Comment' }).click();
  await fresh.fill('Move to Doing');
  await fresh.press('Enter');
  await side.getByRole('button', { name: 'Close comments' }).click();
  await expect(board.getByRole('button', { name: /^1 comment on/ })).toBeVisible();
  await shot(p, 'comments-board');
  await app.saved();
  await p.reload();
  await app.ready();
  // Nothing was ever said in this chat: it is found by its file's name, and opens on its files.
  const bar = p.getByRole('button', { name: 'Show sidebar' });
  // On a phone the chat that was open comes back with its files over everything.
  await p.waitForTimeout(1500);
  if (!(await panel.isVisible())) {
    if (await bar.isVisible()) await bar.click();
    await app.openChat(/^Trip/);
  }
  await panel.getByRole('tab', { name: 'Trip' }).click();
  await panel.getByRole('button', { name: 'Comments' }).click();
  await side.getByLabel('Resolved').click();
  await expect(side.getByText('Seven then')).toBeVisible();
});

test('WS-012 suggesting: the document stays as it is until a suggestion is accepted @core @phone', async ({ app }) => {
  const p = app.page;
  const panel = p.getByRole('complementary', { name: /^Artifact panel/ });
  const side = panel.getByRole('complementary', { name: 'Comments' });
  await p.getByRole('button', { name: 'New file' }).click();
  await p.getByRole('menuitem', { name: 'Docs' }).click();
  const doc = panel.locator('.pnx-doc');
  await expect(doc).toBeFocused();
  await p.keyboard.type('Trip');
  await p.keyboard.press('Enter');
  await p.keyboard.type('We leave at six.');
  await p.keyboard.press('Enter');
  await p.keyboard.type('Bring rope.');
  await expect(panel.getByText('Saved', { exact: true })).toBeAttached();
  const mode = async (name: string) => { await panel.getByRole('button', { name: /^Mode:/ }).click(); await p.getByRole('menuitemradio', { name }).click(); };
  await mode('Suggesting');
  await doc.locator('p').nth(0).click();
  await p.keyboard.press('End');
  await p.keyboard.type(' Sharp.');
  await doc.locator('p').nth(1).click();
  await p.keyboard.press('End');
  await p.keyboard.press('Enter');
  await p.keyboard.type('And water.');
  await expect(panel.getByRole('button', { name: 'Comments' })).toHaveText('2');
  await panel.getByRole('button', { name: 'Comments' }).click();
  const cards = side.getByRole('group', { name: 'Suggested change' });
  await expect(cards).toHaveCount(2);
  await shot(p, 'suggesting');
  await expect(cards.first().locator('ins')).toHaveText('Sharp.');
  await cards.first().getByRole('button', { name: 'Accept' }).click();
  await expect(cards).toHaveCount(1);
  await cards.first().getByRole('button', { name: 'Reject' }).click();
  await expect(cards).toHaveCount(0);
  await side.getByRole('button', { name: 'Close comments' }).click();
  await mode('Editing');
  await expect(doc.locator('p')).toHaveText(['We leave at six. Sharp.', 'Bring rope.']);
});

test('WS-013 an Excel file opens as a sheet, and the ask is about the cells chosen @core @phone', async ({ app }) => {
  const p = app.page;
  const panel = p.getByRole('complementary', { name: /^Artifact panel/ });
  await p.getByLabel('Open a spreadsheet').setInputFiles({ name: 'costs.csv', mimeType: 'text/csv', buffer: Buffer.from('Item,Cost\nBus,"1,200"\nTent,800\n') });
  await expect(panel.getByRole('tablist', { name: 'Open files' }).getByRole('tab', { name: 'costs' })).toBeVisible();
  const grid = panel.getByRole('grid');
  const cell = (r: number, c: number) => grid.locator(`[aria-rowindex="${r}"] [aria-colindex="${c}"]`);
  await expect(cell(2, 2)).toHaveText('1,200');
  await cell(2, 2).click();
  await cell(3, 2).click({ modifiers: ['Shift'] });
  await panel.getByRole('button', { name: 'Ask Primnox' }).click();
  await expect(panel.getByRole('button', { name: /^About B2:B3/ })).toBeVisible();
  await shot(p, 'ask-cells');
  await panel.getByLabel('Ask for a change to this artifact').fill('make these bold');
  await panel.getByRole('button', { name: 'Send this change' }).click();
  await expect(app.asks.last()).toContainText('about cells B2:B3 of the sheet "costs": make these bold', { timeout: 15_000 });
  await app.settled();
});
