"""Which conversations are code sessions, and the folder each one works in."""
from __future__ import annotations

import time
from pathlib import Path

from ..chat import turns
from ..storage import db


class FolderError(ValueError):
    pass


def _real_folder(folder: str) -> Path:
    text = (folder or "").strip().strip('"')
    if not text:
        raise FolderError("Choose a folder for the session.")
    path = Path(text).expanduser()
    if not path.is_absolute():
        raise FolderError(f"{text} is not a full path. Use one like C:\\Users\\you\\project.")
    try:
        real = path.resolve(strict=True)
    except (OSError, RuntimeError):
        raise FolderError(f"{text} does not exist.")
    if not real.is_dir():
        raise FolderError(f"{real} is a file, not a folder.")
    return real


def create(folder: str) -> dict:
    """A new conversation bound to `folder`.

    Titled "New Chat" on purpose: the runtime retitles that from the first
    message, which says what the session is for better than the folder does.
    The folder is shown beside the title instead.
    """
    real = _real_folder(folder)
    conv = turns.create_conversation(title="New Chat")
    with db.tx() as c:
        c.execute("INSERT INTO code_sessions (conversation_id, folder, created_at) VALUES (?,?,?)",
                  (conv["id"], str(real), int(time.time() * 1000)))
    return {**conv, "folder": str(real), "turn_count": 0}


def folder_for(conversation_id: str | None) -> Path | None:
    if not conversation_id:
        return None
    row = db.connect().execute("SELECT folder FROM code_sessions WHERE conversation_id = ?",
                               (conversation_id,)).fetchone()
    return Path(row["folder"]) if row else None


def ids() -> set[str]:
    rows = db.connect().execute("SELECT conversation_id FROM code_sessions").fetchall()
    return {r["conversation_id"] for r in rows}


def list_sessions(limit: int = 200) -> list[dict]:
    rows = db.connect().execute(
        "SELECT c.id, c.title, c.created_at, c.updated_at, c.pinned_at, s.folder,"
        "       (SELECT COUNT(*) FROM turns t WHERE t.conversation_id = c.id) AS turn_count"
        "  FROM code_sessions s JOIN conversations c ON c.id = s.conversation_id"
        " WHERE c.archived_at IS NULL"
        " ORDER BY c.updated_at DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def recent_folders(limit: int = 8) -> list[str]:
    rows = db.connect().execute(
        "SELECT s.folder, MAX(c.updated_at) AS last FROM code_sessions s"
        "  JOIN conversations c ON c.id = s.conversation_id"
        " GROUP BY s.folder ORDER BY last DESC LIMIT ?", (limit,)).fetchall()
    return [r["folder"] for r in rows if Path(r["folder"]).is_dir()]
