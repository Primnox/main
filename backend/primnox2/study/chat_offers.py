"""Study, reached from a chat: the trigger `cognition/teaching.py` decides, and
this keeps track of how its offers went.

A turn that asked plainly to be taught gets a `study_open` notice before the
model starts; the app opens Study on it. A turn whose reply taught gets a
`study_offer` notice after it; the app puts "Open as a lesson" under the reply.
Either notice's message is the lesson topic. They are ordinary turn notices,
so they are stored with the reply and come back when the chat is reopened.

Declines are counted per chat, so a person who keeps saying no stops being
asked. Accepting, or asking plainly, resets the count.
"""
from __future__ import annotations

import logging
import time

from ..chat import turns
from ..cognition import teaching
from ..storage import db

log = logging.getLogger(__name__)

OPEN_CODE = "study_open"
# Turns where the model already opened Study, so they get no offer as well.
_opened_turns: set[str] = set()
OFFER_CODE = "study_offer"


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
            # A chat deleted while its offer was still on screen has nothing left to count.
            " SELECT ?,?,?,? WHERE EXISTS (SELECT 1 FROM conversations WHERE id = ?)"
            " ON CONFLICT(conversation_id) DO UPDATE SET"
            " declines = excluded.declines, pending_turn = excluded.pending_turn,"
            " updated_at = excluded.updated_at",
            (conversation_id, count, pending, _now(), conversation_id))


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


def _recent_texts(messages: list) -> list[str]:
    out: list[str] = []
    for m in messages[-7:-1]:
        if not isinstance(m, dict) or m.get("role") not in ("user", "assistant"):
            continue
        content = m.get("content")
        if isinstance(content, str):
            out.append(content)
    return out


def open_lesson(conversation_id: str, turn_id: str, topic: str) -> bool:
    """The model decided this turn should be a lesson. Emits `study_open`; False
    where Study does not belong (incognito, a Code session)."""
    if turns.is_incognito(conversation_id) or _is_code_session(conversation_id):
        return False
    if turn_id not in _opened_turns:
        _opened_turns.add(turn_id)
        turns.add_notice(turn_id, OPEN_CODE, topic)
        accepted(conversation_id)
    return True


def on_reply(conversation_id: str, turn_id: str, user_text: str, reply: str, *,
             incognito: bool, messages: list | None = None) -> str | None:
    """After the reply, before the turn completes. Emits `study_offer` and
    returns the topic when the reply taught. Never raises."""
    try:
        opened = turn_id in _opened_turns
        _opened_turns.discard(turn_id)
        if incognito:
            return None
        d = teaching.decide_reply(
            user_text, reply, incognito=incognito,
            code_session=_is_code_session(conversation_id),
            declines=declines(conversation_id), opened=opened,
            coding_chat=teaching.is_coding_chat(_recent_texts(messages or [])))
        if d.mode != teaching.OFFER or not d.topic:
            return None
        turns.add_notice(turn_id, OFFER_CODE, d.topic)
        _offered(conversation_id, turn_id)
        return d.topic
    except Exception:
        log.exception("study trigger failed on reply for turn %s", turn_id)
        return None
