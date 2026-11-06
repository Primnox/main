"""Course material: Library documents a course holds, read page by page, and
the pages a lesson started in the course is given to quote.

The Library keeps a document's whole text and its retrieval chunks, but no
page numbers (a PDF's pages are joined before chunking), and a citation is
checked against one page. So a document attached here is read again from its
stored file, once, into `study_source_pages`: a PDF by its pages, a deck by
its slides, anything else in parts of about a page.

Reading a textbook takes seconds, so it starts on a thread when the document
is attached; a lesson that starts before that finishes reads it itself.
"""
from __future__ import annotations

import logging
import math
import re
import threading
import unicodedata
from collections import Counter

from ..assets import service as assets
from ..storage import db
from . import courses, prompts, service

log = logging.getLogger(__name__)

# What a document is cited by, per kind the Library can read text from.
UNITS: dict[str, str] = {"pdf": "page", "pptx": "slide", "docx": "part", "text": "part",
                         "code": "part", "xlsx": "part"}
# A part, and the window of a long page a lesson is given: what the model sees
# of one page, so what it quotes is always inside what is checked.
PART_CHARS = prompts.SOURCE_CHARS
# Pages scoring under this share of the best one are left out: a word the
# topic shares with an unrelated chapter is not a reason to quote it.
RELATIVE_CUTOFF = 0.35

_SLIDE = re.compile(r"^--- Slide (\d+) ---$", re.MULTILINE)
_WORD = re.compile(r"[a-z0-9]+")
# Topic words that say nothing about which page is about it.
_STOPWORDS = frozenset(
    "the a an and or but not of to in on at by for with from into onto about over under as is are "
    "was were be been it its this that these those how what why when which who does do did can "
    "explain explained introduction intro lesson learn learning understand understanding basics "
    "overview work works working use using used example examples".split())

_lock = threading.Lock()
_reading: set[str] = set()
_asset_locks: dict[str, threading.Lock] = {}
# Read this run and found nothing (or not readable): not read again until
# Primnox restarts, so listing a course doesn't start the same read forever.
_unreadable: set[str] = set()
# (pages read, pages in the file) for a PDF being read now. The pages are
# saved together at the end, so a lesson never quotes half a book; this is
# only how far along that is, for the Add material screen.
_progress: dict[str, tuple[int, int]] = {}


class MaterialError(ValueError):
    pass


# ── attaching ────────────────────────────────────────────────────────────────
def attach(course_id: str, asset_id: str) -> list[dict]:
    if courses.get(course_id) is None:
        raise MaterialError("That course doesn't exist any more.")
    asset = assets.get(asset_id)
    if asset is None:
        raise MaterialError("That document isn't in your Library any more.")
    if asset["kind"] not in UNITS:
        raise MaterialError(f"Primnox can't read the text of {asset['original_name']} yet, so a lesson "
                            f"couldn't quote it. Add a PDF, slides, a Word file or a text file.")
    with db.tx() as c:
        c.execute("INSERT OR IGNORE INTO study_course_sources (course_id, asset_id, created_at)"
                  " VALUES (?,?,?)", (course_id, asset_id, service.now_ms()))
    _start_reading(asset_id)
    return list_sources(course_id)


def detach(course_id: str, asset_id: str) -> bool:
    with db.tx() as c:
        gone = c.execute("DELETE FROM study_course_sources WHERE course_id = ? AND asset_id = ?",
                         (course_id, asset_id)).rowcount
        # Nothing quotes it now; reading it again later is cheaper than
        # keeping every page of a document nobody uses.
        if gone and c.execute("SELECT 1 FROM study_course_sources WHERE asset_id = ?",
                              (asset_id,)).fetchone() is None:
            c.execute("DELETE FROM study_source_pages WHERE asset_id = ?", (asset_id,))
    return bool(gone)


def _linked(course_id: str) -> list:
    return db.connect().execute(
        "SELECT a.id, a.kind, a.original_name, a.status, s.created_at AS added_at"
        " FROM study_course_sources s JOIN assets a ON a.id = s.asset_id"
        " WHERE s.course_id = ? ORDER BY s.created_at", (course_id,)).fetchall()


def list_sources(course_id: str) -> list[dict]:
    out = []
    rows = _linked(course_id)
    counts = _page_counts([r["id"] for r in rows])
    for r in rows:
        pages, with_text = counts.get(r["id"], (0, 0))
        if r["status"] == "failed":
            state = "failed"
        elif r["status"] != "ready":
            state = "waiting"
        elif with_text:
            state = "ready"
        elif pages or r["id"] in _unreadable:
            state = "no_text"
        else:
            state = "reading"
            _start_reading(r["id"])  # also picks up a read cut short by a restart
        out.append({"asset_id": r["id"], "name": r["original_name"], "kind": r["kind"],
                    "unit": UNITS.get(r["kind"], "part"), "state": state, "pages": pages,
                    "added_at": r["added_at"]})
    return out


def _page_counts(asset_ids: list[str]) -> dict[str, tuple[int, int]]:
    if not asset_ids:
        return {}
    rows = db.connect().execute(
        f"SELECT asset_id, COUNT(*) AS n, SUM(LENGTH(TRIM(text)) > 0) AS t FROM study_source_pages"
        f" WHERE asset_id IN ({','.join('?' * len(asset_ids))}) GROUP BY asset_id", asset_ids)
    return {r["asset_id"]: (r["n"], r["t"] or 0) for r in rows}


# ── reading ──────────────────────────────────────────────────────────────────
def _start_reading(asset_id: str) -> None:
    with _lock:
        if asset_id in _reading:
            return
        _reading.add(asset_id)
    threading.Thread(target=_read_in_background, args=(asset_id,),
                     name=f"primnox2-material-{asset_id}", daemon=True).start()


def _read_in_background(asset_id: str) -> None:
    try:
        pages(asset_id)
    except Exception:
        log.exception("couldn't read course material %s", asset_id)
    finally:
        with _lock:
            _reading.discard(asset_id)


def reading_progress(asset_id: str) -> tuple[int, int] | None:
    """(pages read, pages in the file) while a PDF is being read, else None."""
    with _lock:
        return _progress.get(asset_id)


def _cached(asset_id: str) -> list[tuple[int, str]]:
    return [(r["page"], r["text"]) for r in db.connect().execute(
        "SELECT page, text FROM study_source_pages WHERE asset_id = ? ORDER BY page", (asset_id,))]


def pages(asset_id: str) -> list[tuple[int, str]]:
    """(page number, text) for a document, read once and kept."""
    cached = _cached(asset_id)
    if cached:
        return cached
    with _lock:
        guard = _asset_locks.setdefault(asset_id, threading.Lock())
    with guard:
        cached = _cached(asset_id)  # read by another thread while this one waited
        if cached:
            return cached
        asset = assets.get(asset_id)
        if asset is None or asset["status"] != "ready" or asset_id in _unreadable:
            return []
        try:
            try:
                read = _read(asset)
            except Exception as exc:
                log.warning("couldn't split %s into pages: %s", asset_id, exc)
                read = []
            if not read:
                _unreadable.add(asset_id)
                return []
            with db.tx() as c:
                c.executemany("INSERT OR IGNORE INTO study_source_pages (asset_id, page, text) VALUES (?,?,?)",
                              [(asset_id, n, text) for n, text in read])
            return read
        finally:
            with _lock:
                _progress.pop(asset_id, None)


def _clean(text: str) -> str:
    # NFKC turns the ligatures PDFs are full of (ﬁ, ﬂ) back into letters a
    # model types; a soft hyphen is invisible on the page but not in a quote.
    text = unicodedata.normalize("NFKC", text).replace("\u00ad", "")
    return re.sub(r"\n{3,}", "\n\n", "\n".join(line.rstrip() for line in text.splitlines())).strip()


def _read(asset: dict) -> list[tuple[int, str]]:
    if asset["kind"] == "pdf":
        try:
            from pypdf import PdfReader
        except ImportError:  # pragma: no cover - the same fallback assets/service.py has
            from PyPDF2 import PdfReader  # type: ignore
        pdf_pages = PdfReader(asset["path"]).pages
        out = []
        for n, p in enumerate(pdf_pages, 1):
            out.append((n, _clean(p.extract_text() or "")))
            with _lock:
                _progress[asset["id"]] = (n, len(pdf_pages))
        return out
    text = asset.get("extracted_text") or ""
    if asset["kind"] == "pptx":
        # The Library's own "--- Slide N ---" headers; a slide without text
        # has none, so the number comes from the header, not the order.
        marks = list(_SLIDE.finditer(text))
        return [(int(m.group(1)), _clean(text[m.end():marks[i + 1].start() if i + 1 < len(marks) else None]))
                for i, m in enumerate(marks)]
    return list(enumerate(_parts(_clean(text)), 1))


def _parts(text: str) -> list[str]:
    """Text with no pages, in parts of about a page, split between lines."""
    parts: list[str] = []
    current = ""
    for line in (x.strip() for x in text.splitlines()):
        if not line:
            continue
        if current and len(current) + 1 + len(line) > PART_CHARS:
            parts.append(current)
            current = ""
        while len(line) > PART_CHARS:
            cut = line.rfind(" ", 0, PART_CHARS)
            cut = cut if cut > 0 else PART_CHARS
            parts.append(line[:cut].strip())
            line = line[cut:].strip()
        current = f"{current}\n{line}" if current else line
    if current:
        parts.append(current)
    return parts


# ── picking pages for a lesson ───────────────────────────────────────────────
def _stem(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _tokens(text: str) -> list[str]:
    return [_stem(w) for w in _WORD.findall(text.lower()) if len(w) > 1]


def _terms(topic: str) -> list[str]:
    seen: dict[str, None] = {}
    for w in _tokens(topic):
        if w not in _STOPWORDS:
            seen.setdefault(w)
    return list(seen)


def pick(course_id: str, topic: str, limit: int | None = None) -> list[dict]:
    """The pages of a course's material most about `topic`, best first, as
    `sources` for the lesson planner: asset id, page, the text it may quote,
    and the document's name and unit for showing where a citation came from.

    BM25 over the course's pages: a page that says a rare topic word often
    beats one that says a common one once, and a long page doesn't win just
    by being long. Two topic words side by side on the page ("AVL rotation")
    count extra. A page must share at least half the topic's words, its
    document's name included: "path" on a page about AVL trees is no reason
    to quote it in a lesson on Dijkstra's shortest path."""
    if limit is None:
        from ..settings import tunables
        limit = int(tunables.get("drawing.source_pages"))
    terms = _terms(topic)
    if not terms or limit <= 0:
        return []
    pairs = set(zip(terms, terms[1:]))
    candidates = []
    for a in _linked(course_id):
        if a["kind"] not in UNITS:
            continue
        name_words = set(_tokens(a["original_name"]))
        for n, text in pages(a["id"]):
            words = _tokens(text)
            if words:
                candidates.append((a, n, text, Counter(words), set(zip(words, words[1:])), name_words))
    if not candidates:
        return []

    total = len(candidates)
    avg_len = sum(sum(c[3].values()) for c in candidates) / total
    idf = {}
    for t in terms:
        df = sum(1 for c in candidates if t in c[3])
        idf[t] = math.log(1 + (total - df + 0.5) / (df + 0.5))
    k1, b = 1.2, 0.75
    scored = []
    for a, n, text, counts, bigrams, name_words in candidates:
        if 2 * sum(1 for t in terms if counts[t] or t in name_words) < len(terms):
            continue
        length = sum(counts.values())
        score = sum(idf[t] * counts[t] * (k1 + 1) / (counts[t] + k1 * (1 - b + b * length / avg_len))
                    for t in terms if counts[t])
        if not score:
            continue
        score += sum(idf[x] + idf[y] for x, y in pairs if (x, y) in bigrams)
        score += 0.5 * sum(idf[t] for t in terms if t in name_words)
        scored.append((score, a, n, text))
    if not scored:
        return []
    scored.sort(key=lambda s: (-s[0], s[1]["original_name"], s[2]))
    best = scored[0][0]
    return [{"asset_id": a["id"], "page": n, "text": _window(text, set(terms)),
             "name": a["original_name"], "unit": UNITS[a["kind"]]}
            for score, a, n, text in scored[:limit] if score >= best * RELATIVE_CUTOFF]


def _window(text: str, terms: set[str], size: int = PART_CHARS) -> str:
    """The stretch of a long page with the most topic words in it, starting
    at a line or sentence where one is close."""
    if len(text) <= size:
        return text
    hits = [m.start() for m in _WORD.finditer(text.lower()) if _stem(m.group()) in terms]
    if not hits:
        return text[:size].strip()
    lead = size // 4
    start = max((max(0, h - lead) for h in hits), key=lambda s: sum(1 for x in hits if s <= x < s + size))
    if start:
        cut = max(text.rfind(". ", 0, start), text.rfind("\n", 0, start))
        if cut != -1 and start - cut < lead:
            start = cut + 1
    return text[start:start + size].strip()
