/* Builds the documentation site:  node documentation/build.mjs
 *
 * pages/*.md + site.json -> site/*.html, and a copy in web/server/docs-site/, which the Web server
 * serves to admins and managers only (web/server/src/docs.ts); the docs are no longer public.
 * Commit that copy: the server's deploy doesn't build the docs. All of it is static: it opens from a folder, with no server
 * and nothing fetched from anywhere else. Three pages (commands, shortcuts, settings) are written
 * from the app's own source first, so they list what the app has. reference.py does the same for
 * the backend. A link to a page or a heading that isn't there stops the build.
 *
 * Markdown, plus:  :::note / :::tip / :::warning … :::     ```bash title="Where"
 *                  :::tabs, with "== Label" starting each tab
 *                  :::cards, with one "- [Title](page.html): words" for each
 */
import { createRequire } from 'node:module';
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const front = path.join(here, '..', 'frontend');
const need = createRequire(path.join(front, 'package.json'));
const { Marked } = await import(pathToFileURL(need.resolve('marked')));
const esbuild = need('esbuild');
const Prism = need('prismjs');
for (const l of ['markup', 'css', 'clike', 'javascript', 'json', 'bash', 'powershell', 'python', 'yaml', 'markdown', 'typescript']) need(`prismjs/components/prism-${l}`);

const read = (...p) => readFileSync(path.join(...p), 'utf8').replace(/\r\n/g, '\n');
const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const slug = (s) => s.toLowerCase().replace(/<[^>]+>/g, '').replace(/&[a-z#0-9]+;/g, '').replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-|-$/g, '');
const cell = (s) => String(s).replace(/\|/g, '\\|').replace(/</g, '&lt;');

/* ── pages written from the app's source ─────────────────────────────────── */
async function fromApp() {
  const note = '<!-- Written by documentation/build.mjs from the code. Change the code, not this page. -->\n';
  const put = (name, title, lead, body) => writeFileSync(path.join(here, 'pages', `${name}.md`), `---\ntitle: ${title}\nlead: ${lead}\n---\n${note}\n${body.trim()}\n`);
  const load = async (file, define = {}) => {
    const out = await esbuild.build({ entryPoints: [path.join(front, 'src/app', file)], bundle: true, write: false, format: 'esm', platform: 'node', define: { 'import.meta.env': '{}', ...define } });
    return import(`data:text/javascript;base64,${Buffer.from(out.outputFiles[0].text).toString('base64')}`);
  };
  const { SHORTCUTS } = await load('shortcuts.ts');
  put('shortcuts', 'Keyboard shortcuts', 'Every shortcut in the app. Ctrl+/ shows the same list inside Primnox.',
    'On a Mac, read Ctrl as ⌘ and Alt as ⌥. The ones marked * can be changed or turned off in that list.\n\n' +
    SHORTCUTS.map((g) => `## ${g.title}\n\n| Keys | What they do |\n|---|---|\n${g.items.map((i) => `| ${i.keys.map((k) => k.map((x) => `<kbd>${cell(x)}</kbd>`).join(' ')).join(' or ')} | ${cell(i.what)}${i.id ? ' *' : ''} |`).join('\n')}`).join('\n\n'));

  const { SETTINGS_INDEX } = await load('settings/settingsIndex.ts');
  const HEADINGS = new Set(['Advanced/Model behaviour', 'Advanced/Diagnostics']);
  const tabs = [...new Set(SETTINGS_INDEX.map((e) => e.tab))];
  const about = JSON.parse(read(here, 'settings-words.json'));
  const missing = SETTINGS_INDEX.filter((e) => !about[`${e.tab}/${e.label}`]).map((e) => `${e.tab}/${e.label}`);
  if (missing.length) throw new Error(`settings-words.json has no words for: ${missing.join(', ')}`);
  put('settings', 'Settings', 'Every setting, and what it changes.',
    'Open Settings with <kbd>Ctrl</kbd> <kbd>,</kbd> or from your name at the foot of the sidebar. The box at the top of Settings finds any of these by name, or by what you would call it.\n\n' +
    tabs.map((t) => `## ${t}\n\n| Setting | What it does |\n|---|---|\n${SETTINGS_INDEX.filter((e) => e.tab === t && !HEADINGS.has(`${t}/${e.label}`)).map((e) => `| **${cell(e.label)}** | ${about[`${t}/${e.label}`]} |`).join('\n')}`).join('\n\n'));

  const src = read(front, 'src/app/code/CodeComposer.tsx');
  const list = src.slice(src.indexOf('= [', src.indexOf('export const COMMANDS')) + 2, src.indexOf('\n];', src.indexOf('export const COMMANDS')) + 2);
  const commands = new Function(`return ${list}`)();
  const order = [['Change how it works', (c) => c.mode || ['model', 'effort', 'permissions', 'hooks', 'mcp', 'agents', 'plugins', 'memory', 'output-style', 'fewer-permission-prompts', 'check', 'import'].includes(c.name)],
    ['Keep going by itself', (c) => ['goal', 'loop', 'schedules', 'race', 'batch'].includes(c.name)],
    ['Work on the code', (c) => c.prompt || c.name === 'review'],
    ['Look at something', (c) => ['files', 'changes', 'terminal', 'tasks', 'browser', 'status', 'context', 'usage', 'btw', 'recap', 'doctor', 'insights', 'focus'].includes(c.name)],
    ['This session', () => true]];
  let left = commands;
  const parts = order.map(([title, is]) => {
    const mine = left.filter(is);
    left = left.filter((c) => !mine.includes(c));
    return `## ${title}\n\n| Command | What it does |\n|---|---|\n${mine.map((c) => `| \`/${c.name}\`${c.also ? ` or \`/${c.also}\`` : ''} | ${cell(c.hint)} |`).join('\n')}`;
  });
  put('commands', 'Commands', `The ${commands.length} commands in a Code session, and the ones in a chat.`,
    `Type \`/\` in the box to see them and keep typing to narrow the list. Words after a command go with it: \`/test only the API\`.\n\n${parts.join('\n\n')}\n\n` +
    "## The project's own\n\nFiles in `.primnox/commands`, `.claude/commands` and the skills folders show in the same list. See [Commands and skills](code-customise.html).\n\n" +
    '## Add to the instructions\n\nA line that starts with `# ` is added to the project’s instructions file, and not sent: `# use pnpm, not npm`.\n\n' +
    '## In a chat\n\n| Command | What it does |\n|---|---|\n' +
    [...read(front, 'src/app/CommandPalette.tsx').matchAll(/\{ id: '([a-z-]+)', label: '[^']+', description: '([^']+)'/g)].map((m) => `| \`/${m[1]}\` | ${m[2]} |`).join('\n') +
    '\n\nMake your own in **Settings › General › Your commands**: a name, and the words it puts in the box. Up to 30.');
}

/* ── Markdown ────────────────────────────────────────────────────────────── */
const ICON = { note: 'Note', tip: 'Tip', warning: 'Careful' };
function page(md) {
  const toc = [];
  const used = new Set();
  const marked = new Marked({ gfm: true });
  marked.use({
    renderer: {
      heading({ tokens, depth }) {
        const html = this.parser.parseInline(tokens);
        let id = slug(html);
        while (used.has(id)) id += '-2';
        used.add(id);
        if (depth === 2 || depth === 3) toc.push({ id, depth, text: html.replace(/<[^>]+>/g, '') });
        return `<h${depth} id="${id}"><a class="anchor" href="#${id}" aria-label="Link to this heading">#</a>${html}</h${depth}>\n`;
      },
      code({ text, lang }) {
        const [, l = '', title = ''] = /^(\S*)(?:\s+title="([^"]*)")?/.exec(lang ?? '') ?? [];
        const g = Prism.languages[{ html: 'markup', ps: 'powershell', sh: 'bash', js: 'javascript', ts: 'typescript', text: '' }[l] ?? l];
        return `<div class="code">${title ? `<div class="code-title">${esc(title)}</div>` : ''}<button class="copy" type="button" aria-label="Copy code"></button><pre tabindex="0"><code>${g ? Prism.highlight(text, g, l) : esc(text)}</code></pre></div>\n`;
      },
      table(t) {
        const row = (cells, tag) => `<tr>${cells.map((c) => `<${tag}>${this.parser.parseInline(c.tokens)}</${tag}>`).join('')}</tr>`;
        return `<div class="table" tabindex="0"><table><thead>${row(t.header, 'th')}</thead><tbody>${t.rows.map((r) => row(r, 'td')).join('')}</tbody></table></div>\n`;
      },
    },
  });
  const inner = (s) => marked.parse(s);
  // Blocks are cut out before Markdown sees the page, and come back in place of a marker.
  const kept = [];
  const body = md.replace(/^:::(note|tip|warning|tabs|cards|steps)\n([\s\S]*?)\n:::$/gm, (_, kind, text) => {
    kept.push([kind, text]);
    return `\n<!--block ${kept.length - 1}-->\n`;
  });
  let tabs = 0;
  const html = marked.parse(body).replace(/<!--block (\d+)-->/g, (_, n) => {
    const [kind, text] = kept[+n];
    if (kind === 'cards') {
      return `<div class="cards">${[...text.matchAll(/^- \[([^\]]+)\]\(([^)]+)\): (.+)$/gm)].map((m) => `<a class="card" href="${m[2]}"><strong>${m[1]}</strong><span>${marked.parseInline(m[3])}</span></a>`).join('')}</div>`;
    }
    if (kind === 'steps') return `<div class="steps">${inner(text)}</div>`;
    if (kind === 'tabs') {
      const id = `t${tabs++}`;
      const all = text.split(/^== /m).slice(1).map((p) => [p.slice(0, p.indexOf('\n')).trim(), p.slice(p.indexOf('\n') + 1)]);
      return `<div class="tabs"><div role="tablist">${all.map(([label], i) => `<button type="button" role="tab" id="${id}-${i}" aria-controls="${id}-p${i}" aria-selected="${!i}" tabindex="${i ? -1 : 0}">${esc(label)}</button>`).join('')}</div>${all.map(([, b], i) => `<div role="tabpanel" id="${id}-p${i}" aria-labelledby="${id}-${i}"${i ? ' hidden' : ''}>${inner(b)}</div>`).join('')}</div>`;
    }
    return `<aside class="callout ${kind}"><strong>${ICON[kind]}</strong><div>${inner(text)}</div></aside>`;
  });
  return { html, toc, ids: used };
}

/* ── the site ────────────────────────────────────────────────────────────── */
await fromApp();
const site = JSON.parse(read(here, 'site.json'));
const version = JSON.parse(read(front, 'package.json')).version;
const order = site.tabs.flatMap((t) => t.groups.flatMap((g) => g.pages.map((p) => ({ name: p, tab: t.title, group: g.title }))));
const listed = new Set(order.map((o) => o.name));
const loose = readdirSync(path.join(here, 'pages')).map((f) => f.replace(/\.md$/, '')).filter((f) => !listed.has(f));
if (loose.length) throw new Error(`Not in site.json: ${loose.join(', ')}`);

const pages = order.map((o) => {
  const [, head, md] = /^---\n([\s\S]*?)\n---\n([\s\S]*)$/.exec(read(here, 'pages', `${o.name}.md`));
  const get = (k) => new RegExp(`^${k}: (.+)$`, 'm').exec(head)?.[1] ?? '';
  const text = md.replace(/<!--[\s\S]*?-->\n?/g, '').trim();
  return { ...o, title: get('title'), nav: get('nav') || get('title'), lead: get('lead'), md: text, ...page(text) };
});
const by = new Map(pages.map((p) => [p.name, p]));

const bad = [];
for (const p of pages) {
  for (const [, href] of p.html.matchAll(/href="([^"]+)"/g)) {
    if (/^(https?:|mailto:)/.test(href)) continue;
    const [file, hash] = href.split('#');
    const to = file ? by.get(file.replace(/\.html$/, '')) : p;
    if (!to || (hash && !to.ids.has(hash))) bad.push(`${p.name}: ${href}`);
  }
}
if (bad.length) throw new Error(`Links that go nowhere:\n  ${bad.join('\n  ')}`);

const mark = '<svg class="mark" viewBox="10 0 28 46" aria-hidden="true"><path d="M22 8C22 6.3 20.6 5 18.9 5.4L15.2 6.3C13.8 6.6 12.8 7.9 12.8 9.3L12.8 42.5C12.8 44.6 15.3 45.7 16.8 44.2L21.4 39.6C21.8 39.2 22 38.7 22 38.1Z" fill="currentColor"/><path d="M26 3.6C26 2.1 27.6 1.1 28.9 1.8L34.3 4.6C35.3 5.1 36 6.2 36 7.4L36 24.6C36 25.8 35.3 26.9 34.3 27.4L28.9 30.2C27.6 30.9 26 29.9 26 28.4Z" fill="#8E95E1"/></svg>';
const out = path.join(here, 'site');
rmSync(out, { recursive: true, force: true });
mkdirSync(path.join(out, 'assets/fonts'), { recursive: true });
for (const f of ['inter-400-normal-latin', 'inter-500-normal-latin', 'inter-600-normal-latin', 'jetbrains-mono-400-normal-latin']) cpSync(path.join(front, 'public/fonts', `${f}.woff2`), path.join(out, 'assets/fonts', `${f}.woff2`));
cpSync(path.join(front, 'public/favicon.svg'), path.join(out, 'assets/favicon.svg'));
for (const f of ['docs.css', 'docs.js']) cpSync(path.join(here, 'assets', f), path.join(out, 'assets', f));
if (existsSync(path.join(here, 'assets/img'))) cpSync(path.join(here, 'assets/img'), path.join(out, 'assets/img'), { recursive: true });

pages.forEach((p, i) => {
  const tab = site.tabs.find((t) => t.title === p.tab);
  const link = (n, cls) => (n ? `<a class="${cls}" href="${n.name}.html"><span>${cls === 'prev' ? 'Previous' : 'Next'}</span>${esc(n.nav)}</a>` : '<span></span>');
  writeFileSync(path.join(out, `${p.name}.html`), `<!doctype html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(p.title)} · Primnox docs</title>
<meta name="description" content="${esc(p.lead)}">
<link rel="icon" href="assets/favicon.svg">
<script>try{document.documentElement.dataset.theme=localStorage.getItem('primnox-docs.theme')||'dark'}catch{}</script>
<link rel="stylesheet" href="assets/docs.css">
</head>
<body data-page="${p.name}">
<a class="skip" href="#content">Skip to the page</a>
<header class="top">
  <div class="bar">
    <button class="icon menu" type="button" aria-label="Pages" aria-expanded="false" aria-controls="side"></button>
    <a class="brand" href="index.html">${mark}<span>Primnox</span><em>Docs</em></a>
    <a class="to-site" href="https://www.primnox.tech/">primnox.tech</a>
    <button class="find" type="button" aria-haspopup="dialog"><span>Search<i> the docs</i></span><kbd>Ctrl K</kbd></button>
    <span class="version">${esc(version)}</span>
    <button class="icon theme" type="button" aria-label="Switch between dark and light"></button>
  </div>
  <nav class="sections" aria-label="Sections">${site.tabs.map((t) => `<a href="${t.groups[0].pages[0]}.html"${t === tab ? ' aria-current="true"' : ''}>${esc(t.title)}</a>`).join('')}</nav>
</header>
<div class="layout">
<nav class="side" id="side" aria-label="${esc(tab.title)}">
<div class="side-sections">${site.tabs.map((t) => `<a href="${t.groups[0].pages[0]}.html"${t === tab ? ' aria-current="true"' : ''}>${esc(t.title)}</a>`).join('')}</div>
${tab.groups.map((g) => `<h2>${esc(g.title)}</h2><ul>${g.pages.map((n) => `<li><a href="${n}.html"${n === p.name ? ' aria-current="page"' : ''}>${esc(by.get(n).nav)}</a></li>`).join('')}</ul>`).join('\n')}
</nav>
<main id="content" tabindex="-1">
<article>
<div class="eyebrow">${esc(p.group)}</div>
<div class="head"><h1>${esc(p.title)}</h1><button class="copy-page" type="button">Copy page</button></div>
<p class="lead">${esc(p.lead)}</p>
${p.html}
<nav class="around" aria-label="Next and previous">${link(pages[i - 1], 'prev')}${link(pages[i + 1], 'next')}</nav>
</article>
</main>
<nav class="toc" aria-label="On this page">${p.toc.length ? `<h2>On this page</h2><ul>${p.toc.map((t) => `<li class="d${t.depth}"><a href="#${t.id}">${t.text}</a></li>`).join('')}</ul>` : ''}</nav>
</div>
<script type="text/markdown" id="source">${JSON.stringify(`# ${p.title}\n\n${p.lead}\n\n${p.md}`).replace(/</g, '\\u003c')}</script>
<script src="assets/search.js" defer></script>
<script src="assets/docs.js" defer></script>
</body>
</html>
`);
});

/* One entry for each heading, so a result lands on the part that answers. */
const index = pages.flatMap((p) => {
  const parts = p.html.split(/(?=<h[23] id=)/);
  return parts.map((h, i) => {
    const m = /^<h[23] id="([^"]+)">[\s\S]*?<\/a>([\s\S]*?)<\/h/.exec(h);
    const text = h.replace(/<h[23][\s\S]*?<\/h[23]>/, '').replace(/<[^>]+>/g, ' ').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, '&').replace(/\s+/g, ' ').trim();
    return { u: `${p.name}.html${m ? `#${m[1]}` : ''}`, p: p.title, h: m ? m[2].replace(/<[^>]+>/g, '').replace(/&amp;/g, '&').replace(/&#39;/g, "'").replace(/&quot;/g, '"') : '', t: i ? text : `${p.lead} ${text}` };
  });
});
// A script and not a JSON file: a page opened straight from a folder may not fetch one.
writeFileSync(path.join(out, 'assets/search.js'), `window.DOCS_INDEX=${JSON.stringify(index).replace(/</g, '\\u003c')};`);
console.log(`${pages.length} pages, ${index.length} parts to search, ${pages.reduce((n, p) => n + p.md.split(/\s+/).length, 0).toLocaleString('en')} words -> ${path.relative(process.cwd(), out)}`);

// The Web server's copy (see the top). Replaced whole, so a page taken out here is gone there too.
const served = path.join(here, '..', 'web', 'server', 'docs-site');
rmSync(served, { recursive: true, force: true });
cpSync(out, served, { recursive: true });
