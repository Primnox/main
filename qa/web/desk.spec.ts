/* The desktop app's screens, and this month's features, against the real service. */
import { expect, test, type Page } from '@playwright/test';
import { mkdirSync } from 'node:fs';

const DIR = 'out/desk';
mkdirSync(DIR, { recursive: true });
const errors: string[] = [];
const box = (p: Page) => p.getByRole('textbox', { name: 'Message' });
const ask = async (p: Page, text: string) => {
  const n = await p.locator('.pnx-you, .pnx-cover').count();
  await box(p).fill(text);
  await box(p).press('Enter');
  await expect(p.locator('.pnx-you, .pnx-cover')).toHaveCount(n + 1);
  await expect(p.getByRole('button', { name: /Ask again for a new reply|^Retry$/ }).last()).toBeVisible({ timeout: 60_000 });
  await expect(p.getByRole('button', { name: 'Stop', exact: true })).toHaveCount(0);
};
const open = async (p: Page) => {
  p.on('pageerror', (e) => errors.push(String(e)));
  p.on('console', (m) => m.type() === 'error' && errors.push(m.text().slice(0, 300)));
  await p.goto('/?guest=1');
  await p.mouse.move(700, 300); // off the sidebar, whose preview opens over its buttons
  await expect(box(p)).toBeEnabled({ timeout: 60_000 });
};
const snap = async (p: Page, name: string) => {
  await p.waitForTimeout(700);
  await p.screenshot({ path: `${DIR}/desk-dark-${name}.png` });
};

test('chat features on the desktop service', async ({ page: p }) => {
  await open(p);
  await snap(p, '00home');
  for (const q of ['one', 'two', 'three', 'four']) await ask(p, q);
  await snap(p, '01chat');
  await p.getByRole('button', { name: 'Change this reply' }).click();
  await p.getByRole('menuitem', { name: 'Shorter' }).click();
  await expect(p.getByLabel('Version 2 of 2')).toBeVisible({ timeout: 30_000 });
  await p.locator('.pnx-turn').nth(1).hover();
  await p.getByRole('button', { name: 'Continue in a new chat from here' }).nth(1).click();
  await expect(p.locator('.pnx-you, .pnx-cover')).toHaveCount(2);
  await expect(p.getByRole('gridcell', { name: 'one (continued)', exact: true })).toBeVisible();
  await box(p).fill('/new');
  await p.getByRole('option', { name: /New command/ }).click();
  const d = p.getByRole('dialog', { name: 'New command' });
  await d.getByRole('textbox', { name: 'Name' }).fill('standup');
  await d.getByRole('textbox', { name: 'What it writes' }).fill('Write my standup from: ');
  await d.getByRole('button', { name: 'Save' }).click();
  await expect(d).toHaveCount(0);
  await p.reload();
  await expect(box(p)).toBeEnabled({ timeout: 60_000 });
  await box(p).fill('/sta');
  await expect(p.getByRole('option', { name: /standup/ })).toBeVisible();
  await box(p).press('Enter');
  await expect(box(p)).toHaveValue(/^Write my standup from:/);
  await box(p).fill('');
});

test('every screen opens, and nothing breaks', async ({ page: p }) => {
  await open(p);
  errors.length = 0;
  const rail = p.getByRole('navigation', { name: 'Sidebar' });
  const names = (await rail.getByRole('button').allInnerTexts()).map((t) => t.split('\n')[0]!.trim()).filter(Boolean);
  console.log('rail:', names.join(', '));
  for (const [i, n] of ['Library', 'Study', 'Code', 'Calendar', 'Notes', 'Memory', 'Projects'].entries()) {
    const b = p.getByRole('button', { name: n, exact: true }).or(p.getByRole('tab', { name: n, exact: true })).first();
    if (!(await b.isVisible().catch(() => false))) {
      console.log('not found:', n);
      continue;
    }
    await b.click();
    await snap(p, `1${i}${n.toLowerCase()}`);
  }
  await p.keyboard.press('Control+,');
  for (const t of await p.getByRole('tab').allInnerTexts()) {
    const tab = p.getByRole('tab', { name: t.trim(), exact: true });
    if (!(await tab.isVisible().catch(() => false))) continue;
    await tab.click();
    await snap(p, `2set-${t.trim().toLowerCase().replace(/\W+/g, '-')}`);
  }
  // It only used to print these. A refused request is told in words on the page (nobody is signed in here); anything else is a break.
  expect([...new Set(errors)].filter((e) => !e.startsWith('Failed to load resource'))).toEqual([]);
});

test('a document is changed by hand, kept as a version, and its card opens the newest', async ({ page: p }) => {
  await open(p);
  const viewer = p.getByRole('dialog').first();
  await p.locator('input[type=file]').first().setInputFiles(['list.xlsx', 'plan.docx', 'plan.pptx'].map((f) => `../../frontend/tests/fixtures/office/${f}`));
  await expect(p.getByText('plan.pptx').first()).toBeVisible();
  await ask(p, 'look at these');
  const card = (name: string) => p.getByRole('main').getByRole('button', { name: new RegExp(name.replace('.', '\\.')) }).first();
  await card('list.xlsx').click();
  await viewer.getByRole('button', { name: 'Edit', exact: true }).click();
  await viewer.locator('[data-at="1-1"]').click();
  await p.keyboard.type('2000');
  await p.keyboard.press('Enter');
  await expect(viewer.locator('[data-at="5-3"]')).toHaveText('4342');
  await p.keyboard.press('Control+z');
  await expect(viewer.locator('[data-at="5-3"]')).toHaveText('2742');
  await p.keyboard.press('Control+y');
  await expect(viewer.locator('[data-at="5-3"]')).toHaveText('4342');
  await snap(p, 'edit-excel');
  await p.keyboard.press('Control+s');
  await expect(viewer.getByText(/Saved\. The version before/)).toBeVisible();
  await snap(p, 'edit-saved');
  await p.keyboard.press('Escape');
  await expect(p.getByRole('dialog')).toHaveCount(0);
  // The same card in the same old message.
  await card('list.xlsx').click();
  await expect(viewer.locator('[data-at="5-3"]')).toHaveText('4342');
  await viewer.getByRole('button', { name: /Versions \(2\)/ }).click();
  await p.getByRole('menuitem', { name: /Version 1 · First version/ }).click();
  await expect(viewer.locator('[data-at="5-3"]')).toHaveText('2742');
  await p.keyboard.press('Escape');
  await card('plan.docx').click();
  await viewer.getByRole('button', { name: 'Edit', exact: true }).click();
  await viewer.getByRole('textbox').filter({ hasText: /^Snacks$/ }).click();
  await p.keyboard.press('End');
  await p.keyboard.type(' for two');
  // Closed without Save: kept all the same.
  await p.keyboard.press('Escape');
  await p.keyboard.press('Escape');
  await expect(p.getByRole('dialog')).toHaveCount(0);
  await card('plan.docx').click();
  await expect(viewer.getByText('Snacks for two')).toBeVisible();
});
