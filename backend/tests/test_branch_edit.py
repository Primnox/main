"""Editing an older message opens a new chat up to that point."""
import pytest
from fastapi.testclient import TestClient

from conftest import run_turn, wait_for_turn
from primnox2 import app as server
from primnox2.chat import turns
from primnox2.models import gateway


def _texts(conversation_id):
    return [t["user_message"]["text"] for t in turns.get_history(conversation_id)]


def test_the_new_chat_has_what_came_before_and_the_original_is_untouched(monkeypatch):
    monkeypatch.setattr(gateway, "stream_completion", lambda m, *a, **k: iter(["ok."]))
    source = turns.create_conversation("branching")["id"]
    ids = []
    for words in ("one", "two", "three"):
        ids.append(run_turn(source, words))
        wait_for_turn(ids[-1])

    client = TestClient(server.app, base_url="http://127.0.0.1")
    new = client.post(f"/turns/{ids[1]}/branch", json={"text": "two, but better"}).json()
    wait_for_turn(new["turn_id"])

    assert new["conversation_id"] != source
    assert _texts(new["conversation_id"]) == ["one", "two, but better"]
    assert turns.get_history(new["conversation_id"])[0]["assistant_message"]["text"] == "ok."
    assert _texts(source) == ["one", "two", "three"]


def test_incognito_and_unknown_turns_are_refused():
    secret = turns.create_conversation("x", incognito=True)["id"]
    turn = turns.create_turn(secret, "hush")["turn_id"]
    with pytest.raises(ValueError):
        turns.branch_before(turn)
    with pytest.raises(KeyError):
        turns.branch_before("turn_nope")
