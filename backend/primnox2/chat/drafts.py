"""Unsent composer text, kept across restarts.

Switching chats already kept each chat's draft in memory; closing the app lost
it. A draft is stored per conversation in the encrypted database (never in the
webview's localStorage, which is plain text on disk), replaced as it changes,
and removed when it is sent or emptied.

- Incognito chats keep nothing: they have no conversations row, and a draft
  for one is refused rather than stored.
- A draft is bounded (MAX_CHARS): a huge paste stays in the composer for this
  run but is not written whole on every keystroke.
- Archived and deleted conversations: the row goes with the conversation
  (ON DELETE CASCADE); archived ones are left out of the list.
"""
from __future__ import annotations

import time

from ..storage import db
from . import ephemeral

MAX_CHARS = 100_000
MAX_LISTED = 200


def save(conversation_id: str, text: str) -> bool:
    """Store (or clear, for empty text) a draft. False when it was not kept."""
    if not conversation_id or ephemeral.is_incognito(conversation_id):
        return False
    text = text if isinstance(text, str) else ""
    with db.tx() as c:
        if not text.strip():
            c.execute("DELETE FROM drafts WHERE conversation_id = ?", (conversation_id,))
            return True
        if len(text) > MAX_CHARS:
            return False
        row = c.execute("SELECT incognito FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
        if row is None or row["incognito"]:
            return False
        c.execute(
            "INSERT INTO drafts (conversation_id, text, updated_at) VALUES (?, ?, ?)"
            " ON CONFLICT(conversation_id) DO UPDATE SET text = excluded.text, updated_at = excluded.updated_at",
            (conversation_id, text, int(time.time() * 1000)))
    return True


def all_drafts() -> dict[str, str]:
    """Every kept draft of a conversation that is still open, newest first."""
    rows = db.connect().execute(
        "SELECT d.conversation_id, d.text FROM drafts d JOIN conversations c ON c.id = d.conversation_id"
        " WHERE c.archived_at IS NULL AND c.incognito = 0 ORDER BY d.updated_at DESC LIMIT ?",
        (MAX_LISTED,)).fetchall()
    return {r["conversation_id"]: r["text"] for r in rows}
