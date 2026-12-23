import AxeBuilder from '@axe-core/playwright';
import { readFileSync } from 'node:fs';
import { type App, bot, emailBox, expect, sev, test } from '../rig/fixtures';

const axe = async (app: App, where: string) => {
  // A tile fading in is measured half see-through, and its contrast with it (4.37 for ink on the accent, which is 7).
  // A cover that drifts as the chat scrolls is on the scroll's timeline, where 'running' is for ever: this never got past it.
  await app.page.waitForFunction(() => !document.getAnimations().some((a) => a.timeline === document.timeline && a.playState === 'running' && a.effect?.getComputedTiming().endTime !== Infinity));
  const r = await new AxeBuilder({ page: app.page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa']).exclude('iframe')
    .exclude('[data-tabster-dummy]') // Fluent's focus library puts these in; they pass focus on, by design
    .analyze();
  const list = r.violations.map((v) => `${where} · ${v.impact} · ${v.id} ×${v.nodes.length}: ${v.nodes[0]!.target.join(' ')} — ${(v.nodes[0]!.any[0]?.message ?? v.help).slice(0, 170)}`);
  for (const l of list) test.info().annotations.push({ type: 'saw', description: l });
  return list;
};
const sideways = (app: App) => app.page.evaluate(() => Math.max(0, document.documentElement.scrollWidth - innerWidth));

test('A11Y-001 sign-in page passes the accessibility scan', sev('S1'), async ({ open }) => {
  const app = await open();
  await app.page.goto('/');
  await expect(emailBox(app.page)).toBeVisible();
  await app.page.waitForTimeout(3500);
  expect(await axe(app, 'sign-in')).toEqual([]);
});

test('A11Y-002 home, a chat and settings pass the accessibility scan (dark)', sev('S2'), async ({ app }) => {
  const all = await axe(app, 'home');
  await app.ask(`rich ${bot('# T\n\ntext `code` [l](https://example.com)\n\n```js\nconst a = 1 // note\n```\n\n|a|b|\n|-|-|\n|1|2|')}`);
  await app.page.waitForTimeout(800);
  all.push(...(await axe(app, 'chat')));
  await app.settings('Account');
  await app.page.waitForTimeout(600);
  all.push(...(await axe(app, 'settings')));
  expect(all).toEqual([]);
});

test('A11Y-003 home, a chat and settings pass the accessibility scan (light)', sev('S2'), async ({ app }) => {
  await app.settings('Appearance');
  await app.page.getByText('Light', { exact: true }).first().click();
  await app.page.waitForTimeout(900);
  const all = await axe(app, 'settings');
  await app.page.keyboard.press('Escape');
  await app.page.getByRole('button', { name: 'New chat', exact: true }).first().click();
  await app.ask(`rich ${bot('# T\n\ntext `code` [l](https://example.com)\n\n```js\nconst a = 1 // note\n```')}`);
  await app.page.waitForTimeout(800);
  all.push(...(await axe(app, 'chat')));
  await app.page.screenshot({ path: test.info().outputPath('light.png') });
  expect(all).toEqual([]);
});

test('A11Y-004 everything in a chat can be reached with Tab, with a visible focus ring', sev('S1'), async ({ app }) => {
  await app.ask('keyboard only');
  await app.page.locator('body').click({ position: { x: 640, y: 5 } });
  const seen = new Set<string>();
  const noRing: string[] = [];
  for (let i = 0; i < 45; i++) {
    await app.page.keyboard.press('Tab');
    const f = await app.page.evaluate(() => {
      const e = document.activeElement as HTMLElement | null;
      if (!e || e === document.body) return null;
      const css = (x: Element, p?: string) => getComputedStyle(x, p);
      const ring = [css(e), css(e, '::after'), css(e, '::before'), e.parentElement ? css(e.parentElement, '::after') : css(e), e.parentElement ? css(e.parentElement) : css(e)].some(
        (s) => (s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0) || s.boxShadow !== 'none' || (parseFloat(s.borderTopWidth) >= 2 && s.borderTopStyle !== 'none'),
      );
      return { name: (e.getAttribute('aria-label') ?? e.textContent ?? e.tagName).trim().slice(0, 50), ring };
    });
    if (!f) continue;
    seen.add(f.name);
    if (!f.ring) noRing.push(f.name);
  }
  test.info().annotations.push({ type: 'saw', description: `reached: ${[...seen].join(', ')}` });
  // The sidebar is one Tab stop; arrows move inside it.
  await app.page.getByRole('button', { name: 'New chat', exact: true }).first().focus();
  for (let i = 0; i < 4; i++) {
    await app.page.keyboard.press('ArrowDown');
    seen.add(await app.page.evaluate(() => document.activeElement?.textContent?.trim() ?? ''));
  }
  for (const want of ['New chat', 'Search', 'Library', 'Message', 'Attach files', 'Copy reply', 'Ask again for a new reply']) expect([...seen].join('|')).toContain(want);
  expect([...new Set(noRing)]).toEqual([]);
});

test('A11Y-005 dialogs trap focus, close with Escape and give focus back', sev('S2'), async ({ app }) => {
  await app.ask('dialog test');
  const b = app.page.getByRole('button', { name: 'Search', exact: true });
  await b.focus();
  await app.page.keyboard.press('Enter');
  const d = app.page.getByRole('dialog');
  await expect(d).toBeVisible();
  for (let i = 0; i < 12; i++) await app.page.keyboard.press('Tab');
  expect(await app.page.evaluate(() => !!document.activeElement?.closest('[role=dialog]'))).toBe(true);
  await app.page.keyboard.press('Escape');
  await expect(d).toHaveCount(0);
  await app.page.waitForTimeout(400);
  expect(await app.page.evaluate(() => document.activeElement?.textContent ?? '')).toMatch(/Search/);
});

test('A11Y-006 every icon button has a name', sev('S2'), async ({ app }) => {
  await app.ask('names test');
  const bad = await app.page.locator('button:visible').evaluateAll((l) => l.filter((b) => !(b.getAttribute('aria-label') || b.textContent?.trim() || b.getAttribute('aria-labelledby') || b.title)).map((b) => b.outerHTML.slice(0, 150)));
  expect(bad).toEqual([]);
});

test('A11Y-007 with reduced motion on, nothing keeps moving', sev('S3'), async ({ app }) => {
  await app.page.emulateMedia({ reducedMotion: 'reduce' });
  await app.page.reload();
  await app.ready();
  await app.page.waitForTimeout(1500);
  const moving = await app.page.evaluate(() =>
    document.getAnimations().filter((a) => a.playState === 'running' && Number(a.effect?.getComputedTiming().duration) > 50).map((a) => (a as CSSAnimation).animationName ?? 'transition'),
  );
  expect(moving).toEqual([]);
});

test('A11Y-008 screen readers are told when a reply finishes', sev('S2'), async ({ app }) => {
  await app.ask('announce');
  await expect(app.page.getByRole('status').filter({ hasText: 'Reply finished' }).first()).toBeAttached();
});

test('I18N-001 Hindi, Telugu, Arabic, Japanese, French and emoji come back unbroken @core', sev('S2'), async ({ app }) => {
  const lines = ['नमस्ते, आप कैसे हैं?', 'నమస్కారం, మీరు ఎలా ఉన్నారు?', 'مرحبا، كيف حالك؟ hello', 'こんにちは、元気ですか', 'Ça va très bien, œuvre', '👨‍👩‍👧‍👦 🏳️‍🌈 é'];
  for (const l of lines) await app.ask(l);
  for (const l of lines) expect((await app.asks.allTextContents()).join('\n')).toContain(l);
  await app.saved();
  await app.page.reload();
  await app.ready();
  await app.openChat(/नमस्ते/);
  await expect(app.asks).toHaveCount(lines.length);
  const all = (await app.replies.allTextContents()).join('\n');
  for (const l of lines) expect(all).toContain(l);
  expect(await app.page.locator('body').innerText()).not.toContain('�');
});

test('I18N-002 an Arabic reply reads right to left', sev('S3'), async ({ app }) => {
  await app.ask(`ar ${bot('مرحبا، هذا رد باللغة العربية مع كلمة English في الوسط.')}`);
  expect(await app.replies.last().evaluate((e) => getComputedStyle(e).direction)).toBe('rtl');
});

test('I18N-003 pressing Enter to pick a word in a Japanese or Hindi keyboard does not send', sev('S1'), async ({ app }) => {
  await app.composer.fill('にほ');
  await app.composer.dispatchEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 229, isComposing: true, bubbles: true, cancelable: true });
  await app.page.waitForTimeout(800);
  expect((await app.who.state()).completions).toHaveLength(0);
});

for (const [w, h] of [[320, 640], [375, 812], [768, 1024], [1024, 700], [1920, 1080]] as const)
  test(`BRW-004 nothing spills sideways at ${w}px, and you can type and send`, sev('S2'), async ({ app }) => {
    await app.page.setViewportSize({ width: w, height: h });
    await app.ask(`wide ${bot(`| ${'column | '.repeat(14)}\n|${'-|'.repeat(14)}\n| ${'some value | '.repeat(14)}\n\n\`\`\`\n${'x'.repeat(400)}\n\`\`\`\n\nhttps://example.com/${'a'.repeat(250)}\n\n$$\\sum_{i=0}^{n} \\frac{a_i x^i + b_i y^i + c_i z^i + d_i w^i}{\\sqrt{1 + x^2 + y^2 + z^2 + w^2}} + \\int_0^\\infty e^{-x^2} dx$$`)}`);
    await app.page.waitForTimeout(600);
    await app.page.screenshot({ path: test.info().outputPath(`w${w}.png`) });
    expect(await sideways(app)).toBe(0);
    const box = (await app.composer.boundingBox())!;
    expect(box.x).toBeGreaterThanOrEqual(0);
    expect(box.x + box.width).toBeLessThanOrEqual(w + 1);
    expect(box.y + box.height).toBeLessThanOrEqual(h + 1);
    const clipped = await app.replies.last().evaluate((e) => {
      const r = e.getBoundingClientRect();
      return [...e.querySelectorAll('p,pre,table,.katex-display')].filter((x) => x.getBoundingClientRect().right > Math.max(r.right, innerWidth) + 2 && !x.closest('[style*=overflow],pre,div')).length;
    });
    expect(clipped).toBe(0);
  });

test('BRW-007 usable at 200% and 400% zoom', sev('S2'), async ({ app }) => {
  for (const z of [2, 4]) {
    await app.page.setViewportSize({ width: Math.round(1280 / z), height: Math.round(800 / z) });
    await app.page.waitForTimeout(700);
    await app.page.screenshot({ path: test.info().outputPath(`zoom${z}.png`) });
    expect(await sideways(app), `${z * 100}%`).toBe(0);
    await app.composer.scrollIntoViewIfNeeded(); // a short window may scroll; it must not be cut off
    const b = await app.composer.boundingBox();
    expect(b && b.width > 100 && b.y + b.height <= 800 / z + 1, `message box on screen at ${z * 100}%`).toBeTruthy();
  }
});

test('PHONE-001 on a phone, tap targets are big enough to hit @phone', sev('S2'), async ({ app }) => {
  await app.ask('phone test');
  await app.page.waitForTimeout(500);
  const small = await app.page.locator('button:visible').evaluateAll((l) =>
    l.map((b) => ({ n: (b.getAttribute('aria-label') ?? b.textContent ?? '').trim().slice(0, 40), r: b.getBoundingClientRect() })).filter((x) => x.r.width && (x.r.width < 24 || x.r.height < 24)).map((x) => `${x.n} ${Math.round(x.r.width)}×${Math.round(x.r.height)}`),
  );
  await app.page.screenshot({ path: test.info().outputPath('phone.png') });
  expect(small).toEqual([]);
});

test('PHONE-002 on a phone: open the chat list, switch chats, start a new one @phone', sev('S1'), async ({ app }, info) => {
  // With a mouse the folded sidebar opens by hovering, which rail-peek.test.tsx covers.
  test.skip(info.project.name !== 'phone');
  await app.ask('phone one');
  const open = app.page.getByRole('button', { name: /sidebar|chats|menu/i }).first();
  await open.click();
  await app.page.waitForTimeout(600);
  await app.page.screenshot({ path: test.info().outputPath('phone-list.png') });
  await app.page.getByRole('button', { name: 'New chat', exact: true }).first().click();
  await expect(app.asks).toHaveCount(0);
  await app.ask('phone two');
  await open.click();
  await app.chatRow(/phone one/).click();
  await expect(app.asks.first()).toContainText('phone one');
});

test('UI-001 a huge table, deep nesting, broken maths and an open code fence all render', sev('S2'), async ({ app }) => {
  const md = `${Array.from({ length: 300 }, (_, i) => `| ${i} | a | b |`).join('\n').replace('| 0 |', '| n | x | y |\n|-|-|-|\n| 0 |')}\n\n${Array.from({ length: 12 }, (_, i) => `${'  '.repeat(i)}- level ${i}`).join('\n')}\n\n$\\frac{1}{$ and $$\\notacommand{x}$$\n\n\`\`\`python\nprint("never closed")`;
  await app.ask(`render ${bot(md)}`);
  await expect(app.replies.last().locator('tr')).toHaveCount(301);
  await expect(app.replies.last()).toContainText('level 11');
  await expect(app.replies.last()).toContainText('never closed');
  expect(app.errors.filter((e) => e.startsWith('pageerror'))).toEqual([]);
});

test('UI-002 scrolling up while it writes is not fought', sev('S2'), async ({ app }) => {
  await app.ask(`long ${bot(Array.from({ length: 80 }, (_, i) => `Paragraph ${i}`).join('\n\n'))}`);
  await app.send('[[slow:200,25]]');
  await expect(app.replies.last()).toContainText('w5');
  const at = () => app.page.evaluate(() => Math.max(...[...document.querySelectorAll('main *')].filter((e) => e.scrollHeight > e.clientHeight + 200 && /auto|scroll/.test(getComputedStyle(e).overflowY)).map((e) => e.scrollTop)));
  await app.replies.first().hover();
  await app.page.mouse.wheel(0, -1500);
  await app.page.waitForTimeout(600);
  const a = await at();
  await app.page.waitForTimeout(2000);
  expect(Math.abs((await at()) - a)).toBeLessThan(40);
});

test('UI-003 menus stay on screen when opened from the edges', sev('S3'), async ({ app }) => {
  await app.ask('edges');
  await app.page.setViewportSize({ width: 700, height: 480 });
  await app.page.waitForTimeout(500);
  for (const open of [() => app.page.getByRole('button', { name: /^Model:/ }).click(), () => app.page.getByRole('button', { name: 'Copy or save' }).last().click()]) {
    await open();
    const m = app.page.getByRole('menu').or(app.page.getByRole('listbox')).or(app.page.getByRole('dialog')).last();
    await expect(m).toBeVisible();
    const b = (await m.boundingBox())!;
    expect(b.x >= -1 && b.y >= -1 && b.x + b.width <= 701 && b.y + b.height <= 481, JSON.stringify(b)).toBe(true);
    await app.page.keyboard.press('Escape');
  }
});

test('PHONE-003 an artifact opens over the chat and its Close button is on the screen @phone', sev('S1'), async ({ app }) => {
  for (const width of [390, 320]) {
    await app.page.setViewportSize({ width, height: 740 });
    for (const n of ['One', 'Two']) {
      await app.send(`make ${n}${width} ${bot(`<artifact title="${n}${width}" kind="html">\n<h1>${n}</h1>\n</artifact>\nDone.`)}`);
      const close = app.page.getByRole('button', { name: 'Close artifact' });
      await expect(close).toBeInViewport({ ratio: 1, timeout: 15_000 });
      await close.click();
      await app.settled();
      await expect(app.composer).toBeInViewport();
    }
  }
});

for (const [name, size] of [['desk', { width: 1280, height: 800 }], ['phone', { width: 390, height: 844 }]] as const)
  test(`A11Y-009 ${name}: closing Rename or Delete gives focus back to the chat it was about`, sev('S2'), async ({ app }) => {
    const page = app.page;
    for (const q of ['First question', 'Second question']) {
      await app.newChat();
      await app.ask(q);
    }
    await page.setViewportSize(size);
    const sidebar = page.getByRole('dialog', { name: 'Sidebar' });
    if (name === 'phone') await page.getByRole('button', { name: 'Show sidebar' }).first().click();
    const options = page.getByRole('button', { name: 'Options for First question' });
    for (const what of ['Rename', 'Delete']) {
      await app.menu('First question');
      await page.getByRole('menuitem', { name: what, exact: true }).focus();
      await page.keyboard.press('Enter');
      await page.getByRole('button', { name: 'Cancel' }).click();
      await expect(options).toBeFocused();
      // Hidden from a screen reader while focus was lost behind it.
      if (name === 'phone') await expect(sidebar).toBeVisible();
    }
    await app.menu('First question');
    await page.getByRole('menuitem', { name: 'Delete', exact: true }).click();
    await page.getByRole('button', { name: 'Delete', exact: true }).last().click();
    await expect(options).toHaveCount(0);
    await expect.poll(() => page.evaluate(() => !!document.activeElement?.closest('.pnx-rail'))).toBe(true);
  });
test('UI-004 every setting the search offers is there when you open it', sev('S2'), async ({ app }) => {
  test.setTimeout(180_000);
  // The list itself, read as text: importing it would bring the app's build settings along.
  const file = readFileSync(new URL('../../../frontend/src/app/settings/settingsIndex.ts', import.meta.url), 'utf8');
  const named = (after: string) => new Set([...file.slice(file.indexOf(after)).split(');')[0]!.matchAll(/'([^']+)'/g)].map((m) => m[1]!));
  const [hidden, tabs] = [named('const DESKTOP_ONLY'), named('const DESKTOP_TABS')];
  const offered = [...file.matchAll(/\{ tab: '([^']+)', label: '([^']+)'/g)].map((m) => ({ tab: m[1]!, label: m[2]! })).filter((e) => !hidden.has(e.label) && !tabs.has(e.tab));
  expect(offered.length).toBeGreaterThan(15);
  await app.settings();
  const find = app.page.getByPlaceholder('Find a setting');
  const nowhere: string[] = [];
  for (const { tab, label } of offered) {
    await find.fill(label);
    const hit = app.page.getByRole('option').filter({ hasText: label }).first();
    if (!(await hit.click({ timeout: 3000 }).then(() => true, () => false))) { nowhere.push(`${tab} › ${label}: not offered`); continue; }
    if (!(await app.page.locator('.pnx-landed').first().waitFor({ state: 'attached', timeout: 3000 }).then(() => true, () => false))) nowhere.push(`${tab} › ${label}: nothing to land on`);
    await app.page.waitForFunction(() => !document.querySelector('.pnx-landed'));
  }
  expect(nowhere).toEqual([]);
});

test('UI-030 the message box goes back to one line when it is emptied, however that happens @phone', sev('S2'), async ({ app }) => {
  await app.ask('hello');
  const box = app.composer;
  const tall = () => box.evaluate((e) => e.getBoundingClientRect().height);
  const settled = async () => { await app.page.waitForTimeout(400); return tall(); };
  const one = await settled();
  const long = 'A message long enough to wrap onto a second line, a third and even a fourth on a phone. '.repeat(3);
  await box.fill(long);
  expect(await settled()).toBeGreaterThan(one + 20);
  await box.fill('');
  expect(await settled()).toBe(one);
  await box.fill(long);
  await settled();
  await box.fill('one line');
  expect(await settled()).toBe(one);
  await box.fill(long);
  await box.press('Enter');
  expect(await settled()).toBe(one);
});

test('UI-031 a long message is changed in a box that shows it @phone', sev('S2'), async ({ app }) => {
  const { page } = app; // the signed-in one; the `page` fixture is a blank tab
  const long = Array.from({ length: 9 }, (_, i) => `Line ${i + 1} of what I asked.`).join('\n');
  await app.ask('first');
  await app.ask(long);
  await page.getByText('Line 3 of what I asked').last().hover();
  await page.getByRole('button', { name: 'Edit and ask again' }).click();
  const box = page.getByRole('textbox', { name: 'Edit your message' });
  await expect(box).toHaveValue(long);
  expect(await box.evaluate((e) => e.scrollHeight - e.clientHeight)).toBeLessThanOrEqual(1);
  await box.fill('short');
  expect(await box.evaluate((e) => e.getBoundingClientRect().height)).toBeLessThan(110);
  // Half the screen at most, and then it scrolls.
  await box.fill('line\n'.repeat(200));
  const [tall, half] = await box.evaluate((e) => [e.getBoundingClientRect().height, innerHeight / 2]);
  expect(tall).toBeLessThanOrEqual(half + 1);
  await expect(page.getByRole('button', { name: 'Cancel' })).toBeInViewport();
});

test('UI-032 a key in a very long text is drawn soon', sev('S2'), async ({ app }) => {
  // 2.3 s before 2026-12-23 (frontend/src/lib/textDir.ts).
  await app.composer.fill('some words of a very long log line '.repeat(26_000), { timeout: 30_000 });
  const key = await app.composer.evaluate(async (el: HTMLTextAreaElement) => {
    el.focus();
    const t = performance.now();
    document.execCommand('insertText', false, 'x');
    await new Promise((r) => requestAnimationFrame(() => setTimeout(r, 0)));
    return Math.round(performance.now() - t);
  });
  expect(key).toBeLessThan(1200);
});
