"""What the Privacy Mirror knows of the messages of a chat, kept with them.

Each request sends the whole conversation, and the Mirror remembered what it had read only
while Primnox ran. So the first message after a restart waited for all of it to be read
again: 41 s for 16 turns, 27,000 characters, on four cores (2026-12-23), and a model that
holds a million tokens is sent chats fifty times as long. Nearly all of that is the
model's own replies.

Two things are kept, in the encrypted database, beside the message and gone with it:
- that a reply was written by a hosted model that saw stand-ins, and where the details
  they stood for are in it. There is nobody else in it, so it needs no reading
  (mirror.ScrubSession.scrub_reply);
- for any other message, where something was found and what kind of thing. Not the words.

Each goes by a hash of the exact text, so a message that is changed, cut or sent with a
note is read like a new one. Incognito chats have no rows here, as they have none anywhere.
"""
from __future__ import annotations

import json
import logging

from ..storage import db
from . import mirror

log = logging.getLogger("primnox2.privacy")

HOST = "host"


def put_back(sent: list[tuple[str, str]]) -> None:
    """Before a request: tell the Mirror what is known of these (message id, text as sent)."""
    if not sent:
        return
    texts = dict(sent)
    marks = ",".join("?" * len(texts))
    try:
        rows = db.connect().execute(
            f"SELECT message_id, of, by, finds FROM message_reads WHERE message_id IN ({marks})", tuple(texts)).fetchall()
    except Exception:                                          # noqa: BLE001 - then it is read again
        log.warning("what is known of earlier messages could not be read", exc_info=True)
        return
    for r in rows:
        text = texts[r["message_id"]]
        if mirror.text_hash(text) != r["of"]:
            continue
        if r["by"] == HOST:
            mirror.written_by_hosted_model(text, json.loads(r["finds"]))
        elif r["by"] == mirror.RULES:
            mirror.remember(text, json.loads(r["finds"]))


def keep(sent: list[tuple[str, str]]) -> None:
    """After a reply: keep what was found in these, where it isn't kept yet. Reads nothing itself."""
    if not sent:
        return
    try:
        conn = db.connect()
        marks = ",".join("?" * len(sent))
        have = {(r["message_id"], r["of"]) for r in conn.execute(
            f"SELECT message_id, of FROM message_reads WHERE message_id IN ({marks}) AND by IN (?, ?)",
            (*(i for i, _ in sent), HOST, mirror.RULES)).fetchall()}
        rows = []
        for message_id, text in sent:
            of = mirror.text_hash(text)
            if (message_id, of) not in have and (finds := mirror.found_in(text)) is not None:
                rows.append((message_id, of, mirror.RULES, json.dumps(finds)))
        _write(rows)
    except Exception:                                          # noqa: BLE001 - a reply never fails for this
        log.warning("what was found in earlier messages could not be kept", exc_info=True)


def by_a_hosted_model(turn_id: str, text: str, hidden: dict[str, str]) -> None:
    """`text`, the finished reply of `turn_id`, is a hosted model's that saw stand-ins for `hidden` (detail: label)."""
    finds = mirror.standing_in(text, hidden)
    mirror.written_by_hosted_model(text, finds)
    try:
        row = db.connect().execute(
            "SELECT id, text FROM messages WHERE turn_id = ? AND role = 'assistant'", (turn_id,)).fetchone()
        if row is not None and row["text"] == text:
            _write([(row["id"], mirror.text_hash(text), HOST, json.dumps(finds))])
    except Exception:                                          # noqa: BLE001
        log.warning("who wrote the reply of %s could not be kept", turn_id, exc_info=True)


def _write(rows: list[tuple]) -> None:
    if not rows:
        return
    with db.tx() as c:
        # Only while the message is there: it may have been deleted meanwhile.
        c.executemany(
            "INSERT INTO message_reads (message_id, of, by, finds)"
            " SELECT ?1, ?2, ?3, ?4 WHERE EXISTS (SELECT 1 FROM messages WHERE id = ?1)"
            " ON CONFLICT(message_id) DO UPDATE SET of = excluded.of, by = excluded.by, finds = excluded.finds", rows)
