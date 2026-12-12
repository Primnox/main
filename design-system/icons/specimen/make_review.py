"""The Visual pass sheet for the specimen: every candidate at its Use sizes beside 14px text,
on dark and light, plus an enlarged 64px render. Run after make_specimen.py."""
import pathlib,sys
HERE=pathlib.Path(__file__).parent
C=HERE/'candidates'
G=['search','document','send','copy','chat','memory']
LABEL={'search':'Search','document':'Document','send':'Send','copy':'Copy','chat':'Chat','memory':'Memory'}
def svg(g,c,size,cls=''):
    suffix='16' if c=='m16' else '20'
    s=(C/f'{g}-{c}-{suffix}.svg').read_text().strip()
    return s.replace('<svg ',f'<svg width="{size}" height="{size}" class="{cls}" ',1)
def row(c,size,label):
    items=''.join(f'<span class="it">{svg(g,c,size)}<span>{LABEL[g]}</span></span>' for g in G)
    return f'<div class="row"><b>{label}</b><div class="items">{items}</div></div>'
def block(theme):
    out=f'<section class="{theme}"><h2>{theme} · 20px use size, 14px text</h2>'
    for c,l in [('base','base · 1.5 round r2'),('w125','w125 · 1.25'),('w175','w175 · 1.75'),('sharp','sharp · butt/miter r0.5'),('r1','r1 · radius 1'),('r4','r4 · radius 4')]:
        out+=row(c,20,l)
    out+=f'<h2>{theme} · 16px use size: the 20 master scaled down vs the 16 master</h2>'
    out+=row('base',16,'base @16 (scaled)')+row('m16',16,'m16 (own master)')
    out+='</section>'
    return out
big=''.join(f'<div class="big">{svg(g,"base",64)}<small>{g}</small></div>' for g in G)+''.join(f'<div class="big">{svg(g,"sharp",64)}<small>{g} sharp</small></div>' for g in G)
html=f'''<!doctype html><meta charset=utf-8><style>
body{{margin:0;font:14px/20px "Segoe UI",system-ui,sans-serif}}
section{{padding:14px 18px}} .dark{{background:#0B0B0D;color:#E8E8ED}} .light{{background:#fff;color:#1b1b1f}}
h2{{font:600 11px/16px system-ui;margin:10px 0 6px;opacity:.6;text-transform:uppercase;letter-spacing:.06em}}
.row{{display:flex;align-items:center;gap:14px;height:34px}} .row b{{width:170px;font:12px system-ui;opacity:.7}}
.items{{display:flex;gap:22px}} .it{{display:inline-flex;align-items:center;gap:8px}} svg{{flex:none}}
.bigs{{display:flex;flex-wrap:wrap;gap:18px;padding:14px 18px;background:#0B0B0D;color:#E8E8ED}} .big{{display:flex;flex-direction:column;align-items:center;gap:4px}}
</style>{block('dark')}{block('light')}<div class=bigs>{big}</div>'''
(HERE/'review.html').write_text(html)
print('wrote', HERE/'review.html', '- open it, or screenshot it at 1x and 2x, dark and light')
