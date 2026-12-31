"""Sharing a chat by a link: the PC passes on what the window sealed, and nothing that would open it."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from primnox2.account import admin_proxy
from primnox2.app import app

ID = "A" * 22


@pytest.fixture
def server(monkeypatch):
    sent = []
    monkeypatch.setattr(admin_proxy, "_call", lambda *a: sent.append(a) or {"shares": [{"id": ID}], "id": ID, "expires_at": None})
    return sent, TestClient(app, headers={"Origin": "http://localhost:5273"})


def test_only_the_sealed_copy_goes_on(server):
    sent, window = server
    body = {"id": ID, "conversation_id": "conv_1", "body": {"v": 1, "ct": "x"}, "days": None}
    assert window.post("/web/shares", json={**body, "key": "K" * 43, "title": "Trains to Pune", "link": "https://x"}).status_code == 200
    assert sent == [("POST", "/shares", body)]
    assert window.get("/web/shares").json() == {"shares": [{"id": ID}]}


@pytest.mark.parametrize("method, path, goes", [
    ("DELETE", f"/web/shares/{ID}", ("DELETE", f"/shares/{ID}")), ("DELETE", "/web/shares/of/conv_1", ("DELETE", "/shares/of/conv_1")),
    ("DELETE", "/web/shares/..%2Fadmin", None), ("DELETE", "/web/shares/of/a%20b", None), ("DELETE", "/web/shares/short", None)])
def test_a_link_is_stopped_by_its_number(server, method, path, goes):
    sent, window = server
    r = window.request(method, path)
    assert (r.status_code == 200 and sent == [goes]) if goes else (r.status_code in (400, 404) and not sent)
