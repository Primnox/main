/* Every screen of the desktop app, opened while the service answers badly: errors, junk, or not at all.
 * Each must say what happened in words; none may go blank, or take the window with it. */
import { expect, test, type Route } from '@playwright/test';
import { mkdirSync } from 'node:fs';
import { PLACES } from './places';

const DIR = 'out/broken';
mkdirSync(DIR, { recursive: true });
const API = /127\.0\.0\.1:4199\/(?!ws)/;

const json = (status: number, body: string) => (r: Route) => r.fulfill({ status, body, headers: { 'content-type': 'application/json', 'access-control-allow-origin': '*' } });
const WAYS: Record<string, (r: Route) => Promise<unknown>> = {
  right: (r) => r.continue(),
  error: json(500, '{"detail":"The disk is full."}'),
  page: (r) => r.fulfill({ status: 502, body: '<html>Bad gateway</html>', headers: { 'content-type': 'text/html', 'access-control-allow-origin': '*' } }),
  gone: (r) => r.abort(),
};
const ways = (process.env.WAYS ?? Object.keys(WAYS).join()).split(',');

for (const [place, go] of Object.entries(PLACES).filter(([n]) => !process.env.PLACES || process.env.PLACES.split(',').includes(n))) {
  test(place, async ({ page: p }) => {
    const said: string[] = [];
    const errors: string[] = [];
    p.on('pageerror', (e) => errors.push(String(e).slice(0, 200)));
    for (const way of ways) {
      errors.length = 0;
      await p.unrouteAll({ behavior: 'ignoreErrors' });
      await p.goto('/?guest=1');
      await p.mouse.move(700, 300);
      await expect(p.getByRole('textbox', { name: 'Message' })).toBeEnabled({ timeout: 60_000 });
      await p.route(API, WAYS[way]!);
      await go(p).catch((e) => said.push(`${way}: could not get there: ${String(e).split('\n')[0]}`));
      await p.waitForTimeout(1500);
      const main = p.getByRole('main');
      const words = (await main.innerText().catch(() => '')).replace(/\s+/g, ' ').trim();
      const trouble = await p.getByText(/ran into a problem|didn't load/).count();
      await p.screenshot({ path: `${DIR}/${place.replace(/\W+/g, '-')}-${way}.png` });
      if (process.env.SAY) console.log(`SAY ${place} | ${way} | ${trouble ? 'TROUBLE ' : ''}${errors.length ? `ERR ${[...new Set(errors)].join(' ; ')} | ` : ''}${words.slice(0, 260)}`);
      if (trouble) said.push(`${way}: the net caught it`);
      if (errors.length) said.push(`${way}: ${[...new Set(errors)].join('; ')}`);
      if (words.length < 12) said.push(`${way}: nothing on the page`);
      const raw = words.match(/Failed to fetch|Bad Gateway|TypeError|\[object Object\]|\bundefined\b|\bNaN\b|\b50[02]\b/);
      if (raw) said.push(`${way}: shows "${raw[0]}"`);
    }
    expect(said).toEqual([]);
  });
}
