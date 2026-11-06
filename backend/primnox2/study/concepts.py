"""Concepts: what a course teaches, which ideas need which first, and how well
the learner has shown they know each one. The Atlas draws it as a map; You
counts it by chapter.

Where a course's concepts come from:
- its lessons: each plan's concepts and the terms its steps define;
- its material: the local model reads the course's pages a few at a time and
  names the concepts on them and which needs which. Kept per document in
  `study_material_concepts` and `study_material_edges`; a document is
  content-addressed, so a book in two courses is read once and never goes
  stale;
- the curriculum order the lesson canvas shows beside a lesson (what its topic
  builds on and leads to), for edges the material doesn't give.

Code checks all of it. A concept must appear in the text of one of the
course's lessons or on a page of its material, whoever named it. A name the
model gives must be on a page it was shown, a quote must be copied from the
page, and an edge must join two concepts that passed. Edges are added in a
fixed order (material first, then the curriculum) and one that would close a
loop is dropped, so the map has no cycles and is the same every time. The map
is laid out here, in ranks as the diagram engine is, never by the model.

How well a concept is known comes from graded answers only: the learner's
first answer to each prediction about it, and whether a miss was put right
since, as the Study home counts them. Results other study tables keep
(practice, review, exams) count too when those tables exist; see
`_extra_answers`.
"""
from __future__ import annotations

import json
import logging
import re
import threading
from dataclasses import dataclass, field

from ..models import oneshot
from ..storage import db
from . import lessons, material, service
from .layout import _ranks
from .validate import _norm

log = logging.getLogger(__name__)

MASTERED, SHAKY, LEARNING, NOT_STARTED, GAP = "mastered", "shaky", "learning", "not_started", "gap"
STATES = (MASTERED, LEARNING, SHAKY, GAP, NOT_STARTED)

# Mastered: at least this many graded answers, this share right first time,
# and no miss left open. One right answer is a start, not a verdict.
MASTERY_MIN_ANSWERS = 2
MASTERY_SHARE = 0.8
# A gap by answers: the material covers it, at least this many answers, under
# this share right, and a miss still open. "Keeps missing", not "missed once".
GAP_MIN_ANSWERS = 2
GAP_SHARE = 0.5
# Answers the Atlas shows as evidence for one concept.
EVIDENCE_SHOWN = 8

NAME_MAX_CHARS = 60
NAME_MAX_WORDS = 6
QUOTE_MIN_CHARS = 20
QUOTE_MAX_CHARS = 300
# Words that head a page rather than name an idea, as keys (stemmed).
_GENERIC = frozenset(
    "introduction summary example exercise chapter section figure table conclusion overview problem "
    "solution note review question answer lecture page definition theorem lemma proof algorithm "
    "contents index appendix reference preface glossary".split())

# One model call reads at most this much of a document; one run makes at most
# RUN_BATCHES calls. Ollama is shared, so a textbook is read a stretch at a
# time and the Atlas says how far it has got.
BATCH_CHARS = 6000
BATCH_PAGES = 5
PAGE_CHARS = 2500
CONCEPTS_PER_BATCH = 12
KNOWN_LISTED = 60
EXTRACT_TOKENS = 1200
RUN_BATCHES = 8

# The map, in CSS pixels.
MAP_MAX = 60
COLUMN_ROWS = 7
ROW_H = 92
COL_GAP = 48
MARGIN_X = 72
MARGIN_TOP = 120
MARGIN_BOTTOM = 150     # the legend sits over the bottom left
LABEL_CHAR_W = 6.9
LABEL_PAD = 20
SLOT_MIN_W = 112
# Chapters get a zone on the map only when there are few enough to read.
ZONES_MAX = 5

_TOKEN = re.compile(r"[a-z0-9+#]+")
_CHAPTER = re.compile(r"^(chapter|ch\.?|unit|lecture|week|part|module|topic)\s+(\d{1,3})\b[\s.:\-]*(.*)$", re.I)


# ── names ────────────────────────────────────────────────────────────────────
def _tokens(text: str) -> list[str]:
    return [material._stem(w) for w in _TOKEN.findall(_norm(text))]


def key_of(name: str) -> str:
    """What two spellings of one concept share: "AVL trees" and "AVL-tree"
    are both `avl tree`."""
    return " ".join(_tokens(name))


def _haystack(text: str) -> str:
    return f" {' '.join(_tokens(text))} "


def _says(hay: str, key: str) -> bool:
    return bool(key) and f" {key} " in hay


def _clean_name(name) -> str:
    return " ".join(str(name or "").split()).strip(" .,:;\"'()[]")


def _display(name: str) -> str:
    return name[:1].upper() + name[1:] if name[:1].islower() else name


def _name_problem(name: str, key: str) -> str | None:
    if not name or not key:
        return "no name"
    if len(name) > NAME_MAX_CHARS or len(name.split()) > NAME_MAX_WORDS:
        return "too long to be a concept's name"
    if key.replace(" ", "").isdigit() or len(key) < 2:
        return "not a name"
    if key in _GENERIC:
        return "a heading word, not a concept"
    return None


# ── the curriculum order (same as relatedFor() in StudyView.tsx) ─────────────
def _curriculum(engine: dict | None) -> tuple[list[str], list[str]]:
    engine = engine or {}
    ops = engine.get("ops") or [{}]
    first = ops[0] if ops else {}
    match engine.get("name"):
        case "avl":
            return ["BST ordering", "Tree height", "Balance factor"], ["Red-black trees"]
        case "search":
            return ["Arrays", "Sorted order"], ["Binary search trees"]
        case "graph":
            if first.get("op") == "dfs":
                return ["Graphs", "Stacks"], ["Topological sort"]
            return ["Graphs", "Queues"], ["Shortest paths"]
        case "linear":
            if (engine.get("params") or {}).get("kind") == "queue":
                return ["Arrays"], ["Breadth-first search"]
            return ["Arrays"], ["Recursion"]
        case "sorting":
            algo = (first.get("args") or {}).get("algorithm")
            if algo == "merge":
                return ["Arrays", "Recursion"], ["Quick sort"]
            if algo == "quick":
                return ["Arrays", "Recursion"], ["Heaps and heapsort"]
            return ["Arrays", "Comparisons"], ["Merge sort"]
    return [], []


# ── what a course holds ──────────────────────────────────────────────────────
@dataclass
class _Lesson:
    id: str
    title: str
    created_at: int
    reached: int                 # the furthest step the learner has been at, as far as is known
    engine: dict | None
    hay: str
    beat_hays: dict[int, str]
    beat_says: dict[int, str]
    questions: dict[int, str]
    named: list[str]             # plan concepts, else the built-in's, else the title
    named_from_title: bool
    defines: list[tuple[str, int]]


@dataclass
class _Doc:
    asset_id: str
    name: str
    unit: str
    pages: list[tuple[int, str, str]]      # (page, hay, text)
    chapters: dict[int, tuple[int, str]]   # page -> the chapter heading in force there


def _lesson_rows(course_id: str | None):
    if course_id is None:
        return db.connect().execute(
            "SELECT l.* FROM study_lessons l WHERE l.deleted_at IS NULL AND l.lesson_json IS NOT NULL"
            " AND l.id NOT IN (SELECT cl.lesson_id FROM study_course_lessons cl"
            " JOIN study_courses c ON c.id = cl.course_id WHERE c.deleted_at IS NULL)"
            " ORDER BY l.created_at").fetchall()
    return db.connect().execute(
        "SELECT l.* FROM study_lessons l JOIN study_course_lessons cl ON cl.lesson_id = l.id"
        " WHERE cl.course_id = ? AND l.deleted_at IS NULL AND l.lesson_json IS NOT NULL"
        " ORDER BY l.created_at", (course_id,)).fetchall()


def _course_lessons(rows, answered_steps: dict[str, int]) -> list[_Lesson]:
    out = []
    for row in rows:
        lesson = json.loads(row["lesson_json"])
        beats = sorted(lesson.get("beats") or [], key=lambda b: b["index"])
        if not beats:
            continue
        says, questions, beat_hays, defines = {}, {}, {}, []
        parts = [row["title"], row["topic"]]
        for b in beats:
            beat = b.get("beat") or {}
            predict = beat.get("predict") or {}
            say = beat.get("say") or ""
            question = predict.get("question") or ""
            choices = " ".join(c.get("text") or "" for c in predict.get("choices") or [])
            says[b["index"]] = say
            questions[b["index"]] = question
            beat_hays[b["index"]] = _haystack(" ".join((say, question, choices, *(beat.get("defines") or []))))
            parts += [say, question, choices, *(beat.get("defines") or [])]
            defines += [(d, b["index"]) for d in beat.get("defines") or [] if d]
        named = [c for c in lesson.get("concepts") or [] if isinstance(c, str) and c.strip()]
        from_title = False
        if not named:
            key = lessons.match_built_in(row["topic"])
            named = list(lessons.BUILT_IN[key]["concepts"]) if key else []
        if not named:
            named, from_title = [row["title"]], True
        # What the lesson says it is about is part of its text, as its title is.
        parts += named
        out.append(_Lesson(row["id"], row["title"], row["created_at"],
                           max(row["current_step"], answered_steps.get(row["id"], -1)),
                           lesson.get("engine"), _haystack("\n".join(parts)), beat_hays, says,
                           questions, named, from_title, defines))
    return out


def _chapters(pages: list[tuple[int, str]]) -> dict[int, tuple[int, str]]:
    """The chapter heading in force on each page: "Chapter 4. Trees" at the
    top of a page holds until the next one. Only headings in a page's first
    lines count, so a "see Chapter 4" in a paragraph doesn't start one."""
    out: dict[int, tuple[int, str]] = {}
    current: tuple[int, str] | None = None
    for n, text in pages:
        lines = [x.strip() for x in text.splitlines() if x.strip()][:4]
        for i, line in enumerate(lines[:3]):
            m = _CHAPTER.match(line)
            if not m:
                continue
            title = re.split(r"(?<=\w)[.:]\s", m.group(3).strip() + " ", maxsplit=1)[0].strip(" .:")
            if not title and i + 1 < len(lines):
                nxt = lines[i + 1]
                title = nxt if len(nxt.split()) <= 6 and not nxt.endswith(".") else ""
            if len(title.split()) > 6:
                title = " ".join(title.split()[:6])
            current = (int(m.group(2)), title or f"{m.group(1).rstrip('.').capitalize()} {m.group(2)}")
            break
        if current is not None:
            out[n] = current
    return out


# Pages as token strings, per document. Assets are content-addressed, so a
# document's pages never change once read.
_DOC_CACHE: dict[str, tuple[list[tuple[int, str, str]], dict[int, tuple[int, str]]]] = {}
_DOC_CACHE_MAX = 8
_doc_lock = threading.Lock()


def _course_docs(course_id: str | None) -> list[_Doc]:
    if course_id is None:
        return []
    out = []
    for a in material._linked(course_id):
        if a["kind"] not in material.UNITS:
            continue
        with _doc_lock:
            cached = _DOC_CACHE.get(a["id"])
        if cached is None:
            raw = material._cached(a["id"])
            if not raw:
                continue
            cached = ([(n, _haystack(t), t) for n, t in raw if t.strip()], _chapters(raw))
            with _doc_lock:
                if len(_DOC_CACHE) >= _DOC_CACHE_MAX:
                    _DOC_CACHE.pop(next(iter(_DOC_CACHE)))
                _DOC_CACHE[a["id"]] = cached
        out.append(_Doc(a["id"], a["original_name"], material.UNITS[a["kind"]], *cached))
    return out


# ── answers ──────────────────────────────────────────────────────────────────
@dataclass
class _Answer:
    correct: bool         # the first answer
    fixed: bool           # right then, or put right since
    at: int
    question: str | None
    lesson_id: str | None = None
    step: int | None = None
    source: str = "prediction"


def _predictions(lesson_ids: list[str]) -> dict[str, dict[int, _Answer]]:
    if not lesson_ids:
        return {}
    out: dict[str, dict[int, _Answer]] = {}
    marks = ",".join("?" * len(lesson_ids))
    for a in db.connect().execute(
            f"SELECT lesson_id, step, question, correct, created_at FROM study_attempts"
            f" WHERE deleted_at IS NULL AND lesson_id IN ({marks}) ORDER BY created_at", lesson_ids):
        steps = out.setdefault(a["lesson_id"], {})
        seen = steps.get(a["step"])
        if seen is None:
            steps[a["step"]] = _Answer(bool(a["correct"]), bool(a["correct"]), a["created_at"],
                                       a["question"], a["lesson_id"], a["step"])
        elif a["correct"]:
            seen.fixed = True
    return out


def _extra_tables() -> list[tuple[str, set[str]]]:
    """Study tables that keep graded answers by concept: any `study_*` table
    with `concept`, `correct` and `created_at` columns. The practice, review
    and exam screens keep their results this way; until they exist, there
    are none and the predictions are the whole record."""
    conn = db.connect()
    out = []
    for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name LIKE 'study\\_%' ESCAPE '\\'"):
        if name == "study_attempts":
            continue
        cols = {r[1] for r in conn.execute(f'PRAGMA table_info("{name}")')}
        if {"concept", "correct", "created_at"} <= cols:
            out.append((name, cols))
    return out


def _extra_answers(course_id: str | None, lesson_ids: list[str]) -> list[tuple[str, _Answer]]:
    out = []
    for table, cols in _extra_tables():
        where, params = [], []
        if "deleted_at" in cols:
            where.append("deleted_at IS NULL")
        if "course_id" in cols:
            where.append("course_id IS ?")
            params.append(course_id)
        elif "lesson_id" in cols:
            if not lesson_ids:
                continue
            where.append(f"lesson_id IN ({','.join('?' * len(lesson_ids))})")
            params += lesson_ids
        elif course_id is not None:
            continue  # nothing says which course it is from
        question = "question" if "question" in cols else "NULL"
        sql = (f'SELECT concept, correct, created_at, {question} AS question FROM "{table}"'
               + (f" WHERE {' AND '.join(where)}" if where else "") + " ORDER BY created_at")
        try:
            for r in db.connect().execute(sql, params):
                out.append((key_of(str(r["concept"] or "")),
                            _Answer(bool(r["correct"]), bool(r["correct"]), int(r["created_at"]),
                                    r["question"], source=table.removeprefix("study_"))))
        except Exception:
            log.exception("couldn't read answers from %s", table)
    return out


# ── the course's concepts ────────────────────────────────────────────────────
# Where a concept's display name came from; lower wins.
_FROM_PLAN, _FROM_MATERIAL, _FROM_CURRICULUM, _FROM_DEFINE, _FROM_TITLE = range(5)


@dataclass
class _Concept:
    key: str
    name: str
    named_from: int
    order: int
    lessons: list[tuple[_Lesson, int]] = field(default_factory=list)   # (lesson, first beat that says it)
    pages: list[tuple[_Doc, int]] = field(default_factory=list)
    taught_in: dict[str, int] = field(default_factory=dict)   # lesson id -> the step that teaches it
    material_quote: dict | None = None
    answers: list[_Answer] = field(default_factory=list)
    state: str = NOT_STARTED
    why: str = ""
    group: int | None = None


def _material_rows(asset_ids: list[str]):
    if not asset_ids:
        return [], []
    marks = ",".join("?" * len(asset_ids))
    conn = db.connect()
    found = conn.execute(f"SELECT * FROM study_material_concepts WHERE asset_id IN ({marks})"
                         f" ORDER BY page, rowid", asset_ids).fetchall()
    edges = conn.execute(f"SELECT * FROM study_material_edges WHERE asset_id IN ({marks})"
                         f" ORDER BY page, rowid", asset_ids).fetchall()
    order = {a: i for i, a in enumerate(asset_ids)}
    return (sorted(found, key=lambda r: order[r["asset_id"]]),
            sorted(edges, key=lambda r: order[r["asset_id"]]))


def _reaches(succ: dict[str, set[str]], start: str, goal: str) -> bool:
    seen, stack = {start}, [start]
    while stack:
        n = stack.pop()
        if n == goal:
            return True
        for m in succ.get(n, ()):
            if m not in seen:
                seen.add(m)
                stack.append(m)
    return False


def acyclic(edges: list[tuple[str, str, str]]) -> list[tuple[str, str, str]]:
    """Edges in the order given, without repeats, self-loops, or any edge
    that would close a loop with the ones kept before it."""
    succ: dict[str, set[str]] = {}
    kept = []
    for a, b, source in edges:
        if a == b or b in succ.get(a, ()):
            continue
        if _reaches(succ, b, a):
            continue
        succ.setdefault(a, set()).add(b)
        kept.append((a, b, source))
    return kept


def _state(c: _Concept, met: bool, dependents_met: list[str]) -> tuple[str, str]:
    n = len(c.answers)
    right = sum(1 for a in c.answers if a.correct)
    open_misses = sum(1 for a in c.answers if not a.fixed)
    in_material = bool(c.pages)
    tally = f"{right} of {n} answer{'' if n == 1 else 's'} right first time"
    if n >= MASTERY_MIN_ANSWERS and right >= MASTERY_SHARE * n and not open_misses:
        return MASTERED, f"{tally}."
    if in_material and n >= GAP_MIN_ANSWERS and right < GAP_SHARE * n and open_misses:
        return GAP, (f"Your material covers this, and only {tally}; "
                     f"{open_misses} miss{'es' if open_misses > 1 else ''} not put right yet.")
    if n and (open_misses or right < MASTERY_SHARE * n):
        return SHAKY, f"{tally}" + ("; a miss isn't put right yet." if open_misses else ".")
    if n:
        return LEARNING, f"{tally} so far; it counts as mastered after {MASTERY_MIN_ANSWERS} answers."
    if met:
        first = next((l.title for l, _ in c.lessons if l.id in c.taught_in), "a lesson")
        return LEARNING, f"Met in {first}. No graded answers on it yet."
    if in_material and dependents_met:
        names = " and ".join(dependents_met[:2])
        return GAP, (f"Your material covers this and {names} build{'s' if len(dependents_met) == 1 else ''} "
                     f"on it, but no lesson you've had has taught it yet.")
    if in_material:
        return NOT_STARTED, "In your material; not in a lesson yet."
    return NOT_STARTED, "Not in a lesson you've reached yet."


def _collect(course_id: str | None) -> tuple[list[_Concept], list[tuple[str, str, str]], list[_Lesson], list[_Doc]]:
    rows = _lesson_rows(course_id)
    lesson_ids = [r["id"] for r in rows]
    preds_raw = _predictions(lesson_ids)
    answered_steps = {lid: max(steps) for lid, steps in preds_raw.items() if steps}
    les = _course_lessons(rows, answered_steps)
    docs = _course_docs(course_id)
    found, material_edges = _material_rows([d.asset_id for d in docs])

    concepts: dict[str, _Concept] = {}

    def appears(key: str) -> bool:
        return any(_says(l.hay, key) for l in les) or any(_says(h, key) for d in docs for _, h, _t in d.pages)

    def add(name: str, named_from: int) -> _Concept | None:
        name = _clean_name(name)
        key = key_of(name)
        if _name_problem(name, key) or not appears(key):
            return None
        c = concepts.get(key)
        if c is None:
            c = concepts[key] = _Concept(key, _display(name), named_from, len(concepts))
        elif named_from < c.named_from:
            c.name, c.named_from = _display(name), named_from
        return c

    primary: dict[str, str] = {}
    for l in les:
        for name in l.named:
            c = add(name, _FROM_TITLE if l.named_from_title else _FROM_PLAN)
            if c is not None:
                c.taught_in[l.id] = 0  # what the lesson is about: met once it is open
                primary.setdefault(l.id, c.key)
        for term, beat in l.defines:
            c = add(term, _FROM_DEFINE)
            if c is not None:
                c.taught_in[l.id] = min(c.taught_in.get(l.id, beat), beat)
    for r in found:
        c = add(r["name"], _FROM_MATERIAL)
        if c is not None and c.material_quote is None and r["quote"]:
            doc = next(d for d in docs if d.asset_id == r["asset_id"])
            c.material_quote = {"text": r["quote"], "asset_id": doc.asset_id, "name": doc.name,
                                "unit": doc.unit, "page": r["quote_page"]}
    curriculum: list[tuple[str, str, str]] = []
    for l in les:
        main = primary.get(l.id)
        if main is None:
            continue
        builds, leads = _curriculum(l.engine)
        for name in builds:
            c = add(name, _FROM_CURRICULUM)
            if c is not None:
                curriculum.append((c.key, main, "curriculum"))
        for name in leads:
            c = add(name, _FROM_CURRICULUM)
            if c is not None:
                curriculum.append((main, c.key, "curriculum"))

    for c in concepts.values():
        for l in les:
            if _says(l.hay, c.key):
                first = next((i for i in sorted(l.beat_hays) if _says(l.beat_hays[i], c.key)), 0)
                c.lessons.append((l, first))
        for d in docs:
            c.pages += [(d, n) for n, h, _t in d.pages if _says(h, c.key)]

    edges = acyclic(
        [(r["from_key"], r["to_key"], "material") for r in material_edges
         if r["from_key"] in concepts and r["to_key"] in concepts] + curriculum)

    # A prediction counts for what the lesson is about, and for the lesson's
    # other concepts its step talks about.
    for l in les:
        own = [c for c in concepts.values() if l.id in c.taught_in]
        for step, ans in (preds_raw.get(l.id) or {}).items():
            hay = _haystack(" ".join((l.beat_says.get(step, ""), l.questions.get(step, ""))))
            targets = [concepts[primary[l.id]]] if l.id in primary else []
            targets += [c for c in own if _says(hay, c.key) and c not in targets]
            for c in targets:
                c.answers.append(ans)
    for key, ans in _extra_answers(course_id, lesson_ids):
        if key in concepts:
            concepts[key].answers.append(ans)
    for c in concepts.values():
        c.answers.sort(key=lambda a: a.at)

    succ: dict[str, list[str]] = {}
    for a, b, _s in edges:
        succ.setdefault(a, []).append(b)

    def met(c: _Concept) -> bool:
        return any(l.reached >= c.taught_in[l.id] for l in les if l.id in c.taught_in) or bool(c.answers)

    met_keys = {c.key for c in concepts.values() if met(c)}
    for c in concepts.values():
        dependents = [concepts[k].name for k in succ.get(c.key, []) if k in met_keys]
        c.state, c.why = _state(c, c.key in met_keys, dependents)
    return list(concepts.values()), edges, les, docs


# ── chapters ─────────────────────────────────────────────────────────────────
def _groups(items: list[_Concept], les: list[_Lesson], docs: list[_Doc]) -> list[dict]:
    """A concept's chapter: the heading in force on the first page of the
    material that mentions it, or else the first lesson that teaches it."""
    groups: dict[tuple, dict] = {}
    doc_order = {d.asset_id: i for i, d in enumerate(docs)}
    lesson_order = {l.id: i for i, l in enumerate(les)}
    for c in items:
        where = None
        if c.pages:
            doc, page = c.pages[0]
            chapter = doc.chapters.get(page)
            if chapter is not None:
                where = ((0, doc_order[doc.asset_id], chapter[0], 0), chapter[0], chapter[1])
            elif len(docs) > 1:
                where = ((0, doc_order[doc.asset_id], 10_000, 0), None, doc.name.rsplit(".", 1)[0])
        if where is None:
            taught = [l for l, _ in c.lessons if l.id in c.taught_in] or [l for l, _ in c.lessons]
            if taught:
                where = ((1, lesson_order[taught[0].id], 0, 0), None, taught[0].title)
            elif c.pages:
                doc = c.pages[0][0]
                where = ((0, doc_order[doc.asset_id], 10_000, 0), None, doc.name.rsplit(".", 1)[0])
            else:
                where = ((2, 0, 0, 0), None, "Other")
        g = groups.setdefault(where[0], {"number": where[1], "label": where[2], "keys": []})
        g["keys"].append(c.key)
    out = []
    for i, sort_key in enumerate(sorted(groups)):
        g = groups[sort_key]
        out.append({"id": f"g{i}", "number": g["number"], "label": g["label"], "keys": g["keys"]})
        for c in items:
            if c.key in g["keys"]:
                c.group = i
    return out


# ── the map's layout ─────────────────────────────────────────────────────────
def _label_w(name: str) -> float:
    return len(name) * LABEL_CHAR_W + LABEL_PAD


def lay_out(keys: list[str], edges: list[tuple[str, str]], names: dict[str, str],
            group_of: dict[str, int]) -> tuple[dict[str, dict], dict]:
    """Prerequisites to the left of what needs them, a column per rank.

    Ranks are longest paths, as the diagram engine ranks its parts. A column
    keeps a chapter's concepts together, then puts each concept level with
    the ones it builds on (one barycentre pass); a rank with more concepts
    than fit is split over neighbouring columns."""
    rank = _ranks(keys, edges)
    preds: dict[str, list[str]] = {k: [] for k in keys}
    for a, b in edges:
        preds[b].append(a)
    order = {k: i for i, k in enumerate(keys)}
    row: dict[str, float] = {}
    slots: list[list[str]] = []
    for r in sorted(set(rank.values())):
        members = [k for k in keys if rank[k] == r]

        def pull(k: str) -> tuple:
            ys = [row[p] for p in preds[k] if p in row]
            return (group_of.get(k, 0), sum(ys) / len(ys) if ys else float("inf"), order[k])

        members.sort(key=pull)
        for i in range(0, len(members), COLUMN_ROWS):
            chunk = members[i:i + COLUMN_ROWS]
            for j, k in enumerate(chunk):
                row[k] = j
            slots.append(chunk)
    tallest = max((len(s) for s in slots), default=0)
    pos: dict[str, dict] = {}
    x = MARGIN_X
    for slot in slots:
        width = max([SLOT_MIN_W] + [_label_w(names[k]) for k in slot])
        top = MARGIN_TOP + (tallest - len(slot)) * ROW_H / 2
        for j, k in enumerate(slot):
            pos[k] = {"x": round(x + width / 2, 1), "y": round(top + j * ROW_H, 1), "rank": rank[k]}
        x += width + COL_GAP
    size = {"w": round(x - COL_GAP + MARGIN_X, 1) if slots else 0,
            "h": round(MARGIN_TOP + max(tallest - 1, 0) * ROW_H + MARGIN_BOTTOM, 1) if slots else 0}
    return pos, size


def _zone(keys: list[str], pos: dict[str, dict], names: dict[str, str]) -> dict:
    xs0 = [pos[k]["x"] - _label_w(names[k]) / 2 for k in keys]
    xs1 = [pos[k]["x"] + _label_w(names[k]) / 2 for k in keys]
    ys = [pos[k]["y"] for k in keys]
    x0, x1, y0, y1 = min(xs0), max(xs1), min(ys) - 30, max(ys) + 40
    return {"cx": round((x0 + x1) / 2, 1), "cy": round((y0 + y1) / 2, 1),
            "rx": round((x1 - x0) / 2 + 28, 1), "ry": round((y1 - y0) / 2 + 30, 1),
            "label_x": round(x0, 1), "label_y": round(y0 - 34, 1)}


# ── the course map ───────────────────────────────────────────────────────────
def _ranges(pages: list[int]) -> list[list[int]]:
    out: list[list[int]] = []
    for p in sorted(set(pages)):
        if out and p == out[-1][1] + 1:
            out[-1][1] = p
        else:
            out.append([p, p])
    return out


def _quote(c: _Concept) -> dict | None:
    if c.material_quote:
        return {**c.material_quote, "lesson_id": None, "step": None}
    for l, beat in c.lessons:
        say = l.beat_says.get(beat) or ""
        if say and _says(_haystack(say), c.key):
            return {"text": say, "asset_id": None, "name": l.title, "unit": None, "page": None,
                    "lesson_id": l.id, "step": beat}
    return None


def _view(c: _Concept) -> dict:
    by_doc: dict[str, tuple[_Doc, list[int]]] = {}
    for d, n in c.pages:
        by_doc.setdefault(d.asset_id, (d, []))[1].append(n)
    shown = c.answers[-EVIDENCE_SHOWN:]
    return {
        "key": c.key, "name": c.name, "state": c.state, "why": c.why, "group": c.group,
        "lessons": [{"id": l.id, "title": l.title, "step": c.taught_in.get(l.id, beat), "teaches": l.id in c.taught_in}
                    for l, beat in c.lessons],
        "sources": [{"asset_id": d.asset_id, "name": d.name, "unit": d.unit, "ranges": _ranges(pages)}
                    for d, pages in by_doc.values()],
        "quote": _quote(c),
        "answered": len(c.answers), "right": sum(1 for a in c.answers if a.correct),
        "evidence": [{"correct": a.correct, "fixed": a.fixed, "at": a.at, "question": a.question,
                      "lesson_id": a.lesson_id, "step": a.step, "source": a.source} for a in shown],
    }


def _weight(c: _Concept) -> tuple:
    return (-len(c.answers), -len(c.taught_in), -len(c.lessons), -len(c.pages), c.order)


def course_map(course_id: str | None, *, with_layout: bool = True) -> dict:
    items, edges, les, docs = _collect(course_id)
    items.sort(key=lambda c: c.order)
    groups = _groups(items, les, docs)
    shown = sorted(items, key=_weight)[:MAP_MAX] if with_layout else items
    shown_keys = {c.key for c in shown}
    on_map = [c for c in items if c.key in shown_keys]
    map_edges = [(a, b) for a, b, _s in edges if a in shown_keys and b in shown_keys]
    names = {c.key: c.name for c in on_map}
    pos, size = (lay_out([c.key for c in on_map], map_edges, names, {c.key: c.group or 0 for c in on_map})
                 if with_layout else ({}, {"w": 0, "h": 0}))
    needs: dict[str, list[str]] = {}
    leads: dict[str, list[str]] = {}
    for a, b, _s in edges:
        needs.setdefault(b, []).append(a)
        leads.setdefault(a, []).append(b)
    zoned = [g for g in groups if sum(1 for k in g["keys"] if k in pos) >= 2]
    draw_zones = with_layout and 2 <= len(zoned) <= ZONES_MAX
    return {
        "course_id": course_id,
        "concepts": [{**_view(c), "needs": needs.get(c.key, []), "leads_to": leads.get(c.key, []),
                      "pos": pos.get(c.key)} for c in items],
        "edges": [{"from": a, "to": b, "source": s} for a, b, s in edges],
        "groups": [{**g, "zone": _zone([k for k in g["keys"] if k in pos], pos, names)
                    if draw_zones and g in zoned else None} for g in groups],
        "size": size,
        "hidden": len(items) - len(on_map),
        "lessons": len(les),
        "documents": documents(course_id) if course_id and with_layout else [],
    }


# ── reading the material for concepts ────────────────────────────────────────
EXTRACT_PROMPT = """You read pages of a student's course material and list the concepts they teach, for a map of the course.

- A concept is a named idea a student has to learn: a structure, a method, a rule, a property or a term, like "AVL tree", "balance factor" or "rotation". Not a chapter title, a person, a number from an example, or a word like "introduction" or "exercise".
- name: the concept exactly as the pages write it, 1 to 5 words.
- page: the page number where it is explained.
- quote: one sentence from that page that says what it is, copied exactly, or "" if no sentence does.
- needs: pairs where a student must understand "needs" before "concept". Use only names from your list or from the concepts already found, and only pairs the pages make clear.
- At most {limit} concepts, the most important first."""

EXTRACT_SCHEMA = {
    "type": "object",
    "properties": {
        "concepts": {"type": "array", "items": {
            "type": "object",
            "properties": {"name": {"type": "string"}, "page": {"type": "integer"}, "quote": {"type": "string"}},
            "required": ["name", "page", "quote"]}},
        "needs": {"type": "array", "items": {
            "type": "object",
            "properties": {"concept": {"type": "string"}, "needs": {"type": "string"}},
            "required": ["concept", "needs"]}},
    },
    "required": ["concepts", "needs"],
}


def batches(pages: list[tuple[int, str]]) -> list[list[tuple[int, str]]]:
    """A document's pages in the runs one model call reads, always the same
    for the same document, so a stopped read resumes where it was."""
    out: list[list[tuple[int, str]]] = []
    cur: list[tuple[int, str]] = []
    size = 0
    for n, text in pages:
        text = text.strip()[:PAGE_CHARS]
        if not text:
            continue
        if cur and (size + len(text) > BATCH_CHARS or len(cur) >= BATCH_PAGES):
            out.append(cur)
            cur, size = [], 0
        cur.append((n, text))
        size += len(text)
    if cur:
        out.append(cur)
    return out


def messages(batch: list[tuple[int, str]], known: dict[str, str]) -> list[dict]:
    listed = list(known.values())[:KNOWN_LISTED]
    head = f"Concepts already found earlier in this document: {', '.join(listed)}.\n\n" if listed else ""
    body = "\n\n".join(f"[page {n}]\n{text}" for n, text in batch)
    return [{"role": "system", "content": EXTRACT_PROMPT.format(limit=CONCEPTS_PER_BATCH)},
            {"role": "user", "content": head + body}]


def _checked_quote(quote, key: str, norms: dict[int, str], prefer: int) -> tuple[str, int] | None:
    text = " ".join(str(quote or "").split()).strip("\"'“”")
    if not QUOTE_MIN_CHARS <= len(text) <= QUOTE_MAX_CHARS or not _says(_haystack(text), key):
        return None
    wanted = _norm(text)
    for n in [prefer] + [p for p in norms if p != prefer]:
        if wanted in norms[n]:
            return text, n
    return None


def check(data: dict, pages: dict[int, str], known: dict[str, str],
          limit: int = CONCEPTS_PER_BATCH) -> tuple[list[dict], list[tuple[str, str]], list[str]]:
    """What survives of the model's answer for one run of pages: concepts
    named on those pages (the page set to one that says it), quotes copied
    from them, and `needs` pairs between concepts that passed here or
    earlier. Returns (concepts, edges as (needed, needing), what was dropped
    and why)."""
    hays = {n: _haystack(t) for n, t in pages.items()}
    norms = {n: _norm(t) for n, t in pages.items()}
    accepted: dict[str, dict] = {}
    dropped: list[str] = []
    for item in data.get("concepts") or []:
        if len(accepted) >= limit:
            break
        if not isinstance(item, dict):
            continue
        name = _clean_name(item.get("name"))
        key = key_of(name)
        problem = _name_problem(name, key)
        if problem:
            dropped.append(f"{name!r}: {problem}")
            continue
        if key in accepted or key in known:
            continue
        on = [n for n in pages if _says(hays[n], key)]
        if not on:
            dropped.append(f"{name!r}: not on the pages it was shown")
            continue
        page = item.get("page") if item.get("page") in on else on[0]
        quote = _checked_quote(item.get("quote"), key, norms, page)
        if item.get("quote") and quote is None:
            dropped.append(f"quote for {name!r}: not copied from the page")
        accepted[key] = {"key": key, "name": _display(name), "page": page,
                         "quote": quote[0] if quote else None, "quote_page": quote[1] if quote else None}
    names = {**known, **{k: c["name"] for k, c in accepted.items()}}
    edges: list[tuple[str, str]] = []
    for e in data.get("needs") or []:
        if not isinstance(e, dict):
            continue
        a, b = key_of(_clean_name(e.get("needs"))), key_of(_clean_name(e.get("concept")))
        if a not in names or b not in names:
            dropped.append(f"needs {e.get('concept')!r} <- {e.get('needs')!r}: not a concept found")
            continue
        if a == b or (a, b) in edges:
            continue
        edges.append((a, b))
    return list(accepted.values()), edges, dropped


_run_lock = threading.Lock()      # one document at a time: the model is shared
_state_lock = threading.Lock()
_extracting: set[str] = set()


def _run_row(asset_id: str):
    return db.connect().execute("SELECT * FROM study_concept_runs WHERE asset_id = ?", (asset_id,)).fetchone()


def _save_run(asset_id: str, **fields) -> None:
    ts = service.now_ms()
    with db.tx() as c:
        if c.execute("SELECT 1 FROM study_concept_runs WHERE asset_id = ?", (asset_id,)).fetchone() is None:
            c.execute("INSERT INTO study_concept_runs (asset_id, state, created_at, updated_at) VALUES (?,?,?,?)",
                      (asset_id, fields.get("state", "running"), ts, ts))
        cols = ", ".join(f"{k} = ?" for k in fields)
        c.execute(f"UPDATE study_concept_runs SET {cols}, updated_at = ? WHERE asset_id = ?",
                  (*fields.values(), ts, asset_id))


def extract(asset_id: str, *, call=None, max_batches: int = RUN_BATCHES) -> str:
    """Read the next stretch of a document for concepts. Returns the run's
    state: done, paused (more to read), or failed (the model couldn't be
    reached; what was read is kept)."""
    call = call or oneshot.complete_json
    from ..settings import tunables
    timeout = float(tunables.get("drawing.call_timeout_s"))
    runs = batches(material.pages(asset_id))
    row = _run_row(asset_id)
    done = row["batches_done"] if row else 0
    skipped = row["batches_skipped"] if row else 0
    known = {r["key"]: r["name"] for r in db.connect().execute(
        "SELECT key, name FROM study_material_concepts WHERE asset_id = ? ORDER BY page, created_at",
        (asset_id,))}
    _save_run(asset_id, state="running", batches_total=len(runs), error=None)
    for i in range(done, min(len(runs), done + max_batches)):
        batch = runs[i]
        res = call(messages(batch, known), EXTRACT_SCHEMA, max_tokens=EXTRACT_TOKENS, timeout_s=timeout)
        if not res.ok and not res.raw:
            # No answer at all (no local model, Ollama down): stop, keep what was read.
            _save_run(asset_id, state="failed", error=res.error, model=res.model)
            return "failed"
        found, edges, dropped = check(res.data or {}, dict(batch), known) if res.ok else ([], [], [])
        if dropped:
            log.info("concepts %s pages %s-%s dropped: %s", asset_id, batch[0][0], batch[-1][0], dropped[:8])
        ts = service.now_ms()
        with db.tx() as c:
            c.executemany(
                "INSERT OR IGNORE INTO study_material_concepts (asset_id, key, name, page, quote, quote_page,"
                " created_at) VALUES (?,?,?,?,?,?,?)",
                [(asset_id, f["key"], f["name"], f["page"], f["quote"], f["quote_page"], ts) for f in found])
            c.executemany(
                "INSERT OR IGNORE INTO study_material_edges (asset_id, from_key, to_key, page, created_at)"
                " VALUES (?,?,?,?,?)", [(asset_id, a, b, batch[0][0], ts) for a, b in edges])
        known.update({f["key"]: f["name"] for f in found})
        skipped += 0 if res.ok else 1
        _save_run(asset_id, batches_done=i + 1, batches_skipped=skipped, pages_done=batch[-1][0],
                  model=res.model)
    finished = (_run_row(asset_id)["batches_done"] >= len(runs))
    _save_run(asset_id, state="done" if finished else "paused")
    return "done" if finished else "paused"


def start_extraction(asset_id: str, *, call=None, background: bool = True) -> bool:
    with _state_lock:
        if asset_id in _extracting:
            return False
        _extracting.add(asset_id)
    _save_run(asset_id, state="running")

    def run() -> None:
        try:
            with _run_lock:
                extract(asset_id, call=call)
        except Exception as exc:
            log.exception("couldn't read %s for concepts", asset_id)
            _save_run(asset_id, state="failed", error=f"Something went wrong ({exc}).")
        finally:
            with _state_lock:
                _extracting.discard(asset_id)

    if background:
        threading.Thread(target=run, name=f"primnox2-concepts-{asset_id}", daemon=True).start()
    else:
        run()
    return True


def documents(course_id: str) -> list[dict]:
    """Each document of the course and how far it has been read for concepts."""
    out = []
    counts = {r["asset_id"]: r["n"] for r in db.connect().execute(
        "SELECT asset_id, COUNT(*) AS n FROM study_material_concepts GROUP BY asset_id")}
    for s in material.list_sources(course_id):
        if s["state"] != "ready":
            out.append({"asset_id": s["asset_id"], "name": s["name"], "unit": s["unit"], "state": s["state"],
                        "pages": s["pages"], "pages_read": 0, "concepts": 0, "error": None})
            continue
        row = _run_row(s["asset_id"])
        with _state_lock:
            live = s["asset_id"] in _extracting
        if row is None:
            state = "running" if live else "not_started"
        elif row["state"] == "running" and not live:
            state = "paused"  # Primnox closed mid-read
        else:
            state = row["state"]
        out.append({"asset_id": s["asset_id"], "name": s["name"], "unit": s["unit"], "state": state,
                    "pages": s["pages"], "pages_read": row["pages_done"] if row else 0,
                    "concepts": counts.get(s["asset_id"], 0), "error": row["error"] if row else None})
    return out


def find_concepts(course_id: str, *, more: bool = False, call=None) -> int:
    """Start reading the course's documents for concepts: those never read,
    and with `more`, those paused or stopped by a failure. Returns how many
    started."""
    wanted = {"not_started"} | ({"paused", "failed"} if more else set())
    started = 0
    for d in documents(course_id):
        if d["state"] in wanted and start_extraction(d["asset_id"], call=call):
            started += 1
    return started

