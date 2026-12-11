"""The same message sent twice with one id is answered once."""
from fastapi.testclient import TestClient

from primnox2 import app as server
from primnox2.chat import turns


def test_a_resend_returns_the_first_turn():
    client = TestClient(server.app, base_url="http://127.0.0.1")
    conversation = turns.create_conversation("x")["id"]
    body = {"text": "hello", "client_message_id": "abc"}
    first = client.post(f"/conversations/{conversation}/turns", json=body).json()
    again = client.post(f"/conversations/{conversation}/turns", json=body).json()
    assert again["turn_id"] == first["turn_id"]
    assert len(turns.get_history(conversation)) == 1


def test_without_an_id_or_with_another_one_it_is_a_new_message():
    client = TestClient(server.app, base_url="http://127.0.0.1")
    conversation = turns.create_conversation("y")["id"]
    for body in ({"text": "hi"}, {"text": "hi"}, {"text": "hi", "client_message_id": "other"}):
        assert client.post(f"/conversations/{conversation}/turns", json=body).status_code == 200
    assert len(turns.get_history(conversation)) == 3
