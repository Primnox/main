"""What the person writes, wherever they write it: a message, an edit, a word in the middle of the work, an answer on a card.

"From now on keep it short", "don't save this" and "never mention riya again" were heard in a message, and passed over where
they were typed while Primnox was working or in answer to its question (2026-12-24)."""
from __future__ import annotations


def _before(conversation_id: str, turn_id: str, most: int = 3) -> "list[str]":
    """Their last messages in this chat before this one, the newest first."""
    from ..storage import db
    return [r["text"] or "" for r in db.connect().execute(
        "SELECT m.text FROM messages m JOIN turns t ON t.id = m.turn_id WHERE t.conversation_id = ? AND m.role = 'user' AND t.id != ? ORDER BY t.seq_in_conversation DESC LIMIT ?", (conversation_id, turn_id, most))]


def person(conversation_id: "str | None", turn_id: str, text: str = "", button: "str | None" = None) -> None:
    """How they like to be answered (likes.py), before the reply is written, so that it holds from this one on; and what is
    to be left alone or not kept (kept_out.py), at once. Not in a chat that keeps nothing."""
    from ..chat import guest, turns
    from . import kept_out, lately, likes, renamed
    if not conversation_id or turns.memory_is_off(conversation_id):
        return
    if guest.typing(conversation_id, turn_id):
        return                                      # "hi, this is his sister": her wishes are hers, not his
    likes.notice(text, turns.message_before(turn_id) if text else "", button=button, chat=conversation_id)
    if kept_out.asked(text):
        kept_out.chat(conversation_id)
    kept_out.heard(text, _before(conversation_id, turn_id) if text else [])
    renamed.heard(text, turns.reply_before(turn_id) if text else "")
    if text:
        lately.soon(conversation_id)            # now, and again when the reply is there: it may never come
