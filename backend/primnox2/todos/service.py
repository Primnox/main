"""What the person has to do, kept until it is done or dropped.

A checklist in a chat was words: it could not be ticked, and it was gone once it scrolled away. "If a to-do is made, let
that to-do not fall out … let the model decide what stays and what doesn't" (the owner, 2026-12-23; coding/todo.py is the
same promise for a Code session's own steps). So there is one list, the person's. A chat puts things on it, and each leaves
in one of two ways only: done, or dropped, with why when the model does it. The model sees what is open in every chat
(`prompt`) and says what became of it; the person ticks, adds and drops on its own screen, and can put back anything
either of them took off.

Not memory: these are things to do, not facts about anybody. But an incognito chat writes nothing, and a chat with memory
off is not told what is on it.
"""
from __future__ import annotations

import re
import time

from ..coding.todo import same
from ..storage import db

MAX_OPEN = 200
MAX_TEXT = 300
SHOWN = 15                 # to the model, in every chat; the rest are counted
DONE_KEPT = 14 * 86_400_000
STATES = ("open", "done", "dropped")


class TodoError(ValueError):
    pass


def now_ms() -> int:
    return int(time.time() * 1000)


def _clean(text) -> str:
    return re.sub(r"^(?:[-*•]\s+|\d+[.)]\s+)?(?:\[[ xX]?\]\s*)?", "", " ".join(str(text or "").split()))[:MAX_TEXT].strip()


def _row(r) -> dict:
    return {k: r[k] for k in ("id", "text", "state", "why", "conversation_id", "created_at", "changed_at")}


def open_() -> list[dict]:
    return [_row(r) for r in db.connect().execute("SELECT * FROM todos WHERE state='open' ORDER BY id")]


def settled() -> list[dict]:
    """Done or dropped lately, newest first."""
    return [_row(r) for r in db.connect().execute(
        "SELECT * FROM todos WHERE state<>'open' AND changed_at > ? ORDER BY changed_at DESC, id DESC LIMIT 50", (now_ms() - DONE_KEPT,))]


def get(todo_id: int) -> dict | None:
    r = db.connect().execute("SELECT * FROM todos WHERE id=?", (todo_id,)).fetchone()
    return _row(r) if r else None


def add(texts, conversation_id: str | None = None) -> list[dict]:
    """Put things on the list. One already open, word for word, stays as it is rather than being there twice."""
    if isinstance(texts, str):
        texts = [texts]
    have = {t["text"].casefold() for t in open_()}
    new = []
    for text in texts or []:
        text = _clean(text.get("text") if isinstance(text, dict) else text)
        if text and text.casefold() not in have:
            have.add(text.casefold())
            new.append(text)
    if not new:
        return []
    if len(have) > MAX_OPEN:
        raise TodoError(f"The list holds {MAX_OPEN} open things at most. Finish or drop some first.")
    ts = now_ms()
    with db.tx() as c:
        ids = [c.execute("INSERT INTO todos (text,state,conversation_id,created_at,changed_at) VALUES (?,'open',?,?,?)",
                         (t, conversation_id, ts, ts)).lastrowid for t in new]
    return [get(i) for i in ids]


def change(todo_id: int, *, state: str | None = None, text: str | None = None, why: str | None = None) -> dict:
    row = get(todo_id)
    if row is None:
        raise TodoError("That isn't on the list any more.")
    if state is not None and state not in STATES:
        raise TodoError("A thing to do is open, done or dropped.")
    if text is not None:
        text = _clean(text)
        if not text:
            raise TodoError("Type what there is to do.")
    state = state or row["state"]
    why = _clean(why)[:200] or None if state == "dropped" else None
    with db.tx() as c:
        c.execute("UPDATE todos SET text=?, state=?, why=?, changed_at=? WHERE id=?",
                  (text or row["text"], state, why, now_ms() if state != row["state"] else row["changed_at"], todo_id))
    return get(todo_id) or {}


def delete(todo_id: int) -> bool:
    with db.tx() as c:
        return c.execute("DELETE FROM todos WHERE id=?", (todo_id,)).rowcount > 0


def find(said) -> dict | None:
    """The open thing a model means: by its number ("#12"), its words, or near enough its words."""
    if isinstance(said, dict):
        said = said.get("id") or said.get("text")
    text = str(said or "").strip()
    number = re.match(r"^#?(\d+)\b", text)
    items = open_()
    if number:
        by_id = next((t for t in items if t["id"] == int(number.group(1))), None)
        if by_id:
            return by_id
    plain = _clean(re.sub(r"^#\d+\s*", "", text))
    exact = next((t for t in items if t["text"].casefold() == plain.casefold()), None)
    if exact:
        return exact
    near = [t for t in items if same(t["text"], plain)]
    # Two it could be is none: ticking the wrong one loses the right one.
    return near[0] if len(near) == 1 else None


def search(q: str, limit: int = 5) -> list[dict]:
    """For the search box: every word of it, in what is open and then in what was settled lately."""
    words = re.findall(r"\w+", (q or "").lower())
    if not words:
        return []
    return [t for t in open_() + settled() if all(w in t["text"].lower() for w in words)][:limit]


# ── said to the model ────────────────────────────────────────────────────────
def lines(items: list[dict]) -> str:
    said = "\n".join(f"- #{t['id']} {t['text']}" for t in items[:SHOWN])
    return said + (f"\n- and {len(items) - SHOWN} more" if len(items) > SHOWN else "")


def prompt() -> str:
    """What is open, for every chat, so nothing on it is forgotten by being in another."""
    items = open_()
    if not items:
        return ""
    return ("On the user's to-do list (their own; they see it and tick it in Primnox):\n" + lines(items) + "\n"
            "Something leaves it only as done, or as dropped with why. When what is said shows one is done or no longer "
            "needed, decide which, call todo, and say so in a few words. Otherwise leave the list alone, and don't bring it "
            "up unless it bears on what is asked.")
