"""Study, reached from a chat: whoever decides calls `open_lesson` or `offer_lesson`,
and this keeps track of how its offers went.

WHO DECIDES is not in this file, on purpose. Today it is the model running the
chat: it has a `start_lesson` tool (study/tool.py), and calling it is the
decision, made with the whole conversation in view rather than from keywords.
A separate decider can replace that without touching anything else, by calling
the same two functions.

`open_lesson` puts a `study_open` notice on the turn; the app opens Study on it
with the lesson building while the chat reply is written. `offer_lesson` puts a
`study_offer` notice there; the app shows "Open as a lesson" under the reply.
Either notice's message is the lesson topic. They are ordinary turn notices, so
they are stored with the reply and come back when the chat is reopened, and a
reopened chat never opens Study again.

What stays in code whoever decides, because it is a promise to the person and
not a judgement: nothing in an incognito chat or a Code session, and a chat in
which three offers in a row were turned down (or ignored) stops offering. Asking
plainly still opens. Accepting, or asking plainly, resets the count.
"""
from __future__ import annotations

import logging
import re
import time

from ..chat import turns
from ..storage import db

log = logging.getLogger(__name__)

OPEN_CODE = "study_open"
OFFER_CODE = "study_offer"

# Offers turned down (or ignored) in a row before a chat stops offering.
DECLINE_LIMIT = 3
TOPIC_MAX = 120

# What a topic can't be: a bare pronoun means the model had nothing to name.
_PRONOUN_ONLY = {"it", "this", "that", "these", "those", "them", "something", "anything", "stuff"}


class Refused(Exception):
    """The lesson can't be opened here; the message says why, to the model."""


def clean_topic(raw: str | None) -> str | None:
    """A lesson topic as a short phrase, or None when nothing teachable is left."""
    if not raw:
        return None
    t = " ".join(str(raw).split()).strip(" \t\"'“”‘’`.,:;!?()[]")
    if not t or t.lower() in _PRONOUN_ONLY or not re.search(r"\w", t):
        return None
    if len(t) > TOPIC_MAX:
        t = t[:TOPIC_MAX].rsplit(" ", 1)[0]
    return t[:1].upper() + t[1:] if t[:1].islower() and not re.match(r"[a-z]+[A-Z]", t) else t


def _now() -> int:
    return int(time.time() * 1000)


def _row(conversation_id: str):
    return db.connect().execute(
        "SELECT declines, pending_turn FROM study_chat_offers WHERE conversation_id = ?",
        (conversation_id,)).fetchone()


def declines(conversation_id: str) -> int:
    """Offers turned down in a row, counting one still unanswered."""
    row = _row(conversation_id)
    if row is None:
        return 0
    return int(row["declines"]) + (1 if row["pending_turn"] else 0)


def _write(conversation_id: str, count: int, pending: str | None) -> None:
    with db.tx() as c:
        c.execute(
            "INSERT INTO study_chat_offers (conversation_id, declines, pending_turn, updated_at)"
            " VALUES (?,?,?,?) ON CONFLICT(conversation_id) DO UPDATE SET"
            " declines = excluded.declines, pending_turn = excluded.pending_turn,"
            " updated_at = excluded.updated_at",
            (conversation_id, count, pending, _now()))


def accepted(conversation_id: str) -> None:
    if turns.is_incognito(conversation_id):
        return
    _write(conversation_id, 0, None)


def declined(conversation_id: str) -> None:
    if turns.is_incognito(conversation_id):
        return
    row = _row(conversation_id)
    _write(conversation_id, (int(row["declines"]) if row else 0) + 1, None)


def _offered(conversation_id: str, turn_id: str) -> None:
    # An offer still pending when the next one is made was ignored: that is a no.
    _write(conversation_id, declines(conversation_id), turn_id)


def _is_code_session(conversation_id: str) -> bool:
    try:
        from ..coding import sessions
        return sessions.folder_for(conversation_id) is not None
    except Exception:
        return False


def _check(conversation_id: str | None, turn_id: str | None, topic: str | None) -> str:
    """The cleaned topic, or `Refused` with a reason the model can act on."""
    if not conversation_id or not turn_id:
        raise Refused("There is no chat turn to open a lesson from.")
    if turns.is_incognito(conversation_id):
        raise Refused("This chat is private, so lessons aren't offered here. Answer in the chat.")
    if _is_code_session(conversation_id):
        raise Refused("Lessons aren't available in a Code session. Answer in the chat.")
    cleaned = clean_topic(topic)
    if cleaned is None:
        raise Refused("Name the topic in a few words, like “AVL rotations”.")
    return cleaned


def open_lesson(conversation_id: str | None, turn_id: str | None, topic: str | None) -> str:
    """Open Study on `topic` beside the chat. Returns the cleaned topic, or raises
    `Refused`. Asking plainly resets the decline count."""
    cleaned = _check(conversation_id, turn_id, topic)
    turns.add_notice(turn_id, OPEN_CODE, cleaned)
    accepted(conversation_id)
    return cleaned


def offer_lesson(conversation_id: str | None, turn_id: str | None, topic: str | None) -> str:
    """Put "Open as a lesson" under the reply. Returns the cleaned topic, or raises
    `Refused`, also when this chat has turned down `DECLINE_LIMIT` offers in a row."""
    cleaned = _check(conversation_id, turn_id, topic)
    if declines(conversation_id) >= DECLINE_LIMIT:
        raise Refused("This person has turned down lessons here several times. Don't offer another; "
                      "just answer in the chat. If they ask to be taught, open one.")
    turns.add_notice(turn_id, OFFER_CODE, cleaned)
    _offered(conversation_id, turn_id)
    return cleaned
