"""Courses: a name and code (MA 204, Discrete maths), a subject and an exam
date, with the lessons that belong to them.

A lesson belongs to at most one course, through `study_course_lessons`
rather than a column on the lesson, so courses arrived as new tables only and
an existing database needed no migration. The subject is what a lesson
started inside the course tells the model: "an example a maths student would
meet" gives different examples from the same topic in a CS course.
"""
from __future__ import annotations

from ..ids import new_id
from ..storage import db
from . import service

SUBJECTS: dict[str, str] = {
    "computer_science": "Computer science",
    "maths": "Maths",
    "physics": "Physics",
    "chemistry": "Chemistry",
    "biology": "Biology",
    "economics": "Economics",
    "history": "History",
    "languages": "Languages",
    "other": "Other",
}
NAME_MAX = 80
CODE_MAX = 16
# 2200-01-01 UTC in ms. Past SQLite's 64-bit integers a date was an HTTP 500.
EXAM_AT_MAX = 7_258_118_400_000


class CourseError(ValueError):
    pass


def _now() -> int:
    return service.now_ms()


def _view(row) -> dict:
    documents = db.connect().execute(
        "SELECT COUNT(*) FROM study_course_sources WHERE course_id = ?", (row["id"],)).fetchone()[0]
    return {"id": row["id"], "name": row["name"], "code": row["code"], "subject": row["subject"],
            "subject_label": SUBJECTS.get(row["subject"], SUBJECTS["other"]), "exam_at": row["exam_at"],
            "documents": documents, "created_at": row["created_at"], "updated_at": row["updated_at"]}


def _row(course_id: str):
    return db.connect().execute(
        "SELECT * FROM study_courses WHERE id = ? AND deleted_at IS NULL", (course_id,)).fetchone()


def _clean(name, code, subject, exam_at) -> tuple[str, str, str, int | None]:
    name = " ".join(str(name or "").split())
    code = " ".join(str(code or "").split())
    if not name:
        raise CourseError("Give the course a name, like “Discrete maths”.")
    if len(name) > NAME_MAX:
        raise CourseError(f"Keep the course name under {NAME_MAX} characters.")
    if len(code) > CODE_MAX:
        raise CourseError(f"Keep the course code under {CODE_MAX} characters, like “MA 204”.")
    if subject not in SUBJECTS:
        raise CourseError(f"Subject must be one of: {', '.join(SUBJECTS)}.")
    if exam_at is not None and (isinstance(exam_at, bool) or not isinstance(exam_at, int)
                                or not 0 <= exam_at <= EXAM_AT_MAX):
        raise CourseError("The exam date must be a time in milliseconds, or empty.")
    return name, code, subject, exam_at


def create(name: str, *, code: str = "", subject: str = "other", exam_at: int | None = None) -> dict:
    name, code, subject, exam_at = _clean(name, code, subject, exam_at)
    cid, ts = new_id("crs"), _now()
    with db.tx() as c:
        c.execute("INSERT INTO study_courses (id, name, code, subject, exam_at, created_at, updated_at)"
                  " VALUES (?,?,?,?,?,?,?)", (cid, name, code, subject, exam_at, ts, ts))
    return _view(_row(cid))


def update(course_id: str, *, name: str, code: str = "", subject: str = "other",
           exam_at: int | None = None) -> dict | None:
    if _row(course_id) is None:
        return None
    name, code, subject, exam_at = _clean(name, code, subject, exam_at)
    with db.tx() as c:
        c.execute("UPDATE study_courses SET name = ?, code = ?, subject = ?, exam_at = ?, updated_at = ?"
                  " WHERE id = ?", (name, code, subject, exam_at, _now(), course_id))
    return _view(_row(course_id))


def list_courses() -> list[dict]:
    rows = db.connect().execute(
        "SELECT * FROM study_courses WHERE deleted_at IS NULL ORDER BY updated_at DESC").fetchall()
    return [_view(r) for r in rows]


def get(course_id: str) -> dict | None:
    row = _row(course_id)
    return _view(row) if row else None


def delete(course_id: str) -> bool:
    """The course goes; its lessons stay, outside any course, and its
    material stays in the Library."""
    if _row(course_id) is None:
        return False
    ts = _now()
    unopened = ("SELECT cl.lesson_id FROM study_course_lessons cl JOIN study_lessons_ahead a"
                " ON a.lesson_id = cl.lesson_id WHERE cl.course_id = ?")
    with db.tx() as c:
        # But for what was written ahead for it, which nobody has seen.
        c.execute(f"UPDATE study_lessons SET deleted_at = ?, updated_at = ? WHERE id IN ({unopened})", (ts, ts, course_id))
        c.execute(f"DELETE FROM study_lessons_ahead WHERE lesson_id IN ({unopened})", (course_id,))
        c.execute("UPDATE study_courses SET deleted_at = ?, updated_at = ? WHERE id = ?", (ts, ts, course_id))
        c.execute("DELETE FROM study_course_lessons WHERE course_id = ?", (course_id,))
        c.execute("DELETE FROM study_course_sources WHERE course_id = ?", (course_id,))
        c.execute("DELETE FROM study_course_topics WHERE course_id = ?", (course_id,))
        c.execute("DELETE FROM study_exams WHERE course_id = ?", (course_id,))
    return True


def assign(lesson_id: str, course_id: str | None) -> None:
    """Put a lesson in a course, move it to another, or (None) out of any."""
    if course_id is not None and _row(course_id) is None:
        raise CourseError("That course doesn't exist any more.")
    with db.tx() as c:
        c.execute("DELETE FROM study_course_lessons WHERE lesson_id = ?", (lesson_id,))
        if course_id is not None:
            c.execute("INSERT INTO study_course_lessons (lesson_id, course_id, created_at) VALUES (?,?,?)",
                      (lesson_id, course_id, _now()))


def course_ids() -> dict[str, str]:
    """lesson id -> course id, for the lessons in a course that still exists."""
    return {r["lesson_id"]: r["course_id"] for r in db.connect().execute(
        "SELECT l.lesson_id, l.course_id FROM study_course_lessons l"
        " JOIN study_courses c ON c.id = l.course_id WHERE c.deleted_at IS NULL")}


def brief(course_id: str | None) -> str | None:
    """What a lesson planned inside this course should keep in mind."""
    course = get(course_id) if course_id else None
    if course is None:
        return None
    title = " ".join(x for x in (course["code"], course["name"]) if x)
    return (f"This lesson is part of the course {title}, a {course['subject_label'].lower()} course. "
            f"Choose examples and words a student of that course would meet.")
