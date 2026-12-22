"""Notes in the margin of a reply: the person's own, beside the words they are about.

They are kept with the chat, not in the interface's own storage as marks are
(frontend/src/lib/marks.ts), because they hold words: here they are encrypted
where the chats are, go into the backup with them, and are deleted with the reply.

The model never reads them. Nothing in context/ knows this table exists.

A note's place is where the words are in the reply as it is shown: from `at`, for
`size`, in a reply `of` so many characters. The interface makes it and reads it;
here it is only checked to be possible.
"""
from __future__ import annotations

from ..ids import new_id
from ..storage import db
from .turns import now_ms

TEXT_MAX = 4000
PER_REPLY = 100


class MarginError(ValueError):
    pass


def _place(body: dict) -> tuple[int, int, int]:
    at, size, of = (body.get(k) for k in ("at", "size", "of"))
    if not all(isinstance(n, int) and not isinstance(n, bool) for n in (at, size, of)) or at < 0 or size < 1 or at + size > of:
        raise MarginError("Select the words the note is about, then try again.")
    return at, size, of


def _text(body: dict) -> str:
    text = body.get("text")
    text = text.strip() if isinstance(text, str) else ""
    if not text:
        raise MarginError("Write something in the note first.")
    if len(text) > TEXT_MAX:
        raise MarginError(f"A margin note can be {TEXT_MAX:,} characters long at most. For more than that, make a note in Notes.")
    return text


def _public(r) -> dict:
    return {"id": r["id"], "turn_id": r["turn_id"], "at": r["place"], "size": r["size"], "of": r["length"],
            "text": r["text"], "created_at": r["created_at"], "updated_at": r["updated_at"]}


def add(turn_id: str, body: dict) -> dict:
    text, (at, size, of) = _text(body), _place(body)
    conn = db.connect()
    # An incognito chat's turns are never in the database, so it is refused here too.
    if conn.execute("SELECT 1 FROM turns WHERE id = ?", (turn_id,)).fetchone() is None:
        raise KeyError(turn_id)
    if conn.execute("SELECT COUNT(*) FROM margin_notes WHERE turn_id = ?", (turn_id,)).fetchone()[0] >= PER_REPLY:
        raise MarginError(f"This reply already has {PER_REPLY} notes. Delete one to add another.")
    nid, ts = new_id("mnote"), now_ms()
    with db.tx() as c:
        c.execute("INSERT INTO margin_notes (id, turn_id, place, size, length, text, created_at, updated_at)"
                  " VALUES (?,?,?,?,?,?,?,?)", (nid, turn_id, at, size, of, text, ts, ts))
    return get(nid)


def get(note_id: str) -> dict:
    r = db.connect().execute("SELECT * FROM margin_notes WHERE id = ?", (note_id,)).fetchone()
    if r is None:
        raise KeyError(note_id)
    return _public(r)


def change(note_id: str, body: dict) -> dict:
    text = _text(body)
    with db.tx() as c:
        if c.execute("UPDATE margin_notes SET text = ?, updated_at = ? WHERE id = ?", (text, now_ms(), note_id)).rowcount == 0:
            raise KeyError(note_id)
    return get(note_id)


def remove(note_id: str) -> None:
    with db.tx() as c:
        if c.execute("DELETE FROM margin_notes WHERE id = ?", (note_id,)).rowcount == 0:
            raise KeyError(note_id)


def for_conversation(conversation_id: str) -> list[dict]:
    return [_public(r) for r in db.connect().execute(
        "SELECT m.* FROM margin_notes m JOIN turns t ON t.id = m.turn_id"
        " WHERE t.conversation_id = ? ORDER BY t.seq_in_conversation, m.place", (conversation_id,))]


def copy(c, old_turn: str, new_turn: str) -> None:
    """A chat carried on elsewhere takes its notes along (chat/turns.py, branch_before)."""
    for r in c.execute("SELECT * FROM margin_notes WHERE turn_id = ?", (old_turn,)).fetchall():
        c.execute("INSERT INTO margin_notes (id, turn_id, place, size, length, text, created_at, updated_at)"
                  " VALUES (?,?,?,?,?,?,?,?)",
                  (new_id("mnote"), new_turn, r["place"], r["size"], r["length"], r["text"], r["created_at"], r["updated_at"]))
