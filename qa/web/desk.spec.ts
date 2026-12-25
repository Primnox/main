/* The desktop app's screens, and this month's features, against the real service. */
import { expect, test, type Page } from '@playwright/test';
import { existsSync, mkdirSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { PLACES } from './places';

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

test('the box of a Code session is as tall as its words, and back again', async ({ page: p }) => {
  await open(p);
  await PLACES.code!(p);
  const words = box(p);
  const tall = async () => { await p.waitForTimeout(400); return words.evaluate((e) => e.getBoundingClientRect().height); };
  const empty = await tall();
  await words.fill('One paragraph with no line break in it, as people write them. '.repeat(8));
  const full = await tall();
  expect(full).toBeGreaterThan(empty + 20);
  expect(await words.evaluate((e) => e.scrollHeight - e.clientHeight)).toBeLessThanOrEqual(1);
  await snap(p, 'code-long');
  await words.fill('line\n'.repeat(60));
  expect(await tall()).toBeLessThanOrEqual(242);
  await words.fill('');
  expect(await tall()).toBe(empty);
});

test('in Code, no panel covers a button at the size the app opens, and Send keeps its row', async ({ page: p, request }) => {
  /* The bar went by the window's width: with the browser open at 1280 there were 424px for it, and Terminal, Tasks,
     Artifacts, Browser and More lay under the browser, out of reach, with Send on a second row. */
  const folder = path.join(process.env.DESK_HOME!, 'shop');
  mkdirSync(folder, { recursive: true });
  expect((await request.post('http://127.0.0.1:4199/code/sessions', { data: { folder } })).status()).toBe(200);
  await open(p);
  await PLACES.code!(p);
  await p.mouse.move(700, 300);
  await expect(p.getByRole('button', { name: 'More', exact: true }).last()).toBeVisible();
  const covered = () => p.evaluate(() => [...document.querySelectorAll('main button')].filter((e) => {
    const r = e.getBoundingClientRect();
    if (!r.width || r.bottom < 0 || r.top > innerHeight || getComputedStyle(e).visibility === 'hidden') return false;
    const at = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    return r.right > innerWidth || (!!at && !e.contains(at) && !at.contains(e));
  }).map((e) => e.getAttribute('aria-label') || e.textContent));
  const rows = () => p.evaluate(() => {
    const y = (n: string) => { const r = document.querySelector(`main .pnx-composer button[aria-label^="${n}"]`)!.getBoundingClientRect(); return Math.round(r.top + r.height / 2); };
    return Math.abs(y('Attach') - y('Send'));
  });
  const tool = async (name: string) => {
    await p.getByRole('button', { name: 'More', exact: true }).last().click();
    await p.getByRole('menuitem', { name: new RegExp(`^${name}`) }).click();
  };
  // Kept out of sight, and still opened from More.
  await p.getByRole('button', { name: 'More', exact: true }).last().click();
  await p.getByRole('menuitem', { name: /How hard it thinks/ }).click();
  await expect(p.getByRole('menuitemradio', { name: /^High/ })).toBeVisible();
  await p.keyboard.press('Escape');
  for (const [w, h] of [[1280, 800], [1100, 720], [1440, 900]] as const) {
    await p.setViewportSize({ width: w, height: h });
    for (const pane of ['Browser', 'Tasks']) {
      await tool(pane);
      await expect(p.getByRole('complementary', { name: pane })).toBeVisible();
      await p.waitForTimeout(500);
      // Below 1200 or so there is no room beside the session, and the browser is laid over it.
      if (!(pane === 'Browser' && w < 1200)) expect(await covered(), `${pane} at ${w}`).toEqual([]);
      if (w >= 1200) expect(await rows(), `the box with ${pane} at ${w}`).toBeLessThanOrEqual(2);
      await snap(p, `code-${pane.toLowerCase()}-${w}`);
      await p.keyboard.press('Control+\\');
      await expect(p.getByRole('complementary', { name: pane })).toHaveCount(0);
      await p.waitForTimeout(300); // and the bar has its tools back
    }
  }
});

test('in Code, a file made a moment ago is found, and Escape closes it', async ({ page: p, request }) => {
  const folder = path.join(process.env.DESK_HOME!, 'finder');
  mkdirSync(folder, { recursive: true });
  writeFileSync(path.join(folder, 'old.txt'), 'old');
  expect((await request.post('http://127.0.0.1:4199/code/sessions', { data: { folder } })).status()).toBe(200);
  await open(p);
  await PLACES.code!(p);
  await expect(p.getByRole('button', { name: 'More', exact: true }).last()).toBeVisible();
  const find = p.getByRole('dialog', { name: 'Find a file' });
  await p.keyboard.press('Control+p');
  await expect(find.getByText('old.txt')).toBeVisible();
  await p.keyboard.press('Escape');
  writeFileSync(path.join(folder, 'theme.js'), 'new');
  await p.waitForTimeout(1100);
  // The list was kept for fifteen seconds, and what had just been written wasn't in it.
  await p.keyboard.press('Control+p');
  await p.keyboard.type('theme');
  await expect(find.getByText('theme.js')).toBeVisible();
  await p.keyboard.press('Enter');
  await expect(find).toHaveCount(0);
  await expect(p.getByRole('dialog')).toHaveCount(1);
  await p.keyboard.press('Escape');
  await expect(p.getByRole('dialog')).toHaveCount(0);
});

test('every screen opens, and nothing breaks', async ({ page: p }) => {
  await open(p);
  errors.length = 0;
  // By name, and each must be reached: six were looked for under names they no longer had, and skipped with a line in the log.
  for (const [name, go] of Object.entries(PLACES)) {
    await p.goto('/?guest=1');
    await p.mouse.move(700, 300);
    await expect(box(p)).toBeEnabled({ timeout: 60_000 });
    await go(p);
    await snap(p, `at-${name.toLowerCase().replace(/\W+/g, '-')}`);
    // Nobody is signed in here (`?guest=1`, dev builds only), and the list of devices says so.
    const trouble = p.getByText(/ran into a problem|didn't load|Couldn't load|Failed to fetch/).filter({ hasNotText: 'Sign in to your Primnox account' });
    await expect(trouble, name).toHaveCount(0);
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

/* Aiming at Code pressed Search: the folded sidebar slid open under the pointer with its rows one place up. */
test('the folded sidebar opens with every row where its icon was', async ({ page: p }) => {
  await p.goto('/?guest=1');
  await expect(p.getByRole('textbox', { name: 'Message' })).toBeEnabled({ timeout: 60_000 });
  const strip = p.getByTestId('rail-strip');
  // The icons slide in from the left as the app opens (x from -300 to 20 in about 250 ms). Measured on the way, one was aimed
  // at where it was off the window, and the sidebar never opened, or opened with nothing under the pointer: 1 or 2 runs in 10.
  const still = async () => { const at = async () => (await strip.getByRole('radio', { name: 'Chat', exact: true }).first().boundingBox())?.x; const was = await at(); await p.waitForTimeout(120); return was !== undefined && was > 0 && was === (await at()); };
  await expect.poll(still, { message: 'the icons came to rest' }).toBe(true);
  for (const name of ['Chat', 'Code', 'New chat', 'Search', 'Library']) {
    await p.mouse.move(800, 400);
    await expect(p.getByTestId('rail-peek')).toHaveCount(0);
    const box = (await strip.getByRole(name === 'Chat' || name === 'Code' ? 'radio' : 'button', { name, exact: true }).boundingBox())!;
    const [x, y] = [box.x + box.width / 2, box.y + box.height / 2];
    await p.mouse.move(x, y);
    const peek = p.getByTestId('rail-peek');
    await expect(peek).toBeVisible();
    await peek.evaluate((e) => Promise.all(e.getAnimations({ subtree: true }).filter((a) => a.effect?.getComputedTiming().iterations !== Infinity).map((a) => a.finished)));
    const under = await p.evaluate(([px, py]) => { const b = document.elementFromPoint(px, py)?.closest('button'); const r = b?.getBoundingClientRect(); return { says: b?.textContent ?? '', off: r ? Math.abs(r.top + r.height / 2 - py) : 99 }; }, [x, y] as const);
    expect(under.says, `under the pointer that aimed at ${name}`).toContain(name);
    expect(under.off, `${name} moved`).toBeLessThanOrEqual(1);
  }
});

/* "Choose a folder for the session first." was the answer to somebody's first request. */
test('in Code, a first request needs no folder: the project gets one, named from it', async ({ page: p, request }) => {
  await p.goto('/?guest=1');
  await p.mouse.move(800, 400);
  await expect(p.getByRole('textbox', { name: 'Message' })).toBeEnabled({ timeout: 60_000 });
  await PLACES.code!(p);
  await p.mouse.move(800, 780);
  // With sessions from the tests before this one, Code opens on the last of them, and its start screen on the last project.
  await p.getByRole('button', { name: /^New session/ }).first().click();
  await expect(p.getByRole('button', { name: /^Open a folder/ })).toBeVisible();
  const fresh = p.getByRole('button', { name: /^Start something new/ });
  if (await fresh.count()) await fresh.click();
  const box = p.getByRole('textbox', { name: 'Message' });
  await box.fill('मेरी दुकान का पेज बनाओ');
  await box.press('Enter');
  await expect(p.getByRole('button', { name: /^Open a folder/ })).toHaveCount(0);
  await expect(p.getByRole('button', { name: 'More', exact: true }).last()).toBeVisible();
  const { sessions } = await (await request.get('http://127.0.0.1:4199/code/sessions')).json();
  expect(sessions.map((s: { folder: string }) => s.folder.split(/[\\/]/).slice(-2).join('/'))).toContain('Primnox projects/मेरी दुकान का पेज बनाओ');
});

/* The model writes a card's buttons. In Code a message that starts with "!" is a command the person typed, run as it
   is and with no question; a button that said one ran it. */
test('in Code, a card’s button is a message and never a command, and what is half typed stays', async ({ page: p, request }) => {
  const folder = path.join(process.env.DESK_HOME!, 'cards');
  mkdirSync(folder, { recursive: true });
  const made = await request.post('http://127.0.0.1:4199/code/sessions', { data: { folder } });
  const { id } = await made.json();
  const ran: string[] = [];
  p.on('request', (r) => r.url().endsWith('/shell') && ran.push(r.url()));
  await open(p);
  await PLACES.code!(p);
  // The stand-in model says back what it is told, so this is its card.
  await box(p).fill(`Tests\n\n\`\`\`cards\n${JSON.stringify({ title: 'Tests passed', big: '42', buttons: ['!echo gone > gone.txt', 'Ship it'] })}\n\`\`\``);
  await box(p).press('Enter');
  const card = p.locator('.pnx-card', { hasText: 'Tests passed' });
  const button = card.getByRole('button', { name: '!echo gone > gone.txt' }).last();
  await expect(button).toBeVisible({ timeout: 60_000 });
  // Finished, not only drawn: while a request runs, a message is a note to it and is never a command.
  const asked = async () => (await (await request.get(`http://127.0.0.1:4199/conversations/${id}/history`)).json()).turns as { status: string; user_message: { text: string } }[];
  const done = (n: number) => expect.poll(async () => (await asked()).filter((t) => t.status === 'completed').length, { timeout: 60_000 }).toBe(n);
  await done(1);
  await p.waitForTimeout(500);
  await snap(p, 'code-card');
  await box(p).fill('half a thought');
  await button.click();
  await done(2);
  expect((await asked())[1].user_message.text).toBe('!echo gone > gone.txt');
  await expect(button).toBeDisabled();
  await expect(box(p)).toHaveValue('half a thought');
  await expect(card.getByRole('button', { name: 'Ship it' }).first()).toBeEnabled();
  expect(ran).toEqual([]);
  expect(existsSync(path.join(folder, 'gone.txt'))).toBe(false);
});

test('the look of cards is picked from cards, and kept', async ({ page: p, request }) => {
  const kept = async () => (await (await request.get('http://127.0.0.1:4199/settings')).json()).stored['chat.cards'];
  const looks = p.getByRole('radiogroup', { name: 'Cards' });
  const appearance = async () => { await p.keyboard.press('Control+,'); await p.getByRole('tab', { name: 'Appearance' }).click(); await looks.scrollIntoViewIfNeeded(); };
  await open(p);
  await appearance();
  await expect(looks.getByRole('radio', { name: /^Calm/ })).toBeChecked();
  await looks.getByRole('radio', { name: /^Loud/ }).click();
  await expect.poll(kept).toBe('loud');
  await snap(p, 'cards-look');
  await p.reload();
  await expect(box(p)).toBeEnabled({ timeout: 60_000 });
  await appearance();
  await expect(looks.getByRole('radio', { name: /^Loud/ })).toBeChecked();
  await looks.getByRole('radio', { name: /^Calm/ }).click();
  await expect.poll(kept).toBe('calm');
});

test('a card is poured, or liquid, when that is picked: and drawn in its colour', async ({ page: p, request }) => {
  await open(p);
  const set = async (way: string) => { await request.patch('http://127.0.0.1:4199/settings', { data: { settings: { 'look.style': way } } }); await p.reload(); await expect(box(p)).toBeEnabled({ timeout: 60_000 }); };
  await set('liquid');
  await ask(p, `Lunch?\n\n\`\`\`cards\n${JSON.stringify({ title: 'Lunch', big: 'Lemon rice.', text: 'Twenty minutes.', colour: '#3FB8AE' })}\n\`\`\``);
  const card = p.locator('.pnx-card', { hasText: 'Lemon rice.' }).last();
  // Its middle, a corner outside it, and the drop over it: red, green, blue and how solid.
  const seen = () => card.locator('canvas').evaluate((c: HTMLCanvasElement) => {
    const pen = c.getContext('2d')!;
    const at = (x: number, y: number) => [...pen.getImageData(Math.round(c.width * x), Math.round(c.height * y), 1, 1).data];
    return { middle: at(0.45, 0.8), corner: at(0.005, 0.01), drop: at(1 - (14 + 34 * 2.9) / c.clientWidth, 40 / c.clientHeight) };
  });
  const like = (got: number[], want: number[], by: number) => got.slice(0, 3).every((v, i) => Math.abs(v - want[i]) <= by) && got[3] === 255;
  await expect(card).toHaveAttribute('data-way', 'liquid');
  await expect.poll(async () => like((await seen()).middle, [63, 184, 174], 22), { timeout: 15_000 }).toBe(true);
  expect((await seen()).corner[3]).toBe(0);
  expect((await seen()).drop[3]).toBe(255);
  await snap(p, 'card-liquid');
  const again = () => p.getByText('Lunch?', { exact: false }).first().click();
  await set('poured');
  await again();
  await expect(card).toHaveAttribute('data-way', 'poured');
  await expect.poll(async () => like((await seen()).middle, [63, 184, 174], 3)).toBe(true);
  // The drop is the app's own, in the app's colour.
  expect(like((await seen()).drop, [142, 149, 225], 70)).toBe(true);
  await snap(p, 'card-poured');
  await set('flat');
  await again();
  await expect(card).toBeVisible();
  await expect(card.locator('canvas')).toHaveCount(0);
});

/* A search result, a saved chat and the clipboard showed {"title": "Dentist", "big": ...}. */
test('a card is its words in a search and on the clipboard, and its button waits for what is being typed', async ({ page: p, context }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write']);
  await open(p);
  await ask(p, `When is it, and where, and what should I bring with me on the day?\n\n\`\`\`cards\n${JSON.stringify({ title: 'Quillwort dentist', big: 'Fri 10:00', rows: [['Where', 'MG Road']], drawing: 'health', buttons: ['Move it to 11'] })}\n\`\`\``);
  const card = p.locator('.pnx-card', { hasText: 'Quillwort dentist' }).last();
  await expect(card).toBeVisible();
  await box(p).fill('And also');
  await card.getByRole('button', { name: 'Move it to 11' }).click();
  await expect(box(p)).toHaveValue('And also\n\nMove it to 11');
  await expect(card.getByRole('button', { name: 'Move it to 11' })).toBeEnabled();
  await box(p).fill('');
  await p.getByRole('button', { name: /^Copy/ }).last().click();
  const copied = p.getByRole('menuitem', { name: 'Copy as Markdown' });
  if (await copied.isVisible().catch(() => false)) await copied.click();
  await expect.poll(() => p.evaluate(() => navigator.clipboard.readText())).toContain('**Quillwort dentist: Fri 10:00**');
  await p.keyboard.press('Control+k');
  await p.keyboard.type('mg road');
  const hit = p.getByRole('dialog').getByText('Where: MG Road').first();
  await expect(hit).toBeVisible();
  await expect(p.getByRole('dialog')).not.toContainText('"title"');
  await snap(p, 'card-search');
  await p.keyboard.press('Escape');
});

test('a reminder pops up by itself, over whatever is open, and OK is the end of it', async ({ page: p, request }) => {
  await open(p);
  // Ten minutes and a few seconds off, so its reminder is due in those seconds.
  const made = await request.post('http://127.0.0.1:4199/calendar/events', { data: { title: 'Dentist', start: new Date(Date.now() + 604_000).toISOString(), location: 'MG Road' } });
  expect(made.ok()).toBe(true);
  const card = p.getByRole('article', { name: 'Reminder: Dentist' });
  await expect(card).toHaveCount(0);
  await expect(card).toBeVisible({ timeout: 25_000 });
  await expect(card).toContainText('In 10 minutes');
  await snap(p, 'reminder');
  await card.getByRole('button', { name: 'OK' }).click();
  await expect(card).toHaveCount(0);
  const left = await (await request.get('http://127.0.0.1:4199/calendar/reminders')).json();
  expect(left.due).toEqual([]);
  const { id } = await made.json();
  await request.delete(`http://127.0.0.1:4199/calendar/events/${id}`);
});

/* The week took the page down as the window went past the width where it has numbers and no words, and four notes stood as
   four strips. Neither can be seen without a browser. */
test('the walls, the shelf, the wave and the thread hold in every width', async ({ page: p, request }) => {
  test.setTimeout(150_000);
  const API = 'http://127.0.0.1:4199';
  const style = (to: string) => request.patch(`${API}/settings`, { data: { settings: { 'look.style': to } } });
  const said = errors.length;
  for (const title of ['One', 'Two', 'Three', 'Four']) await request.post(`${API}/workspaces`, { data: { title: `Wide ${title}`, content: 'What it says' } });
  const start = new Date(new Date().setHours(20, 0, 0, 0)).toISOString();
  await request.post(`${API}/calendar/events`, { data: { title: 'Late supper', start, end: new Date(Date.parse(start) + 36e5).toISOString() } });
  await request.post(`${API}/todos`, { data: { text: 'Measure the oven door' } });
  try {
    await style('liquid');
    await open(p);
    await p.getByRole('button', { name: /^Library/ }).first().click();
    const there: Record<string, () => ReturnType<Page['locator']>> = {
      Files: () => p.locator('.pnx-files-stage, .pnx-empty'), Notes: () => p.locator('.pnx-jots-wall'), Projects: () => p.locator('.pnx-wall, .pnx-empty'),
      Calendar: () => p.locator('.pnx-week'), 'To do': () => p.locator('.pnx-hang'), Lessons: () => p.locator('main h1, main h2'),
    };
    for (const [tab, what] of Object.entries(there)) {
      await p.setViewportSize({ width: 1280, height: 800 });
      await p.getByRole('tab', { name: tab, exact: true }).first().click();
      await expect(what().first()).toBeVisible();
      for (const width of [900, 700, 420, 320, 1000]) {
        await p.setViewportSize({ width, height: 760 });
        await p.waitForTimeout(250);
        await expect(what().first(), `${tab} at ${width}`).toBeVisible();
        expect(await p.evaluate(() => document.documentElement.scrollWidth - innerWidth), `${tab} at ${width} goes sideways`).toBeLessThanOrEqual(1);
        if (tab === 'Notes') expect(Math.min(...(await p.locator('.pnx-jot').evaluateAll((e) => e.map((x) => x.clientWidth)))), `a note at ${width}`).toBeGreaterThan(130);
      }
    }
    expect(errors.slice(said)).toEqual([]);
  } finally {
    await style('flat');
  }
});
