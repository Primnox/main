"""Every message that matches, one by one: what Search lists when it is asked for more than a name (GET /search/messages).

Search had listed chats that have the words somewhere in them. To the question "where did we talk about it" the answer is
the message, who wrote it and when, all of them, counted, and a way there. The filters are read from what is typed by the
screen (frontend/src/lib/searchFilters.ts), which knows the person's day and the names of their chats; here they are plain.

What was said on a card or in a note while a reply was made counts as said (told.py). A question asked again with other
words stands once, as it does in the chat. Incognito chats are never stored, so never found.
"""
from __future__ import annotations

import json

from ..storage import db
from . import told, words
from .turns import in_words

PAGE = 25
MOST = 100
HAS = ("file", "image", "link", "code", "artifact")
SORTS = ("new", "old", "best")
_AROUND = 280                   # characters of a message shown round the words

_FILES = "SELECT 1 FROM turn_assets ta JOIN assets a ON a.id = ta.asset_id WHERE ta.turn_id = m.turn_id"
_WITH = {
    "file": f"(m.role = 'user' AND EXISTS ({_FILES}))",
    "image": f"(m.role = 'user' AND EXISTS ({_FILES} AND a.kind IN ('image', 'screenshot')))",
    "link": "(m.text LIKE '%http://%' OR m.text LIKE '%https://%')",
    "code": "m.text LIKE '%```%'",
    "artifact": "(m.role = 'assistant' AND EXISTS (SELECT 1 FROM artifact_versions v WHERE v.created_by_turn_id = m.turn_id))",
}
# A card is kept as the JSON it was written in. Found by the words of that ("title", "text"), every chat with one matched.
_CARD = "(instr(m.text, '```') OR instr(m.text, '~~~') OR ltrim(m.text) GLOB '[[{]*')"


def messages(q: str = "", *, who: str = "", places: "list[str] | None" = None, kinds: "list[str] | None" = None,
             has: "list[str] | None" = None, after: "int | None" = None, before: "int | None" = None, pinned: bool = False,
             sort: str = "new", offset: int = 0, limit: int = PAGE) -> dict:
    """{total, results}. `who` is "me" or "primnox"; `kinds` of "chats" and "code", and `places`, ids of chats and
    sessions, say where, either being enough; `after` and `before` are moments in milliseconds."""
    wanted, whole = words.terms(q), words.phrase(q)
    where, given = ["t.conversation_id = c.id", "m.text <> ''", "m.role IN ('user', 'assistant')", "c.incognito = 0",
                    # A question that was asked again: the chat shows the newer one.
                    "NOT EXISTS (SELECT 1 FROM turns r WHERE r.retry_of_turn_id = t.id AND r.status <> 'failed')"], []
    for term in wanted:
        # The name of a file that came with it is part of what was sent.
        where.append(f"({words.says('m.text', term)} OR (m.role = 'user' AND EXISTS ({_FILES} AND {words.says('a.original_name', term)})))")
        given += [words.like(term)] * 2
    if who in ("me", "primnox"):
        where.append("m.role = ?")
        given.append("user" if who == "me" else "assistant")
    if places or kinds:
        spots = [{"chats": "s.folder IS NULL", "code": "s.folder IS NOT NULL"}[k] for k in kinds or [] if k in ("chats", "code")]
        if places:
            spots.append("c.id IN (SELECT value FROM json_each(?))")
            given.append(json.dumps(places))
        where.append(f"({' OR '.join(spots) or '0'})")
    where += [_WITH[h] for h in dict.fromkeys(has or []) if h in _WITH]
    for moment, sign in ((after, ">="), (before, "<")):
        if moment is not None:
            where.append(f"m.created_at {sign} ?")
            given.append(moment)
    if pinned:
        where.append("c.pinned_at IS NOT NULL")

    together = words.says("m.text", whole) if whole else "0"
    each = " UNION ALL ".join(
        f"SELECT m.created_at, t.seq_in_conversation AS seq, {n} AS n, m.role, m.turn_id, {together} AS whole,"
        f" CASE WHEN {_CARD} THEN m.text END AS card, {place_id} AS place"
        f" FROM {place} JOIN turns t ON t.id = m.turn_id JOIN conversations c ON c.id = t.conversation_id"
        f" LEFT JOIN code_sessions s ON s.conversation_id = c.id WHERE {' AND '.join(where)}"
        for place_id, (place, n) in enumerate(told._PLACES))
    params = [*([words.like(whole)] if whole else []), *given]
    rows = [r for r in map(tuple, db.connect().execute(each, params * 2)) if r[6] is None or _really(r[6], wanted)]
    # Of one moment, the question before its answer.
    order = lambda r: (r[0], r[1], r[3] == "assistant", r[2])       # noqa: E731
    rows.sort(key=order, reverse=sort != "old")
    if sort == "best":
        rows.sort(key=lambda r: not r[5])                           # stable: the newest first within each
    offset, limit = max(0, offset), max(1, min(limit, MOST))
    return {"total": len(rows), "offset": offset,
            "results": [_shown(r[7], r[4], r[3], r[2], q) for r in rows[offset:offset + limit]]}


def _really(text: str, wanted: "list[str]") -> bool:
    """A message with a block in it: do the words stand in what is read, not only in how a card is written?"""
    said = in_words(text)
    return said == text or not wanted or words.has_all(said, wanted)


def _shown(place: int, turn_id: str, role: str, n: int, q: str) -> dict:
    source, column = told._PLACES[place]
    r = db.connect().execute(
        f"SELECT m.text, m.created_at, c.id, c.title, c.archived_at, s.folder FROM {source} JOIN turns t ON t.id = m.turn_id"
        " JOIN conversations c ON c.id = t.conversation_id LEFT JOIN code_sessions s ON s.conversation_id = c.id"
        f" WHERE m.turn_id = ? AND m.role = ? AND {column} = ?", (turn_id, role, n)).fetchone()
    text = in_words(r["text"])
    files = [dict(f) for f in db.connect().execute(
        "SELECT a.id, a.original_name AS name, a.kind FROM turn_assets ta JOIN assets a ON a.id = ta.asset_id WHERE ta.turn_id = ?"
        " ORDER BY a.created_at", (turn_id,))] if role == "user" and not place else []
    return {"turn_id": turn_id, "role": role, "text": _around(text, q), "created_at": r["created_at"], "files": files,
            "conversation_id": r["id"], "title": r["title"], "archived": r["archived_at"] is not None, "folder": r["folder"]}


def _around(text: str, q: str) -> str:
    flat = " ".join(text.split())
    _line, needle = words.best_line([flat], q)
    at = max(0, flat.lower().find(needle)) if needle else 0
    # From its beginning where the words are near it: a message is easiest known by how it starts.
    start = 0 if at + len(needle) <= _AROUND else max(0, at - _AROUND // 3)
    end = min(len(flat), start + _AROUND)
    return ("…" if start else "") + flat[start:end] + ("…" if end < len(flat) else "")
