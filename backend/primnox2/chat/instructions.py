"""Custom instructions: how the user wants Primnox to answer, everywhere and
inside one project.

Kept in the `settings` table (one row each, so no schema change), on this
machine like everything else. They reach the model as one system block placed
after the built-in rules, so on style and content the user's own words win.
They are preferences, not new permissions: the block says that a safety rule
or the current message comes first.

A project is a folder (chat/turns.py). Its instructions go when it does.
"""
from __future__ import annotations

from ..settings import models as settings_store
from ..storage import db

# The same order of size as ChatGPT's and Claude's boxes. Refused, not cut:
# silently dropping the end of what someone wrote is worse than saying so.
MAX_CHARS = 4000
HEADING = "The user's own instructions"

_PERSONAL_KEY = "instructions.personal"
_PROJECT_PREFIX = "instructions.folder."


def _clean(text: str | None) -> str:
    text = (text or "").strip()
    if len(text) > MAX_CHARS:
        raise ValueError(f"instructions can be at most {MAX_CHARS} characters; these are {len(text)}")
    return text


def get_personal() -> str:
    return str(settings_store._read(_PERSONAL_KEY, "") or "")


def set_personal(text: str | None) -> str:
    text = _clean(text)
    settings_store._write(_PERSONAL_KEY, text)
    return text


def get_project(folder_id: str) -> str:
    return str(settings_store._read(_PROJECT_PREFIX + folder_id, "") or "")


def set_project(folder_id: str, text: str | None) -> str:
    text = _clean(text)
    if not db.connect().execute("SELECT 1 FROM folders WHERE id = ?", (folder_id,)).fetchone():
        raise KeyError(folder_id)
    settings_store._write(_PROJECT_PREFIX + folder_id, text)
    return text


def forget_project(folder_id: str) -> None:
    with db.tx() as c:
        c.execute("DELETE FROM settings WHERE key = ?", (_PROJECT_PREFIX + folder_id,))


def project_ids_with_instructions() -> set[str]:
    rows = db.connect().execute(
        "SELECT key, value FROM settings WHERE key LIKE ?", (_PROJECT_PREFIX + "%",))
    return {r["key"][len(_PROJECT_PREFIX):] for r in rows if r["value"] not in ('""', "null", "")}


def _folder_of(conversation_id: str) -> tuple[str | None, str | None]:
    row = db.connect().execute(
        "SELECT f.id, f.name FROM conversations c JOIN folders f ON f.id = c.folder_id WHERE c.id = ?",
        (conversation_id,)).fetchone()
    return (row["id"], row["name"]) if row else (None, None)


def block_for(conversation_id: str) -> str:
    """The system block for this conversation, or "" when there is nothing."""
    personal = get_personal()
    folder_id, folder_name = _folder_of(conversation_id)
    project = get_project(folder_id) if folder_id else ""
    if not personal and not project:
        return ""
    parts = [f"{HEADING}. Follow them unless a safety rule or the user's current "
             "message says otherwise; they change how you answer, not what you are allowed to do."]
    if personal:
        parts.append("For every conversation:\n" + personal)
    if project:
        parts.append(f"For this project ({folder_name}):\n" + project)
    return "\n\n".join(parts)
