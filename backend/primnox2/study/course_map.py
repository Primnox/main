"""A course laid out from its material: what there is to learn, in order, how
far the student is, and what comes next.

Nothing here is typed in by hand. Each document's topics come from
study/outline.py; a topic met in two documents is one topic with two places to
read about it; the lessons already taken in the course say which are done. It
is worked out each time it is shown, so a new document, a finished lesson or a
moved exam date needs nothing kept in step. The only thing saved is what the
student said: "I know this", or "Not in my course".

Lecture notes say what a course covers and a textbook has far more than that.
So where a course has both, the notes make the map, and what only the book has
is listed after it, out of the count.
"""
from __future__ import annotations

import re
from datetime import date, datetime

from ..storage import db
from . import courses, material, outline, service

MARKS = ("known", "skipped")
# From this many pages a document is a book, not notes for one course.
BOOK_PAGES = 120
_DIGITS = re.compile(r"(\d+)")


class MapError(ValueError):
    pass


def _in_order(name: str) -> list:
    """Lecture 2 before Lecture 10."""
    return [int(x) if x.isdigit() else x for x in _DIGITS.split(name.lower())]


def _words(key: str) -> frozenset[str]:
    return frozenset(key.split())


def _same(a: str, b: str) -> bool:
    """Whether two topics are one: "AVL trees" in the notes, "AVL trees and
    their rotations" in the book. One shared word is not enough."""
    x, y = sorted((_words(a), _words(b)), key=len)
    return a == b or (len(x) >= 2 and x <= y and len(y) - len(x) <= 2)


def topics(course_id: str) -> list[dict]:
    """The course's topics in the order to learn them, before anything about
    the student."""
    docs = [d for d in material._linked(course_id) if d["kind"] in material.UNITS]
    outlines = outline.stored([d["id"] for d in docs])
    counts = material._page_counts([d["id"] for d in docs])
    books = {d["id"] for d in docs if counts.get(d["id"], (0, 0))[0] >= BOOK_PAGES}
    has_notes = any(outlines.get(d["id"], {}).get("topics") for d in docs if d["id"] not in books)
    docs.sort(key=lambda d: (d["id"] in books, "syllabus" not in d["original_name"].lower(),
                             _in_order(d["original_name"])))
    out: list[dict] = []
    by_key: dict[str, dict] = {}
    for d in docs:
        named = _name(d["original_name"])
        for t in outlines.get(d["id"], {}).get("topics", []):
            k = outline.key(t.title)
            place = {"asset_id": d["id"], "name": d["original_name"], "unit": material.UNITS[d["kind"]],
                     "first": t.first, "last": t.last}
            there = by_key.get(k) or next((x for x in out if x["places"][0]["asset_id"] != d["id"]
                                           and _same(x["key"], k)), None)
            if there:
                if all(p["asset_id"] != d["id"] for p in there["places"]):
                    there["places"].append(place)
                continue
            by_key[k] = topic = {"key": k, "title": t.title, "group": t.group or named, "places": [place],
                                 "extra": has_notes and d["id"] in books}
            out.append(topic)
    return out


def _name(file_name: str) -> str:
    """A document's name as a heading: "lecture_07-trees.pdf", "Lecture 07 trees"."""
    stem = file_name.rsplit(".", 1)[0] if "." in file_name else file_name
    stem = " ".join(re.sub(r"[_\-]+", " ", stem).split()) or file_name
    return stem[:1].upper() + stem[1:]


def lesson_topic(topic: dict) -> str:
    """What a lesson on it is asked for: a section called "Searching" says
    which chapter it is in."""
    title, group = topic["title"], topic["group"]
    if outline._VAGUE.match(group) or _words(outline.key(group)) & _words(topic["key"]) or ":" in title:
        return title
    return f"{title} ({group})" if len(topic["key"].split()) <= 2 else title


def places(course_id: str | None, topic: str) -> dict[str, tuple[int, int]]:
    """Where the course's material covers what a lesson was asked for."""
    if course_id is None:
        return {}
    k = outline.key(topic)
    found = next((t for t in topics(course_id) if k in (t["key"], outline.key(lesson_topic(t)))), None)
    return {p["asset_id"]: (p["first"], p["last"]) for p in found["places"]} if found else {}


# ── where the student is ─────────────────────────────────────────────────────
def _state(lesson: dict | None) -> str:
    if lesson is None:
        return "new"
    if lesson["status"] == "generating":
        return "writing"
    if lesson["status"] == "failed" or not lesson["beats"]:
        return "failed"
    ended = lesson["current_step"] >= lesson["beats"] - 1 and not lesson["waiting_at_prediction"]
    return "done" if ended else "started"


def summaries(rows: list[dict]) -> dict[str, dict]:
    """How far each course with a map is and what comes next in it, for the
    home. `rows` are the lessons, already read for that same screen."""
    out = {}
    for course in courses.list_courses():
        if course["documents"] and (seen := view(course["id"], rows=rows))["topics"]:
            coming = next((t for t in seen["topics"] if t["key"] == seen["next"]), None)
            out[course["id"]] = {"total": seen["total"], "done": seen["done"], "pace": seen["pace"], "next": coming}
    return out


def view(course_id: str, *, today: date | None = None, rows: list[dict] | None = None) -> dict | None:
    course = courses.get(course_id)
    if course is None:
        return None
    from . import lessons
    mine = [r for r in (lessons.list_lessons(unopened=True) if rows is None else rows) if r["course_id"] == course_id]
    taken: dict[str, dict] = {}
    # Oldest first, so a finished lesson isn't hidden by a newer failed one,
    # and of two that worked the newer counts. One nobody has opened never
    # stands in front of one they have.
    for row in sorted(reversed(mine), key=lambda r: not r["unopened"]):
        for k in {outline.key(row["topic"]), outline.key(row["title"])}:
            if k not in taken or _state(row) != "failed":
                taken[k] = row
    marks = {r["topic_key"]: r["mark"] for r in db.connect().execute(
        "SELECT topic_key, mark FROM study_course_topics WHERE course_id = ?", (course_id,))}
    from . import exam
    wrong, examined = exam.missed(course_id)
    out, on_map = [], set()
    for t in topics(course_id):
        ask = lesson_topic(t)
        lesson = taken.get(outline.key(ask)) or taken.get(t["key"])
        # One written ahead changes nothing about the student but how soon they can start.
        ahead = _state(lesson) if lesson and lesson["unopened"] else None
        if ahead == "failed":
            lesson = ahead = None
        state = "new" if ahead else _state(lesson)
        mark = marks.get(t["key"])
        if lesson:
            on_map.add(lesson["id"])
        out.append({**t, "ask": ask, "state": mark if mark and state in ("new", "failed") else state,
                    "lesson_id": lesson["id"] if lesson else None,
                    "ahead": ahead and ("writing" if ahead == "writing" else "ready"),
                    "missed": len(lesson["missed_steps"]) if lesson else 0,
                    # Until its lesson has been gone through again.
                    "exam_missed": t["key"] in wrong and not (
                        state == "done" and lesson["updated_at"] > examined)})
    counted = [t for t in out if not t["extra"] and t["state"] != "skipped"]
    left = [t for t in counted if t["state"] not in ("done", "known")]
    after = [t for t in out if t["extra"] and t["state"] not in ("done", "known", "skipped")]
    reading = _keep_reading(course_id)
    upcoming = [t for t in left if t["state"] == "started"] or left or after
    return {"topics": out, "next": upcoming[0]["key"] if upcoming else None,
            "total": len(counted), "done": len(counted) - len(left),
            "other_lessons": [r["id"] for r in mine if r["id"] not in on_map and not r["unopened"]],
            "reading": reading, "asks_model": _asks_model(course_id), "pace": _pace(course["exam_at"], len(left), today)}


def _keep_reading(course_id: str) -> int:
    """How many documents are still being gone through; starts any that aren't,
    such as those added before there was a map."""
    sources = material.list_sources(course_id)
    ready = [s["asset_id"] for s in sources if s["state"] == "ready"]
    have = outline.stored(ready)
    for asset_id in ready:
        if outline.is_wanted(asset_id, have.get(asset_id)):
            outline.start(asset_id)
    waiting = sum(s["state"] in ("waiting", "reading") for s in sources)
    return waiting + sum(outline.is_busy(a) for a in ready)


def _asks_model(course_id: str) -> bool:
    """Whether a document here has no headings to go by and no model has
    answered about it yet, which is something to switch on."""
    have = outline.stored([d["id"] for d in material._linked(course_id)])
    return any(o["how"] == "waiting" for o in have.values())


def _pace(exam_at: int | None, left: int, today: date | None = None) -> dict | None:
    """What it takes to be through the map by the exam, with the last days
    kept for reviewing."""
    if exam_at is None or not left:
        return None
    days = (datetime.fromtimestamp(exam_at / 1000).date() - (today or date.today())).days
    if days < 0:
        return None
    learning = days - min(3, days // 4)
    return {"days": days, "left": left, "a_day": round(left / max(1, learning), 2)}


def mark(course_id: str, keys: list[str], what: str | None) -> dict | None:
    if courses.get(course_id) is None:
        return None
    if what is not None and what not in MARKS:
        raise MapError("A topic can be marked as known or as not in the course.")
    known = {t["key"] for t in topics(course_id)}
    ts = service.now_ms()
    with db.tx() as c:
        for k in dict.fromkeys(keys):
            if what is None:
                c.execute("DELETE FROM study_course_topics WHERE course_id = ? AND topic_key = ?", (course_id, k))
            elif k in known:
                c.execute("INSERT INTO study_course_topics (course_id, topic_key, mark, created_at, updated_at)"
                          " VALUES (?,?,?,?,?) ON CONFLICT (course_id, topic_key) DO UPDATE SET"
                          " mark = excluded.mark, updated_at = excluded.updated_at", (course_id, k, what, ts, ts))
    return view(course_id)
