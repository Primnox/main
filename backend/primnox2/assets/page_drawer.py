"""Pages of a PDF as pictures, for a model that can see: its charts, drawings, photos and scans.

Of a PDF a model got the words and nothing else. "What does the chart on page 3 show?" had no answer, and on a Mac or on Linux
nor had anything about a scan (2026-12-30). PDFium draws the pages, which is what Chrome and Edge show a PDF with.

In a program of its own, as models/hearing.py: files come from anywhere, PDFium is C++, and what takes that program down or keeps
it busy for ever mustn't take Primnox along. It writes to a folder that is thrown away at once.
"""
from __future__ import annotations

import base64
import json
import logging
import subprocess
import sys
import tempfile
import threading
from collections import Counter, OrderedDict
from pathlib import Path
from typing import NamedTuple

log = logging.getLogger("primnox2.assets.page_drawer")

FLAG = "--draw"
SIDE = 1568                 # a page's words are large enough at this; a whole screen's aren't (context/images.py MAX_SIDE)
SECONDS = 25.0              # for all of it; starting it takes one or two on a slow PC
LOOK_SECONDS = 6.0          # looking for pages worth drawing: 1,000 pages of a book take three
# A picture is worth showing from this share of the page on: below it is a logo or an icon.
SHOWS = 0.02
# Shapes that are more than a line or a box's edge, so many of them, on so much of the page: a chart, a plan, letters saved as shapes.
SHAPES, SHAPES_COVER = 6, 0.03


class Pages(NamedTuple):
    total: int = 0
    shown: "dict[int, dict]" = {}           # page number: {"mime", "data"}
    pictured: "list[int]" = []              # every page with something to see, drawn here or not


_kept: "OrderedDict[tuple, Pages]" = OrderedDict()
KEPT = 6
_lock = threading.Lock()                # two chats at once


def draw(path: "str | Path", only: "list[int] | None" = None, first: "list[int]" = (), most: int = 4) -> Pages:
    """The pages in `only`, or else at most `most` of those with something to see on them, the ones in `first` before others.
    Page numbers start at 1; -1 is the last. Nothing when the file can't be drawn: its words are there all the same."""
    path = Path(path)
    try:
        there = path.stat()
    except OSError:
        return Pages()
    key = (str(path), there.st_mtime_ns, tuple(only or ()), tuple(first), most)
    with _lock:
        if key in _kept:
            _kept.move_to_end(key)
            return _kept[key]
    got = _asked({"pdf": str(path), "only": list(only or ()), "first": list(first), "most": most})
    if got is None:
        return Pages()
    with _lock:
        _kept[key] = got
        while len(_kept) > KEPT:
            _kept.popitem(last=False)
    return got


def _program() -> "list[str]":
    return [sys.executable, FLAG] if getattr(sys, "frozen", False) else [sys.executable, "-m", "primnox2.assets.page_drawer"]


def _asked(what: dict) -> "Pages | None":
    from ..child_env import child_env
    with tempfile.TemporaryDirectory(prefix="primnox-pages-", ignore_cleanup_errors=True) as at:
        ask, said = Path(at) / "ask.json", Path(at) / "pages.json"
        ask.write_text(json.dumps(what), encoding="utf-8")
        try:
            subprocess.run([*_program(), str(ask), str(said)], cwd=Path(__file__).parents[2], env=child_env(), timeout=SECONDS,
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            got = json.loads(said.read_text(encoding="utf-8"))
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            log.warning("no page could be drawn: %s", type(exc).__name__)
            return None
    return Pages(got["total"], {int(n): {"mime": "image/jpeg", "data": data} for n, data in got["shown"].items()}, got["pictured"])


# ── The program ──────────────────────────────────────────────────────────────
def main(argv: "list[str]") -> None:
    import io
    import time

    import pypdfium2 as pdfium

    ask, to = json.loads(Path(argv[0]).read_text(encoding="utf-8")), Path(argv[1])
    pdf = pdfium.PdfDocument(ask["pdf"])
    pdf.init_forms()                                    # what is filled in is on the page
    total = len(pdf)

    def numbers(some: "list[int]") -> "list[int]":
        return list(dict.fromkeys(n if n > 0 else total + 1 + n for n in some if 0 < (n if n > 0 else total + 1 + n) <= total))
    worth = {} if ask["only"] else _worth_seeing(pdf, time.monotonic() + LOOK_SECONDS)
    if ask["only"]:
        chosen = numbers(ask["only"])
    else:
        chosen = [n for n in numbers(ask["first"]) if n in worth]
        chosen += sorted((n for n in worth if n not in chosen), key=lambda n: (-round(worth[n], 1), n))
        chosen = chosen[:ask["most"]]
    shown = {}
    for n in sorted(chosen):
        try:
            page = pdf[n - 1]
            picture = page.render(scale=min(4.0, SIDE / max(1.0, *page.get_size()))).to_pil().convert("RGB")
        except Exception:                               # noqa: BLE001 - one broken page; the others are drawn
            continue
        out = io.BytesIO()
        picture.save(out, format="JPEG", quality=85)
        shown[n] = base64.b64encode(out.getvalue()).decode()
        # As it goes: what is drawn when the time is up isn't lost.
        part = to.with_suffix(".part")
        part.write_text(json.dumps({"total": total, "shown": shown, "pictured": sorted(worth)}), encoding="utf-8")
        part.replace(to)
    if not shown:
        to.write_text(json.dumps({"total": total, "shown": {}, "pictured": sorted(worth)}), encoding="utf-8")


def _worth_seeing(pdf, ends: float) -> "dict[int, float]":
    """The pages with more on them than words, and how much of the page that covers."""
    import time

    import pypdfium2.raw as raw

    pictures: "dict[int, list[tuple]]" = {}
    drawn: "dict[int, float]" = {}
    for i in range(len(pdf)):
        if time.monotonic() > ends:
            break
        try:
            page = pdf[i]
            left, bottom, right, top = page.get_cropbox()
            whole = max(1.0, (right - left) * (top - bottom))
            shapes = []
            for thing in page.get_objects(filter=(raw.FPDF_PAGEOBJ_IMAGE, raw.FPDF_PAGEOBJ_PATH, raw.FPDF_PAGEOBJ_SHADING), max_depth=4):
                a, b, c, d = thing.get_bounds()
                box = (max(a, left), max(b, bottom), min(c, right), min(d, top))
                wide, high = box[2] - box[0], box[3] - box[1]
                if wide <= 0 or high <= 0:
                    continue
                if thing.type == raw.FPDF_PAGEOBJ_IMAGE:
                    if wide * high / whole >= SHOWS:
                        pictures.setdefault(i + 1, []).append((tuple(round(x / 4) for x in box), wide * high / whole))
                elif wide > 3 and high > 3 and wide * high < 0.9 * whole:
                    shapes.append(box)
            if len(shapes) >= SHAPES:
                over = ((max(s[2] for s in shapes) - min(s[0] for s in shapes)) * (max(s[3] for s in shapes) - min(s[1] for s in shapes))) / whole
                if over >= SHAPES_COVER:
                    drawn[i + 1] = min(1.0, over)
            page.close()
        except Exception:                               # noqa: BLE001 - one broken page
            continue
    # The same picture in the same place on most pages is the letterhead, or the design behind a deck's words.
    places = Counter(place for there in pictures.values() for place, _ in there)
    often = max(3, 0.6 * len(pdf))
    worth = dict(drawn)
    for n, there in pictures.items():
        if share := sum(share for place, share in there if places[place] < often or share > 0.8 and len(there) == 1 and not _words(pdf, n)):
            worth[n] = max(worth.get(n, 0.0), min(1.0, share))
    return worth


def _words(pdf, n: int) -> bool:
    """Whether a page has words of its own: every page of a scan is one picture in the same place."""
    try:
        return len(pdf[n - 1].get_textpage().get_text_range().strip()) > 40
    except Exception:                                   # noqa: BLE001
        return False


if __name__ == "__main__":
    main(sys.argv[1:])
