// Renders one shader scene frame by frame in headless Chromium (exact timing, no dropped frames).
//   node render.js <scene> <outDir> [t1,t2,...|all] [width] [height]
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

function source(scene, header) {
  const g = f => fs.readFileSync(path.join(__dirname, 'glsl', f), 'utf8');
  const nn = String(scene).padStart(2, '0');
  return header + `#define SCENE ${scene}\n` + g('lib.glsl') + g('extra.glsl') + g(`scene${nn}.glsl`) + g('main.glsl');
}
module.exports = { source };

if (require.main === module) (async () => {
  const [scene, outDir, which = 'all', w = '1920', h = '1080'] = process.argv.slice(2);
  fs.mkdirSync(outDir, { recursive: true });
  const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const page = await browser.newPage({ viewport: { width: +w, height: +h } });
  page.on('pageerror', e => { console.error('PAGE ERROR', e.message); process.exit(1); });
  await page.goto('file://' + path.resolve(__dirname, 'scenes.html'));
  await page.evaluate(([w, h]) => { const c = document.getElementById('c'); c.width = w; c.height = h; }, [+w, +h]);
  const land = 'data:image/png;base64,' + fs.readFileSync(path.join(__dirname, 'assets', 'land.png')).toString('base64');
  try {
    await page.evaluate(([src, land]) => window.init(src, land), [source(scene, '#version 300 es\nprecision highp float;\n'), land]);
  } catch (e) { console.error('COMPILE ERROR scene', scene, e.message.slice(0, 2000)); process.exit(1); }
  const FPS = 24;
  const times = which === 'all' ? Array.from({ length: 15 * FPS }, (_, i) => i / FPS) : which.split(',').map(Number);
  const t0 = Date.now();
  for (let i = 0; i < times.length; i++) {
    const t = times[i];
    const data = await page.evaluate(([t, f]) => { renderAt(t, f); return document.getElementById('c').toDataURL('image/png'); }, [t, Math.round(t * FPS)]);
    const name = which === 'all' ? `f_${String(i).padStart(4, '0')}.png` : `still_${t.toFixed(2)}.png`;
    fs.writeFileSync(path.join(outDir, name), Buffer.from(data.split(',')[1], 'base64'));
    if (i % 24 === 0) console.log(`frame ${i + 1}/${times.length}  ${((Date.now() - t0) / (i + 1) / 1000).toFixed(2)} s/frame`);
  }
  await browser.close();
})();
