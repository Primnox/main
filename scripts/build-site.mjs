/* Puts the public site together in website-dist/, exactly as it is published:
 *   node documentation/build.mjs && node scripts/build-site.mjs
 * website/ with its shared top and foot filled in, and the documentation under /docs/.
 * A link to a page or a file that isn't there stops the build. */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const from = path.join(root, 'website'), out = path.join(root, 'website-dist');
const part = (name) => fs.readFileSync(path.join(from, '_parts', `${name}.html`), 'utf8').trimEnd();

fs.rmSync(out, { recursive: true, force: true });
// The word list is the vault's, kept in website/ for the backend's build. It is not part of the site.
fs.cpSync(from, out, { recursive: true, filter: (f) => !/[\\/](_parts|wordlist\.txt)$/.test(f) });
fs.cpSync(path.join(root, 'documentation', 'site'), path.join(out, 'docs'), { recursive: true });

const files = fs.readdirSync(out, { recursive: true }).map((f) => f.replaceAll('\\', '/'));
const pages = files.filter((f) => f.endsWith('.html') && !f.startsWith('docs/'));
const broken = [];
for (const page of pages) {
  const at = path.join(out, page);
  const here = page === '404.html' ? '' : `/${page.replace(/index\.html$/, '')}`;
  let html = fs.readFileSync(at, 'utf8').replace(/<!-- part:(\w+) -->/g, (_, name) => part(name));
  if (here !== '/') html = html.replaceAll(`href="${here}"`, `href="${here}" aria-current="page"`);
  fs.writeFileSync(at, html);
  for (const [, link] of html.matchAll(/(?:href|src|poster)="(\/[^"#?]*)/g)) {
    const file = path.join(out, link.endsWith('/') ? `${link}index.html` : link);
    if (!fs.existsSync(file)) broken.push(`${page}: ${link}`);
  }
}
if (broken.length) { console.error(`Links that go nowhere:\n${broken.join('\n')}`); process.exit(1); }
console.log(`${pages.length} pages and the docs -> website-dist`);
