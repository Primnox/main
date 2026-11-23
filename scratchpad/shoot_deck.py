"""Screenshot every slide of an HTML deck with headless Brave, then tile them."""
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

BRAVE = r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe"
deck = Path(sys.argv[1])
out = Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)

shots = []
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=BRAVE, headless=True)
    page = browser.new_page(viewport={"width": 1280, "height": 720})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(deck.as_uri())
    page.wait_for_timeout(1800)
    count = page.evaluate("document.querySelectorAll('.slide').length") or 1
    for i in range(count):
        path = out / f"slide{i + 1:02d}.png"
        page.screenshot(path=str(path))
        shots.append(path)
        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(1600)
    browser.close()
print(f"{len(shots)} slides; page errors: {errors or 'none'}")

thumbs = [Image.open(s).resize((640, 360)) for s in shots]
cols = 3
rows = (len(thumbs) + cols - 1) // cols
sheet = Image.new("RGB", (cols * 640 + (cols - 1) * 8, rows * 360 + (rows - 1) * 8), "white")
for i, t in enumerate(thumbs):
    sheet.paste(t, ((i % cols) * 648, (i // cols) * 368))
sheet.save(out / "sheet.png")
print(out / "sheet.png")
