"""Keeping in mind, for a lesson: what the tutor is working from right now.

The items are read from the lesson when they are asked for: the topic the
learner typed, the step on screen, the latest questions they have asked, this
step's prediction while it is open, the facts the engine gives for what is
drawn, and the level. Each item says where it came from. No model is asked:
code sets every item, so the list cannot invent a fact.

`kept` hands the same list to the tutor (ask.Kept), so what the card says and
what an answer is built from are one thing.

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
MAX_QUESTIONS = 6          # the latest; the tutor's brief has room for a few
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


def _step_of(detail: dict, step: int | None = None) -> int | None:
    """The step the items are about: the one asked from, else the one saved."""
    beats = (detail.get("lesson") or {}).get("beats") or []
    if not beats:
        return None
    return min(detail.get("current_step") or 0 if step is None else step, max(b["index"] for b in beats))


def _questions(detail: dict) -> list[dict]:
    # One outside the lesson is filed on its own card and not worked from.
    return [b for b in detail.get("branches") or [] if b["on_topic"]][-MAX_QUESTIONS:]


def _derived(detail: dict, step: int | None = None) -> list[dict]:
    """Every item the lesson supports right now, before the learner's changes."""
    lesson = detail.get("lesson") or {}
    beats = sorted(lesson.get("beats") or [], key=lambda b: b["index"])
    step = _step_of(detail, step)
    if step is None:
        return []
    beat = next(b for b in beats if b["index"] == step)
    total = len(beats)
    engine = (lesson.get("engine") or {}).get("name")
    origin_engine = f"engine:{engine}" if engine else "lesson"

    items = [
        _item("goal", "goal", detail.get("topic") or detail.get("title") or "", "user"),
        _item("focus", "focus", f"Step {step + 1} of {total}: {beat['beat'].get('say', '')}", "lesson"),
        _item("level", "level", f"{(detail.get('depth') or 'beginner').capitalize()} level", "user"),
    ]

    # Only this step's: past it the answer has been shown, so there is nothing to hold back.
    predict = beat["beat"].get("predict")
    if predict and step not in {a["step"] for a in detail.get("attempts") or []}:
        items.append(_item(f"predict:{step}", "question", predict["question"], f"lesson:step {step + 1}"))

    for branch in _questions(detail):
        items.append(_item(f"question:{branch['id']}", "question", branch["question"], "user",
                           status="answered" if branch.get("answer") else "open"))

    if engine:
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
    step = _step_of(detail)
    shown: list[dict] = []
    removed: list[dict] = []
    for item in _derived(detail):
        change = changes.get(_stored(item["key"], step))
        if change and change["status"] == "removed":
            removed.append({**item, "status": "removed"})
            continue
        if change and change["status"] == "edited":
            item = {**item, "text": change["text"], "status": "edited", "replaces": item["text"]}
        shown.append(item)
    return {"items": shown, "removed": removed, "step": detail.get("current_step") or 0}


def kept(detail: dict, step: int) -> tuple[asking.Kept, str | None]:
    """What the tutor is told for a question asked at `step`, and the question
    there it must not answer for them. Read at the step asked from: the saved
    one can still be a moment behind it."""
    changes = _overrides(detail["id"])

    def change(key: str) -> dict:
        return changes.get(_stored(key, step)) or {"status": None, "text": None}

    def words(key: str) -> str | None:
        return change(key)["text"] if change(key)["status"] == "edited" else None

    def out(key: str) -> bool:
        return change(key)["status"] == "removed"

    derived = {i["key"]: i for i in _derived(detail, step)}
    guard = derived.get(f"predict:{step}")
    said = {f"question:{b['id']}": b for b in _questions(detail)}
    return asking.Kept(
        goal=None if out("goal") else words("goal") or derived["goal"]["text"],
        focus=words("focus"), step_kept=not out("focus"),
        level=words("level"), level_kept=not out("level"),
        # An answer that was only the facts, because the model failed, is not
        # something to build on; the question still is.
        asked=tuple(asking.Asked(b["step"], words(key) or b["question"], b["answer"] if b["checked"] else "")
                    for key, b in said.items() if not out(key)),
        without=frozenset(key[len("fact:"):] for key, c in changes.items()
                          if key.startswith("fact:") and c["status"] == "removed"),
    ), None if guard is None or out(guard["key"]) else guard["text"]


def in_their_words(lesson_id: str) -> list[str]:
    """What the learner put in place of the goal and the level, for the model
    that writes the rest of the lesson."""
    changes = _overrides(lesson_id)
    return [f"{what}: {changes[key]['text']}"
            for key, what in (("goal", "What the learner wants from it"), ("level", "Their level, as they put it"))
            if (changes.get(key) or {}).get("status") == "edited"]


# A fact is named by its drawn object, and those ids carry colons, and names a
# person can read ("v:a", "p:mid", "s:Web server"): letters and digits alone
# refused to remove most of what is on a graph, a queue or a sequence.
_KEY = re.compile(r"(goal|focus|level|(question|predict):[A-Za-z0-9_\-]{1,100}|fact:[^\x00-\x1f\x7f]{1,150})")


def _stored(key: str, step: int | None) -> str:
    """The key a change is kept under. The focus is about one step: kept as
    just "focus", rewording it at step 3 said the same at every step after."""
    return f"focus:{step}" if key == "focus" else key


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


def _change(lesson_id: str, key: str, status: str, text: str | None = None) -> dict | None:
    detail = lessons.get(lesson_id)
    if detail is None:
        return None
    _save(lesson_id, _stored(key, _step_of(detail)), status, text)
    return items(lesson_id)


def remove(lesson_id: str, key: str) -> dict | None:
    _check_key(key)
    return _change(lesson_id, key, "removed")


def edit(lesson_id: str, key: str, text: str) -> dict | None:
    _check_key(key)
    if key.startswith(("fact:", "predict:")):
        raise StateError("The lesson worked that out, so it can’t be reworded. You can remove it instead.")
    text = " ".join((text or "").split())
    if not text:
        raise StateError("Write what Primnox should keep in mind instead.")
    if len(text) > MAX_TEXT_CHARS:
        raise StateError(f"Keep it under {MAX_TEXT_CHARS} characters.")
    return _change(lesson_id, key, "edited", text)


def restore(lesson_id: str, key: str) -> dict | None:
    """Put back an item the learner removed or edited, as Primnox first read it."""
    _check_key(key)
    return _change(lesson_id, key, "restored")
