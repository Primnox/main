"""How many pictures a document has, so that nobody makes one again without them.

A model is given a document's words. It wasn't told that there was more, so a changed PDF came back as its words alone,
once with "everything else unchanged" in the reply (2026-12-30: four PDFs of four, two models). The number is kept when the file
is read (assets/service.py), said beside its name (context/service.py) and compared after a run (artifacts/review.py).

Counted as they are shown, a logo on ten pages ten times, because one of them can go missing. Charts count too.
"""
from __future__ import annotations

import json
import re
import time
import zipfile
from pathlib import Path

KINDS = {".docx", ".docm", ".pptx", ".pptm", ".xlsx", ".xlsm", ".pdf"}
_SHOWN = re.compile(r"(?:word/(?:document|header\d*|footer\d*)|ppt/slides/slide\d+|xl/drawings/drawing\d+)\.xml")
_BLIP = re.compile(rb"<a:blip\b[^>]*\br:(?:embed|link)=")
_CHART = re.compile(rb"<c:chart\b[^>]*\br:id=")
_OLD = re.compile(rb"<v:imagedata\b")
_DRAWN = re.compile(rb"/([^\s/<>\[\]()%{}]+)\s+Do\b")
# 600 scanned pages take 0.35 s and 1,000 pages of a book 0.5 s; a file made to take for ever isn't counted at all.
MAX_SECONDS = 10.0


def count(path: "str | Path", name: str = "") -> "int | None":
    """How many, or None when that can't be told. `name` gives the kind of a file stored without its ending."""
    end = Path(name or str(path)).suffix.lower()
    try:
        return _pdf(Path(path)) if end == ".pdf" else _office(Path(path)) if end in KINDS else None
    except Exception:                       # noqa: BLE001 - a broken file: nothing certain to say about it
        return None


def of_asset(asset: dict) -> int:
    """The number kept when the file was read; counted now for one that came before there was a number."""
    meta = asset.get("metadata") or {}
    try:
        kept = (json.loads(meta) if isinstance(meta, str) else meta).get("pictures")
    except ValueError:
        kept = None
    return kept if isinstance(kept, int) else count(asset["path"], asset["original_name"]) or 0


def _office(path: Path) -> int:
    from . import unpacked

    unpacked.check(path)
    found = 0
    with zipfile.ZipFile(path) as z:
        for part in z.namelist():
            if _SHOWN.fullmatch(part):
                xml = z.read(part)
                # The old way of placing a picture is also written beside the new one, for old programs.
                found += (len(_BLIP.findall(xml)) or len(_OLD.findall(xml))) + len(_CHART.findall(xml))
    return found


def on_page(page, ends: "float | None" = None) -> int:
    """How many pictures a PDF's page shows. Past `ends` it looks no deeper."""
    ends = ends or time.monotonic() + MAX_SECONDS

    def drawn(content: bytes, resources, depth: int) -> int:
        things = resources.get_object().get("/XObject") if resources is not None else None
        if things is None:
            return 0
        things, found = things.get_object(), 0
        for raw in _DRAWN.findall(content):
            thing = things.get("/" + raw.decode("latin-1"))
            thing = thing.get_object() if thing is not None else None
            if thing is None:
                continue
            if thing.get("/Subtype") == "/Image":
                found += 1
            elif thing.get("/Subtype") == "/Form" and depth < 4 and time.monotonic() < ends:
                found += drawn(thing.get_data(), thing.get("/Resources", resources), depth + 1)
        return found
    content = page.get_contents()
    return drawn(content.get_data(), page.get("/Resources"), 0) if content is not None else 0


def _pdf(path: Path) -> "int | None":
    from pypdf import PdfReader

    ends, total = time.monotonic() + MAX_SECONDS, 0
    for page in PdfReader(str(path)).pages:
        if time.monotonic() > ends:
            return None
        total += on_page(page, ends)
    return total
