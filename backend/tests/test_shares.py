"""Sharing a chat by a link: the PC keeps what opens it, and passes on only what the window sealed."""
from __future__ import annotations

import json

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from primnox2.account import admin_proxy
from primnox2.app import app
from primnox2.storage import db

ID, OTHER, KEY = "A" * 22, "B" * 22, "K" * 43
SEALED = {"v": 1, "ct": "x"}
NEW = {"id": ID, "conversation_id": "conv_1", "body": SEALED, "days": None}


@pytest.fixture
def server(monkeypatch):
    """What went to Primnox's server, which here knows two links."""
    sent = []

    def call(*a):
        sent.append(a)
        return {"shares": [{"id": ID, "conversation_id": "conv_1"}, {"id": OTHER, "conversation_id": "conv_2"}]} if a[0] == "GET" else {"id": ID, "expires_at": None}
    monkeypatch.setattr(admin_proxy, "_call", call)
    with db.tx() as c:
        c.execute("DELETE FROM share_keys")
    return sent, TestClient(app, headers={"Origin": "http://localhost:5273"})


def test_the_key_stays_here_and_only_the_sealed_copy_goes_on(server):
    sent, window = server
    assert window.post("/web/shares", json={**NEW, "key": KEY, "what": "last", "title": "Trains to Pune"}).status_code == 200
    assert window.put(f"/web/shares/{ID}", json={"body": SEALED, "what": "all", "key": KEY, "title": "Trains to Pune"}).status_code == 200
    assert sent == [("POST", "/shares", NEW), ("PUT", f"/shares/{ID}", {"body": SEALED})]
    first, second = window.get("/web/shares").json()["shares"]
    assert (first["key"], first["what"]) == (KEY, "all") and "key" not in second            # made on another device
    assert KEY not in json.dumps(sent)


def test_a_link_the_server_did_not_take_leaves_no_key(server, monkeypatch):
    def refuse(*_a):
        raise HTTPException(409, "You have 100 shared chats.")
    monkeypatch.setattr(admin_proxy, "_call", refuse)
    assert server[1].post("/web/shares", json={**NEW, "key": KEY}).status_code == 409
    assert db.connect().execute("SELECT count(*) FROM share_keys").fetchone()[0] == 0


@pytest.mark.parametrize("path, goes", [(f"/web/shares/{ID}", f"/shares/{ID}"), ("/web/shares/of/conv_1", "/shares/of/conv_1")])
def test_stopped_its_key_goes_too(server, path, goes):
    sent, window = server
    for share, chat in ((ID, "conv_1"), (OTHER, "conv_2")):
        window.post("/web/shares", json={**NEW, "id": share, "conversation_id": chat, "key": KEY})
    assert window.delete(path).status_code == 200 and sent[-1] == ("DELETE", goes)
    assert [r["id"] for r in db.connect().execute("SELECT id FROM share_keys")] == [OTHER]


@pytest.mark.parametrize("method, path", [("DELETE", "/web/shares/..%2Fadmin"), ("DELETE", "/web/shares/of/a%20b"), ("DELETE", "/web/shares/short"), ("PUT", "/web/shares/short"),
                                          ("PUT", "/web/admin/shares/short")])
def test_only_a_links_own_number_gets_into_an_address(server, method, path):
    sent, window = server
    assert window.request(method, path, json={}).status_code in (400, 404) and not sent


@pytest.mark.parametrize("key", [None, "short", 7, "x" * 43 + "\n"])
def test_what_is_no_key_is_not_kept(server, key):
    server[1].post("/web/shares", json={**NEW, "key": key})
    assert db.connect().execute("SELECT count(*) FROM share_keys").fetchone()[0] == 0
