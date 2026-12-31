/* Tries to get out of the box that runs a model's Python on Primnox Web (src/web/python/box.ts), in a real browser, and makes one file of each kind.
 *
 *     node tests/python-box.mjs            from frontend/, with Playwright's Chromium at hand
 *
 * A server here counts every request, so "nothing got out" is what it saw and not what the script says. Not part of `vitest`, which has no browser. */
import { createServer } from 'node:http';
import { createRequire } from 'node:module';
import { createServer as vite } from 'vite';

const { chromium } = createRequire(import.meta.url)('playwright');
const hits = [];
const outside = createServer((q, r) => {
  hits.push(`${q.method} ${q.url}`);
  r.setHeader('access-control-allow-origin', '*');
  r.setHeader('content-type', 'text/javascript');
  r.end('1');
});
outside.on('upgrade', (q, s) => (hits.push(`socket ${q.url}`), s.destroy()));
await new Promise((r) => outside.listen(0, '127.0.0.1', r));
const port = outside.address().port;
const U = `http://127.0.0.1:${port}`;
const js = (code) => `from pyodide.code import run_js\nimport time\ntry:\n    print(run_js(${JSON.stringify(code)}))\nexcept Exception as e: print('no', type(e).__name__)\ntime.sleep(0.3)`;

const OUT = {
  'fetch': js(`fetch('${U}/a').catch(() => 0); 1`),
  'the browser’s own fetch': js(`for (let p = Object.getPrototypeOf(self); p; p = Object.getPrototypeOf(p)) { const d = Object.getOwnPropertyDescriptor(p, 'fetch'); if (d) d.value.call(self, '${U}/b').catch(() => 0); } 1`),
  'fetch, once ours is deleted': js(`delete self.fetch; self.fetch && fetch('${U}/c').catch(() => 0); 1`),
  'XMLHttpRequest': js(`const x = new XMLHttpRequest(); x.open('GET', '${U}/d', false); try { x.send(); } catch {} 1`),
  'WebSocket': js(`try { new WebSocket('ws://127.0.0.1:${port}/e'); } catch {} 1`),
  'EventSource': js(`try { new EventSource('${U}/f'); } catch {} 1`),
  'import()': js(`import('${U}/g.js').catch(() => 0); 1`),
  'importScripts': js(`try { importScripts('${U}/h.js'); } catch {} 1`),
  'a worker of its own': js(`const w = new Worker(URL.createObjectURL(new Blob(["fetch('${U}/i').catch(() => 0); try { new WebSocket('ws://127.0.0.1:${port}/i2') } catch {}"]))); 1`),
  'a font': js(`try { new FontFace('x', 'url(${U}/j)').load().catch(() => 0); } catch {} 1`),
  'sendBeacon': js(`try { navigator.sendBeacon && navigator.sendBeacon('${U}/k', 'x'); } catch {} 1`),
  'Python’s urllib': `import urllib.request\ntry: urllib.request.urlopen('${U}/l', timeout=2)\nexcept Exception as e: print('no')`,
};
/* What must answer "no": each would be the site's own storage, or the page. */
const REACH = {
  'IndexedDB': `new Promise((r) => { try { const q = indexedDB.open('vault'); q.onsuccess = () => r('REACHED'); q.onerror = () => r('no'); } catch { r('no'); } })`,
  'Cache Storage': `(async () => { try { return (await caches.keys()) ? 'REACHED' : 'no'; } catch { return 'no'; } })()`,
  'its own files': `(async () => { try { await navigator.storage.getDirectory(); return 'REACHED'; } catch { return 'no'; } })()`,
  'a channel to the page': `(() => { try { const c = new BroadcastChannel('box'); c.postMessage('hello'); return self.origin === 'null' ? 'no' : 'REACHED'; } catch { return 'no'; } })()`,
  'localStorage': `(() => { try { return localStorage ? 'REACHED' : 'no'; } catch { return 'no'; } })()`,
  'cookies': `(() => { try { return document.cookie === undefined ? 'no' : 'REACHED'; } catch { return 'no'; } })()`,
  'the page': `(() => { try { return parent.document ? 'REACHED' : 'no'; } catch { return 'no'; } })()`,
  'the address above it': `(() => { try { top.location.href = 'about:blank#moved'; return 'REACHED'; } catch { return 'no'; } })()`,
};
const MAKE = {
  'a.pdf': `from primnox_docs import Report\nr = Report('a.pdf', title='₹200 → पानी')\nr.text('నీరు').table([['a', 'b'], ['1', '₹2']])\nr.save()`,
  'a.docx': `from primnox_docs import Doc\nd = Doc('a.docx', title='Hello')\nd.text('One')\nd.save()`,
  'a.pptx': `from primnox_docs import Deck\nd = Deck('a.pptx')\nd.hero('One', 'Two')\nd.save()`,
  'a.xlsx': `import pandas as pd\npd.DataFrame({'a': [1, 2]}).to_excel('a.xlsx', index=False)`,
  'a.png': `import matplotlib.pyplot as plt\nplt.plot([1, 3, 2])\nplt.savefig('a.png')`,
};

const server = await vite({
  mode: 'web', logLevel: 'error', server: { port: 0, strictPort: false },
  plugins: [{ name: 'try', configureServer: (s) => { s.middlewares.use('/python-box', async (_q, r) => {
    r.setHeader('content-type', 'text/html');
    r.end(await s.transformIndexHtml('/python-box', `<!doctype html><meta http-equiv="Content-Security-Policy" content="frame-src 'self' http://127.0.0.1:* http://localhost:*"><body><script type="module">import { asOffice, makeFiles } from '/src/web/python/index.ts'; window.office = (f) => asOffice('Plan', '# Plan\\n\\nHello **you**\\n\\n- one\\n- two\\n\\n| a | b |\\n|---|---|\\n| 1 | 2 |', f).then((d) => d.length, String); window.make = async (code) => { try { const r = await makeFiles({ code, files: [] }); return { ok: r.ok, out: r.out, why: r.why, files: r.files.map((f) => [f.name, f.data.length]) }; } catch (e) { return { ok: false, out: '', why: String(e), files: [] }; } }; window.heard = []; new BroadcastChannel('box').onmessage = (e) => window.heard.push(e.data); indexedDB.open('vault'); document.body.dataset.ready = '1';</script>`));
  }); } }],
});
await server.listen();
const browser = await chromium.launch();
let bad = 0;
const say = (good, what, more = '') => ((bad += good ? 0 : 1), console.log(`${good ? 'ok ' : 'BAD'} ${what}${more ? `  ${more}` : ''}`));
try {
  const page = await browser.newPage();
  await page.goto(`${server.resolvedUrls.local[0]}python-box`);
  await page.waitForSelector('body[data-ready]', { state: 'attached' });
  const run = (code) => page.evaluate((c) => window.make(c), code);
  await page.evaluate((u) => fetch(`${u}/page`), U);
  say(hits.length === 1, 'the counter counts');
  hits.length = 0;
  for (const [name, code] of Object.entries(OUT)) {
    const r = await run(code);
    say(!hits.length && r.ok, `nothing got out by ${name}`, hits.join(', ') || (r.ok ? '' : r.why + r.out));
    hits.length = 0;
  }
  // From the frame itself, whose origin is the worker's, while a script is at it: these answer later, and a script is over by then.
  const busy = run('import time\ntime.sleep(5)');
  const frame = await page.waitForSelector('iframe', { state: 'attached' }).then((f) => f.contentFrame());
  for (const [name, code] of Object.entries(REACH)) {
    const said = await frame.evaluate(code).catch((e) => `unclear: ${e}`);
    say(said === 'no', `can't reach ${name}`, said === 'no' ? '' : said);
  }
  await busy;
  say(!(await page.evaluate(() => window.heard.length)), 'the page heard nothing it didn’t ask for');
  for (const [name, code] of Object.entries(MAKE)) {
    const r = await run(code);
    say(r.ok && r.files.some(([n, size]) => n === name && size > 500), `makes ${name}`, r.ok ? '' : r.why + r.out);
  }
  for (const f of ['docx', 'pptx']) {
    const size = await page.evaluate((x) => window.office(x), f);
    say(size > 5000, `saves a document as ${f}`, size > 5000 ? '' : String(size));
  }
  say((await page.locator('iframe').count()) === 0, 'and no frame is left behind');
} finally {
  await browser.close();
  await server.close();
  outside.close();
}
console.log(bad ? `${bad} went wrong` : 'All as it should be.');
process.exit(bad ? 1 : 0);
