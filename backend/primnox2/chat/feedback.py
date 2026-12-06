"""Thumbs up or down on a reply (tracker 1.10).

Kept on this machine and nowhere else. What it is for:
- the Usage panel shows each model's thumbs beside its tokens, so a person
  can see which model gives them better answers (chat/usage.py);
- a thumbs down on the newest reply offers to ask again (the chat screen).

Only finished replies in saved chats can be rated: an incognito chat's turns
are never in the database, so they are refused as unknown.
"""
from __future__ import annotations

import time

from ..storage import db

REASON_MAX = 300
REASONS = ("wrong", "too_long", "not_what_asked", "other")


class FeedbackError(ValueError):
    pass


def set_feedback(turn_id: str, rating: int | None, reason: str | None = None) -> dict | None:
    """Store, change or (rating None) clear a turn's rating. Returns what is
    now stored, or None once cleared."""
    conn = db.connect()
    row = conn.execute("SELECT status FROM turns WHERE id = ?", (turn_id,)).fetchone()
    if row is None:
        raise FeedbackError("There's no saved reply with that id.")
    if row["status"] != "completed":
        raise FeedbackError("Only a finished reply can be rated.")
    if rating is None:
        conn.execute("DELETE FROM turn_feedback WHERE turn_id = ?", (turn_id,))
        conn.commit()
        return None
    if rating not in (1, -1):
        raise FeedbackError("A rating is 1 or -1.")
    if reason is not None:
        if rating == 1:
            reason = None                      # a reason explains a thumbs down only
        elif reason not in REASONS:
            reason = str(reason).strip()[:REASON_MAX] or None
    conn.execute(
        "INSERT INTO turn_feedback (turn_id, rating, reason, created_at) VALUES (?, ?, ?, ?)"
        " ON CONFLICT(turn_id) DO UPDATE SET rating = excluded.rating, reason = excluded.reason,"
        " created_at = excluded.created_at",
        (turn_id, rating, reason, int(time.time() * 1000)),
    )
    conn.commit()
    return {"rating": rating, "reason": reason}


def for_conversation(conversation_id: str) -> dict:
    rows = db.connect().execute(
        "SELECT f.turn_id, f.rating, f.reason FROM turn_feedback f JOIN turns t ON t.id = f.turn_id"
        " WHERE t.conversation_id = ?",
        (conversation_id,),
    ).fetchall()
    return {r["turn_id"]: {"rating": r["rating"], "reason": r["reason"]} for r in rows}
