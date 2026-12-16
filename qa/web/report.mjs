/* One page from the runs: node report.mjs out/report.html out/results.json [more.json …] */
import fs from 'node:fs';
import path from 'node:path';
const [out, ...files] = process.argv.slice(2);
const esc = (s) => String(s).replace(/\x1b\[[0-9;]*m/g, '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const AREAS = { CHAT: 'Conversations', ST: 'State, tabs and devices', NET: 'Network and model failures', FILE: 'Files', ART: 'Artifacts', SET: 'Settings and screens', SEC: 'Security', SES: 'Sign-in and accounts', A11Y: 'Accessibility', I18N: 'Languages', BRW: 'Screen sizes and zoom', PHONE: 'Phone', UI: 'Interface', PERF: 'Speed', END: 'Endurance' };
const rows = new Map();
for (const f of files) {
  const walk = (s) => {
    for (const x of s.specs ?? [])
      for (const t of x.tests) {
        const r = t.results.at(-1);
        const id = x.title.split(' ')[0];
        rows.set(`${t.projectName}|${x.title}`, {
          id, area: AREAS[id.split('-')[0]] ?? 'Other', title: x.title.slice(id.length + 1).replace(/ ?@\w+/g, ''), browser: t.projectName, ok: r?.status === 'passed', status: r?.status ?? 'not run',
          ms: r?.duration ?? 0, sev: t.annotations.find((a) => a.type === 'severity')?.description ?? '', notes: t.annotations.filter((a) => a.type === 'measured' || (a.type === 'saw' && r?.status !== 'passed')).map((a) => a.description),
          error: r?.error?.message?.split('\n').slice(0, 6).join('\n') ?? '', shot: r?.attachments?.find((a) => a.contentType === 'image/png' && a.path)?.path,
        });
      }
    (s.suites ?? []).forEach(walk);
  };
  JSON.parse(fs.readFileSync(f, 'utf8')).suites.forEach(walk);
}
const all = [...rows.values()];
const bad = all.filter((r) => !r.ok);
const img = (p) => (p && fs.existsSync(p) ? `<img alt="" src="data:image/png;base64,${fs.readFileSync(p).toString('base64')}">` : '');
const fixed = fs.existsSync(path.join(import.meta.dirname, 'findings.json')) ? JSON.parse(fs.readFileSync(path.join(import.meta.dirname, 'findings.json'), 'utf8')) : { fixed: [], open: [], speed: [] };
const areas = [...new Set(all.map((r) => r.area))];
fs.writeFileSync(out, `<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Primnox Web test report</title>
<style>:root{color-scheme:light dark;--bg:light-dark(#fbfbfd,#0e0e12);--ink:light-dark(#191a22,#ecebf2);--dim:light-dark(#5b5d70,#a3a4b5);--line:light-dark(#e2e3ec,#2a2b36);--card:light-dark(#fff,#16171e);--ok:light-dark(#1a7f4b,#6fd6a0);--bad:light-dark(#b3261e,#ff9d94);--acc:light-dark(#4b51a8,#a7adf0)}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 "Segoe UI",system-ui,sans-serif}main{max-width:940px;margin:0 auto;padding:40px 16px 80px}h1{font-size:30px;margin:0 0 4px}h2{font-size:21px;margin:44px 0 10px}p{margin:8px 0}.dim{color:var(--dim)}
.n{display:flex;flex-wrap:wrap;gap:32px;margin:24px 0}.n b{display:block;font-size:32px;font-variant-numeric:tabular-nums;line-height:1.2}.ok{color:var(--ok)}.bad{color:var(--bad)}
.wrap{overflow-x:auto;border:1px solid var(--line);border-radius:12px;background:var(--card)}table{border-collapse:collapse;width:100%;font-size:14.5px}td,th{padding:9px 12px;text-align:left;vertical-align:top;border-top:1px solid var(--line)}th{border:0;color:var(--dim);font-weight:600}
details{border:1px solid var(--line);border-radius:12px;background:var(--card);margin:8px 0;padding:10px 14px}summary{cursor:pointer;font-weight:600}pre{white-space:pre-wrap;font-size:12.5px;color:var(--dim)}img{max-width:100%;border:1px solid var(--line);border-radius:8px;margin-top:8px}.s{font-weight:600;color:var(--acc);white-space:nowrap}</style><main>
<h1>Primnox Web test report</h1><p class="dim">${new Date().toLocaleString('en-IN', { dateStyle: 'long', timeStyle: 'short' })}. The real site code, on a local copy with a fake sign-in, storage and model. No real account was touched.</p>
<div class="n"><div><b>${all.length}</b>tests run</div><div><b class="ok">${all.length - bad.length}</b>passed</div><div><b class="${bad.length ? 'bad' : 'ok'}">${bad.length}</b>failed</div><div><b>${fixed.fixed.length}</b>bugs found and fixed</div></div>
<h2>Bugs found and fixed</h2><div class="wrap"><table><tr><th>How bad<th>What happened<th>Now${fixed.fixed.map((f) => `<tr><td class="s">${esc(f.sev)}<td>${esc(f.was)}<td>${esc(f.now)}`).join('')}</table></div>
<h2>Speed</h2><div class="wrap"><table><tr><th>Measured<th>Before<th>After${fixed.speed.map((f) => `<tr><td>${esc(f.what)}<td>${esc(f.before)}<td>${esc(f.after)}`).join('')}</table></div>
<h2>Still open</h2>${fixed.open.length ? `<ul>${fixed.open.map((o) => `<li>${esc(o)}`).join('')}</ul>` : '<p>Nothing.</p>'}
${bad.length ? `<h2>Failed in this run</h2>${bad.map((r) => `<details open><summary class="bad">${esc(r.id)} ${esc(r.title)} (${esc(r.browser)})</summary><pre>${esc(r.error)}</pre>${r.notes.map((n) => `<p>${esc(n)}</p>`).join('')}${img(r.shot)}</details>`).join('')}` : ''}
<h2>Every test</h2>${areas.map((a) => { const l = all.filter((r) => r.area === a); const f = l.filter((r) => !r.ok).length; return `<details><summary>${esc(a)}: ${l.length - f} of ${l.length} passed</summary><div class="wrap" style="margin-top:10px"><table><tr><th>ID<th>Test<th>Browser<th>Result${l.map((r) => `<tr><td class="s">${esc(r.id)}<td>${esc(r.title)}${r.notes.length && r.ok ? `<br><span class="dim">${r.notes.map(esc).join('<br>')}</span>` : ''}<td>${esc(r.browser)}<td class="${r.ok ? 'ok' : 'bad'}">${r.ok ? 'Passed' : esc(r.status)}`).join('')}</table></div></details>`; }).join('')}
</main>`);
console.log(`${all.length} tests, ${bad.length} failed → ${out}`);
