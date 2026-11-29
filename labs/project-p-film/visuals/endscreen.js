// Composites the end screen (mark, title, COMING SOON, fade to black) over clip 20's frames,
// and also writes the overlay alone with transparency for the editor.
//   node endscreen.js <clip20FramesDir> <outComposite> <outAlpha> [t1,t2,...]
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

(async () => {
  const [bgDir, outC, outA, which] = process.argv.slice(2);
  fs.mkdirSync(outC, { recursive: true });
  fs.mkdirSync(outA, { recursive: true });
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
  page.on('pageerror', e => { console.error('PAGE ERROR', e.message); process.exit(1); });
  await page.goto('file://' + path.resolve(__dirname, 'endscreen.html'));
  await page.waitForFunction(() => window.ready === true);
  const frames = which ? which.split(',').map(t => Math.round(+t * 24)) : Array.from({ length: 360 }, (_, i) => i);
  for (const i of frames) {
    const t = i / 24;
    const name = `f_${String(i).padStart(4, '0')}.png`;
    const bg = 'data:image/png;base64,' + fs.readFileSync(path.join(bgDir, name)).toString('base64');
    await page.evaluate(([t, bg]) => window.frameAt(t, bg), [t, bg]);
    await page.screenshot({ path: path.join(outC, name) });
    await page.evaluate(t => window.frameAt(t, null), t);
    await page.screenshot({ path: path.join(outA, name), omitBackground: true });
  }
  await browser.close();
  console.log('end screen frames:', frames.length);
})();
