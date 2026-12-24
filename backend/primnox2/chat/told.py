"""What the person said while a reply was being made, besides the message it began with: the answer to a question
Primnox asked on a card, and a note they sent while it worked (kernel/steering.py).

Only the events held these, and nothing that reads a chat reads events. "Which job at the library is it?", "the
evening shelving one": the next message went to the model without it, no summary of a long chat had it, and memory
and the search of earlier chats never saw it (2026-12-24). They are the person's words, so wherever their message is
read they stand below it, in their voice: a reply written that way would be a model answering its own questions.
"""
from __future__ import annotations

import logging

from ..storage import db
from . import ephemeral
from .ephemeral import now_ms

log = logging.getLogger(__name__)

LONGEST = 2_000                 # characters of an answer or a note
LONGEST_QUESTION = 600

_ONE = ("CASE WHEN s.question IS NULL THEN '(While you worked I added: \"' || s.text || '\")'"
        " ELSE '(You asked: \"' || s.question || '\" I said: \"' || s.text || '\")' END")
# The text of `m` (messages) with what else the person said during that turn.
TEXT = ("CASE WHEN m.role = 'user' THEN m.text || coalesce((SELECT group_concat(line, '') FROM (SELECT char(10) || " + _ONE
        + " AS line FROM turn_said s WHERE s.turn_id = m.turn_id ORDER BY s.n)), '') ELSE m.text END")
# The two places where something said is, each as `m` with turn_id, role, text and created_at; `n` puts a turn's in order.
_PLACES = (("messages m", "0"), ("(SELECT s.turn_id, 'user' AS role, " + _ONE + " AS text, s.created_at, s.n FROM turn_said s) m", "m.n"))


def by_chat(wanted: "list[tuple[str, str]]", where: str = "") -> str:
    """SQL that looks through everything said in every chat: conversation_id, then each ("MAX", "of this") of `wanted`.
    Its parameters are given twice. Each place is added up by itself: both as one list, joined with their turns, took
    2.9 seconds on 40,000 messages instead of 0.05."""
    each = " UNION ALL ".join("SELECT t.conversation_id AS chat, " + ", ".join(f"{how}({what}) AS c{i}" for i, (how, what) in enumerate(wanted))
                              + f" FROM {place} JOIN turns t ON t.id = m.turn_id{f' WHERE {where}' if where else ''} GROUP BY t.conversation_id" for place, _n in _PLACES)
    return "SELECT chat, " + ", ".join(f"{how}(c{i})" for i, (how, _) in enumerate(wanted)) + f" FROM ({each}) GROUP BY chat"


def in_chat(where: str = "") -> str:
    """SQL for everything said in one chat, in order: role, text, created_at, turn_id. The chat, then the parameters
    of `where`, and all of that twice."""
    each = " UNION ALL ".join(f"SELECT m.role, m.text, m.created_at, m.turn_id, t.seq_in_conversation AS seq, {n} AS n FROM {place}"
                              f" JOIN turns t ON t.id = m.turn_id WHERE t.conversation_id = ? AND m.role IN ('user', 'assistant'){f' AND ({where})' if where else ''}" for place, n in _PLACES)
    return f"SELECT role, text, created_at, turn_id FROM ({each}) ORDER BY seq, role = 'assistant', n, created_at"


def answered(turn_id: "str | None", question: str, text: str) -> None:
    _keep(turn_id, " ".join((question or "").split())[:LONGEST_QUESTION], text)


def noted(turn_id: "str | None", text: str) -> None:
    _keep(turn_id, None, text)


def _keep(turn_id: "str | None", question: "str | None", text: str) -> None:
    text = (text or "").strip()[:LONGEST]
    if not turn_id or not text:
        return
    try:
        if ephemeral.has_turn(turn_id):             # incognito: in memory, gone with the chat
            have = (ephemeral.turn(turn_id) or {}).get("said") or []
            ephemeral.update_turn(turn_id, said=[*have, {"question": question, "text": text, "created_at": now_ms()}])
            return
        with db.tx() as c:
            c.execute("INSERT INTO turn_said (turn_id, n, question, text, created_at)"
                      " SELECT ?, coalesce(max(n), 0) + 1, ?, ?, ? FROM turn_said WHERE turn_id = ?",
                      (turn_id, question, text, now_ms(), turn_id))
    except Exception:                               # noqa: BLE001 - the reply that asked goes on
        log.warning("what was said during %s was not kept", turn_id, exc_info=True)


def below(said: "list[dict] | None") -> str:
    """The same words as `TEXT` has, for an incognito chat, which has no rows."""
    return "".join(f'\n(You asked: "{s["question"]}" I said: "{s["text"]}")' if s["question"] is not None
                   else f'\n(While you worked I added: "{s["text"]}")' for s in said or [])


def by_turn(conversation_id: str) -> "dict[str, list[dict]]":
    out: "dict[str, list[dict]]" = {}
    for r in db.connect().execute("SELECT s.turn_id, s.question, s.text, s.created_at FROM turn_said s JOIN turns t ON t.id = s.turn_id"
                                  " WHERE t.conversation_id = ? ORDER BY s.turn_id, s.n", (conversation_id,)):
        out.setdefault(r["turn_id"], []).append({"question": r["question"], "text": r["text"], "created_at": r["created_at"]})
    return out


def of_turn(turn_id: "str | None") -> "list[dict]":
    if not turn_id:
        return []
    if ephemeral.has_turn(turn_id):
        return list((ephemeral.turn(turn_id) or {}).get("said") or [])
    return [dict(r) for r in db.connect().execute("SELECT question, text, created_at FROM turn_said WHERE turn_id = ? ORDER BY n", (turn_id,))]


def go_along(old_turn: str, new_turn: str) -> None:
    """The reply broke off and is asked for again: what was answered on the way needn't be asked again. Only then. After
    a whole reply the same question may be just what they want, having pressed the wrong button."""
    if ephemeral.has_turn(new_turn):
        ephemeral.update_turn(new_turn, said=of_turn(old_turn))
        return
    with db.tx() as c:
        copy(c, old_turn, new_turn)


def copy(c, old_turn: str, new_turn: str) -> None:
    """A chat continued elsewhere takes them along."""
    c.execute("INSERT INTO turn_said (turn_id, n, question, text, created_at)"
              " SELECT ?, n, question, text, created_at FROM turn_said WHERE turn_id = ?", (new_turn, old_turn))
