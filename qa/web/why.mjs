/* Short reason for each failure in a results file. */
import fs from 'node:fs';
const r = JSON.parse(fs.readFileSync(process.argv[2] ?? 'out/results.json', 'utf8'));
const strip = (s) => s.replace(/\x1b\[[0-9;]*m/g, '');
const walk = (s) => { for (const x of s.specs ?? []) for (const t of x.tests) { const l = t.results.at(-1); if (l?.status !== 'passed' && l?.status !== 'skipped') console.log(`\n## [${t.projectName}] ${x.title}\n${strip(l?.error?.message ?? '').split('\n').filter(Boolean).slice(0, 14).join('\n').slice(0, 900)}\n   at line ${l?.error?.location?.line}`); } for (const c of s.suites ?? []) walk(c); };
r.suites.forEach(walk);
