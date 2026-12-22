"""Keeping in mind, for a lesson: what the tutor is working from right now.

The items are read from the lesson when they are asked for: the topic the
learner typed, the step on screen, the questions they have asked, the
predictions still open, the facts the engine gives for what is drawn, and the
level. Each item says where it came from. No model is asked: code sets every
item, so the list cannot invent a fact.

What the learner changes is kept on the side, in `study_state_items`: a
removal, or the wording they put in place of an item. A removed item stays
out of the list until it is restored, and an edited one shows their wording
with the same origin. Nothing is deleted, so the learner can always put it back.
"""
from __future__ import annotations

import re
import time

from ..ids import new_id
from ..storage import db
from . import ask as asking
from . import lessons

MAX_FACTS = 12
MAX_TEXT_CHARS = 300
KINDS = ("goal", "focus", "question", "fact", "level")


class StateError(ValueError):
    pass


def _item(key: str, kind: str, text: str, origin: str, status: str = "open") -> dict:
    return {"key": key, "kind": kind, "text": text, "origin": origin, "status": status}


def _overrides(lesson_id: str) -> dict[str, dict]:
    rows = db.connect().execute(
        "SELECT item_key, status, text FROM study_state_items"
        " WHERE lesson_id = ? AND deleted_at IS NULL", (lesson_id,)).fetchall()
    return {r["item_key"]: {"status": r["status"], "text": r["text"]} for r in rows}


def _derived(detail: dict) -> list[dict]:
    """Every item the lesson supports right now, before the learner's changes."""
    lesson = detail.get("lesson") or {}
    beats = sorted(lesson.get("beats") or [], key=lambda b: b["index"])
    if not beats:
        return []
    step = min(detail.get("current_step") or 0, beats[-1]["index"])
    beat = next(b for b in beats if b["index"] == step)
    total = len(beats)
    engine = (lesson.get("engine") or {}).get("name")
    origin_engine = f"engine:{engine}" if engine else "lesson"

    items = [
        _item("goal", "goal", detail.get("topic") or detail.get("title") or "", "user"),
        _item("focus", "focus", f"Step {step + 1} of {total}: {beat['beat'].get('say', '')}", "lesson"),
        _item("level", "level", f"{(detail.get('depth') or 'beginner').capitalize()} level", "user"),
    ]

    answered = {a["step"] for a in detail.get("attempts") or []}
    for b in beats:
        predict = b["beat"].get("predict")
        if predict and b["index"] <= step and b["index"] not in answered:
            items.append(_item(f"predict:{b['index']}", "question", predict["question"],
                               f"lesson:step {b['index'] + 1}"))

    for branch in detail.get("branches") or []:
        items.append(_item(f"question:{branch['id']}", "question", branch["question"], "user",
                           status="answered" if branch.get("answer") else "open"))

    if engine and beat is not None:
        board = asking.board_at(lesson, step)
        for object_id, fact in list(board.facts.items())[:MAX_FACTS]:
            items.append(_item(f"fact:{object_id}", "fact", fact, origin_engine))
    return items


def items(lesson_id: str) -> dict | None:
    """The lesson's items as the screen shows them. None when there is no such lesson."""
    detail = lessons.get(lesson_id)
    if detail is None:
        return None
    changes = _overrides(lesson_id)
    shown: list[dict] = []
    removed: list[dict] = []
    for item in _derived(detail):
        change = changes.get(item["key"])
        if change and change["status"] == "removed":
            removed.append({**item, "status": "removed"})
            continue
        if change and change["status"] == "edited":
            item = {**item, "text": change["text"], "status": "edited", "replaces": item["text"]}
        shown.append(item)
    return {"items": shown, "removed": removed, "step": detail.get("current_step") or 0}


# A fact is named by its drawn object, and those ids carry colons, and names a
# person can read ("v:a", "p:mid", "s:Web server"): letters and digits alone
# refused to remove most of what is on a graph, a queue or a sequence.
_KEY = re.compile(r"(goal|focus|level|(question|predict):[A-Za-z0-9_\-]{1,100}|fact:[^\x00-\x1f\x7f]{1,150})")


def _now() -> int:
    return int(time.time() * 1000)


def _check_key(key: str) -> None:
    if not isinstance(key, str) or not _KEY.fullmatch(key):
        raise StateError("That item isn't one Primnox keeps in mind.")


def _save(lesson_id: str, key: str, status: str, text: str | None) -> None:
    ts = _now()
    with db.tx() as c:
        row = c.execute("SELECT id FROM study_state_items WHERE lesson_id = ? AND item_key = ?"
                        " AND deleted_at IS NULL", (lesson_id, key)).fetchone()
        if row is None:
            if status == "restored":
                return
            c.execute("INSERT INTO study_state_items (id, lesson_id, item_key, status, text,"
                      " created_at, updated_at) VALUES (?,?,?,?,?,?,?)",
                      (new_id("ss"), lesson_id, key, status, text, ts, ts))
        elif status == "restored":
            c.execute("UPDATE study_state_items SET deleted_at = ?, updated_at = ? WHERE id = ?",
                      (ts, ts, row["id"]))
        else:
            c.execute("UPDATE study_state_items SET status = ?, text = ?, updated_at = ? WHERE id = ?",
                      (status, text, ts, row["id"]))


def remove(lesson_id: str, key: str) -> dict | None:
    _check_key(key)
    if lessons.get(lesson_id) is None:
        return None
    _save(lesson_id, key, "removed", None)
    return items(lesson_id)


def edit(lesson_id: str, key: str, text: str) -> dict | None:
    _check_key(key)
    text = " ".join((text or "").split())
    if not text:
        raise StateError("Write what Primnox should keep in mind instead.")
    if len(text) > MAX_TEXT_CHARS:
        raise StateError(f"Keep it under {MAX_TEXT_CHARS} characters.")
    if lessons.get(lesson_id) is None:
        return None
    _save(lesson_id, key, "edited", text)
    return items(lesson_id)


def restore(lesson_id: str, key: str) -> dict | None:
    """Put back an item the learner removed or edited, as Primnox first read it."""
    _check_key(key)
    if lessons.get(lesson_id) is None:
        return None
    _save(lesson_id, key, "restored", None)
    return items(lesson_id)
