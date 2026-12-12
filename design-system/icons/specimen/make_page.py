"""Builds page/index.html: the publishable specimen page. Run after make_specimen.py."""
import pathlib
HERE=pathlib.Path(__file__).parent
C=HERE/'candidates'
G=['search','document','send','copy','chat','memory']
L={'search':'Search','document':'Document','send':'Send','copy':'Copy','chat':'Chat','memory':'Memory'}
V=[('fluid','Fluid','Soft curves, drop-led shapes','Proposed'),
   ('base','Geometric','1.5px, round, radius 2','Alternate'),
   ('w125','Light','1.25px stroke','Alternate'),
   ('w175','Heavy','1.75px stroke','Alternate'),
   ('sharp','Sharp','Butt caps, mitre joins','Rejected'),
   ('r1','Tight','Corner radius 1','Alternate'),
   ('r4','Round','Corner radius 4','Rejected')]
def svg(g,c,suffix='20'):
    s=(C/f'{g}-{c}-{suffix}.svg').read_text().strip()
    return s.replace('<svg ','<svg class="ic" aria-hidden="true" ',1)
def cells(c,suffix='20'):
    return ''.join(f'<td>{svg(g,c,suffix)}</td>' for g in G)
def table():
    head='<tr><th scope="col">Variant</th>'+''.join(f'<th scope="col">{L[g]}</th>' for g in G)+'</tr>'
    rows=''
    for c,n,d,s in V:
        rows+=f'<tr><th scope="row"><span class="vn">{n}</span><span class="vd">{d}</span><span class="tag t-{s.lower()}">{s}</span></th>{cells(c)}</tr>'
    return f'<table class="mx"><thead>{head}</thead><tbody>{rows}</tbody></table>'
def table16():
    head='<tr><th scope="col">Drawing</th>'+''.join(f'<th scope="col">{L[g]}</th>' for g in G)+'</tr>'
    rows=''
    for c,n,d,suf in [('fluid','Fluid 20, scaled','Stroke becomes 1.2px','20'),('fluid16','Fluid 16 master','Own drawing, 1.5px','16'),('m16','Geometric 16 master','Earlier draft','16')]:
        tr=''.join(f'<td>{svg(g,c,suf)}</td>' for g in G)
        rows+=f'<tr><th scope="row"><span class="vn">{n}</span><span class="vd">{d}</span></th>{tr}</tr>'
    return f'<table class="mx s16"><thead>{head}</thead><tbody>{rows}</tbody></table>'
RULES=[('Character','Fluid and calm. Corners are soft curves, shapes lean on the drop, and nothing has a hard edge. Memory, send and chat share that language.'),
('Sizes','Two masters, 16 and 20, each drawn on its own. A 20 shrunk to 16 gets a 1.2px stroke and loses fine detail.'),
('Weight','One outline weight, 1.5px, with round caps and joins. Corner radius 2 (1.6 at 16). Colour comes from currentColor.'),
('Filled','Filled means the active state of the same icon. It never carries a different meaning.'),
('Direction','Chevrons, arrows and send mirror in right-to-left layouts. Search, document, copy and chat do not.'),
('Detail','Keep one inner detail per glyph. If it disappears at 16, it belongs in the 20 master only.')]
DEC=['Dark mode stroke: keep 1.5px or lighten to 1.4px.','Which icons need a Filled variant.','Whether the drop motif goes beyond memory.','Naming and aliases for the @primnox/icons package.']
names=sorted({f.name.split('-fluid-20')[0] for f in C.glob('*-fluid-20.svg')})
def gcell(n):
    return f'<div class="gc"><span class="gi">{svg(n,"fluid")}</span><span class="gn">{n}</span></div>'
grid=''.join(gcell(n) for n in names)
rules=''.join(f'<div class="rule"><h3>{a}</h3><p>{b}</p></div>' for a,b in RULES)
dec=''.join(f'<li>{d}</li>' for d in DEC)
html=f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Primnox icon family</title>
<meta name="claude:search" content="A specimen page for a proposed desktop-app icon family. It states the drawing rules, then shows six glyphs in six stroke and corner variants on dark and light surfaces, with a size control and a 16px master comparison. Resembles an icon set style guide.">
<style>
/* Layout: one column, rules as a grid, then the specimen matrix on a surface the viewer can flip. */
:root{{--bg:#F6F6FA;--panel:#FFFFFF;--ink:#1A1B24;--mute:#5E6070;--line:#DDDEE8;--accent:#5B63C9;
--surf:#FFFFFF;--surf-ink:#1A1B24;--display:"Fraunces",Georgia,serif;--body:"Figtree","Segoe UI",system-ui,sans-serif}}
@media (prefers-color-scheme:dark){{:root:not([data-theme="light"]){{--bg:#0B0B0D;--panel:#141418;--ink:#ECECF2;--mute:#9A9CAD;--line:#26262E;--accent:#8E95E1;color-scheme:dark}}}}
:root[data-theme="dark"]{{--bg:#0B0B0D;--panel:#141418;--ink:#ECECF2;--mute:#9A9CAD;--line:#26262E;--accent:#8E95E1;color-scheme:dark}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 var(--body)}}
main{{max-width:1040px;margin:0 auto;padding:40px 20px 72px;display:flex;flex-direction:column;gap:44px}}
h1,h2{{font-family:var(--display);font-weight:500;text-wrap:balance;margin:0}}
h1{{font-size:38px;line-height:1.15}} h2{{font-size:24px;margin-bottom:6px}}
h3{{margin:0 0 4px;font-size:13px;letter-spacing:.04em;text-transform:uppercase;color:var(--accent)}}
p{{margin:0}} .lede{{color:var(--mute);max-width:62ch;margin-top:10px}}
.status{{display:inline-block;margin-top:14px;font-size:13px;border:1px solid var(--line);border-radius:99px;padding:3px 12px;color:var(--mute)}}
.rules{{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:14px;margin-top:16px}}
.rule{{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:16px 18px}}
.rule p{{color:var(--ink);max-width:48ch}}
.bar{{display:flex;flex-wrap:wrap;gap:10px 20px;align-items:center;margin:14px 0}}
.seg{{display:inline-flex;border:1px solid var(--line);border-radius:10px;overflow:hidden}}
.seg button{{font:inherit;font-size:13px;background:var(--panel);color:var(--ink);border:0;padding:6px 14px;cursor:pointer}}
.seg button+button{{border-left:1px solid var(--line)}}
.seg button[aria-pressed="true"]{{background:var(--accent);color:#0B0B0D}}
button:focus-visible{{outline:2px solid var(--accent);outline-offset:2px}}
.lab{{font-size:13px;color:var(--mute)}}
.surface{{--surf:#0B0B0D;--surf-ink:#ECECF2;background:var(--surf);color:var(--surf-ink);border:1px solid var(--line);border-radius:16px;padding:8px 14px;overflow-x:auto}}
.surface.light{{--surf:#FFFFFF;--surf-ink:#1A1B24}}
.mx{{border-collapse:collapse;width:100%;min-width:640px}}
.mx th,.mx td{{padding:12px 8px;text-align:center;font-weight:400}}
.mx thead th{{font-size:12px;color:inherit;opacity:.6;letter-spacing:.04em;text-transform:uppercase}}
.mx tbody tr+tr{{border-top:1px solid color-mix(in srgb,currentColor 12%,transparent)}}
.mx tbody th{{text-align:left;width:210px}}
.vn{{display:block;font-weight:600;font-size:14px}} .vd{{display:block;font-size:12px;opacity:.65}}
.tag{{display:inline-block;margin-top:4px;font-size:11px;border-radius:99px;padding:1px 9px;border:1px solid currentColor}}
.t-proposed{{color:var(--accent)}} .t-rejected{{opacity:.55}} .t-alternate{{opacity:.7}}
.ic{{width:var(--sz,20px);height:var(--sz,20px)}}
.s16 .ic{{width:16px;height:16px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(96px,1fr));gap:4px;background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:12px;margin-top:14px}}
.gc{{display:flex;flex-direction:column;align-items:center;gap:6px;padding:12px 4px;border-radius:10px}}
.gi .ic{{width:24px;height:24px}} .gn{{font-size:11px;color:var(--mute);text-align:center;overflow-wrap:anywhere}}
.note{{color:var(--mute);font-size:13px;margin-top:10px;max-width:70ch}}
ul.dec{{margin:10px 0 0;padding-left:20px;display:flex;flex-direction:column;gap:6px}}
.gaps{{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:16px 20px}}
@media (max-width:520px){{h1{{font-size:30px}}}}
</style></head><body><main>
<header><h1>Primnox icon family</h1>
<p class="lede">A proposed drawing contract for the icons that will replace Fluent in the app, with six glyphs drawn to test it. Calm, round, one weight, built around the drop.</p>
<span class="status">Draft. No rules accepted yet.</span></header>
<section><h2>The rules</h2><div class="rules">{rules}</div></section>
<section><h2>Six glyphs, six variants</h2>
<p class="lede">Fluid is the proposal: soft curves, a leaf-shaped plane, a drip-tail bubble, a drop for memory. Geometric is the earlier draft. The rest show what each rule rules out.</p>
<div class="bar"><span class="lab" id="szl">Size</span>
<div class="seg" role="group" aria-labelledby="szl">
<button type="button" data-sz="16px" aria-pressed="false">16</button>
<button type="button" data-sz="20px" aria-pressed="true">20</button>
<button type="button" data-sz="32px" aria-pressed="false">32</button>
<button type="button" data-sz="64px" aria-pressed="false">64</button></div></div>
<h3 style="margin-top:18px">Dark surface</h3><div class="surface" id="sd">{table()}</div>
<h3 style="margin-top:18px">Light surface</h3><div class="surface light" id="sl">{table()}</div>
<p class="note">Sharp loses the fluid character. Round turns document and copy into blobs. Light and heavy are within tolerance but not preferred at 20.</p></section>
<section><h2>The 16px master</h2>
<p class="lede">The scaled 20 drawing thins to 1.2px. The own 16 drawing keeps 1.5px and drops the second text line and the drop's inner curl.</p>
<div class="surface" style="margin-top:14px">{table16()}</div></section>
<section><h2>The full set</h2><p class="lede">{len(names)} outline glyphs now in the app, each with a 20 and a 16 drawing. Filled states are masked variants of the same shapes.</p><div class="grid">{grid}</div></section>
<section class="gaps"><h2>Open for your call</h2><ul class="dec">{dec}</ul>
<p class="note">Not yet checked: the glyphs inside the real app, next to the Fluent originals, or with people recognising them. Only six glyphs are drawn, so test the rules on a seventh, such as settings or branch.</p></section>
</main>
<script>
document.querySelectorAll('[data-sz]').forEach(function(b){{b.addEventListener('click',function(){{
document.querySelectorAll('[data-sz]').forEach(function(x){{x.setAttribute('aria-pressed',x===b?'true':'false')}});
['sd','sl'].forEach(function(i){{document.getElementById(i).style.setProperty('--sz',b.dataset.sz)}});}})}});
</script></body></html>'''
out=HERE/'page'; out.mkdir(exist_ok=True)
(out/'index.html').write_text(html)
print('wrote',out/'index.html',len(html))
