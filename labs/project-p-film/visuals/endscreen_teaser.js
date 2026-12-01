// End screen for the anime teaser: 10 s on black (mark at 1.0 s, title at 4.5 s, COMING SOON at 6.5 s).
//   node endscreen_teaser.js <outDir>
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
(async () => {
  const out = process.argv[2];
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
  await page.goto('file://' + path.resolve(__dirname, 'endscreen.html'));
  await page.waitForFunction(() => window.ready === true);
  await page.evaluate(() => { document.body.style.background = '#000'; });
  for (let i = 0; i < 240; i++) {
    await page.evaluate(t => window.frameAt(t, null), i / 24 + 1.0);   // the page's timeline starts 1 s earlier
    await page.screenshot({ path: path.join(out, `f_${String(i).padStart(4, '0')}.png`) });
  }
  await browser.close();
})();
