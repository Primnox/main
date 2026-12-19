"""Deleting a chat, incognito or not, drops what it established from memory too."""
from primnox2.chat import turns
from primnox2.cognition import session as session_context


def test_a_deleted_chats_context_is_not_kept_in_memory():
    conv = turns.create_conversation(title="Trip")
    cid = conv["id"] if isinstance(conv, dict) else conv
    session_context.for_conversation(cid)
    assert cid in session_context._sessions
    turns.delete_conversation(cid)
    assert cid not in session_context._sessions


def test_a_closed_incognito_chats_context_is_not_kept_either():
    conv = turns.create_conversation(title="Private", incognito=True)
    cid = conv["id"] if isinstance(conv, dict) else conv
    session_context.for_conversation(cid, persistent=False)
    turns.delete_conversation(cid)
    assert cid not in session_context._sessions
