"""Which conversations are code sessions, and the folder each one works in."""
from __future__ import annotations

import time
from pathlib import Path

from ..chat import turns
from ..storage import db


class FolderError(ValueError):
    pass


# How a session works. 'ask': every edit is shown and approved first. 'edits':
# edits apply straight away. 'plan': read only — Primnox looks around and
# proposes a plan, and nothing in the folder changes. Commands ask in every
# mode (coding/tools.py code_run is always_ask).
MODES = ("ask", "edits", "plan")
DEFAULT_MODE = "ask"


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


def create(folder: str, mode: str = DEFAULT_MODE) -> dict:
    """A new conversation bound to `folder`.

    Titled "New Chat" on purpose: the runtime retitles that from the first
    message, which says what the session is for better than the folder does.
    The folder is shown beside the title instead.
    """
    real = _real_folder(folder)
    if (mode or DEFAULT_MODE) not in MODES:
        raise FolderError(f"Unknown mode {mode!r}. Use one of: {', '.join(MODES)}.")
    conv = turns.create_conversation(title="New Chat")
    with db.tx() as c:
        c.execute("INSERT INTO code_sessions (conversation_id, folder, created_at) VALUES (?,?,?)",
                  (conv["id"], str(real), int(time.time() * 1000)))
    mode = set_mode(conv["id"], mode)
    return {**conv, "folder": str(real), "turn_count": 0, "mode": mode}


def mode_for(conversation_id: str | None) -> str | None:
    """The session's mode, or None when the conversation is not a code session."""
    if not conversation_id:
        return None
    row = db.connect().execute(
        "SELECT st.mode FROM code_sessions s LEFT JOIN code_session_settings st"
        "  ON st.conversation_id = s.conversation_id WHERE s.conversation_id = ?",
        (conversation_id,)).fetchone()
    if row is None:
        return None
    return row["mode"] if row["mode"] in MODES else DEFAULT_MODE


def set_mode(conversation_id: str, mode: str) -> str:
    mode = (mode or DEFAULT_MODE).strip().lower()
    if mode not in MODES:
        raise FolderError(f"Unknown mode {mode!r}. Use one of: {', '.join(MODES)}.")
    with db.tx() as c:
        c.execute("INSERT INTO code_session_settings (conversation_id, mode, updated_at) VALUES (?,?,?)"
                  " ON CONFLICT(conversation_id) DO UPDATE SET mode = excluded.mode,"
                  " updated_at = excluded.updated_at",
                  (conversation_id, mode, int(time.time() * 1000)))
    return mode


def approval_mode(conversation_id: str | None, global_mode: str) -> str:
    """The approval preset for a request in this conversation.

    Outside a code session, the Primnox-wide setting. Inside one, the
    session's mode decides edits: 'edits' approves them, 'ask' and 'plan' ask
    (never looser than the global setting: 'off' stays 'off')."""
    mode = mode_for(conversation_id)
    if mode is None:
        return global_mode
    if mode == "edits":
        return "all"
    return "off" if global_mode == "off" else "safe"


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
        "       COALESCE(st.mode, 'ask') AS mode,"
        "       (SELECT COUNT(*) FROM turns t WHERE t.conversation_id = c.id) AS turn_count"
        "  FROM code_sessions s JOIN conversations c ON c.id = s.conversation_id"
        "  LEFT JOIN code_session_settings st ON st.conversation_id = s.conversation_id"
        " WHERE c.archived_at IS NULL"
        " ORDER BY c.updated_at DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def recent_folders(limit: int = 8) -> list[str]:
    return [p["folder"] for p in recent_projects(limit)]


def recent_projects(limit: int = 8) -> list[dict]:
    """The folders worked in, most recent first, with how much was done there.

    Archived sessions count: a project does not stop being recent because its
    old sessions were tidied away."""
    rows = db.connect().execute(
        "SELECT s.folder, MAX(c.updated_at) AS last, COUNT(*) AS sessions FROM code_sessions s"
        "  JOIN conversations c ON c.id = s.conversation_id"
        " GROUP BY s.folder ORDER BY last DESC LIMIT ?", (limit,)).fetchall()
    return [{"folder": r["folder"], "updated_at": r["last"], "sessions": r["sessions"]}
            for r in rows if Path(r["folder"]).is_dir()]
