// Renders film.js to an MP4:  node render.mjs out.mp4        (needs playwright and ffmpeg)
// Stills for a quick look:    node render.mjs --stills dir 1.2 4.5 9
import { createRequire } from 'module';
import { readFileSync, writeFileSync, mkdirSync, mkdtempSync, rmSync } from 'fs';
import { spawnSync } from 'child_process';
import { tmpdir } from 'os';
import { dirname, join } from 'path';
import { fileURLToPath } from 'url';
const { chromium } = createRequire(import.meta.url)('playwright');
const here = dirname(fileURLToPath(import.meta.url)), FPS = 60, WORKERS = 4;
// The kit asks for Segoe UI, which only Windows has; Inter keeps the export the same everywhere.
const kit = readFileSync(join(here, '../../../frontend/src/app/kits/motion.js'), 'utf8')
  .replace('"Segoe UI Variable Display", "Segoe UI"', '"Inter Display", Inter, "Segoe UI"')
  .replaceAll('</script', '<\\/script');       // its header comment has one, which would end the inline tag
const html = `<!doctype html><meta charset="utf-8"><body><script>${kit}</script><script>{${readFileSync(join(here, 'film.js'), 'utf8')}}</script>`;
const browser = await chromium.launch();
async function open() {
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
  page.on('pageerror', (e) => { console.error(e); process.exit(1); });
  await page.route('http://film.test/**', (r) => r.fulfill({ contentType: 'text/html', body: html }));
  await page.goto('http://film.test/#render');
  return page;
}
const shot = async (page, t) => Buffer.from((await page.evaluate((t) => { Motion.render(t); return document.getElementById('c').toDataURL('image/jpeg', .96); }, t)).split(',')[1], 'base64');
const args = process.argv.slice(2);
if (args[0] === '--stills') {
  mkdirSync(args[1], { recursive: true }); const page = await open();
  for (const t of args.slice(2)) writeFileSync(join(args[1], `${String(t).padStart(5, '0')}.jpg`), await shot(page, +t));
} else {
  const dir = mkdtempSync(join(tmpdir(), 'pnx-film-')), pages = await Promise.all(Array.from({ length: WORKERS }, open));
  const total = await pages[0].evaluate(() => Motion.total), frames = Math.round(total * FPS);
  writeFileSync(join(dir, 'a.wav'), Buffer.from(await pages[0].evaluate(async () => { const b = await Motion.audioWav(48000); let s = ''; for (let i = 0; i < b.length; i += 32768) s += String.fromCharCode(...b.subarray(i, i + 32768)); return btoa(s); }), 'base64'));
  let next = 0;
  await Promise.all(pages.map(async (p) => { while (next < frames) { const i = next++; writeFileSync(join(dir, `${String(i).padStart(5, '0')}.jpg`), await shot(p, i / FPS)); } }));
  const r = spawnSync('ffmpeg', ['-y', '-loglevel', 'error', '-framerate', FPS, '-i', join(dir, '%05d.jpg'), '-i', join(dir, 'a.wav'), '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11', '-ar', '48000',
    '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-c:v', 'libx264', '-preset', 'slow', '-crf', '17', '-c:a', 'aac', '-b:a', '256k', '-movflags', '+faststart', args[0] || 'primnox.mp4'].map(String), { stdio: 'inherit' });
  rmSync(dir, { recursive: true }); if (r.status) process.exit(r.status);
  console.log(`${frames} frames, ${total}s`);
}
await browser.close();
