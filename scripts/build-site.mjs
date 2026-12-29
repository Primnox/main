/* Puts the public site together in website-dist/, exactly as it is published:
 *   node scripts/build-site.mjs
 * website/ with its shared top and foot filled in. The docs are not part of it: they are
 * for admins and managers, served by the Web server (web/server/src/docs.ts).
 * A link to a page or a file that isn't there stops the build, and so do two pages that
 * disagree about the download, and a page that search engines couldn't tell from another. */
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const from = path.join(root, 'website'), out = process.env.SITE_OUT || path.join(root, 'website-dist'); // SITE_OUT: a folder of the test's own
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

// For search engines. In December 2026 they still showed "Primnox is still being built", a page long gone: the sitemap
// never said that anything had changed. So each page comes with the day it last did, from git.
// The address without www, which Render serves (documentation/pages/website.md): with www it only leads there, and a sitemap of
// addresses that lead elsewhere lists nothing.
const site = 'https://primnox.tech';
const git = (...args) => { try { return execFileSync('git', args, { cwd: root, encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'] }).trim(); } catch { return ''; } };
const oldest = new Set((() => { try { return fs.readFileSync(path.resolve(root, git('rev-parse', '--git-path', 'shallow')), 'utf8').split('\n'); } catch { return []; } })().filter(Boolean));
const changed = (page) => {
  const file = `website/${page}`;
  // What isn't committed yet goes out today.
  if (git('status', '--porcelain', '--', file)) return new Date().toISOString().slice(0, 10);
  const [commit, day] = git('log', '-1', '--format=%H %cs', '--', file).split(' ');
  // A host copies only the newest commits. The oldest of those seems to have made every page: no day is better than a wrong one.
  return oldest.has(commit) ? '' : day;
};
const unclear = [], said = new Map();
const urls = [];
for (const page of pages.filter((p) => p !== '404.html').sort()) {
  const at = path.join(out, page), url = `${site}/${page.replace(/index\.html$/, '')}`;
  let html = fs.readFileSync(at, 'utf8').replace('<!-- version -->', offered);
  const [title, about, canonical] = [/<title>([^<]+)</, /<meta name="description" content="([^"]+)"/, /<link rel="canonical" href="([^"]+)"/].map((r) => r.exec(html)?.[1] ?? '');
  if (!title || !about) unclear.push(`${page} has no ${title ? 'description' : 'title'}.`);
  if (canonical !== url) unclear.push(`${page} says that its address is ${canonical || 'nothing'}, and it is ${url}.`);
  for (const words of [title, about]) {
    if (said.has(words)) unclear.push(`${page} and ${said.get(words)} both say “${words}”.`);
    said.set(words, page);
  }
  // Where a page stands on the site, which a search result shows in place of its address.
  if (page !== 'index.html') {
    const trail = { '@context': 'https://schema.org', '@type': 'BreadcrumbList', itemListElement: [['Primnox', `${site}/`], [title, url]]
      .map(([name, item], i) => ({ '@type': 'ListItem', position: i + 1, name, item })) };
    html = html.replace('</head>', `<script type="application/ld+json">${JSON.stringify(trail)}</script>\n</head>`);
  }
  for (const [, json] of html.matchAll(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/g)) JSON.parse(json);
  fs.writeFileSync(at, html);
  const day = changed(page);
  urls.push(`  <url><loc>${url}</loc>${day ? `<lastmod>${day}</lastmod>` : ''}</url>`);
}
if (unclear.length) { console.error(`Pages a search engine couldn't tell apart:\n${unclear.join('\n')}`); process.exit(1); }
fs.writeFileSync(path.join(out, 'sitemap.xml'), `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls.join('\n')}\n</urlset>\n`);
fs.writeFileSync(path.join(out, 'robots.txt'), `User-agent: *\nAllow: /\n\nSitemap: ${site}/sitemap.xml\n`);
console.log(`${pages.length} pages -> website-dist`);
