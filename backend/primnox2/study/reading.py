"""What the Add material screen shows while a course's files are read.

How far each file is, the headings in its pages, and the problems code can
see for itself: a PDF with no text layer, a file the Library couldn't read,
two files with the same pages. All of it is read off the files; no model is
asked anything. Concepts are the Atlas's to find (study/concepts.py), so this
stops at headings: chapters and sections as the document itself names them.

Headings come from a PDF's own outline (its bookmarks) when it has one, which
names every chapter before a page is read; otherwise from the page text,
lines that look like "Chapter 7" or "7.2 AVL trees", a deck's slide titles,
or Markdown's #-headings. Pages never change once read (assets are content
addressed), so what is found in them is worked out once and kept.
"""
from __future__ import annotations

import hashlib
import logging
import re
import threading

from ..assets import service as assets
from ..storage import db
from . import courses, material

log = logging.getLogger(__name__)

# How much of a long outline the screen is sent: it draws chapters, and a
# textbook's full outline runs to hundreds of subsections.
MAX_OUTLINE = 160
# A page shorter than this (a blank page, a running head) says nothing about
# whether two documents are the same.
MIN_PAGE_CHARS = 80
# Share of the smaller document's pages found in the other for the two to be
# flagged as one document added twice.
SAME_SHARE = 0.8

_CHAPTER = re.compile(r"^(chapter|part|unit|lecture|week|module|topic)\s+(\d{1,3}|[ivxlc]{1,7})\b[\s:.\-–—]*(.*)$", re.I)
_NUMBERED = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){1,2})\.?\s+([A-Z][^\n]{1,70})$")
_MARKDOWN = re.compile(r"^(#{1,3})\s+(\S.{0,78})$")
_FIGURE = re.compile(r"^(?:figure|fig\.)\s*(\d+(?:[.\-]\d+)*)", re.I)

_lock = threading.Lock()
_outlines: dict[str, list[dict]] = {}
_scans: dict[str, dict] = {}
_hashes: dict[str, set[str]] = {}


# ── headings ─────────────────────────────────────────────────────────────────
def _pdf_outline(asset: dict) -> list[dict]:
    """A PDF's bookmarks as headings, with the page each one opens at."""
    with _lock:
        if asset["id"] in _outlines:
            return _outlines[asset["id"]]
    found: list[dict] = []
    try:
        from pypdf import PdfReader

        reader = PdfReader(asset["path"])

        def walk(items, level: int) -> None:
            for item in items:
                if isinstance(item, list):
                    walk(item, level + 1)
                    continue
                title = " ".join(str(getattr(item, "title", "") or "").split())
                if not title:
                    continue
                try:
                    page = reader.get_destination_page_number(item) + 1
                except Exception:  # a bookmark to nowhere still names a part of the book
                    page = None
                found.append({"level": level, "title": title[:120], "page": page})

        walk(reader.outline, 1)
    except Exception as exc:
        log.info("no outline read from %s: %s", asset["id"], exc)
        found = []
    with _lock:
        _outlines[asset["id"]] = found
    return found


def _title(rest: str) -> str:
    """The heading part of a line that runs on into the text."""
    rest = re.split(r"(?<=[a-z0-9)])\.\s", rest.strip(), maxsplit=1)[0]
    return rest.strip(" .:-–—")[:80]


def _scan(asset: dict, pages: list[tuple[int, str]]) -> dict:
    """Headings and figure captions in a read document's pages."""
    with _lock:
        if asset["id"] in _scans:
            return _scans[asset["id"]]
    headings: list[dict] = []
    seen: set[tuple[int, str]] = set()
    figures: set[str] = set()

    def add(level: int, title: str, page: int) -> None:
        key = (level, title.lower())
        # A running head repeats its chapter on every page; the first is the heading.
        if title and key not in seen:
            seen.add(key)
            headings.append({"level": level, "title": title, "page": page})

    for page, text in pages:
        lines = [x.strip() for x in text.splitlines() if x.strip()]
        if asset["kind"] == "pptx" and lines and len(lines[0]) <= 80 and not _CHAPTER.match(lines[0]):
            add(2, lines[0], page)
        for line in lines:
            m = _CHAPTER.match(line)
            # "Chapter 4 covers trees" is a sentence about a chapter, not its heading.
            if m and (not m.group(3).strip(" .:-–—") or m.group(3).strip(" .:-–—")[0].isupper()
                      or m.group(3).strip(" .:-–—")[0].isdigit()):
                label = f"{m.group(1).capitalize()} {m.group(2).upper() if m.group(2).isalpha() else m.group(2)}"
                rest = _title(m.group(3))
                add(1, f"{label}: {rest}" if rest else label, page)
            elif (m := _NUMBERED.match(line)) and not line.endswith(".") and len(line.split()) <= 10:
                add(min(m.group(1).count(".") + 1, 3), f"{m.group(1)} {_title(m.group(2))}", page)
            elif asset["kind"] in ("text", "code") and (m := _MARKDOWN.match(line)):
                add(len(m.group(1)), m.group(2).strip(), page)
            if m := _FIGURE.match(line):
                figures.add(m.group(1))
    found = {"headings": headings, "figures": len(figures)}
    with _lock:
        _scans[asset["id"]] = found
    return found


def _pages(asset_id: str) -> list[tuple[int, str]]:
    return [(r["page"], r["text"]) for r in db.connect().execute(
        "SELECT page, text FROM study_source_pages WHERE asset_id = ? ORDER BY page", (asset_id,))]


# ── the same document twice ──────────────────────────────────────────────────
def _page_hashes(asset_id: str, pages: list[tuple[int, str]]) -> set[str]:
    with _lock:
        if asset_id in _hashes:
            return _hashes[asset_id]
    out = set()
    for _n, text in pages:
        flat = " ".join(text.lower().split())
        if len(flat) >= MIN_PAGE_CHARS:
            out.add(hashlib.sha1(flat.encode("utf-8")).hexdigest())
    with _lock:
        _hashes[asset_id] = out
    return out


# ── the screen ───────────────────────────────────────────────────────────────
def _total(asset: dict, source: dict, progress: tuple[int, int] | None) -> int | None:
    """Pages (slides, parts) in the file, when that is known before reading."""
    if source["state"] in ("ready", "no_text") and source["pages"]:
        return source["pages"]
    if progress:
        return progress[1]
    if asset["kind"] == "pdf":
        return asset.get("page_count")
    if asset["kind"] == "pptx" and asset.get("extracted_text"):
        return len(re.findall(r"^--- Slide \d+ ---$", asset["extracted_text"], re.M)) or None
    return None


def overview(course_id: str) -> dict | None:
    if courses.get(course_id) is None:
        return None
    files: list[dict] = []
    outline: list[dict] = []
    problems: list[dict] = []
    reading_now = None
    read_pages: dict[str, list[tuple[int, str]]] = {}
    for src in material.list_sources(course_id):
        asset = assets.get(src["asset_id"])
        if asset is None:
            continue
        meta = asset.get("metadata") or {}
        progress = material.reading_progress(src["asset_id"]) if src["state"] == "reading" else None
        total = _total(asset, src, progress)
        done = src["pages"] if src["state"] in ("ready", "no_text") else progress[0] if progress else 0
        pages = _pages(src["asset_id"]) if src["state"] == "ready" else []
        if pages:
            read_pages[src["asset_id"]] = pages
        scan = _scan(asset, pages) if pages else {"headings": [], "figures": 0}
        # The file is stored before the Library reads it, so its bookmarks can
        # name the chapters while the pages are still waiting.
        bookmarks = _pdf_outline(asset) if asset["kind"] == "pdf" and asset["status"] != "failed" else []
        heads = bookmarks or scan["headings"]
        chapters = [h for h in heads if h["level"] == 1]
        for h in heads:
            read = src["state"] == "ready" or (src["state"] == "reading" and h["page"] is not None and h["page"] <= done)
            if h["level"] <= 2 and len(outline) < MAX_OUTLINE:
                outline.append({"asset_id": src["asset_id"], "title": h["title"], "level": h["level"],
                                "page": h["page"], "read": read})
        files.append({
            "asset_id": src["asset_id"], "name": src["name"], "kind": src["kind"], "unit": src["unit"],
            "state": src["state"], "pages_read": done, "pages_total": total,
            "chapters": len(chapters), "sections": sum(1 for h in heads if h["level"] >= 2),
            "chapters_read": sum(1 for h in chapters if src["state"] == "ready"
                                 or (h["page"] is not None and h["page"] <= done)),
            "figures": scan["figures"], "outline": "bookmarks" if bookmarks else "pages",
            "added_at": src["added_at"],
        })
        if src["state"] == "reading" and progress and reading_now is None:
            current = [h for h in chapters if h["page"] is not None and h["page"] <= progress[0] + 1]
            reading_now = {"asset_id": src["asset_id"], "name": src["name"], "page": progress[0],
                           "of": progress[1], "chapter": current[-1]["title"] if current else None,
                           "chapter_number": len(current), "chapters": len(chapters)}
        if src["state"] == "no_text":
            scanned = bool(meta.get("ocr_required")) or asset["kind"] == "pdf"
            problems.append({
                "id": f"no_text:{src['asset_id']}", "kind": "no_text", "asset_ids": [src["asset_id"]],
                "message": (f"{src['name']} has no text layer. It looks like a scan, and Primnox can't read "
                            f"scans yet, so lessons can't quote it.") if scanned
                else f"{src['name']} has no text Primnox can quote.",
                "chips": [src["name"], f"{asset['kind'].upper()}" + (f" · {total} {src['unit']}s" if total else "")],
            })
        elif src["state"] == "failed":
            reason = meta.get("error") or meta.get("reason")
            problems.append({
                "id": f"failed:{src['asset_id']}", "kind": "failed", "asset_ids": [src["asset_id"]],
                "message": f"The Library couldn't read {src['name']}." + (f" ({reason})" if reason else ""),
                "chips": [src["name"]],
            })

    names = {f["asset_id"]: f["name"] for f in files}
    ids = list(read_pages)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            ha, hb = _page_hashes(a, read_pages[a]), _page_hashes(b, read_pages[b])
            both = len(ha & hb)
            if both >= 2 and both >= SAME_SHARE * min(len(ha), len(hb)):
                problems.append({
                    "id": f"same_text:{a}:{b}", "kind": "same_text", "asset_ids": [a, b],
                    "message": (f"{names[a]} and {names[b]} have the same text on {both} pages. They may be "
                                f"one document added twice, and lessons would quote it twice."),
                    "chips": [names[a], names[b]],
                })

    known = [f for f in files if f["pages_total"]]
    found = {
        "pages": sum(f["pages_read"] for f in files),
        "chapters": sum(f["chapters_read"] for f in files),
        "sections": sum(1 for h in outline if h["level"] >= 2 and h["read"]),
        "figures": sum(f["figures"] for f in files),
    }
    waiting = sum(1 for f in files if f["state"] == "waiting")
    reading = [f for f in files if f["state"] in ("waiting", "reading")]
    steps = [
        {"key": "library", "title": "Read the files",
         "state": "idle" if not files else "active" if waiting else "done",
         "done": len(files) - waiting, "of": len(files)},
        {"key": "pages", "title": "Split into pages",
         "state": "idle" if not files else "active" if reading else "done",
         "done": sum(f["pages_read"] for f in known), "of": sum(f["pages_total"] for f in known)},
        {"key": "layout", "title": "Find layout",
         "state": "idle" if not files else "active" if reading else "done",
         "chapters": found["chapters"], "sections": found["sections"]},
    ]
    return {"course_id": course_id, "files": files, "outline": outline, "found": found,
            "reading_now": reading_now, "problems": problems, "steps": steps,
            "busy": bool(reading)}
