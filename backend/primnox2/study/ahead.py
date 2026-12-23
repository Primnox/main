"""The course's next lesson, written while this one is studied.

A lesson takes a model on somebody's own computer minutes to write, and the
wait came at the worst moment: just when they had finished one and wanted the
next. So once they are half way through a lesson of a course, the one that
comes after it is started, out of sight, and is there when they get to it.

Only on a model on this computer, where it costs nothing but electricity: a
paid model is never asked for something nobody has opened. And only while
nothing else wants the model: each call gives way, in the middle of a sentence
if need be (`oneshot.complete_json_spare`).

Until it is opened the lesson is nobody's: it isn't in "Your lessons", isn't
carried on with, and counts for nothing but a word on the course map. The mark
for that is a row in `study_lessons_ahead`, which opening it takes away.
"""
from __future__ import annotations

import logging
import threading
from functools import partial

from ..models import oneshot
from ..storage import db
from . import course_map, lessons, outline, service

log = logging.getLogger(__name__)

DEPTH = "beginner"                      # what a topic is started at from the map
RETRY_MS = 60 * 60 * 1000               # a topic the model made nothing of isn't tried at every step
_one = threading.Lock()                 # one lesson ahead at a time
_failed: dict[tuple[str, str], int] = {}


def is_unopened(lesson_id: str) -> bool:
    return db.connect().execute("SELECT 1 FROM study_lessons_ahead WHERE lesson_id = ?", (lesson_id,)).fetchone() is not None


def opened(lesson_id: str) -> None:
    """Somebody is looking at it, so it is a lesson like any other, and what is
    still missing of it is wanted now."""
    if is_unopened(lesson_id):
        with db.tx() as c:
            c.execute("DELETE FROM study_lessons_ahead WHERE lesson_id = ?", (lesson_id,))


def waiting(course_id: str, topic: str, depth: str) -> str | None:
    """The lesson already written, or being written, for what is asked for."""
    for r in db.connect().execute(
            "SELECT l.id, l.topic, l.status FROM study_lessons_ahead a JOIN study_lessons l ON l.id = a.lesson_id"
            " JOIN study_course_lessons cl ON cl.lesson_id = l.id"
            " WHERE l.deleted_at IS NULL AND cl.course_id = ? AND l.depth = ?", (course_id, depth)):
        if r["status"] not in ("failed", "fallback") and outline.key(r["topic"]) == outline.key(topic):
            return r["id"]
    return None


def after(lesson_id: str) -> None:
    """Called as somebody goes through a lesson; returns at once."""
    if _worth_it(lesson_id) and not _one.locked():
        threading.Thread(target=prepare, args=(lesson_id,), name="primnox2-lesson-ahead", daemon=True).start()


def _worth_it(lesson_id: str) -> bool:
    from ..settings import tunables
    if not int(tunables.get("drawing.ahead")) or not oneshot.active_is_local():
        return False
    seen = lessons.get(lesson_id)
    # Half way: long enough before the end to be written, and late enough that
    # a lesson only looked into starts nothing.
    return bool(seen and seen["course_id"] and seen["lesson"] and seen["status"] in ("ready", "fallback")
                and (seen["current_step"] + 1) * 2 >= seen["beats"])


def prepare(lesson_id: str, *, call=None) -> str | None:
    """Write the lesson that comes after this one. Its id, or None where there
    is nothing to write or nothing came of it."""
    if not _one.acquire(blocking=False):
        return None
    try:
        seen = lessons.get(lesson_id)
        topic = _next(seen["course_id"], lesson_id) if seen and seen["course_id"] else None
        if topic is None or lessons.is_writing():
            return None
        made = lessons.create(topic["ask"], depth=DEPTH, course_id=seen["course_id"], ahead=True,
                              background=False, call=call)
        if made and made["status"] in ("failed", "fallback") and is_unopened(made["id"]):
            # Nobody asked for it, so nobody is told: the topic is as it was.
            lessons.delete(made["id"])
            _failed[seen["course_id"], topic["key"]] = service.now_ms()
            return None
        return made and made["id"]
    except Exception:
        log.exception("couldn't write the lesson after %s", lesson_id)
        return None
    finally:
        _one.release()


def _next(course_id: str, lesson_id: str) -> dict | None:
    """The topic the end of this lesson will offer, if there is no lesson on it."""
    seen = course_map.view(course_id)
    others = [t for t in (seen or {"topics": []})["topics"] if t["lesson_id"] != lesson_id]
    topic = next((t for t in others if t["key"] == seen["next"]), None) or next(
        (t for t in others if not t["extra"] and t["state"] not in ("done", "known", "skipped")), None)
    if topic is None or topic["state"] != "new" or topic["ahead"]:
        return None
    if service.now_ms() - _failed.get((course_id, topic["key"]), 0) < RETRY_MS:
        return None
    return topic


def caller(lesson_id: str):
    """The model call this lesson is written with."""
    return partial(oneshot.complete_json_spare,
                   wanted=lambda: not is_unopened(lesson_id),
                   gone=lambda: lessons._row(lesson_id) is None)
