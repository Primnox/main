"""A broken request is answered as one, not as a fault in Primnox (found by sending odd input to all 312 routes)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from primnox2.app import app
from primnox2.chat import turns
from primnox2.study import chat_offers

ROUTES = [("POST", "/skills/preview"), ("POST", "/skills/install"), ("POST", "/skills/design"), ("POST", "/skills/mine"),
          ("POST", "/skills/x/switch"), ("POST", "/calendar/events"), ("PATCH", "/calendar/events/x"),
          ("POST", "/workspaces/x/files"), ("POST", "/integrations/x/connect"), ("POST", "/integrations/google/authorize")]


@pytest.fixture(scope="module")
def client():
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


@pytest.mark.parametrize("raw", [b"", b"null", b"[]", b'"x"', b"{", b"\xff", b"[" * 100_000])
@pytest.mark.parametrize("method,path", ROUTES)
def test_a_broken_body_is_refused_in_a_sentence(client, method, path, raw):
    r = client.request(method, path, content=raw)
    assert r.status_code in (400, 404), r.text
    assert "restart Primnox" not in r.text
    assert r.json()["detail"][0].isupper()


def test_a_number_too_large_for_the_database_is_refused(client):
    assert client.post(f"/memories/organised/{2**63}/undo").status_code == 422
    assert client.get("/usage", params={"since": 2**70}).status_code == 422
    assert client.get("/usage", params={"since": 0}).status_code == 200


def test_a_folder_name_the_disk_cannot_hold_has_no_branches(client):
    for name in ("x" * 5000, "a\x00b"):
        assert client.get("/code/folder-branches", params={"folder": name}).json() == {"branches": [], "current": None, "repo": False}


def test_answering_an_offer_in_a_chat_that_was_deleted(client):
    assert client.post("/chat-offers/conv_gone/accept").json() == {"declines": 0}
    assert client.post("/chat-offers/conv_gone/decline").json() == {"declines": 0}
    # and one in a chat that is still here is counted
    chat = turns.create_conversation("offers")["id"]
    chat_offers.declined(chat)
    chat_offers.declined(chat)
    assert chat_offers.declines(chat) == 2
