"""Editing a message is a retry with new words; attached files go with it."""
from fastapi.testclient import TestClient

from primnox2 import app as server
from primnox2.assets import service as assets
from primnox2.chat import turns


def _client():
    return TestClient(server.app, base_url="http://127.0.0.1")


def test_an_edit_asks_the_new_words_and_keeps_the_old_turn():
    conversation = turns.create_conversation("edit")["id"]
    first = turns.create_turn(conversation, "teh question")["turn_id"]
    new = _client().post(f"/turns/{first}/retry", json={"text": "the question"}).json()
    rows = {t["turn_id"]: t for t in turns.get_history(conversation)}
    assert rows[first]["user_message"]["text"] == "teh question"
    assert rows[new["turn_id"]]["user_message"]["text"] == "the question"
    assert rows[new["turn_id"]]["retry_of"] == first


def test_a_plain_retry_keeps_the_words_and_the_attached_file():
    conversation = turns.create_conversation("files")["id"]
    first = turns.create_turn(conversation, "summarise it")["turn_id"]
    asset = assets.ingest_bytes(b"The capital of France is Paris.", "geo.txt")
    assets.attach(first, asset["id"])
    new = _client().post(f"/turns/{first}/retry").json()
    assert new["text"] == "summarise it"
    assert [a["id"] for a in assets.for_turn(new["turn_id"])] == [asset["id"]]
