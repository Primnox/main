// node render.mjs out.mp4                 the whole film (needs playwright, ffmpeg, and python3 with numpy for score.py)
// node render.mjs --stills dir 1.2 4.5    single frames
import { createRequire } from 'module';
import { readFileSync, mkdirSync, mkdtempSync, rmSync } from 'fs';
import { spawnSync } from 'child_process';
import { tmpdir } from 'os';
import { dirname, join, extname } from 'path';
import { fileURLToPath } from 'url';
const { chromium } = createRequire(import.meta.url)('playwright');
const here = dirname(fileURLToPath(import.meta.url)), FPS = 60, TOTAL = 53, WORKERS = 4;
const TYPE = { '.html': 'text/html', '.json': 'application/json', '.webp': 'image/webp', '.woff2': 'font/woff2' };
const browser = await chromium.launch();
async function open() {
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
  page.on('pageerror', (e) => { console.error(e); process.exit(1); });
  await page.route('http://film.test/**', (r) => { const f = new URL(r.request().url()).pathname; r.fulfill({ contentType: TYPE[extname(f)], body: readFileSync(join(here, f)) }); });
  await page.goto('http://film.test/launch.html#render'); await page.evaluate(() => window.ready);
  return page;
}
const shoot = async (p, t, path) => { await p.evaluate((t) => seek(t), t); await p.screenshot({ path, type: 'jpeg', quality: 95 }); };
const args = process.argv.slice(2);
if (args[0] === '--stills') {
  mkdirSync(args[1], { recursive: true }); const p = await open();
  for (const t of args.slice(2)) await shoot(p, +t, join(args[1], `${(+t).toFixed(2).padStart(5, '0')}.jpg`));
} else {
  const dir = mkdtempSync(join(tmpdir(), 'pnx-film-')), pages = await Promise.all(Array.from({ length: WORKERS }, open)); let next = 0;
  await Promise.all(pages.map(async (p) => { while (next < TOTAL * FPS) { const i = next++; await shoot(p, (i + .5) / FPS, join(dir, `${String(i).padStart(5, '0')}.jpg`)); } }));
  const run = (c, a) => { const r = spawnSync(c, a.map(String), { stdio: 'inherit' }); if (r.status) process.exit(1); };
  run('python3', [join(here, 'score.py'), join(dir, 'a.wav')]);
  run('ffmpeg', ['-y', '-loglevel', 'error', '-framerate', FPS, '-i', join(dir, '%05d.jpg'), '-i', join(dir, 'a.wav'), '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
    '-c:v', 'libx264', '-preset', 'medium', '-crf', 16, '-c:a', 'aac', '-b:a', '256k', '-shortest', '-movflags', '+faststart', args[0]]);
  rmSync(dir, { recursive: true });
}
await browser.close();
