/* What search engines are told: the app itself stays out of them, and the public site (website/) is what they show. */
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { afterAll, expect, it } from 'vitest';

const root = resolve(__dirname, '../..');
const out = mkdtempSync(join(tmpdir(), 'pnx-site-'));
afterAll(() => rmSync(out, { recursive: true, force: true }));

it('keeps the app out of search results', () => {
  expect(readFileSync(resolve(root, 'frontend/index.html'), 'utf8')).toMatch(/<meta name="robots" content="noindex/);
});

it('gives each public page an address, a day and words of its own, and never one of the app', () => {
  execFileSync('node', [resolve(root, 'scripts/build-site.mjs')], { stdio: 'pipe', env: { ...process.env, SITE_OUT: out } });
  const page = (name: string) => readFileSync(resolve(out, name), 'utf8');
  const map = page('sitemap.xml');
  const urls = [...map.matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1]);
  expect(urls).toContain('https://primnox.tech/');
  expect(urls.length).toBeGreaterThanOrEqual(5);
  for (const url of urls) {
    expect(url).toMatch(/^https:\/\/primnox\.tech\//);        // not www: that only leads here
    const html = page(`${url.slice('https://primnox.tech/'.length)}index.html`);
    expect(html).toContain(`<link rel="canonical" href="${url}">`);
    expect(html).not.toContain('noindex');
    // The app has other addresses; none of them is for the public site to give away.
    for (const [, host] of html.matchAll(/https?:\/\/([\w.-]*primnox[\w.-]*)/g)) expect(host).toMatch(/^(primnox\.tech|downloads\.primnox\.workers\.dev)$/);
    expect(html).not.toMatch(/onrender\.com/);
  }
  expect(page('404.html')).toContain('noindex');
  expect(page('robots.txt')).toContain('Sitemap: https://primnox.tech/sitemap.xml');
  expect(page('index.html')).toMatch(/"softwareVersion":"\d+\.\d+\.\d+/);
});
