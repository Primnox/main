"""Rewind: put the files Primnox changed back the way they were.

Every code_edit and code_write stores the file's bytes before and after
(code_checkpoints). Rewinding to a request restores each file to what it held
before the first change made at or after that request.

A file is restored only while it still holds exactly what Primnox last wrote
to it. If it changed since (the person edited it, a command rewrote it), it is
reported as a conflict and left alone: rewinding must never throw away work
it did not make. Of what commands (code_run) change, only the files are
recorded that Auto mode lets one throw away without asking (`keep`); the
rest can't be rewound, and the result says so.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

from ..storage import db

MAX_CHECKPOINT_BYTES = 2_000_000
# In place of what a file held afterwards: it is gone.
GONE = b"\0primnox: gone\0"


def record(conversation_id: str | None, turn_id: str | None, path: str,
           before: bytes | None, after: bytes) -> None:
    if not conversation_id:
        return
    if len(after) > MAX_CHECKPOINT_BYTES or (before and len(before) > MAX_CHECKPOINT_BYTES):
        return
    with db.tx() as c:
        c.execute("INSERT INTO code_checkpoints (conversation_id, turn_id, path, before, after, created_at)"
                  " VALUES (?,?,?,?,?,?)",
                  (conversation_id, turn_id, path, before, after, int(time.time() * 1000)))


def keep(conversation_id: str, turn_id: str, folder: Path, files: "list[str]") -> "list[int]":
    """Copies of files a command is about to throw away. Raises when one can't be read: then it is not to run unasked."""
    held = [(rel, (Path(folder) / rel).read_bytes()) for rel in files]
    now = int(time.time() * 1000)
    with db.tx() as c:
        return [c.execute("INSERT INTO code_checkpoints (conversation_id, turn_id, path, before, after, created_at) VALUES (?,?,?,?,?,?)",
                          (conversation_id, turn_id, rel, before, GONE, now)).lastrowid for rel, before in held]


def settle(folder: Path, ids: "list[int]") -> int:
    """After the command: what became of them. A file it left as it was needs no copy. Returns how many it changed."""
    changed = 0
    with db.tx() as c:
        for i in ids:
            row = c.execute("SELECT path, before FROM code_checkpoints WHERE id = ?", (i,)).fetchone()
            if row is None:
                continue
            there = Path(folder) / row["path"]
            try:
                now = there.read_bytes() if there.is_file() else None
            except OSError:
                now = None
            if now == row["before"]:
                c.execute("DELETE FROM code_checkpoints WHERE id = ?", (i,))
                continue
            changed += 1
            if now is not None and len(now) <= MAX_CHECKPOINT_BYTES:
                c.execute("UPDATE code_checkpoints SET after = ? WHERE id = ?", (now, i))
    return changed


def made_here(conversation_id: "str | None", folder: Path, rel: str) -> bool:
    """Whether this session made the file and nobody has touched it since: then there is nothing in it but its own."""
    if not conversation_id:
        return False
    rows = db.connect().execute("SELECT before, after FROM code_checkpoints WHERE conversation_id = ? AND path = ? ORDER BY id",
                                (conversation_id, rel)).fetchall()
    try:
        return bool(rows) and rows[0]["before"] is None and (Path(folder) / rel).read_bytes() == rows[-1]["after"]
    except OSError:
        return False


def _rows_from(conversation_id: str, turn_id: str) -> list:
    """Checkpoints of `turn_id` and every later request, oldest first."""
    conn = db.connect()
    seq = conn.execute("SELECT seq_in_conversation FROM turns WHERE id = ? AND conversation_id = ?",
                       (turn_id, conversation_id)).fetchone()
    if seq is None:
        raise ValueError("That request isn't in this session.")
    return conn.execute(
        "SELECT cp.id, cp.path, cp.before, cp.after FROM code_checkpoints cp"
        " JOIN turns t ON t.id = cp.turn_id"
        " WHERE cp.conversation_id = ? AND t.seq_in_conversation >= ? ORDER BY cp.id",
        (conversation_id, seq[0])).fetchall()


def _plan(folder: Path, rows) -> list[dict]:
    """One entry per file: what to restore it to, and whether that is safe."""
    first: dict[str, bytes | None] = {}
    last: dict[str, bytes] = {}
    for r in rows:
        first.setdefault(r["path"], r["before"])
        last[r["path"]] = r["after"]
    root = Path(os.path.realpath(folder))
    out = []
    for rel, before in first.items():
        # A file in a folder added to the session is recorded by its full, real
        # path. It is put back only while that path still leads to itself: a
        # link put there since must not send the write somewhere else.
        recorded = Path(rel)
        target = Path(os.path.realpath(root / rel))
        kept = target == recorded if recorded.is_absolute() else root in target.parents
        if not kept:
            continue
        current = target.read_bytes() if target.is_file() else None
        gone = last[rel] == GONE
        if gone and current == before:
            continue                                # the command was stopped before it got to it
        out.append({"path": rel, "target": target, "before": before,
                    "action": "delete" if before is None else "restore",
                    "conflict": current is not None if gone else current != last[rel]})
    return out


def preview(folder: Path, conversation_id: str, turn_id: str) -> dict:
    plan = _plan(folder, _rows_from(conversation_id, turn_id))
    return {"files": [{"path": p["path"], "action": p["action"], "conflict": p["conflict"]} for p in plan]}


def rewind(folder: Path, conversation_id: str, turn_id: str, force: bool = False) -> dict:
    """Restore the files; with `force`, conflicting files are restored too."""
    rows = _rows_from(conversation_id, turn_id)
    restored, skipped = [], []
    for p in _plan(folder, rows):
        if p["conflict"] and not force:
            skipped.append(p["path"])
            continue
        if p["before"] is None:
            if p["target"].is_file():
                p["target"].unlink()
        else:
            p["target"].parent.mkdir(parents=True, exist_ok=True)
            p["target"].write_bytes(p["before"])
        restored.append(p["path"])
    if rows:
        ids = [r["id"] for r in rows if r["path"] in restored]
        if ids:
            with db.tx() as c:
                c.executemany("DELETE FROM code_checkpoints WHERE id = ?", [(i,) for i in ids])
    return {"restored": restored, "skipped": skipped}


def turns_with_changes(conversation_id: str) -> list[str]:
    rows = db.connect().execute("SELECT DISTINCT turn_id FROM code_checkpoints WHERE conversation_id = ?",
                                (conversation_id,)).fetchall()
    return [r["turn_id"] for r in rows if r["turn_id"]]
