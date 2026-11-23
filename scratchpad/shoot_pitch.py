import json, sys
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright
BRAVE = r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe"
root = Path("pitch/project")
order = json.loads((root/"deck.json").read_text(encoding="utf-8"))["order"]
css = (root/"deck.css").read_text(encoding="utf-8")
out = Path("pitch-shots"); out.mkdir(exist_ok=True)
shots=[]
with sync_playwright() as p:
    b = p.chromium.launch(executable_path=BRAVE, headless=True)
    pg = b.new_page(viewport={"width":1920,"height":1080})
    for i,name in enumerate(order):
        html = (root/"slides"/f"{name}.html").read_text(encoding="utf-8")
        doc = f"<html><head><link href='https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500..700&family=Inter:wght@400;600&display=swap' rel='stylesheet'><style>html,body{{margin:0}}section{{position:relative;width:1920px;height:1080px;box-sizing:border-box;overflow:hidden}}{css}</style></head><body>{html}</body></html>"
        pg.set_content(doc); pg.wait_for_timeout(900)
        over = pg.evaluate("(()=>{const s=document.querySelector('section');return s.scrollHeight>s.clientHeight+2||s.scrollWidth>s.clientWidth+2})()")
        f = out/f"{i+1:02d}-{name}.png"; pg.screenshot(path=str(f)); shots.append(f)
        print(name, "OVERFLOW" if over else "ok")
    b.close()
th=[Image.open(s).resize((640,360)) for s in shots]
cols=3; rows=(len(th)+2)//3
sh=Image.new("RGB",(cols*648,rows*368),"white")
for i,t in enumerate(th): sh.paste(t,((i%cols)*648,(i//cols)*368))
sh.save(out/"sheet.png")
