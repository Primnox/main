/* Several screens on one picture: node sheet.mjs out/look desk-dark 2 1home,2chat  (writes out/look/_sheet.png) */
import { chromium } from '@playwright/test';
import { readdirSync, readFileSync } from 'node:fs';
const [dir, prefix, cols, only, to = '_sheet.png'] = process.argv.slice(2);
const keys = only?.split(',');
const shots = readdirSync(dir).filter((f) => f.startsWith(`${prefix}-`) && (!keys || keys.some((k) => f.includes(`-${k}`)))).sort();
const b = await chromium.launch();
const p = await b.newPage({ viewport: { width: Number(cols) * (prefix.startsWith('phone') ? 400 : 1000), height: 600 } });
await p.setContent(`<body style="margin:0;background:#a36;display:grid;gap:8px;grid-template-columns:repeat(${cols},1fr)">${shots.map((f) => `<img style="width:100%;display:block" src="data:image/png;base64,${readFileSync(`${dir}/${f}`).toString('base64')}">`).join('')}`);
await p.screenshot({ path: `${dir}/${to}`, fullPage: true });
await b.close();
