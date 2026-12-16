import { mkdirSync } from 'node:fs';
import { buildSync } from 'esbuild';
import { expect } from '@playwright/test';
import { test } from './rig/fixtures';

/* The drop up close: DROP=1 npx playwright test -c look.config.ts → out/drop. Every mood at four
   moments, then the real one being pressed, pulled, snapped, burst and typed at. */
const MOODS = ['home', 'idle', 'night', 'listening', 'waiting', 'gathering', 'thinking', 'writing', 'tools', 'web', 'sandbox', 'needs', 'done', 'error', 'stopped', 'forget', 'bored', 'birth', 'proud'];
mkdirSync('out/drop', { recursive: true });

test('every mood', async ({ page: p }) => {
  const js = buildSync({ entryPoints: ['../../frontend/src/app/dropBody.ts'], bundle: true, write: false, format: 'iife', globalName: 'D' }).outputFiles[0]!.text;
  await p.setViewportSize({ width: 1500, height: 1500 });
  await p.setContent('<body style="margin:0;background:#000;color:#aaa;font:13px system-ui;display:grid;grid-template-columns:repeat(3,1fr);gap:4px;align-content:start"></body>');
  await p.addScriptTag({ content: js });
  await p.evaluate((moods) => {
    const { DropBody } = (window as any).D;
    for (const m of moods) {
      let html = '';
      const b = new DropBody();
      b.feel(m === 'home' ? 'idle' : 'home');
      for (let i = 0; i < 90; i++) b.step(1 / 60);
      b.feel(m);
      for (const s of [0.15, 0.45, 0.9, 1.6]) {
        while (((b as any).seen ??= 0) < s) { b.step(1 / 60); (b as any).seen += 1 / 60; }
        const dots = [...b.moons, ...b.beads].map((c: any) => `<circle cx="${c.x}" cy="${c.y}" r="${c.r}"/>`).join('');
        html += `<svg width="122" height="150" viewBox="-100 -100 200 200"><filter id="g" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="3.6" in="SourceGraphic" result="b"/><feColorMatrix in="b" values="1 0 0 0 0 0 1 0 0 0 0 0 1 0 0 0 0 0 22 -9" result="m"/><feComposite in="SourceGraphic" in2="m" operator="atop"/></filter><g filter="url(#g)" fill="#8e95e1"><path d="${b.path()}"/>${dots}</g></svg>`;
      }
      document.body.insertAdjacentHTML('beforeend', `<div style="background:#111;text-align:center">${html}<br>${m}</div>`);
    }
  }, MOODS);
  await p.screenshot({ path: 'out/drop/moods.png', fullPage: true });
});

test('touching it', async ({ app }) => {
  const p = app.page;
  p.on('pageerror', (e) => console.log('ERR', e.message));
  await p.waitForTimeout(2500);
  const skin = p.locator('.pnx-home .pnx-pdrop .skin, .pnx-pdrop .skin').first();
  const b = (await skin.boundingBox())!;
  const x = b.x + b.width / 2;
  const y = b.y + b.height / 2;
  let n = 0;
  const clip = { x: x - 260, y: Math.max(0, y - 150), width: 520, height: 300 };
  const snap = async (name: string) => p.screenshot({ path: `out/drop/t-${String(n++).padStart(2, '0')}${name}.png`, clip });
  await p.mouse.move(x + 62, y - 10, { steps: 6 });
  await p.waitForTimeout(500);
  await snap('near');
  await p.mouse.move(x + 8, y);
  await p.mouse.down();
  await p.waitForTimeout(300);
  await snap('press');
  await p.mouse.move(x + 78, y - 22, { steps: 12 });
  await p.waitForTimeout(350);
  await snap('pull');
  await p.mouse.move(x + 150, y - 40, { steps: 10 });
  await p.waitForTimeout(300);
  await snap('snap');
  await p.mouse.up();
  await p.waitForTimeout(350);
  await snap('home');
  await p.waitForTimeout(2500);
  for (let i = 0; i < 5; i++) await p.mouse.click(x, y, { delay: 20 });
  await p.waitForTimeout(160);
  await snap('burst');
  await p.waitForTimeout(700);
  await snap('gather');
  await p.waitForTimeout(3000);
  await p.getByRole('textbox', { name: 'Message' }).pressSequentially('hello there', { delay: 60 });
  await snap('type');
  await app.ask('hi');
  await p.waitForTimeout(700);
  await p.screenshot({ path: 'out/drop/z-chat.png' });
  await expect(p.locator('.pnx-chat-drop')).toHaveCount(1);
  // It is drawn in more room than it takes: none of that may make the chat longer or wider.
  const over = await p.evaluate(() => {
    const el = document.querySelector('.pnx-chat-drop')!;
    let s = el.parentElement;
    while (s && !/(auto|scroll)/.test(getComputedStyle(s).overflowY)) s = s.parentElement;
    if (!s) return null;
    const before = [s.scrollWidth, s.scrollHeight];
    (el.querySelector('.pnx-pdrop') as SVGElement).style.display = 'none';
    return [before[0]! - s.scrollWidth, before[1]! - s.scrollHeight];
  });
  console.log('extra scroll', JSON.stringify(over));
});
