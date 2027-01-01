"""What the account has of ours, and what changed here since: rows with no word of anything in them.

A change is written down by the database itself (the triggers in storage/schema.sql), whoever makes it: a chat is renamed in
one place, a fact forgotten in five, and a list of places to remember to tell this would have been wrong by the next feature.
What is applied from the web runs into the same log. It is seen there to say what the account says already, and goes no further.
"""
from __future__ import annotations

import json
import time

from ..storage import db


def now_ms() -> int:
    return int(time.time() * 1000)


# ── whose ────────────────────────────────────────────────────────────────────
def begin(user_id: str, key_name: str) -> bool:
    """From now on this account's. True when everything here has to be looked at once: the first time, after a while in which
    nobody wrote down what changed, or because the web's store was started over and is another one now."""
    with db.tx() as c:
        was = c.execute("SELECT live, key_name FROM sync_accounts WHERE user_id = ?", (user_id,)).fetchone()
        if was is not None and was["live"] and was["key_name"] == key_name:
            return False
        c.execute("UPDATE sync_accounts SET live = 0")
        c.execute("DELETE FROM sync_log")
        if was is not None and was["key_name"] != key_name:
            c.execute("DELETE FROM sync_records WHERE user_id = ?", (user_id,))
            c.execute("DELETE FROM sync_accounts WHERE user_id = ?", (user_id,))
        c.execute("INSERT INTO sync_accounts (user_id, live, key_name) VALUES (?, 1, ?) ON CONFLICT(user_id) DO UPDATE SET live = 1",
                  (user_id, key_name))
        # Everything there is, and everything the account had of ours: what was deleted meanwhile has to be told as well.
        c.execute("INSERT INTO sync_log (id, at) SELECT 'set_' || id, 0 FROM folders UNION ALL SELECT 'set_' || id, 0 FROM memories"
                  " UNION ALL SELECT id, 0 FROM conversations WHERE incognito = 0 UNION ALL SELECT id, 0 FROM turns WHERE completed_at IS NOT NULL"
                  " UNION ALL SELECT 'set_' || id, 0 FROM artifacts")
        c.execute("INSERT INTO sync_log (id, at) SELECT id, 0 FROM sync_records WHERE user_id = ? AND how = 'sent'", (user_id,))
    return True


def end() -> None:
    """Switched off, or signed out: nothing is written down any more. What the account has stays known, for the next time."""
    with db.tx() as c:
        c.execute("UPDATE sync_accounts SET live = 0")
        c.execute("DELETE FROM sync_log")


def live() -> "str | None":
    row = db.connect().execute("SELECT user_id FROM sync_accounts WHERE live = 1").fetchone()
    return row["user_id"] if row else None


def _of(user_id: str, what: str):
    row = db.connect().execute(f"SELECT {what} FROM sync_accounts WHERE user_id = ?", (user_id,)).fetchone()
    return row[0] if row else None


def cursor(user_id: str) -> int:
    return int(_of(user_id, "cursor") or 0)


def reached(user_id: str, at: int) -> None:
    with db.tx() as c:
        c.execute("UPDATE sync_accounts SET cursor = ? WHERE user_id = ?", (int(at), user_id))


def passed_over(user_id: str, yes: bool = True) -> None:
    with db.tx() as c:
        c.execute("UPDATE sync_accounts SET again = ? WHERE user_id = ?", (int(yes), user_id))


def to_read_again(user_id: str) -> bool:
    return bool(_of(user_id, "again"))


def marks(user_id: str) -> dict:
    """The web's own note of how far it read each chat for memory, and of which chats nothing is to be kept."""
    try:
        said = json.loads(_of(user_id, "marks") or "{}")
    except ValueError:
        said = {}
    through, never = (said.get("through"), said.get("never")) if isinstance(said, dict) else (None, None)
    return {"through": {k: v for k, v in through.items() if isinstance(v, int)} if isinstance(through, dict) else {},
            "never": [c for c in never if isinstance(c, str)] if isinstance(never, list) else []}


def keep_marks(user_id: str, said: dict) -> None:
    with db.tx() as c:
        c.execute("UPDATE sync_accounts SET marks = ? WHERE user_id = ?", (json.dumps(said), user_id))


# ── what changed here ────────────────────────────────────────────────────────
def changed() -> int:
    """The last line of the log, 0 when there is nothing."""
    return db.connect().execute("SELECT COALESCE(MAX(n), 0) FROM sync_log").fetchone()[0]


def waiting(after: int = 0) -> "dict[str, int]":
    """Every record that has to be looked at, and when it last changed here. `after`: only those of later lines."""
    return {r["id"]: r["at"] for r in db.connect().execute("SELECT id, MAX(at) AS at FROM sync_log WHERE n > ? GROUP BY id", (after,))}


def looked_at(ids: "list[str]", through: int) -> None:
    """These are done with, as they were at line `through`. One that changed since keeps its later line."""
    with db.tx() as c:
        c.executemany("DELETE FROM sync_log WHERE id = ? AND n <= ?", [(i, through) for i in ids])


def touched(record_id: str) -> None:
    """Something of this record changed that is in no table."""
    if live():
        look_again([record_id])


def look_again(ids: "list[str]") -> None:
    now = now_ms()
    with db.tx() as c:
        c.executemany("INSERT INTO sync_log (id, at) VALUES (?, ?)", [(i, now) for i in ids])


# ── what the account has ─────────────────────────────────────────────────────
def known(user_id: str, record_id: str) -> "dict | None":
    row = db.connect().execute("SELECT * FROM sync_records WHERE user_id = ? AND id = ?", (user_id, record_id)).fetchone()
    return dict(row) if row else None


def keep(user_id: str, rows: "list[tuple]") -> None:
    """(id, chat, time, what it says, how, whether it was written elsewhere) of each."""
    with db.tx() as c:
        c.executemany("INSERT INTO sync_records (user_id, id, conversation_id, ts, says, how, theirs) VALUES (?,?,?,?,?,?,?)"
                      " ON CONFLICT(user_id, id) DO UPDATE SET conversation_id = excluded.conversation_id, ts = excluded.ts, says = excluded.says,"
                      " how = excluded.how, theirs = excluded.theirs", [(user_id, *r) for r in rows])


def waited_for(user_id: str) -> bool:
    """Is a chat here by now that something came for before it?"""
    return db.connect().execute("SELECT 1 FROM sync_records s WHERE s.user_id = ? AND s.how = 'waits' AND EXISTS"
                                " (SELECT 1 FROM conversations c WHERE c.id = s.conversation_id) LIMIT 1", (user_id,)).fetchone() is not None


def wait_no_more(user_id: str) -> None:
    """Everything was read, and these weren't in it: they were deleted there since."""
    with db.tx() as c:
        c.execute("DELETE FROM sync_records WHERE user_id = ? AND how = 'waits' AND EXISTS (SELECT 1 FROM conversations c WHERE c.id = sync_records.conversation_id)", (user_id,))


def drop_turns(user_id: str, conversation_ids: "list[str]") -> None:
    """The server drops a deleted chat's replies by itself."""
    with db.tx() as c:
        c.executemany("DELETE FROM sync_records WHERE user_id = ? AND conversation_id = ? AND id LIKE 'turn!_%' ESCAPE '!'",
                      [(user_id, cid) for cid in conversation_ids])


def drop_chat(user_id: str, conversation_id: str) -> None:
    """As if it had never been sent: it is sent again as a whole."""
    with db.tx() as c:
        c.execute("DELETE FROM sync_records WHERE user_id = ? AND (id = ? OR conversation_id = ?)", (user_id, conversation_id, conversation_id))
        c.execute("INSERT INTO sync_log (id, at) SELECT id, 0 FROM turns WHERE conversation_id = ? AND completed_at IS NOT NULL", (conversation_id,))
        c.execute("INSERT INTO sync_log (id, at) VALUES (?, ?)", (conversation_id, now_ms()))


def of_another(user_id: str, record_id: str) -> bool:
    """Two people on one PC: what is on one's account doesn't go to the other's."""
    return db.connect().execute("SELECT 1 FROM sync_records WHERE id = ? AND user_id <> ? AND how = 'sent' LIMIT 1", (record_id, user_id)).fetchone() is not None


def counts(user_id: str) -> dict:
    """For Settings: how much of it is on the account, and what isn't."""
    out = {"chats": 0, "facts": 0, "here": 0, "large": 0}
    for r in db.connect().execute("SELECT CASE WHEN id LIKE 'conv!_%' ESCAPE '!' THEN 'chats' WHEN id LIKE 'set!_mem!_%' ESCAPE '!' THEN 'facts' ELSE '' END AS what, how,"
                                  " COUNT(*) AS n FROM sync_records r WHERE user_id = ? AND (how <> 'stays' OR EXISTS(SELECT 1 FROM turns t WHERE t.conversation_id = r.id))"
                                  " GROUP BY 1, 2", (user_id,)):         # an empty new chat isn't one that stays
        if r["how"] == "sent" and r["what"]:
            out[r["what"]] += r["n"]
        elif r["how"] == "stays" and r["what"] == "chats":
            out["here"] += r["n"]
        elif r["how"] == "large":
            out["large"] += r["n"]
    return out
