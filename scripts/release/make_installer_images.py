"""Draw the two pictures of Tauri's own installer window, which shows when an installed copy updates itself
and when somebody runs that installer without Primnox Setup. The sizes and the format are NSIS's.

    python scripts/release/make_installer_images.py      (needs Pillow)
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

SHELL = Path(__file__).resolve().parents[2] / "frontend" / "src-tauri"
OUT = SHELL / "windows"
ICON = Image.open(SHELL / "icons" / "icon.png").convert("RGBA")


def picture(size: "tuple[int, int]", icon: int, at: "tuple[int, int]", ground: str, pools=()) -> Image.Image:
    im = Image.new("RGB", size, ground)
    for x, y, r, colour in pools:
        ImageDraw.Draw(im).ellipse((x - r, y - r, x + r, y + r), fill=colour)
    if pools:
        im = im.filter(ImageFilter.GaussianBlur(26))
    small = ICON.resize((icon, icon), Image.LANCZOS)
    im.paste(small, at, small)
    return im


# The side: the pools of Primnox Setup's own. The strip at the top has the window's white beside it.
picture((164, 314), 84, (40, 96), "#0b0b0f", [(20, 300, 90, "#4f527b"), (150, 230, 55, "#676ca3")]).save(OUT / "sidebar.bmp")
picture((150, 57), 41, (101, 8), "#ffffff").save(OUT / "header.bmp")
