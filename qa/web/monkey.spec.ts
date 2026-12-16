/* Random clicks, keys and swipes, looking for crashes and dead ends:
     MONKEY=<runs> npx playwright test -c look.config.ts      SEED=n repeats one. */
import { App, Person, bot, expect, test, wire } from './rig/fixtures';

const rng = (seed: number) => () => {
  seed = (seed + 0x6d2b79f5) | 0;
  let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};
const RICH = bot('## Title\n\nWords and `code`.\n\n| a | b |\n|-|-|\n| 2 | x |\n| 1 | y |\n\n```html\n<!doctype html><title>Page</title><h1>Hi</h1>\n```\n\n- one\n- two');

const runs = Number(process.env.MONKEY ?? 1);
for (let k = 0; k < runs; k++) {
  const seed = process.env.SEED ? Number(process.env.SEED) : Number(process.env.FROM ?? 1000) + k * 77;
  test(`seed ${seed}`, async ({ browser }) => {
    test.setTimeout(240_000);
    const r = rng(seed);
    const pick = <T,>(l: T[]) => l[Math.floor(r() * l.length)]!;
    const phone = k % 3 === 2;
    const ctx = await browser.newContext({ baseURL: 'http://localhost:5480', viewport: phone ? { width: 390, height: 844 } : { width: 1280, height: 800 }, hasTouch: phone, isMobile: phone });
    await wire(ctx);
    const who = new Person(`monkey${seed}.${Date.now().toString(36)}@rig.test`);
    await who.set();
    const p = await ctx.newPage();
    const app = new App(p, who);
    const bad: string[] = [];
    const log: string[] = [];
    p.on('pageerror', (e) => bad.push(`crash: ${e.message} after ${log.slice(-4).join(' > ')}`));
    // about:srcdoc: the trace recorder trying to look into the page being printed.
    p.on('console', (m) => {
      if (m.type() === 'error' && !/Failed to load resource|model error|net::|favicon|about:srcdoc/.test(m.text())) bad.push(`console: ${m.text().slice(0, 260)} after ${log.slice(-3).join(' > ')}`);
    });
    p.on('filechooser', (f) => void f.setFiles([{ name: `n${log.length}.txt`, mimeType: 'text/plain', buffer: Buffer.from('hi') }]).catch(() => undefined));
    await app.signIn();
    await app.ask(`hello ${RICH}`);
    const end = Date.now() + 100_000;
    while (Date.now() < end) {
      const roll = r();
      if (roll < 0.74) {
        const what = await p.evaluate((n) => {
          const on = [...document.querySelectorAll<HTMLElement>('button, [role=menuitem], [role=menuitemradio], [role=tab], [role=radio], [role=switch], [role=option], [role=row], [role=checkbox]')].filter((e) => {
            const b = e.getBoundingClientRect();
            if (!b.width || b.bottom < 0 || b.top > innerHeight || b.right < 0 || b.left > innerWidth || (e as HTMLButtonElement).disabled) return false;
            if (/sign out|install$|^install|delete account/i.test(e.textContent ?? '')) return false;
            const at = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);
            return !!at && (e.contains(at) || at.contains(e));
          });
          const e = on[Math.floor(n * on.length)];
          if (!e) return null;
          const b = e.getBoundingClientRect();
          return { x: b.left + b.width / 2, y: b.top + b.height / 2, name: (e.getAttribute('aria-label') || e.textContent || '').trim().slice(0, 40) };
        }, r());
        if (!what) {
          await p.keyboard.press('Escape');
          continue;
        }
        log.push(what.name);
        await p.mouse.click(what.x, what.y, { clickCount: r() < 0.06 ? 2 : 1 });
      } else if (roll < 0.86) {
        const key = pick(['Escape', 'Escape', 'Enter', 'Tab', 'ArrowDown', 'ArrowUp', 'Control+k', 'Control+b', 'Control+,', 'Control+f', 'Alt+ArrowUp', 'F2', 'Control+Shift+o', '/']);
        log.push(key);
        await p.keyboard.press(key);
      } else if (roll < 0.95) {
        const t = pick(['hi there', '/sum', `rich ${RICH}`, '[[slow:20,30]]', '😀 नमस्ते', '[[status:500]]']);
        log.push(`type ${t.slice(0, 12)}`);
        await p.keyboard.insertText(t);
        if (r() < 0.7) await p.keyboard.press('Enter');
      } else {
        log.push('wheel');
        await p.mouse.move(r() * 380, r() * 700);
        await p.mouse.wheel(0, (r() - 0.5) * 1600);
      }
      await p.waitForTimeout(40 + r() * 160);
    }
    // Still alive: back to a chat, and it answers.
    for (let i = 0; i < 4; i++) await p.keyboard.press('Escape');
    await p.reload();
    // A reload keeps the page you were on, which may be the Library or Settings.
    await expect(p.locator('#root button').first()).toBeVisible({ timeout: 25_000 });
    for (let i = 0; i < 4; i++) await p.keyboard.press('Escape');
    await p.keyboard.press('Control+Shift+o');
    await app.ready();
    await expect(app.asks).toHaveCount(0);
    await app.ask('still here?');
    console.log(`seed ${seed}${phone ? ' phone' : ''}: ${log.length} actions, ${bad.length} problems`);
    expect([...new Set(bad)]).toEqual([]);
    await ctx.close();
  });
}
