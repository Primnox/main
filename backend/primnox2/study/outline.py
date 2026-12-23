"""What a document is about, topic by topic, read out of the document itself.

A course used to start as an empty page: the student added a textbook, then
had to think of every lesson themselves. A textbook already says what there is
to learn and in what order, so this reads it: a PDF's bookmarks; failing
those, its contents page; failing that, its numbered headings, or the titles
of a deck's slides. A document with none of them (scanned notes, a page of
prose) is shown to the model, whose topics are checked against the pages they
claim to be on.

A topic is about one lesson's worth: a section, not a chapter and not a
paragraph. The chapter becomes the group it is listed under.

Tried on seven open textbooks and papers (6 to 1048 pages). With their
bookmarks hidden, the contents page gave the same topics on the same pages:
see tests/test_study_outline.py for what that is held to.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import unicodedata
from collections import Counter
from dataclasses import astuple, dataclass

from ..assets import service as assets
from ..models import oneshot
from ..storage import db
from . import material, service

log = logging.getLogger(__name__)

# A section with sub-sections is one lesson while it is at most this long.
LESSON_PAGES = 14
TITLE_MAX = 90
# Under this many topics, a contents page or a set of headings is more likely
# something else that looks like one.
FEWEST = 3
MOST = 600

# Parts of a book that aren't something to learn.
_SKIP = re.compile(
    r"^(\W*(table of |detailed |brief )?contents|(front|back) ?matter|half ?title|title( page)?|"
    r"(front |back )?cover( page)?|copyright.*|colophon|dedication|epigraph|acknowledge?ments?|abstract|"
    r"prefaces?\b.*|foreword|about (the|this|these) .*|how to (use|read) this .*|why (this|read) .*\bbook\b.*|notation|conventions|"
    r"(list|table) of (figures|tables|symbols|algorithms|listings|theorems|abbreviations|exercises|definitions|data structures|programs).*|"
    r"(subject |author |name |image |general )?index( of .*)?|glossary.*|bibliograph(y|ies).*|references?( cited)?|works cited|"
    r"(further|additional|suggested|recommended|online) (reading|resources).*|(about the )?code samples|credits|errata|image credits|"
    r"(chapter |section |review |practice |homework |starred |additional |more |end.of.chapter )*"
    r"(exercises?|problems?|questions?|quiz(zes)?|summary|review|homework|key terms|recap|checkpoint)( .{0,14})?\W*|"
    r"(discussion|solutions?|answers?|hints?)( (and|to|for|&) .*)?|answer key|sample .*(exams?|midterms?|finals?)|sample exams?.*|.*\bcredits|"
    r"slide \d+|untitled.*|blank page|this page .*|chapter notes|notes|bibliographic notes|history bits|"
    r"(thank you|thanks|any questions|agenda|outline|today|q ?& ?a)\W*)$", re.IGNORECASE)
# Titles that say nothing without the chapter they are in.
_VAGUE = re.compile(
    r"^(introduction|intro|overview|motivation|background|basics|definitions?|examples?|an example|applications?|"
    r"preliminaries|properties|notations?|implementation|analysis|proofs?|(the )?(algorithm|problem|idea|basic idea)|"
    r"conclusions?|discussion|results?|methods?|more .{0,12}|part [ivx\d]+|variants?|extensions?|"
    r"correctness|running time|(basic|simple) (definitions|examples|properties)|terminology)$", re.IGNORECASE)
_NUMBER = re.compile(
    r"^\s*[★✶*]?\s*((chapter|section|part|unit|lecture|lesson|module|week|topic|appendix)\s+([\divxlc]+|[a-z])\b\s*[:.\-–—)]*"
    r"|\d+(\.\d+)*\s*[.:)\-–—]*(?=\s|[^\W\d])|[a-z]\.\d+(\.\d+)*[.:)]*(?=\s)|[ivxlc]+[.:)](?=\s))\s*", re.IGNORECASE)
# "Slide 12: Rotations", how PowerPoint names the bookmarks of a PDF it saves.
_SLIDE = re.compile(r"^slide \d+\s*[:.\-–]\s*", re.IGNORECASE)
_ROMAN = re.compile(r"^\s*([IVX]{1,5})\s+(?=\S)")
_APPENDIX = re.compile(r"^\s*(appendix|appendices)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Topic:
    title: str
    group: str
    first: int
    last: int


@dataclass
class _Node:
    title: str
    page: int
    depth: int
    last: int = 0


def key(title: str) -> str:
    """The same topic under two spellings: "Red-Black Trees", "red black tree"."""
    words = re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", title).lower())
    return " ".join(material._stem(w) for w in words if w not in ("the", "a", "an", "of", "and"))


def clean(title: str) -> str:
    """A heading without its number, stray marks or shouting."""
    title = unicodedata.normalize("NFKC", str(title or "")).replace("\u00ad", "")
    title = " ".join(re.sub(r"[\x00-\x1f]", " ", title).split())
    title = _SLIDE.sub("", title.replace("``", "“").replace("''", "”"))
    title = _NUMBER.sub("", title, count=1) if not _NUMBER.fullmatch(title) else title
    # A star or a heart is how a book marks a hard section.
    title = re.sub(r"^[^\w(“\"'¿¡]+", "", title).rstrip(" .:;,-–—•·*★✶◦▪")
    letters = [c for c in title if c.isalpha()]
    if len(letters) > 5 and all(c.isupper() for c in letters):
        title = title.capitalize()
    return title[:TITLE_MAX].strip()


def _worth_it(raw: str) -> bool:
    title = clean(raw)
    return (sum(c.isalpha() for c in title) >= 2 and not _SKIP.match(title)
            and not _SKIP.match(" ".join(str(raw).split())))


# ── from headings with a page and a depth ────────────────────────────────────
def _topics(nodes: list[_Node], pages: int) -> list[Topic]:
    """The headings that make a lesson each, with the pages they run over."""
    nodes = [n for n in nodes if 1 <= n.page <= pages][:MOST * 4]
    for i, n in enumerate(nodes):
        after = next((m.page for m in nodes[i + 1:] if m.depth <= n.depth), pages + 1)
        n.last = max(n.page, after - 1)
    # "I Proofs", "II Structures": a number only where there is a second one.
    if sum(1 for n in nodes if (m := _ROMAN.match(n.title)) and m[1] in ("I", "II")) >= 2:
        for n in nodes:
            n.title = _ROMAN.sub("", n.title)
    out: list[Topic] = []
    trail: list[str] = []

    def walk(i: int, end: int) -> None:
        """nodes[i:end] is one heading and everything under it."""
        node = nodes[i]
        if not _worth_it(node.title) or _APPENDIX.match(node.title):
            return
        kids = []
        j = i + 1
        while j < end:
            k = j + 1
            while k < end and nodes[k].depth > nodes[j].depth:
                k += 1
            kids.append((j, k))
            j = k
        real = [(a, b) for a, b in kids if _worth_it(nodes[a].title)]
        title = clean(node.title)
        if len(real) == 1 and real[0][1] - real[0][0] > 1 and node.last - node.page >= LESSON_PAGES:
            walk(*real[0])          # a part with one chapter in it
            return
        chapters = [(a, b) for a, b in real if not _VAGUE.match(clean(nodes[a].title))]
        if len(chapters) >= 2 and all(b - a > 1 for a, b in chapters):
            real = chapters         # without the part's own "Introduction" page beside them
        # A chapter is a group however short; a section with sub-sections
        # that fits in a lesson is one.
        if len(real) < 2 or (trail and node.last - node.page < LESSON_PAGES):
            out.append(Topic(title, trail[-1] if trail else "", node.page, node.last))
            return
        trail.append(title)
        for a, b in real:
            walk(a, b)
        trail.pop()

    i = 0
    while i < len(nodes):
        j = i + 1
        while j < len(nodes) and nodes[j].depth > nodes[i].depth:
            j += 1
        walk(i, j)
        i = j
    return _tidy(out)


def _tidy(topics: list[Topic]) -> list[Topic]:
    out, seen = [], set()
    for t in topics:
        title = f"{t.group}: {t.title[:1].lower()}{t.title[1:]}" if t.group and _VAGUE.match(t.title) else t.title
        k = key(title)
        if not k or k in seen:
            continue
        seen.add(k)
        out.append(Topic(title[:TITLE_MAX], t.group, t.first, t.last))
    return out[:MOST]


def from_bookmarks(reader) -> list[Topic]:
    nodes: list[_Node] = []

    def add(items, depth: int) -> None:
        for item in items:
            if isinstance(item, list):
                add(item, depth + 1)
                continue
            try:
                page = reader.get_destination_page_number(item)
            except Exception:       # a bookmark to nowhere is common in joined PDFs
                page = None
            if page is not None and page >= 0:
                nodes.append(_Node(str(item.title or ""), page + 1, depth))

    add(reader.outline, 0)
    # The whole book under one bookmark is its title, not a chapter.
    while nodes and sum(n.depth == min(m.depth for m in nodes) for n in nodes) == 1 and len(nodes) > FEWEST:
        top = min(m.depth for m in nodes)
        nodes = [n for n in nodes if n.depth != top]
    return _topics(nodes, len(reader.pages))


# ── from a contents page ─────────────────────────────────────────────────────
_CONTENTS = re.compile(r"^\W*(table of |detailed |brief )?contents\b.{0,8}$", re.IGNORECASE)
# "2.3 Array queues . . . . . 36", "Preface ix": a title, then where it is.
# Only the end of a line is matched: a pattern for all of it took 20 s over a
# 1200-page book, trying every place the title could stop.
_PAGE = re.compile(r"(?<=[\s.…·_])(\d{1,4}|[ivxl]{1,7})$", re.IGNORECASE)


def _entry(line: str) -> tuple[str, str] | None:
    m = _PAGE.search(line[-9:])
    title = line[:len(line) - len(m[1])].rstrip(" .…·_") if m else ""
    return (title, m[1]) if any(c.isalpha() for c in title) else None


_SECTION = re.compile(r"^(?:(?:chapter|part|unit|section|lecture|appendix)\s+)?(\d+(?:\.\d+)*|[A-Z](?:\.\d+)+)\.?(?=\s)", re.IGNORECASE)
_PART = re.compile(r"^(part\b|[IVX]{1,5}\s)", re.IGNORECASE)
CONTENTS_WITHIN = 40        # pages from the start a contents page is looked for in


def _depth(title: str) -> int:
    if m := _SECTION.match(title):
        return 1 + m[1].count(".")
    return 0 if _PART.match(title) else 1


def _entries(text: str) -> tuple[list[tuple[str, int]], int]:
    """A page's contents entries as (title, printed page), and how many lines
    it has. A title over two lines is put back together."""
    found, held = [], ""
    lines = [" ".join(x.split()) for x in text.splitlines() if x.strip()]
    for line in lines:
        entry = _entry(line)
        if not entry:
            # Only a numbered title is worth waiting for the rest of: the line
            # before an unnumbered entry is a running header as often as not.
            held = f"{held} {line}".strip() if held or _SECTION.match(line) else ""
            if len(held) > 2 * TITLE_MAX:
                held = ""
            continue
        title, page = entry
        if held and not _SECTION.match(line):
            title = f"{held} {title}"
        held = ""
        if page.isdigit():
            found.append((title, int(page)))
        elif not clean(title) or not _worth_it(title):
            found.append((title, 0))        # front matter, numbered i, ii, iii
    return found, len(lines)


def from_contents(pages: list[tuple[int, str]]) -> list[Topic]:
    listed: list[tuple[str, int]] = []
    last = 0
    for n, text in pages[:CONTENTS_WITHIN]:
        head = [x for x in text.splitlines() if x.strip()][:4]
        found, lines = _entries(text)
        enough = len(found) >= 4 and len(found) >= 0.4 * lines
        if not listed and not (enough and any(_CONTENTS.match(x.strip()) for x in head)):
            continue
        if listed and not enough and not (n == last + 1 and len(found) >= 2 and len(found) >= 0.6 * lines):
            break
        listed += found
        last = n
    listed = [(t, p) for t, p in listed if p]
    if len(listed) < FEWEST:
        return []
    shift = _shift(listed, [(n, text) for n, text in pages if n > last])
    if shift is None:
        return []
    # A page number that goes backwards is a number that belonged to the title.
    nodes, at = [], 0
    for i, (title, page) in enumerate(listed):
        if page < at or (i + 1 < len(listed) and page > listed[i + 1][1] and page > at + 100):
            continue
        at = page
        nodes.append(_Node(title, page + shift, _depth(title)))
    return _topics(nodes, pages[-1][0])


def _shift(listed: list[tuple[str, int]], pages: list[tuple[int, str]]) -> int | None:
    """How far the printed page numbers are from the document's own: what most
    of the titles agree on when they are looked up in the pages."""
    titles: dict[str, list[int]] = {}
    for title, page in listed:
        k = key(clean(title))
        if len(k) >= 8:
            titles.setdefault(k, []).append(page)
    votes: Counter = Counter()
    for n, text in pages:
        for k in {key(clean(line)) for line in text.splitlines() if 4 < len(line) < 2 * TITLE_MAX} & titles.keys():
            votes.update({n - page for page in titles[k]})
    if not votes:
        return None
    shift, agreed = votes.most_common(1)[0]
    return shift if agreed >= max(2, 0.25 * len(titles)) else None


# ── from numbered headings ───────────────────────────────────────────────────
_HEADING = re.compile(r"^(?:(?:chapter|section|lecture|unit|part)\s+)?(\d{1,2}(?:\.\d{1,2}){0,3})\s*[.:)\-–—]?\s+"
                      r"([^\W\d_][^.!?;=]{2,80})$", re.IGNORECASE)


_SENTENCE = re.compile(r"(let|suppose|show|prove|find|consider|give|compute|write|if|for|create|explain|describe|"
                       r"determine|calculate|use|solve|draw|assume|what|which|why|how many)\b|.*\b(the|a|an|of|and|with|is)$",
                       re.IGNORECASE)


def from_headings(pages: list[tuple[int, str]]) -> list[Topic]:
    """Lines like "2.3 Concurrency", kept only where their numbers run on from
    each other: a numbered list or a table's rows do not go 2.1, 2.2, 3, 3.1."""
    found: list[tuple[tuple[int, ...], str, int]] = []
    for n, text in pages:
        lines = [" ".join(x.split()) for x in text.splitlines() if x.strip()]
        if len(_entries(text)[0]) >= max(6, 0.6 * len(lines)):
            continue                # a contents page nothing could be made of
        for line, after in zip(lines, [*lines[1:], ""]):
            # A running header has the page's number at its end.
            m = _HEADING.match(re.sub(r"(?<=\D)\s*\d{1,4}$", "", line))
            if not m or len(m[2].split()) > 12 or not (m[2][0].isupper() or "." in m[1]):
                continue
            # "3. Let A be a matrix with" / "real entries": an exercise.
            if "." not in m[1] and (after[:1].islower() or _SENTENCE.match(m[2])):
                continue
            found.append((tuple(int(x) for x in m[1].split(".")), m[2], n))
    # A running header repeats its heading on every page.
    seen: set = set()
    found = [f for f in found if (f[0], key(f[1])) not in seen and not seen.add((f[0], key(f[1])))][:1500]
    best: list[int] = []
    before: list[int] = []
    for i, (number, _, _) in enumerate(found):
        options = [j for j in range(i) if _follows(found[j][0], number)]
        j = max(options, key=lambda j: (best[j], j), default=-1)
        best.append(1 + (best[j] if j >= 0 else 0))
        before.append(j)
    if not best or max(best) < FEWEST:
        return []
    chain, i = [], max(range(len(best)), key=lambda i: best[i])
    while i >= 0:
        chain.append(found[i])
        i = before[i]
    nodes = [_Node(title, page, len(number)) for number, title, page in reversed(chain)]
    return _topics(nodes, pages[-1][0])


def _follows(a: tuple[int, ...], b: tuple[int, ...]) -> bool:
    """Whether heading `b` can come right after `a`: 2.3 after 2.2 or 2.2.4,
    2.3.1 after 2.3, 3 after 2.7, 3.1 when chapter 3 has no heading line."""
    if len(b) > len(a) and b[:len(a)] == a:
        return b[len(a)] in (0, 1) and len(b) == len(a) + 1
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return y == x + 1 and all(z in (0, 1) for z in b[i + 1:])
    return False


# ── from a deck's slides ─────────────────────────────────────────────────────
_MORE = re.compile(r"\s*[(\[]?\b(cont(inued|\W?d|\.)?|\d+\s*(/|of)\s*\d+|[ivx]+|\d+)[)\].]*$", re.IGNORECASE)


def slide_titles(pages: list[tuple[int, str]]) -> list[tuple[str, int, int]]:
    """(title, first slide, last slide), a title carried over several slides
    counted once."""
    out: list[tuple[str, int, int]] = []
    for n, text in pages:
        head = next((x for x in text.splitlines() if sum(c.isalpha() for c in x) >= 3), "")
        title = clean(head)
        bare = _MORE.sub("", title) or title
        if not title or len(head) > TITLE_MAX or not _worth_it(bare):
            if out:
                out[-1] = (out[-1][0], out[-1][1], n)
            continue
        if out and key(out[-1][0]) == key(bare):
            out[-1] = (out[-1][0], out[-1][1], n)
        else:
            out.append((bare, n, n))
    return out


def from_slides(pages: list[tuple[int, str]]) -> list[Topic]:
    """A deck's titles as topics, for when there is no model to say which of
    them belong together."""
    runs = slide_titles(pages)
    if runs and runs[0][1] == pages[0][0]:
        runs = runs[1:]             # the deck's own name
    return _tidy([Topic(title, "", first, last) for title, first, last in runs])


# ── asking the model ─────────────────────────────────────────────────────────
# What the model is shown at once: enough of each page to say what it is about.
PAGES_AT_ONCE = 40
CALLS = 6                   # a longer document than this reads is shown every other page, or every third
CHARS_AT_ONCE = 7000
TOKENS = 1500
SCHEMA = {"type": "object", "properties": {"topics": {"type": "array", "items": {
    "type": "object", "properties": {"title": {"type": "string"}, "first": {"type": "integer"},
                                     "last": {"type": "integer"}},
    "required": ["title", "first", "last"]}}}, "required": ["topics"]}


def from_model(name: str, unit: str, pages: list[tuple[int, str]], *, timeout_s: float,
               call=None) -> tuple[list[Topic], bool]:
    """The topics a model finds, each one checked, and whether it answered."""
    readable = [(n, text) for n, text in pages if sum(c.isalpha() for c in text) >= 20]
    step = -(-len(readable) // (PAGES_AT_ONCE * CALLS)) or 1
    readable = readable[::step]
    out: list[Topic] = []
    for i in range(0, len(readable), PAGES_AT_ONCE):
        chunk = readable[i:i + PAGES_AT_ONCE]
        room = CHARS_AT_ONCE // len(chunk)
        shown = "\n".join(f"[{unit} {n}] {' '.join(text.split())[:room]}" for n, text in chunk)
        reply = (call or oneshot.complete_json_any)([
            {"role": "system", "content": (
                "You list what a document teaches, so a student can take one short lesson on each topic. "
                f"You see the start of each {unit}. A topic is one idea that takes ten minutes to learn: "
                f"several {unit}s usually belong to one topic. Name it the way the document does, in 2 to 8 "
                "words that make sense on their own, without numbers. Leave out what isn't something to learn: "
                "title pages, agendas, dates, grading, rules, exercises, summaries and references. "
                f"`first` and `last` are the {unit}s it is on. List them in the document's order.")},
            {"role": "user", "content": f"Document: {name}\n\n{shown}"}],
            SCHEMA, max_tokens=TOKENS, timeout_s=timeout_s)
        if not reply.ok:
            if reply.unanswered or reply.error in oneshot.SETUP_ERRORS:
                return _tidy(out), False
            continue
        out += _checked((reply.data or {}).get("topics"), dict(pages), chunk[0][0], chunk[-1][0])
    return _tidy(out), True


def _checked(raw, text: dict[int, str], start: int, end: int) -> list[Topic]:
    """The model's topics whose words are on the pages it gave for them."""
    kept: list[Topic] = []
    for t in raw if isinstance(raw, list) else []:
        if not isinstance(t, dict) or not isinstance(t.get("first"), int):
            continue
        title, first = clean(t.get("title")), t["first"]
        last = t["last"] if isinstance(t.get("last"), int) else first
        if not start <= first <= end or not _worth_it(title) or len(title.split()) > 12:
            continue
        last = min(max(first, last), end)
        there = set(material._tokens(" ".join(text.get(n, "") for n in range(first - 1, last + 2))))
        words = material._terms(title) or material._tokens(title)
        if not words or 2 * sum(w in there for w in words) < len(words):
            continue
        if kept and first <= kept[-1].last:
            if first < kept[-1].first:
                continue
            kept[-1] = Topic(kept[-1].title, "", kept[-1].first, max(kept[-1].first, first - 1))
        kept.append(Topic(title, "", first, last))
    return kept


# ── keeping them ─────────────────────────────────────────────────────────────
# Asked this many times without an answer, a document goes without the model.
TRIES = 3
RETRY_MS = 10 * 60 * 1000
_asked_at: dict[str, int] = {}
_lock = threading.Lock()
_busy: set[str] = set()


def stored(asset_ids: list[str]) -> dict[str, dict]:
    if not asset_ids:
        return {}
    rows = db.connect().execute(
        f"SELECT * FROM study_source_outlines WHERE asset_id IN ({','.join('?' * len(asset_ids))})", asset_ids)
    return {r["asset_id"]: {"how": r["how"], "tries": r["tries"],
                            "topics": [Topic(*t) for t in json.loads(r["topics_json"])]} for r in rows}


def _save(asset_id: str, how: str, topics: list[Topic], tries: int) -> None:
    ts = service.now_ms()
    with db.tx() as c:
        c.execute("INSERT INTO study_source_outlines (asset_id, how, topics_json, tries, created_at, updated_at)"
                  " VALUES (?,?,?,?,?,?) ON CONFLICT (asset_id) DO UPDATE SET how = excluded.how,"
                  " topics_json = excluded.topics_json, tries = excluded.tries, updated_at = excluded.updated_at",
                  (asset_id, how, json.dumps([astuple(t) for t in topics]), tries, ts, ts))


def is_wanted(asset_id: str, have: dict | None) -> bool:
    """Whether the document still has to be read, or shown to the model again."""
    if have is None:
        return True
    return (have["how"] == "waiting" and have["tries"] < TRIES
            and service.now_ms() - _asked_at.get(asset_id, 0) >= RETRY_MS)


def is_busy(asset_id: str) -> bool:
    return asset_id in _busy


def start(asset_id: str) -> None:
    """Work a document's topics out on a thread, once at a time."""
    with _lock:
        if asset_id in _busy:
            return
        _busy.add(asset_id)

    def run() -> None:
        try:
            build(asset_id)
        except Exception:
            log.exception("couldn't list the topics of %s", asset_id)
        finally:
            with _lock:
                _busy.discard(asset_id)
    threading.Thread(target=run, name=f"primnox2-outline-{asset_id}", daemon=True).start()


def build(asset_id: str, *, call=None) -> dict | None:
    """Read a document's topics and keep them. None while the Library is
    still reading the document itself."""
    asset = assets.get(asset_id)
    if asset is None or asset["status"] != "ready" or asset["kind"] not in material.UNITS:
        return None
    pages = material.pages(asset_id)
    if not pages:
        return None
    tries = stored([asset_id]).get(asset_id, {}).get("tries", 0)
    how, topics = _without_model(asset, pages)
    if how in ("bookmarks", "contents", "headings"):
        _save(asset_id, how, topics, tries)
        return stored([asset_id])[asset_id]
    if not tries:
        # A deck's titles are there to use while the model is thinking.
        _save(asset_id, "waiting", topics, 0)
    _asked_at[asset_id] = service.now_ms()
    from ..settings import tunables
    found, answered = from_model(asset["original_name"], material.UNITS[asset["kind"]], pages, call=call,
                                 timeout_s=float(tunables.get("drawing.call_timeout_s")))
    if found and answered:
        _save(asset_id, "model", found, tries + 1)
    else:
        done = answered or tries + 1 >= TRIES
        _save(asset_id, how if done else "waiting", topics, tries + 1)
    return stored([asset_id])[asset_id]


def _without_model(asset: dict, pages: list[tuple[int, str]]) -> tuple[str, list[Topic]]:
    if asset["kind"] == "pdf":
        try:
            from pypdf import PdfReader
            topics = from_bookmarks(PdfReader(asset["path"]))
        except Exception as exc:
            log.warning("couldn't read the bookmarks of %s: %s", asset["id"], exc)
            topics = []
        # PowerPoint gives every slide of a PDF a bookmark: those are titles
        # of slides, not of topics.
        if len(topics) >= FEWEST and len(topics) < 0.6 * len(pages):
            return "bookmarks", topics
    if asset["kind"] != "pptx":
        for how, read in (("contents", from_contents), ("headings", from_headings)):
            topics = read(pages)
            if len(topics) >= FEWEST:
                return how, topics
    if asset["kind"] == "pptx" or _is_deck(pages):
        return "slides", from_slides(pages)
    return "none", []


def _is_deck(pages: list[tuple[int, str]]) -> bool:
    """A PDF saved from slides: little on each page, and a title at its top."""
    lengths = sorted(len(text) for _, text in pages)
    return len(pages) >= 5 and lengths[len(lengths) // 2] < 900 and len(slide_titles(pages)) >= 0.3 * len(pages)
