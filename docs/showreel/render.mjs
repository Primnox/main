// Renders reel.html frame by frame with headless Chromium.
// node render.mjs <outDir> [fps] [workers] [only comma-separated times]
import { createRequire } from 'node:module';
const { chromium } = createRequire(import.meta.url)('playwright');
import { mkdirSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const outDir = process.argv[2] || 'frames';
const fps = Number(process.argv[3] || 60);
const workers = Number(process.argv[4] || 4);
const only = process.argv[5] ? process.argv[5].split(',').map(Number) : null;
mkdirSync(outDir, { recursive: true });

const total = Math.round(15 * fps);
const jobs = only ? only.map((t) => ({ name: `t${t.toFixed(2)}`, t })) :
  Array.from({ length: total }, (_, i) => ({ name: String(i).padStart(5, '0'), t: i / fps }));

const browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
let next = 0, done = 0; const t0 = Date.now();
async function worker() {
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
  page.on('pageerror', (e) => console.error('page error:', e.message));
  await page.goto('file://' + path.join(here, 'reel.html'));
  await page.evaluate(() => Promise.all([...[100,200,300,400,500,600,900].map((w) => document.fonts.load(`${w} 100px "Inter Display"`)), document.fonts.load('700 100px "Inter Display"'),
    document.fonts.load('800 100px "Inter Display"'), document.fonts.load('500 30px "JetBrains Mono"'), document.fonts.load('700 30px "JetBrains Mono"')]));
  const el = await page.$('#out');
  while (next < jobs.length) {
    const j = jobs[next++];
    await page.evaluate((t) => renderFrame(t), j.t);
    await el.screenshot({ path: path.join(outDir, j.name + '.png') });
    if (++done % 60 === 0) console.log(`${done}/${jobs.length} frames, ${((Date.now() - t0) / 1000).toFixed(0)} s`);
  }
}
await Promise.all(Array.from({ length: workers }, worker));
await browser.close();
console.log('done', done, 'frames in', ((Date.now() - t0) / 1000).toFixed(1), 's');
