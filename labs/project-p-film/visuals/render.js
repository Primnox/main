// Renders a scene frame by frame in headless Chromium (exact timing, no dropped frames).
//   node render.js <scene> <outDir> [t1,t2,...]    -> stills at the given seconds
//   node render.js <scene> <outDir> all            -> every frame, 15 s at 24 fps
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

(async () => {
  const [scene, outDir, which = 'all', w = '1920', h = '1080'] = process.argv.slice(2);
  fs.mkdirSync(outDir, { recursive: true });
  const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const page = await browser.newPage({ viewport: { width: +w, height: +h } });
  page.on('pageerror', e => { console.error('PAGE ERROR', e.message); process.exit(1); });
  page.on('console', m => { if (m.type() === 'error') console.error(m.text()); });
  const url = 'file://' + path.resolve(__dirname, 'scenes.html') + `?scene=${scene}&render=1`;
  await page.goto(url);
  await page.evaluate(([w, h]) => { const c = document.getElementById('c'); c.width = w; c.height = h; }, [+w, +h]);
  await page.waitForFunction(() => window.ready === true);
  const FPS = 24;
  const times = which === 'all' ? Array.from({ length: 15 * FPS }, (_, i) => i / FPS) : which.split(',').map(Number);
  const t0 = Date.now();
  for (let i = 0; i < times.length; i++) {
    const t = times[i];
    const frame = Math.round(t * FPS);
    const data = await page.evaluate(([t, f]) => { renderAt(t, f); return document.getElementById('c').toDataURL('image/png'); }, [t, frame]);
    const name = which === 'all' ? `f_${String(i).padStart(4, '0')}.png` : `still_${t.toFixed(2)}.png`;
    fs.writeFileSync(path.join(outDir, name), Buffer.from(data.split(',')[1], 'base64'));
    if (i % 24 === 0) console.log(`frame ${i + 1}/${times.length}  ${((Date.now() - t0) / (i + 1) / 1000).toFixed(2)} s/frame`);
  }
  await browser.close();
})();
