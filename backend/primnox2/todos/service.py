"""What the person has to do, kept until it is done or dropped.

A checklist in a chat was words: it could not be ticked, and it was gone once it scrolled away. "If a to-do is made, let
that to-do not fall out … let the model decide what stays and what doesn't" (the owner, 2026-12-23; coding/todo.py is the
same promise for a Code session's own steps). So there is one list, the person's. A chat puts things on it, and each leaves
in one of two ways only: done, or dropped, with why when the model does it. The model sees what is open in every chat
(`prompt`) and says what became of it; the person ticks, adds and drops on its own screen, and can put back anything
either of them took off.

One may have a time it has to be done by ("Book the van tomorrow 5pm"), and is said when it comes, as an event is
(`due_now`; the page asks for both together, agenda/service.py reminders()).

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


_ALL = "SELECT t.*, d.due_at, d.all_day FROM todos t LEFT JOIN todo_times d ON d.todo_id=t.id"


def _row(r) -> dict:
    return {**{k: r[k] for k in ("id", "text", "state", "why", "conversation_id", "created_at", "changed_at")},
            "due": r["due_at"], "all_day": bool(r["all_day"])}


# ── by when ──────────────────────────────────────────────────────────────────
_CLOCK = re.compile(r"\d[:.]\d\d|\b\d{1,2}\s*[ap]\.?m\b|\b(?:noon|midnight)\b|\dT\d", re.I)


def _when(value) -> tuple[int, bool] | None:
    """"2026-12-25T17:00", "2026-12-25" or "friday 5pm" as when it is due, and whether that is only a day."""
    from ..agenda import service as agenda

    text = str(value or "").strip()
    if not text:
        return None
    try:
        at = agenda.parse(text, field="due")
    except agenda.EventError as exc:
        raise TodoError(str(exc)) from None
    if at is None:
        return None
    day = not _CLOCK.search(text) and (at.hour, at.minute) == (0, 0)
    return int(at.timestamp() * 1000), day


def _alert(due_at: int, all_day: bool) -> int | None:
    """At its time, or at nine that morning. One that is late as it is put down needs no telling."""
    from ..agenda import rules

    at = rules.anchor(due_at, all_day)
    return at if at > now_ms() else None


def _set_due(c, todo_id: int, due: tuple[int, bool] | None) -> None:
    if due is None:
        c.execute("DELETE FROM todo_times WHERE todo_id=?", (todo_id,))
        return
    c.execute("INSERT INTO todo_times (todo_id,due_at,all_day,alert_at) VALUES (?,?,?,?) ON CONFLICT(todo_id) DO UPDATE SET"
              " due_at=excluded.due_at, all_day=excluded.all_day, alert_at=excluded.alert_at", (todo_id, due[0], int(due[1]), _alert(*due)))


def due_now(now: int) -> tuple[list[dict], int | None]:
    """The open ones whose time has come and that nobody has been told of, and when the next one is."""
    from ..agenda import rules

    conn = db.connect()
    rows = [_row(r) for r in conn.execute(
        _ALL + " WHERE t.state='open' AND d.alert_at <= ? AND d.alert_at > ? ORDER BY d.alert_at", (now, now - rules.LATE))]
    following = conn.execute("SELECT MIN(d.alert_at) FROM todo_times d JOIN todos t ON t.id=d.todo_id"
                             " WHERE t.state='open' AND d.alert_at > ?", (now,)).fetchone()[0]
    return rows, following


def told(todo_id: int, due_at: int, snooze: int | None = None) -> bool:
    """The person has seen that it is due: say it again in `snooze` minutes, or no more. False when it was settled
    already, or has another time now."""
    at = now_ms() + min(max(int(snooze), 1), 1440) * 60_000 if snooze else None
    with db.tx() as c:
        return c.execute("UPDATE todo_times SET alert_at=? WHERE todo_id=? AND due_at=? AND alert_at IS NOT NULL",
                         (at, todo_id, due_at)).rowcount > 0


def open_() -> list[dict]:
    return [_row(r) for r in db.connect().execute(
        # What has a time comes first, by its time; the rest as they were put down.
        _ALL + " WHERE t.state='open' ORDER BY d.due_at IS NULL, d.due_at, t.id")]


def settled() -> list[dict]:
    """Done or dropped lately, newest first."""
    return [_row(r) for r in db.connect().execute(
        _ALL + " WHERE t.state<>'open' AND t.changed_at > ? ORDER BY t.changed_at DESC, t.id DESC LIMIT 50", (now_ms() - DONE_KEPT,))]


def get(todo_id: int) -> dict | None:
    r = db.connect().execute(_ALL + " WHERE t.id=?", (todo_id,)).fetchone()
    return _row(r) if r else None


def add(texts, conversation_id: str | None = None) -> list[dict]:
    """Put things on the list: words, or {"text", "due"}. One already open, word for word, stays as it is rather than
    being there twice."""
    if isinstance(texts, str):
        texts = [texts]
    have = {t["text"].casefold() for t in open_()}
    new = []
    for text in texts or []:
        due = _when(text.get("due")) if isinstance(text, dict) else None
        text = _clean(text.get("text") if isinstance(text, dict) else text)
        if text and text.casefold() not in have:
            have.add(text.casefold())
            new.append((text, due))
    if not new:
        return []
    if len(have) > MAX_OPEN:
        raise TodoError(f"The list holds {MAX_OPEN} open things at most. Finish or drop some first.")
    ts = now_ms()
    with db.tx() as c:
        ids = []
        for t, due in new:
            ids.append(c.execute("INSERT INTO todos (text,state,conversation_id,created_at,changed_at) VALUES (?,'open',?,?,?)",
                                 (t, conversation_id, ts, ts)).lastrowid)
            if due:
                _set_due(c, ids[-1], due)
    return [get(i) for i in ids]


def change(todo_id: int, *, state: str | None = None, text: str | None = None, why: str | None = None,
           due: str | None = None) -> dict:
    """`due`: when it has to be done by; "" takes that away."""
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
    by = _when(due) if due else None
    why = _clean(why)[:200] or None if state == "dropped" else None
    with db.tx() as c:
        c.execute("UPDATE todos SET text=?, state=?, why=?, changed_at=? WHERE id=?",
                  (text or row["text"], state, why, now_ms() if state != row["state"] else row["changed_at"], todo_id))
        if due is not None:
            _set_due(c, todo_id, by)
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
def _by(t: dict) -> str:
    if t.get("due") is None:
        return ""
    from ..agenda import rules

    at = rules.local(t["due"])
    said = f"{at:%a} {at.day} {at:%b}" + ("" if t["all_day"] else f" {at:%H:%M}")
    late = t["due"] + (rules.DAY if t["all_day"] else 0) < now_ms()
    return f" (was due {said})" if late else f" (due {said})"


def lines(items: list[dict]) -> str:
    said = "\n".join(f"- #{t['id']} {t['text']}{_by(t)}" for t in items[:SHOWN])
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
