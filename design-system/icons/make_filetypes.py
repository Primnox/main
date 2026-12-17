"""Draws the file icons in frontend/public/filetypes: one sheet with a folded corner, one solid
colour for each kind, ink on top. Run it again after changing a drawing.

    python design-system/icons/make_filetypes.py
"""
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "frontend" / "public" / "filetypes"
INK = "#0c0c14"
TEAL, PERI, BONE, AMBER, CLAY = "#3FB8AE", "#8E95E1", "#E4E2DC", "#E0A85C", "#D9826C"

LINE = f'fill="none" stroke="{INK}" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round"'
KINDS = {
    "file": (BONE, f'<path d="M16 25h16M16 32h16M16 39h9" {LINE}/>'),
    "word": (PERI, f'<path d="M14.500 25l4.500 14 5-11 5 11 4.500-14" {LINE}/>'),
    "markdown": (BONE, f'<path d="M14 39V26l5 6 5-6v13M32 26v12M28.500 34.500L32 38.500l3.500-4" {LINE}/>'),
    "csv": (TEAL, f'<path d="M14.500 24.500h19v15h-19zM14.500 32h19M24 24.500v15" {LINE}/>'),
    "powerpoint": (AMBER, f'<path d="M24 24a8 8 0 1 0 8 8h-8z" {LINE}/><path d="M28.500 27.500v-5a5.500 5.500 0 0 1 5.500 5z" fill="{INK}"/>'),
    "pdf": (CLAY, f'<path d="M18 40V25h6.500a4.700 4.700 0 0 1 0 9.400H18" {LINE}/>'),
    "image": (TEAL, f'<path d="M13.500 39.500l7-9 5 6 3.500-4 5.500 7z" fill="{INK}" stroke="{INK}" stroke-width="2" stroke-linejoin="round"/><circle cx="30" cy="25" r="3.200" fill="{INK}"/>'),
    "python": (PERI, f'<path d="M19 26l-6 6 6 6M29 26l6 6-6 6" {LINE}/>'),
    "zip": (AMBER, f'<path d="M22 13v0M26 17v0M22 21v0M26 25v0" {LINE}/><rect x="20" y="29.500" width="8" height="11" rx="2.500" {LINE}/>'),
}

for name, (colour, glyph) in KINDS.items():
    (OUT / f"{name}.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">'
        f'<path d="M13 3h15.500L42 16.500V39a6 6 0 0 1-6 6H13a6 6 0 0 1-6-6V9a6 6 0 0 1 6-6z" fill="{colour}"/>'
        f'<path d="M28.500 3L42 16.500h-8.500a5 5 0 0 1-5-5z" fill="{INK}" opacity="0.850"/>'
        f"{glyph}</svg>\n".replace(".500", ".5").replace(".700", ".7").replace(".400", ".4").replace(".200", ".2").replace(".850", ".85"),
        encoding="utf-8", newline="\n")
print(f"{len(KINDS)} icons in {OUT}")
