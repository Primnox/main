"""The pictures inside a Word or PowerPoint file, in the order a reader meets them, for a model that can see."""
from __future__ import annotations

import logging
import posixpath
import re
import zipfile
from pathlib import Path

log = logging.getLogger("primnox2.assets.office_pictures")

KINDS = {**dict.fromkeys((".docx", ".docm", ".dotx", ".dotm"), "docx"), **dict.fromkeys((".pptx", ".pptm", ".potx", ".ppsx", ".ppsm"), "pptx")}
_USED = re.compile(r'<(?:a:blip|v:imagedata|asvg:svgBlip)\b[^>]*?\br:(?:embed|id)="([^"]+)"')
_REL = re.compile(r"<Relationship\b[^>]*>")
_SLIDE = re.compile(r"ppt/slides/slide(\d+)\.xml")
MAX_BYTES = 30 * 1024 * 1024


def find(path: "str | Path", name: str, slide: "int | None" = None) -> "list[tuple[str, bytes]]":
    """(where it is, the file) of each picture; one that is there twice comes once. `slide`: of that slide only."""
    kind = KINDS.get(Path(name).suffix.lower())
    if kind is None:
        return []
    try:
        from . import unpacked
        unpacked.check(path)
        with zipfile.ZipFile(path) as z:
            return _of_word(z) if kind == "docx" else _of_slides(z, slide)
    except Exception:                                       # noqa: BLE001 - its words are there all the same
        log.debug("couldn't look for the pictures in a file", exc_info=True)
        return []


def _parts(z: zipfile.ZipFile, part: str) -> "list[str]":
    """The picture files a part shows, in its order."""
    folder, name = posixpath.split(part)
    try:
        rels = z.read(f"{folder}/_rels/{name}.rels").decode("utf-8", "replace")
    except KeyError:
        return []
    to = {}
    for rel in _REL.findall(rels):
        at = dict(re.findall(r'(\w+)="([^"]*)"', rel))
        if at.get("TargetMode") != "External" and "Id" in at:
            target = at.get("Target", "")
            to[at["Id"]] = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join(folder, target))
    there = set(z.namelist())
    used = (to.get(ref) for ref in _USED.findall(z.read(part).decode("utf-8", "replace")))
    return [p for p in dict.fromkeys(used) if p in there and z.getinfo(p).file_size <= MAX_BYTES and not p.lower().endswith(".svg")]


def _of_word(z: zipfile.ZipFile) -> "list[tuple[str, bytes]]":
    found = _parts(z, "word/document.xml")
    return [(f"Picture {n} of {len(found)}", z.read(p)) for n, p in enumerate(found, 1)]


def _of_slides(z: zipfile.ZipFile, only: "int | None") -> "list[tuple[str, bytes]]":
    """By the number in the deck, not in the file's name: slides are moved about."""
    order = _parts_in_order(z)
    shown, out = set(), []
    for n, part in enumerate(order, 1):
        if only is not None and n != only:
            continue
        for p in _parts(z, part):
            if p not in shown:
                shown.add(p)
                out.append((f"A picture on slide {n}", z.read(p)))
    return out


def _parts_in_order(z: zipfile.ZipFile) -> "list[str]":
    named = {m.group(1): m.group(0) for m in map(_SLIDE.fullmatch, z.namelist()) if m}
    try:
        rels = dict(re.findall(r'<Relationship\b(?=[^>]*\bId="([^"]+)")(?=[^>]*\bTarget="/?(?:ppt/)?slides/slide(\d+)\.xml")[^>]*>',
                               z.read("ppt/_rels/presentation.xml.rels").decode("utf-8", "replace")))
        said = re.findall(r'<p:sldId\b[^>]*\br:id="([^"]+)"', z.read("ppt/presentation.xml").decode("utf-8", "replace"))
        if order := [named[rels[r]] for r in said if rels.get(r) in named]:
            return order
    except KeyError:
        pass
    return [named[k] for k in sorted(named, key=int)]
