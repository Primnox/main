"""What Primnox does by itself at a time: "every morning at 8, tell me the news".

An event of the calendar with a prompt beside it, so it repeats, moves, skips a day and ends as any event does, and is
seen and stopped where the rest of the day is. At its time the prompt is sent in its chat as if it had been typed, so it
follows the chat's settings and asks for approval like any other request.

It runs while Primnox is open. One that came due while it was closed runs once when it opens, up to rules.LATE after,
never once for each morning missed. Only the person puts one here: the tool that does (`schedule_task`) always asks, and
the prompt can be changed only in the calendar. A page that talked the model into scheduling something would otherwise
have its words sent later as the person's own.
"""
from __future__ import annotations

import logging
import threading

from ..storage import db
from . import rules

log = logging.getLogger("primnox2.agenda")

TICK_S = 15
MOST = 50
MAX_PROMPT = 4000
SENT = "(Scheduled for "

_lock = threading.Lock()
_thread: threading.Thread | None = None
_stop = threading.Event()


class AskError(ValueError):
    pass


def clean(prompt) -> str | None:
    text = str(prompt or "").strip()
    if len(text) > MAX_PROMPT:
        raise AskError(f"What Primnox is to do is too long: at most {MAX_PROMPT:,} characters.")
    return text or None


def save(c, event_id: str, prompt: str | None, conversation_id: str | None, now: int) -> None:
    """Put a prompt beside an event, change it, or (None) take it away. What has started already isn't done again."""
    if prompt is None:
        c.execute("DELETE FROM calendar_asks WHERE event_id=?", (event_id,))
        return
    held = c.execute("SELECT COUNT(*) FROM calendar_asks WHERE event_id<>?", (event_id,)).fetchone()[0]
    if held >= MOST:
        raise AskError(f"At most {MOST} things can be scheduled. Delete one in the calendar first.")
    c.execute("INSERT INTO calendar_asks (event_id,prompt,conversation_id,done_for) VALUES (?,?,?,?)"
              " ON CONFLICT(event_id) DO UPDATE SET prompt=excluded.prompt", (event_id, prompt, conversation_id, now))


def moved(c, event_id: str, now: int) -> None:
    """Moved to a time already past today, it waits for the next one rather than starting at once."""
    c.execute("UPDATE calendar_asks SET done_for=MAX(done_for, ?) WHERE event_id=?", (now, event_id))


# ── at its time ──────────────────────────────────────────────────────────────
def _come(row: dict, now: int) -> int | None:
    """The newest occurrence that is due and not done."""
    since = max(row["done_for"] + 1, now - rules.LATE - (rules.DAY if row["all_day"] else 0))
    come = [s for s in rules.starts(row, row, since, now + 1)
            if now - rules.LATE <= rules.anchor(s, row["all_day"]) <= now]
    return come[-1] if come else None


def _busy(conversation_id: str) -> bool:
    from ..chat import turns

    last = db.connect().execute("SELECT status FROM turns WHERE conversation_id=?"
                                " ORDER BY seq_in_conversation DESC LIMIT 1", (conversation_id,)).fetchone()
    return bool(last and last["status"] not in turns.TERMINAL)


def _start(row: dict, start_ms: int) -> None:
    from ..chat import turns
    from ..kernel import scheduler

    conn = db.connect()
    chat = row["conversation_id"]
    if chat and conn.execute("SELECT 1 FROM conversations WHERE id=?", (chat,)).fetchone() is None:
        chat = None      # deleted since: it goes on in a chat of its own
    if chat and _busy(chat):
        return           # the next look tries again
    # Before anything is sent: a start that fails half way is one morning missed, not the same one every 15 seconds.
    with db.tx() as c:
        c.execute("UPDATE calendar_asks SET done_for=?, turn_id=NULL, told=NULL WHERE event_id=?", (start_ms, row["id"]))
    chat = chat or turns.create_conversation(row["title"])["id"]
    when = rules.local(rules.anchor(start_ms, row["all_day"]))
    # Said with it, or "every morning at 8, …" copied into the prompt is answered by scheduling it again.
    text = f"{row['prompt']}\n\n{SENT}{when.strftime('%A %d %B, %H:%M')}. Do it now.)"
    turn = turns.create_turn(chat, text)
    with db.tx() as c:
        c.execute("UPDATE calendar_asks SET conversation_id=?, turn_id=? WHERE event_id=?", (chat, turn["turn_id"], row["id"]))
    scheduler.enqueue(turn["turn_id"], "chat.reply", {"conversation_id": chat, "text": text, "model_profile": None})


def tick(now: int) -> None:
    with _lock:
        for r in db.connect().execute(
                "SELECT e.*, r.repeat, r.repeat_until, r.skips, a.prompt, a.conversation_id, a.done_for"
                " FROM calendar_asks a JOIN calendar_events e ON e.id=a.event_id"
                " LEFT JOIN calendar_rules r ON r.event_id=e.id WHERE e.starts_at <= ?", (now,)).fetchall():
            row = dict(r)
            try:
                start = _come(row, now)
                if start is not None:
                    _start(row, start)
            except Exception:                                   # noqa: BLE001: one that can't start holds up no other
                log.warning("a scheduled task did not start", exc_info=True)


# ── saying it is ready ───────────────────────────────────────────────────────
def ready() -> list[dict]:
    """Runs the person has not been told about: finished, failed, or stopped to ask them something."""
    out = []
    for r in db.connect().execute(
            "SELECT a.event_id, a.conversation_id, a.turn_id, a.done_for, a.told, e.title, t.status FROM calendar_asks a"
            " JOIN calendar_events e ON e.id=a.event_id JOIN turns t ON t.id=a.turn_id"
            " WHERE a.told IS NULL OR a.told <> 'done'").fetchall():
        state = {"completed": "done", "failed": "failed", "awaiting_input": "waiting"}.get(r["status"])
        if state is None or (state == "waiting" and r["told"] == "waiting"):
            continue
        out.append({"event_id": r["event_id"], "title": r["title"], "conversation_id": r["conversation_id"],
                    "turn_id": r["turn_id"], "state": state, "for": r["done_for"]})
    return out


def told(event_id: str, turn_id: str, state: str) -> bool:
    with db.tx() as c:
        return c.execute("UPDATE calendar_asks SET told=? WHERE event_id=? AND turn_id=?",
                         ("waiting" if state == "waiting" else "done", event_id, turn_id)).rowcount > 0


# ── the clock ────────────────────────────────────────────────────────────────
def _loop() -> None:
    from . import service

    while not _stop.wait(TICK_S):
        try:
            tick(service.now_ms())
        except Exception:                                       # noqa: BLE001: the clock goes on
            log.warning("scheduled tasks could not be looked at", exc_info=True)


def ensure_running() -> None:
    global _thread
    if _thread and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="agenda-doing", daemon=True)
    _thread.start()


def stop() -> None:
    _stop.set()
