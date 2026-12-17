"""Other folders a Code session may work in, next to its own (Claude Code's /add-dir).

A library checked out beside the app that uses it, say. The person adds one;
the model cannot. The code_* tools then read, search and change files there by
their full path, under the same mode, approvals and rules as the project's own,
and a rewind puts those files back too.

Only the files: the added folder's own settings, hooks, servers, agents and
instructions are not loaded. Adding a folder says "you may look and work in
here", not "run what it says".
"""
from __future__ import annotations

import os
import time
from pathlib import Path

from ..storage import db
from . import sessions

MAX_DIRS = 10


def listed(conversation_id: str | None) -> list[str]:
    if not conversation_id:
        return []
    rows = db.connect().execute("SELECT folder FROM code_session_dirs WHERE conversation_id = ? ORDER BY created_at, rowid",
                                (conversation_id,)).fetchall()
    return [r["folder"] for r in rows]


def roots(conversation_id: str | None) -> list[Path]:
    """The added folders that are there now, with links followed."""
    return [Path(os.path.realpath(d)) for d in listed(conversation_id) if Path(d).is_dir()]


def root_of(path: str, conversation_id: str | None) -> Path | None:
    """The added folder `path` is in, or None."""
    raw = (path or "").strip().strip('"')
    if not raw or not Path(raw).is_absolute():
        return None
    real = Path(os.path.realpath(raw))
    inside = [d for d in roots(conversation_id) if real == d or d in real.parents]
    return max(inside, key=lambda d: len(d.parts), default=None)


def add(conversation_id: str, folder: str) -> list[str]:
    own = sessions.folder_for(conversation_id)
    if own is None:
        raise sessions.FolderError("That Code session no longer exists.")
    text = (folder or "").strip().strip('"')
    if text and not Path(text).expanduser().is_absolute():
        text = str(own / text)                   # "../shared-lib", as it is typed beside the project
    if text.startswith(("\\\\", "//")):
        raise sessions.FolderError("A folder on the network can't be added. Copy it to this PC first.")
    real = sessions._real_folder(text)
    if real == own.resolve() or own.resolve() in real.parents:
        raise sessions.FolderError("That folder is already part of this session.")
    if real.parent == real:
        raise sessions.FolderError("That is a whole drive. Choose a folder in it.")
    have = listed(conversation_id)
    if str(real) in have:
        return have
    if len(have) >= MAX_DIRS:
        raise sessions.FolderError(f"A session can have {MAX_DIRS} extra folders. Remove one first.")
    with db.tx() as c:
        c.execute("INSERT OR IGNORE INTO code_session_dirs (conversation_id, folder, created_at) VALUES (?,?,?)",
                  (conversation_id, str(real), int(time.time() * 1000)))
    from . import hooks
    hooks.tell("DirectoryAdded", own, conversation_id, {"directory": str(real)})
    return listed(conversation_id)


def remove(conversation_id: str, folder: str) -> list[str]:
    with db.tx() as c:
        c.execute("DELETE FROM code_session_dirs WHERE conversation_id = ? AND folder = ?", (conversation_id, folder))
    return listed(conversation_id)


def copy(source: str, target: str) -> None:
    """A fork works in the same folders."""
    with db.tx() as c:
        c.execute("INSERT OR IGNORE INTO code_session_dirs (conversation_id, folder, created_at)"
                  " SELECT ?, folder, created_at FROM code_session_dirs WHERE conversation_id = ?", (target, source))


def prompt_lines(conversation_id: str | None) -> str:
    found = roots(conversation_id)
    if not found:
        return ""
    from .tools import INSTRUCTION_FILES
    out = []
    for d in found:
        notes = next((n for n in INSTRUCTION_FILES if (d / n).is_file()), None)
        out.append(f"    {d}" + (f" (its conventions are in {notes}: read it before changing anything there)" if notes else "") + "\n")
    return ("- The user also added these folders to the session. Name files there by their full path; a search with no "
            "path looks only in the project folder, so give code_search, code_list and code_map the folder's path:\n"
            + "".join(out))
