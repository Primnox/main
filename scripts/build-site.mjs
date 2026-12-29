/* Puts the public site together in website-dist/, exactly as it is published:
 *   node scripts/build-site.mjs
 * website/ with its shared top and foot filled in. The docs are not part of it: they are
 * for admins and managers, served by the Web server (web/server/src/docs.ts).
 * A link to a page or a file that isn't there stops the build, and so do two pages that
 * disagree about the download. */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const from = path.join(root, 'website'), out = path.join(root, 'website-dist');
const part = (name) => fs.readFileSync(path.join(from, '_parts', `${name}.html`), 'utf8').trimEnd();

fs.rmSync(out, { recursive: true, force: true });
// The word list is the vault's, kept in website/ for the backend's build. It is not part of the site.
fs.cpSync(from, out, { recursive: true, filter: (f) => !/[\\/](_parts|wordlist\.txt)$/.test(f) });

const files = fs.readdirSync(out, { recursive: true }).map((f) => f.replaceAll('\\', '/'));
const pages = files.filter((f) => f.endsWith('.html'));
const broken = [];
const sizes = new Map(); // how large each page says the download is
for (const page of pages) {
  const at = path.join(out, page);
  const here = page === '404.html' ? '' : `/${page.replace(/index\.html$/, '')}`;
  let html = fs.readFileSync(at, 'utf8').replace(/<!-- part:(\w+) -->/g, (_, name) => part(name));
  if (here !== '/') html = html.replaceAll(`href="${here}"`, `href="${here}" aria-current="page"`);
  fs.writeFileSync(at, html);
  for (const [, mb] of html.matchAll(/about (\d+)(?:&nbsp;| )MB/g)) sizes.set(mb, [...(sizes.get(mb) ?? []), page]);
  for (const [, link] of html.matchAll(/(?:href|src|poster)="(\/[^"#?]*)/g)) {
    const file = path.join(out, link.endsWith('/') ? `${link}index.html` : link);
    if (!fs.existsSync(file)) broken.push(`${page}: ${link}`);
  }
}
if (broken.length) { console.error(`Links that go nowhere:\n${broken.join('\n')}`); process.exit(1); }

// One download, told the same everywhere: Home said 650 MB for a build the download page gave 560.
const stale = [];
if (sizes.size > 1) stale.push(`The download is ${[...sizes].map(([mb, at]) => `${mb} MB on ${at.join(' and ')}`).join(', ')}.`);
const version = (page) => /\d+\.\d+\.\d+(?:-[a-z]+(?:\.\d+)+)?/.exec(fs.readFileSync(path.join(out, page), 'utf8').split('<main')[1] ?? '')?.[0];
const [offered, newest] = [version('download/index.html'), version('whats-new/index.html')];
if (offered !== newest) stale.push(`The download page offers ${offered}, and the newest in What's new is ${newest}.`);
if (stale.length) { console.error(`Pages that disagree:\n${stale.join('\n')}`); process.exit(1); }

// For search engines: every page but the 404, from the files themselves, so a new page is listed.
const site = 'https://www.primnox.tech';
const urls = pages.filter((p) => p !== '404.html').map((p) => `${site}/${p.replace(/index\.html$/, '')}`).sort();
fs.writeFileSync(path.join(out, 'sitemap.xml'), `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls.map((u) => `  <url><loc>${u}</loc></url>`).join('\n')}\n</urlset>\n`);
fs.writeFileSync(path.join(out, 'robots.txt'), `User-agent: *\nAllow: /\n\nSitemap: ${site}/sitemap.xml\n`);
console.log(`${pages.length} pages -> website-dist`);
