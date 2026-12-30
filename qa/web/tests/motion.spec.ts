/* Things flow instead of snapping, and hold still for anyone who asked for less motion. */
import { bot, expect, test } from '../rig/fixtures';
import type { Page } from '@playwright/test';

/** Every distinct value `read` gives over the next `ms`, a frame at a time, starting now. */
const watch = (p: Page, read: string, ms = 600) =>
  p.evaluate(
    ([src, ms]) =>
      new Promise<unknown[]>((done) => {
        const f = new Function(`return (${src})`) as () => unknown;
        const seen = new Set<unknown>();
        const t0 = performance.now();
        const step = () => {
          seen.add(f());
          if (performance.now() - t0 < (ms as number)) requestAnimationFrame(step);
          else done([...seen]);
        };
        step();
      }),
    [read, ms] as const,
  );
const BOX = `Math.round(document.querySelector('.pnx-composer')?.getBoundingClientRect().top ?? -1)`;
const GLIDE = `document.getAnimations().some((a) => String(a.effect?.pseudoElement).includes('view-transition-group(pnx-main)'))`;

test('MOT-001 the message box travels from home to the foot of the chat', async ({ app }) => {
  const p = app.page;
  await app.composer.fill('hello');
  const seen = watch(p, BOX, 1500);
  await app.composer.press('Enter');
  expect((await seen).length).toBeGreaterThan(6);
  await app.settled();
});

test('MOT-002 folding the sidebar, opening Settings and Library glide, and clicks still land', async ({ app }) => {
  const p = app.page;
  await app.ask('hello');
  for (const go of [
    () => p.getByRole('button', { name: 'Collapse sidebar' }).click(),
    () => p.getByRole('button', { name: 'Library', exact: true }).first().click(),
    () => app.settings(),
  ]) {
    const seen = watch(p, GLIDE, 2500);
    await go();
    expect(await seen).toContain(true);
    await p.waitForTimeout(500);
  }
  // Pressed while the window is still moving: the click goes to the app.
  await p.getByRole('tab', { name: 'General', exact: true }).click();
  await expect(p.getByText('Instructions for every chat')).toBeVisible();
  expect(await p.evaluate(() => 'pnxGlide' in document.documentElement.dataset)).toBe(false);
  expect(app.errors.filter((e) => !/Failed to load|ERR_FAILED/.test(e))).toEqual([]);
});

test('MOT-003 words fade in while a reply is written, and are plain text once it is done', async ({ app, person }) => {
  const p = app.page;
  await person.set({ script: { go: '[[slow:60,30]]', md: bot('One **two** three.\n\n- a b\n- c d') } });
  await app.send('go');
  await expect.poll(() => p.locator('.pnx-word').count()).toBeGreaterThan(5);
  await expect(p.locator('.pnx-composer[data-working]')).toBeVisible();
  await app.settled();
  await expect(p.locator('.pnx-word')).toHaveCount(0);
  await expect(p.locator('.pnx-composer[data-working]')).toHaveCount(0);
  await expect(app.replies.last()).toContainText('w59 w60');
  await app.ask('md');
  await expect(app.replies.last().locator('li')).toHaveText(['a b', 'c d']);
});

test('MOT-004 the open chat\'s plate slides to the chat you pick', async ({ app }) => {
  const p = app.page;
  for (const t of ['alpha', 'bravo', 'charlie']) {
    await app.newChat();
    await app.ask(t);
  }
  const seen = watch(p, `Math.round(document.querySelector('[aria-current=page] > span[aria-hidden]')?.getBoundingClientRect().top ?? -1)`, 1200);
  await app.openChat('alpha');
  expect((await seen).filter((v) => v !== -1).length).toBeGreaterThan(4);
});

test('MOT-005 nothing moves when the system asks for less motion', async ({ app }) => {
  const p = app.page;
  await p.emulateMedia({ reducedMotion: 'reduce' });
  await app.composer.fill('hello');
  const seen = watch(p, BOX, 1500);
  await app.composer.press('Enter');
  expect((await seen).length).toBeLessThan(5);
  await app.settled();
  const glide = watch(p, GLIDE, 700);
  await p.getByRole('button', { name: 'Collapse sidebar' }).click();
  expect(await glide).toEqual([false]);
});

test('UI-001 a message shows the files it was sent with, at once and after a reload, and no preview jumps open', async ({ app }) => {
  const p = app.page;
  const chooser = p.waitForEvent('filechooser');
  await p.getByRole('button', { name: 'Attach files' }).click();
  await (await chooser).setFiles([{ name: 'notes.txt', mimeType: 'text/plain', buffer: Buffer.from('hello') }]);
  await p.waitForTimeout(900);
  await app.ask('read this');
  const sent = p.getByRole('group', { name: 'Files you sent' });
  await expect(sent.getByRole('button', { name: 'Open notes.txt' })).toBeVisible();
  await expect(p.getByRole('button', { name: /close/i })).toHaveCount(0);
  await app.saved();
  await p.reload();
  await app.ready();
  await expect(sent.getByRole('button', { name: 'Open notes.txt' })).toBeVisible();
});

test('UI-002 nothing on the web offers what only the desktop has', async ({ app }) => {
  const p = app.page;
  await app.ask('hello');
  await expect(p.getByRole('button', { name: 'Usage', exact: true })).toHaveCount(0);
  await p.getByRole('button', { name: 'Chat list options' }).click();
  await expect(p.getByRole('menuitem', { name: 'New project' })).toBeVisible();
  await p.keyboard.press('Escape');
  await app.composer.fill('/');
  await expect(p.getByRole('option', { name: /Explain/ })).toBeVisible();
  await expect(p.getByRole('option', { name: /Remember/ })).toBeVisible(); // the web has a memory of its own since 2026-12-30
  await app.composer.fill('');
  await app.settings();
  for (const t of ['Tools', 'Advanced']) await expect(p.getByRole('tab', { name: t, exact: true })).toHaveCount(0);
});
