"""The model can find an earlier chat, never from or into incognito."""
from primnox2.chat import turns
from primnox2.tools import builtins
from primnox2.tools.registry import ToolContext


def _ctx(conversation_id):
    ctx = ToolContext.__new__(ToolContext)
    object.__setattr__(ctx, "conversation_id", conversation_id)
    return ctx


def test_an_earlier_chat_is_found_by_topic():
    old = turns.create_conversation("Zebrafinch aquarium shopping")["id"]
    here = turns.create_conversation("Another one about zebrafinch")["id"]
    result = builtins._search_past_chats({"query": "that zebrafinch aquarium"}, _ctx(here))
    assert result["status"] == "success"
    assert "Zebrafinch aquarium shopping" in result["output"]
    assert "Another one about zebrafinch" not in result["output"]
    assert old != here


def test_nothing_found_says_so():
    here = turns.create_conversation("x")["id"]
    result = builtins._search_past_chats({"query": "qqqqunheardof"}, _ctx(here))
    assert result["summary"] == "no matches"


def test_an_incognito_chat_cannot_search():
    secret = turns.create_conversation("Incognito", incognito=True)["id"]
    result = builtins._search_past_chats({"query": "zebrafinch"}, _ctx(secret))
    assert result["status"] == "error"
