"""Regenerate a reply, or edit the last message and send it again.

Both make a NEW turn (CRS §5.2.3: a terminal turn is never reopened) that
replaces the latest one. The replaced turn stays on disk and in the turn list,
marked, so the screen can offer "1 / 2" versions; it leaves what the model sees,
so the question is never in the history twice.
"""
from __future__ import annotations

import pytest

from primnox2.chat import turns
from primnox2.context import service as context


def _completed(conv: str, text: str, reply: str) -> str:
    t = turns.create_turn(conv, text)
    turns.complete(t["turn_id"], reply)
    return t["turn_id"]


def _history_texts(conv: str) -> list[str]:
    return [m["content"] for m in context.build(conv, "next").messages if m["role"] != "system"]


@pytest.fixture(params=[False, True], ids=["durable", "incognito"])
def conv(request):
    return turns.create_conversation(incognito=request.param)["id"]


def test_regenerate_makes_a_new_turn_with_the_same_text(conv):
    old = _completed(conv, "capital of France?", "Paris.")
    new = turns.regenerate_turn(old)
    assert new["turn_id"] != old and new["text"] == "capital of France?"
    listed = {t["turn_id"]: t for t in turns.get_history(conv)}
    assert listed[new["turn_id"]]["replaces"] == {"turn_id": old, "kind": "regenerate"}
    assert listed[old]["status"] == "completed", "the old turn is kept as it was"


def test_a_replaced_turn_leaves_the_model_s_history(conv):
    old = _completed(conv, "capital of France?", "Paris, obviously.")
    new = turns.regenerate_turn(old)
    turns.complete(new["turn_id"], "Paris.")
    history = _history_texts(conv)
    assert history.count("capital of France?") == 1
    assert "Paris, obviously." not in history and "Paris." in history


def test_edit_sends_the_new_text_and_replaces_the_old(conv):
    old = _completed(conv, "capital of Frnace?", "Did you mean France?")
    new = turns.edit_turn(old, "capital of France?")
    assert new["text"] == "capital of France?"
    turns.complete(new["turn_id"], "Paris.")
    history = _history_texts(conv)
    assert "capital of Frnace?" not in history and "capital of France?" in history
    listed = {t["turn_id"]: t for t in turns.get_history(conv)}
    assert listed[new["turn_id"]]["replaces"]["kind"] == "edit"


def test_only_the_latest_turn_can_be_replaced(conv):
    first = _completed(conv, "one", "1")
    _completed(conv, "two", "2")
    with pytest.raises(ValueError):
        turns.regenerate_turn(first)
    with pytest.raises(ValueError):
        turns.edit_turn(first, "uno")


def test_a_running_turn_cannot_be_replaced(conv):
    live = turns.create_turn(conv, "still thinking")
    with pytest.raises(ValueError):
        turns.regenerate_turn(live["turn_id"])


def test_edit_needs_text(conv):
    old = _completed(conv, "hi", "hello")
    with pytest.raises(ValueError):
        turns.edit_turn(old, "   ")


def test_retrying_a_failed_regeneration_keeps_the_version_chain(conv):
    old = _completed(conv, "q", "a")
    failed = turns.regenerate_turn(old)
    turns.fail(failed["turn_id"], "provider_error", "boom", True)
    retried = turns.retry_turn(failed["turn_id"])
    listed = {t["turn_id"]: t for t in turns.get_history(conv)}
    assert listed[retried["turn_id"]]["replaces"] == {"turn_id": failed["turn_id"], "kind": "regenerate"}
    turns.complete(retried["turn_id"], "a again")
    assert _history_texts(conv).count("q") == 1


def test_unknown_turn_is_a_key_error():
    with pytest.raises(KeyError):
        turns.regenerate_turn("turn_does_not_exist")


def test_api_refuses_an_earlier_turn_and_a_blank_edit():
    from fastapi.testclient import TestClient
    from primnox2.app import app
    conv = turns.create_conversation()["id"]
    first = _completed(conv, "one", "1")
    last = _completed(conv, "two", "2")
    with TestClient(app) as c:
        assert c.post(f"/turns/{first}/regenerate").status_code == 409
        assert c.post(f"/turns/{last}/edit", json={"text": "  "}).status_code == 400
        assert c.post("/turns/turn_nope/regenerate").status_code == 404
