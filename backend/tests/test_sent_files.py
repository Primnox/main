"""The files a request was sent with reach the screen with it, and again when the chat is opened (app._file_row)."""
from fastapi.testclient import TestClient

from primnox2 import app as main


def test_a_sent_file_says_what_it_is_and_how_large():
    client = TestClient(main.app)
    chat = client.post("/conversations", json={}).json()["id"]
    file = client.post("/assets", files={"file": ("notes.txt", b"line one")}, data={"conversation_id": chat}).json()
    assert client.post(f"/conversations/{chat}/turns", json={"text": "look", "asset_ids": [file["id"]]}).status_code < 300
    turn = client.get(f"/conversations/{chat}/history").json()["turns"][0]
    assert turn["assets"] == [{"id": file["id"], "name": "notes.txt", "kind": "text", "bytes": 8, "sent": True}]
