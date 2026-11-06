"""You: what the learner has shown they know, and how they study, from what
Primnox has recorded. Nothing here is a model's estimate: mastery is the
concept states the Atlas computes from graded answers, habits come from
timestamps, and the memories are the user's own, shown read-only.

Times go out as stored (UTC milliseconds). Which hour of the day and which
day an answer belongs to is the learner's local time, so the screen works
that out.
"""
from __future__ import annotations

import re

from ..memory import service as memory
from ..storage import db
from . import concepts, courses

# Words that make a memory about studying. Not "test", "class" or "module":
# in a developer's memories those are about code.
_STUDY_WORDS = frozenset(
    "study studies studying studied learn learning learned learnt lesson lessons course courses exam exams "
    "midterm midterms revise revising revision homework assignment assignments lecture lectures quiz "
    "quizzes syllabus semester tutor tutoring textbook flashcard flashcards university college school "
    "analogy analogies explanation explanations coursework degree".split())
MEMORIES_SHOWN = 20
MEMORIES_SCANNED = 2000
# A concept name alone marks a memory as about studying only if it is
# specific: two words, or one long one ("recursion", not "graphs").
_SPECIFIC_CHARS = 8

_WORD = re.compile(r"[a-z0-9]+")


def _mastery(course_id: str | None, name: str, code: str, m: dict) -> dict:
    by_key = {c["key"]: c for c in m["concepts"]}
    chapters = [{"label": g["label"], "number": g["number"],
                 "concepts": [{"key": k, "name": by_key[k]["name"], "state": by_key[k]["state"]}
                              for k in g["keys"]]}
                for g in m["groups"]]
    return {"id": course_id, "name": name, "code": code, "chapters": chapters,
            "mastered": sum(1 for c in m["concepts"] if c["state"] == concepts.MASTERED),
            "total": len(m["concepts"]), "lessons": m["lessons"]}


def _answers() -> list[dict]:
    """Every graded answer: predictions (first or a retry), then results
    other study tables keep."""
    seen: set[tuple[str, int]] = set()
    out = []
    for r in db.connect().execute(
            "SELECT a.lesson_id, a.step, a.correct, a.created_at FROM study_attempts a"
            " JOIN study_lessons l ON l.id = a.lesson_id"
            " WHERE a.deleted_at IS NULL AND l.deleted_at IS NULL ORDER BY a.created_at"):
        at = (r["lesson_id"], r["step"])
        out.append({"at": r["created_at"], "correct": bool(r["correct"]), "first": at not in seen})
        seen.add(at)
    for table, cols in concepts._extra_tables():
        where = " WHERE deleted_at IS NULL" if "deleted_at" in cols else ""
        for r in db.connect().execute(f'SELECT correct, created_at FROM "{table}"{where}'):
            out.append({"at": int(r["created_at"]), "correct": bool(r["correct"]), "first": True})
    return sorted(out, key=lambda a: a["at"])


def _activity() -> list[int]:
    """When the learner did something in Study: started a lesson, answered,
    asked about a drawing, or put a note on the canvas."""
    conn = db.connect()
    times = [r[0] for r in conn.execute("SELECT created_at FROM study_lessons WHERE deleted_at IS NULL")]
    for table in ("study_attempts", "study_branches", "study_canvas_objects"):
        times += [r[0] for r in conn.execute(
            f"SELECT t.created_at FROM {table} t JOIN study_lessons l ON l.id = t.lesson_id"
            f" WHERE t.deleted_at IS NULL AND l.deleted_at IS NULL")]
    for table, cols in concepts._extra_tables():
        where = " WHERE deleted_at IS NULL" if "deleted_at" in cols else ""
        times += [int(r[0]) for r in conn.execute(f'SELECT created_at FROM "{table}"{where}')]
    return sorted(times)


def _about_study(text: str, names: list[str]) -> str | None:
    """Why a memory is about studying (the word or name it shares), or None."""
    words = _WORD.findall(text.lower())
    hit = next((w for w in words if w in _STUDY_WORDS), None)
    if hit:
        return hit
    padded = f" {' '.join(words)} "
    for name in names:
        key = " ".join(_WORD.findall(name.lower()))
        if key and f" {key} " in padded:
            return name
    return None


def memories(names: list[str]) -> list[dict]:
    rows = memory.live(limit=MEMORIES_SCANNED)
    by_id = {r["id"]: r for r in rows}
    out = []
    for r in rows:
        because = _about_study(r["text"], names)
        if because is None:
            continue
        successor = by_id.get(r.get("superseded_by") or "")
        out.append({"id": r["id"], "text": r["text"], "provenance": r["provenance"],
                    "category": r["category"], "created_at": r["created_at"], "because": because,
                    "replaced_by": ({"text": successor["text"], "at": successor["created_at"]}
                                    if successor else None)})
        if len(out) >= MEMORIES_SHOWN:
            break
    return out


def you() -> dict:
    out = []
    names: list[str] = []
    for c in courses.list_courses():
        m = concepts.course_map(c["id"], with_layout=False)
        out.append(_mastery(c["id"], c["name"], c["code"], m))
        names += [x for x in (c["name"], c["code"]) if x]
        names += [x["name"] for x in m["concepts"]]
    loose = concepts.course_map(None, with_layout=False)
    if loose["concepts"]:
        out.append(_mastery(None, "Not in a course", "", loose))
        names += [x["name"] for x in loose["concepts"]]
    specific = [n for n in dict.fromkeys(names) if len(n.split()) > 1 or len(n) >= _SPECIFIC_CHARS]
    return {"courses": out, "answers": _answers(), "activity": _activity(), "memories": memories(specific)}
