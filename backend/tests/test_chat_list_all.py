"""The sidebar list is not cut off at the newest hundred chats."""
from fastapi.testclient import TestClient

from primnox2 import app as server
from primnox2.chat import turns


def test_more_than_a_hundred_chats_are_all_listed():
    made = {turns.create_conversation(f"chat {i}")["id"] for i in range(105)}
    client = TestClient(server.app, base_url="http://127.0.0.1")
    listed = {c["id"] for c in client.get("/conversations").json()["conversations"]}
    assert made <= listed
