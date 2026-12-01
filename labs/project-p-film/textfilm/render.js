// Renders film.html frame by frame in headless Chromium and pipes the frames to ffmpeg.
//   node render.js OUT.mp4 [seconds] [fps] [still times, comma separated -> PNGs instead of a video]
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

const SCRIPT = fs.readFileSync(path.join(__dirname, 'script.txt'), 'utf8').replace(/\s+/g, ' ').trim();

(async () => {
  const [out, secs = '15', fps = '24', stills] = process.argv.slice(2);
  const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
  page.on('pageerror', e => { console.error('PAGE ERROR', e.message); process.exit(1); });
  page.on('console', m => { if (m.type() === 'error') console.error('console:', m.text()); });
  // serve this folder over a fake origin so ES modules load
  await page.route('http://film.local/**', route => {
    const p = path.join(__dirname, decodeURIComponent(new URL(route.request().url()).pathname));
    const type = p.endsWith('.js') || p.endsWith('.mjs') ? 'text/javascript' : p.endsWith('.html') ? 'text/html' : p.endsWith('.glb') ? 'model/gltf-binary' : 'application/octet-stream';
    route.fulfill({ status: 200, contentType: type, body: fs.readFileSync(p) });
  });
  await page.addInitScript(([s, mode, cols, only]) => { window.FILM_TEXT = s; window.MODE = mode; window.COLS = cols; window.ONLY = only; }, [SCRIPT, process.env.MODE || '', +(process.env.COLS || 0), process.env.ONLY || '']);
  await page.goto('http://film.local/' + (process.env.PAGE || 'film.html'));
  await page.waitForFunction(() => window.ready === true, null, { timeout: 120000 });
  if (stills) {
    for (const t of stills.split(',').map(Number)) {
      await page.evaluate(t => window.renderFrame(t), t);
      await page.screenshot({ path: `${out}_${t.toFixed(1)}.png` });
    }
    await browser.close();
    return;
  }
  const n = Math.round(+secs * +fps);
  const ff = spawn('ffmpeg', ['-loglevel', 'error', '-y', '-f', 'image2pipe', '-framerate', fps, '-i', '-', '-c:v', 'libx264',
    '-crf', '16', '-preset', 'slow', '-pix_fmt', 'yuv420p', out], { stdio: ['pipe', 'inherit', 'inherit'] });
  const t0 = Date.now();
  for (let i = 0; i < n; i++) {
    await page.evaluate(t => window.renderFrame(t), (+(process.env.START || 0)) + i / +fps);
    ff.stdin.write(await page.screenshot({ type: 'png' }));
    if (i % 48 === 0) console.log(`frame ${i}/${n}  ${((Date.now() - t0) / (i + 1) / 1000).toFixed(2)} s/frame`);
  }
  ff.stdin.end();
  await new Promise(r => ff.on('close', r));
  await browser.close();
})();
