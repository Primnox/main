"""Draws the site's icons from the mark (website/assets/img/mark.svg):

    python scripts/make-site-icons.py      (needs Pillow)

  favicon.svg            the tab icon. Its stem is dark on a light tab bar and light on a dark one;
                         mark.svg's near-white stem all but vanished on a light tab.
  favicon.ico            16, 32 and 48 px, at the site's root (where browsers look unasked), for what
                         can't read SVG. A dark tile, so it reads on both.
  apple-touch-icon.png   180 px, for a phone's home screen. Square: the phone rounds it.
  icon-192.png, icon-512.png   for the web manifest; the 512 one is safe to mask (the mark sits in the
                         middle 60%).

Pillow can't read SVG, so the two paths are drawn here from the same numbers, curves flattened.
"""
import re
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "website" / "assets" / "img"

STEM = "M22 8 C22 6.3 20.6 5 18.9 5.4 L15.2 6.3 C13.8 6.6 12.8 7.9 12.8 9.3 L12.8 42.5 C12.8 44.6 15.3 45.7 16.8 44.2 L21.4 39.6 C21.8 39.2 22 38.7 22 38.1 Z"
PANEL = "M26 3.6 C26 2.1 27.6 1.1 28.9 1.8 L34.3 4.6 C35.3 5.1 36 6.2 36 7.4 L36 24.6 C36 25.8 35.3 26.9 34.3 27.4 L28.9 30.2 C27.6 30.9 26 29.9 26 28.4 Z"
LIGHT, PERI, INK, PAGE = "#F1EFEA", "#8B93E0", "#141416", "#000000"
BOX = (12.8, 1.1, 36.0, 45.7)  # the mark's own bounds inside its 48x56 view box


def points(d: str) -> list[tuple[float, float]]:
    tok = re.findall(r"[MLCZ]|-?[\d.]+", d)
    out: list[tuple[float, float]] = []
    i, cur = 0, (0.0, 0.0)
    while i < len(tok):
        t = tok[i]
        if t in ("M", "L"):
            cur = (float(tok[i + 1]), float(tok[i + 2]))
            out.append(cur)
            i += 3
        elif t == "C":
            p1, p2, p3 = [(float(tok[i + 1 + 2 * k]), float(tok[i + 2 + 2 * k])) for k in range(3)]
            for s in range(1, 13):
                u = s / 12
                a, b, c, e = (1 - u) ** 3, 3 * (1 - u) ** 2 * u, 3 * (1 - u) * u * u, u ** 3
                out.append((a * cur[0] + b * p1[0] + c * p2[0] + e * p3[0], a * cur[1] + b * p1[1] + c * p2[1] + e * p3[1]))
            cur = p3
            i += 7
        else:  # Z
            i += 1
    return out


def draw(size: int, fill: float, bg: str | None, stem: str, radius: float = 0) -> Image.Image:
    """The mark at `fill` of the square's height, centred, drawn 4x and scaled down for clean edges."""
    big = size * 4
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if bg:
        d.rounded_rectangle((0, 0, big - 1, big - 1), radius=radius * big, fill=bg)
    w, h = BOX[2] - BOX[0], BOX[3] - BOX[1]
    k = big * fill / h
    ox, oy = (big - w * k) / 2 - BOX[0] * k, (big - h * k) / 2 - BOX[1] * k
    for path, colour in ((STEM, stem), (PANEL, PERI)):
        d.polygon([(ox + x * k, oy + y * k) for x, y in points(path)], fill=colour)
    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "favicon.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 56" fill="none">'
        f"<style>.s{{fill:{INK}}}@media (prefers-color-scheme:dark){{.s{{fill:{LIGHT}}}}}</style>"
        f'<path class="s" d="{STEM}"/><path d="{PANEL}" fill="{PERI}"/></svg>\n',
        encoding="utf-8",
    )
    tiles = [draw(n, 0.72, INK, LIGHT, radius=0.22) for n in (16, 32, 48)]
    tiles[2].save(OUT.parent.parent / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)], append_images=tiles[:2])
    draw(180, 0.6, PAGE, LIGHT).convert("RGB").save(OUT / "apple-touch-icon.png", optimize=True)
    draw(192, 0.6, PAGE, LIGHT).save(OUT / "icon-192.png", optimize=True)
    draw(512, 0.55, PAGE, LIGHT).save(OUT / "icon-512.png", optimize=True)
    print("icons ->", OUT)


if __name__ == "__main__":
    main()
