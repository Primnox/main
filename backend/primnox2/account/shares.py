"""Chats shared by a link, on the desktop: the key of each, kept on this PC so that the link can be copied again and what is in it
renewed (frontend/src/lib/shareChat.ts).

Primnox's server has a sealed copy and the link's number (web/server/src/shares.ts). What opens it is in the link and in this table:
nothing here gives it to a request that goes there.
"""
from __future__ import annotations

import re
import time

from ..storage import db

ID, KEY, CHAT = re.compile(r"[A-Za-z0-9_-]{22}"), re.compile(r"[A-Za-z0-9_-]{43}"), re.compile(r"[\w-]{1,80}")
WHAT = ("all", "last")


def keep(share_id: str, conversation_id: str, key: object, what: object) -> None:
    if not (ID.fullmatch(share_id) and CHAT.fullmatch(conversation_id) and isinstance(key, str) and KEY.fullmatch(key)):
        return
    with db.tx() as c:
        c.execute("INSERT OR REPLACE INTO share_keys (id, conversation_id, key, what, created_at) VALUES (?,?,?,?,?)",
                  (share_id, conversation_id, key, what if what in WHAT else "all", int(time.time() * 1000)))


def renewed(share_id: str, what: object) -> None:
    if what in WHAT:
        with db.tx() as c:
            c.execute("UPDATE share_keys SET what = ? WHERE id = ?", (what, share_id))


def forget(share_id: "str | None" = None, conversation_id: "str | None" = None) -> None:
    with db.tx() as c:
        c.execute("DELETE FROM share_keys WHERE id = ? OR conversation_id = ?", (share_id, conversation_id))


def with_keys(shares: list) -> list[dict]:
    """The server's list, each with its key if this PC made it."""
    mine = {r["id"]: r for r in db.connect().execute("SELECT id, key, what FROM share_keys")}
    return [{**s, "key": mine[s["id"]]["key"], "what": mine[s["id"]]["what"]} if s.get("id") in mine else s
            for s in shares if isinstance(s, dict)]
