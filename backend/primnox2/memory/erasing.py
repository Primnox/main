"""What was forgotten is erased, a month later or at once.

"Forget that" only marked a fact. Its words stayed in the database for good, with a copy in the log of what replaced what, and
went into every backup; "Forget all" the same. The chat said that it could be put back on the Memory screen, where nothing
listed it (2026-12-24). So it is listed there for `KEEP_DAYS`, with a way back and one to erase it now, and then it is gone:
the row, its place in the log, what a model judged of it, and the folder that held nothing else.

What is left is a mark nobody can read, made of its words with a secret of this PC: with it the same thing goes on being kept
out of what is brought up from old chats (kept_out.py).
"""
from __future__ import annotations

import hashlib
import json
import logging
import secrets
from functools import lru_cache

from ..storage import db

log = logging.getLogger(__name__)

KEEP_DAYS, MOST = 30, 200
_DAY_MS = 86_400_000


def listed(now_ms: "int | None" = None) -> "list[dict]":
    """What was forgotten and can still be put back, the newest first. Of a fact that was changed over time the last one."""
    from . import service
    now = now_ms or service.now_ms()
    return [{"id": r["id"], "text": r["text"], "at": r["deleted_at"], "until": r["deleted_at"] + KEEP_DAYS * _DAY_MS} for r in db.connect().execute(
        "SELECT m.id, m.text, m.deleted_at FROM memories m LEFT JOIN memories n ON n.id = m.superseded_by WHERE m.deleted_at > ? AND (n.id IS NULL OR n.deleted_at IS NULL)"
        " ORDER BY m.deleted_at DESC, m.created_at DESC LIMIT ?", (now - KEEP_DAYS * _DAY_MS, MOST))]


def _salt() -> bytes:
    row = db.connect().execute("SELECT value FROM settings WHERE key = 'memory.mark_salt'").fetchone()
    if row is None:
        with db.tx() as c:
            c.execute("INSERT INTO settings (key, value, updated_at) VALUES ('memory.mark_salt', ?, 0) ON CONFLICT(key) DO NOTHING", (json.dumps(secrets.token_hex(16)),))
        row = db.connect().execute("SELECT value FROM settings WHERE key = 'memory.mark_salt'").fetchone()
    return str(json.loads(row["value"])).encode()


@lru_cache(maxsize=65_536)
def _mark(word: str, salt: bytes) -> str:
    return hashlib.sha256(salt + word.encode()).hexdigest()[:10]


def marks_of(stems) -> "frozenset[str]":
    salt = _salt()
    return frozenset(_mark(w, salt) for w in stems)


def marks() -> "list[frozenset[str]]":
    """Of everything that was erased, for kept_out.py."""
    return [frozenset(json.loads(r["marks"])) for r in db.connect().execute("SELECT marks FROM memory_erased ORDER BY at_ms DESC LIMIT 1000")]


def erase(ids: "list[str] | None" = None) -> int:
    """These for good, or all that was forgotten. Only what was forgotten: a fact that stands is never erased by this."""
    from . import kept_out, service
    conn = db.connect()
    rows = [dict(r) for r in conn.execute("SELECT id, text, superseded_by, deleted_at FROM memories WHERE deleted_at IS NOT NULL")]
    if ids is not None:
        # With one of them the versions it had replaced, which were forgotten with it.
        want = set(ids)
        while more := {r["id"] for r in rows if r["superseded_by"] in want} - want:
            want |= more
        rows = [r for r in rows if r["id"] in want]
    if not rows:
        return 0
    gone, now = {r["id"] for r in rows}, service.now_ms()
    kept = [m for r in rows if len(m := service._stems(r["text"], drop_stop=True) - kept_out._FORM) >= 2]
    sealed = [json.dumps(sorted(marks_of(m))) for m in kept]
    with db.write_lock:
        conn.execute("PRAGMA secure_delete = ON")          # the bytes too, not only the row
        try:
            with db.tx() as c:
                after = {r["id"]: r["superseded_by"] for r in rows}
                for old in gone:                        # what stood before it goes on to what came after
                    then, seen = after[old], {old}
                    while then in gone and then not in seen:
                        seen.add(then)
                        then = after[then]
                    c.execute("UPDATE memories SET superseded_by = ? WHERE superseded_by = ?", (None if then in gone else then, old))
                folders = {r["folder_id"] for i in gone for r in c.execute("SELECT folder_id FROM memory_filing WHERE memory_id = ?", (i,))}
                for i in gone:
                    c.execute("DELETE FROM memory_verifications WHERE new_id = ? OR old_id = ?", (i, i))
                    c.execute("DELETE FROM memory_actions WHERE memory_id = ? OR detail LIKE ?", (i, f'%"{i}"%'))
                    c.execute("DELETE FROM memories WHERE id = ?", (i,))
                for f in folders:                       # "Kiran", with nothing about him in it
                    if c.execute("SELECT 1 FROM memory_filing WHERE folder_id = ? LIMIT 1", (f,)).fetchone() is None and c.execute("SELECT 1 FROM memory_folders WHERE id = ? AND type != 'speaker'", (f,)).fetchone():
                        c.execute("DELETE FROM memory_actions WHERE folder_id = ?", (f,))
                        c.execute("DELETE FROM memory_folders WHERE id = ?", (f,))
                c.executemany("INSERT INTO memory_erased (marks, at_ms) VALUES (?, ?)", [(m, now) for m in sealed])
        finally:
            conn.execute("PRAGMA secure_delete = OFF")
    return len(gone)


def clear_out(now_ms: "int | None" = None) -> int:
    """Erase what was forgotten more than `KEEP_DAYS` ago. At each start, and whenever something is forgotten."""
    from . import service
    try:
        old = [r["id"] for r in db.connect().execute("SELECT id FROM memories WHERE deleted_at <= ?", ((now_ms or service.now_ms()) - KEEP_DAYS * _DAY_MS,))]
        return erase(old) if old else 0
    except Exception:                                   # noqa: BLE001 - next time, then
        log.warning("could not erase what was forgotten", exc_info=True)
        return 0
