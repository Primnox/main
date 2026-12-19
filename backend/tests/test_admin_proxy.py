"""The admin dashboard on the desktop: /web/admin/* asks Primnox's server as whoever is signed in here.

Primnox's server is a stand-in (httpx.MockTransport); nothing leaves the test."""
from __future__ import annotations

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from primnox2.account import admin_proxy, supabase
from primnox2.app import app

ORIGIN = {"Origin": "http://localhost:5273"}


@pytest.fixture
def server(monkeypatch):
    """Records what the desktop asked Primnox's server, and answers like it."""
    seen: list[tuple[str, str, str | None, object]] = []
    answers: dict[tuple[str, str], tuple[int, object]] = {}

    def handle(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content) if req.content else None
        seen.append((req.method, req.url.raw_path.decode(), req.headers.get("authorization"), body))
        status, data = answers.get((req.method, req.url.raw_path.decode()), (200, {}))
        return httpx.Response(status, json=data)

    real = httpx.Client
    monkeypatch.setattr(admin_proxy.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handle), **kw))
    monkeypatch.setattr(admin_proxy, "_server", lambda: "https://srv.test")
    monkeypatch.setattr(admin_proxy.identity, "access_token", lambda home=None: "tok")
    monkeypatch.setattr(admin_proxy, "_my_email", lambda: "boss@example.com")
    return seen, answers


def test_says_who_i_am_from_the_server(server):
    seen, answers = server
    answers[("GET", "/admin/me")] = (200, {"role": "manager"})
    r = TestClient(app).get("/web/admin/me")
    assert r.json() == {"role": "manager", "email": "boss@example.com"}
    assert seen[0][2] == "Bearer tok"


def test_not_signed_in_is_simply_not_staff(server, monkeypatch):
    monkeypatch.setattr(admin_proxy.identity, "access_token", lambda home=None: "")
    c = TestClient(app)
    assert c.get("/web/admin/me").json()["role"] is None
    r = c.get("/web/admin/people")
    assert r.status_code == 401
    assert "Sign in" in r.json()["detail"]


def test_lists_people_and_passes_the_servers_refusal_on_in_words(server):
    seen, answers = server
    answers[("GET", "/admin/people")] = (200, {"role": "admin", "people": [{"email": "a@example.com"}]})
    c = TestClient(app)
    assert c.get("/web/admin/people").json() == {"people": [{"email": "a@example.com"}]}
    answers[("GET", "/admin/overview")] = (403, {"error": "Only admins and managers can see this."})
    r = c.get("/web/admin/overview")
    assert r.status_code == 403
    assert r.json()["detail"] == "Only admins and managers can see this."


def test_changes_go_to_the_person_by_their_address(server):
    seen, _ = server
    c = TestClient(app)
    r = c.put("/web/admin/people/New%2BOne%40Example.com", json={"role": "beta_tester"}, headers=ORIGIN)
    assert r.json() == {"email": "new+one@example.com", "role": "beta_tester"}
    assert seen[-1][:2] == ("PUT", "/admin/people/new%2Bone%40example.com")
    assert seen[-1][3] == {"role": "beta_tester"}
    c.put("/web/admin/people/a%40example.com/credit", json={"paused": True, "limits": {"week_usd": 1}, "x": 1}, headers=ORIGIN)
    assert seen[-1][3] == {"paused": True, "limits": {"week_usd": 1}}


def test_chats_come_back_sealed_for_the_dashboard_to_open(server):
    _, answers = server
    answers[("GET", "/admin/people/t%40example.com/chats")] = (200, {"vault": {"kdf": "x"}, "records": []})
    r = TestClient(app).get("/web/admin/people/t%40example.com/chats")
    assert r.json() == {"sealed": {"vault": {"kdf": "x"}, "records": []}}


def test_the_docs_open_on_the_server(server):
    _, answers = server
    answers[("POST", "/docs/ticket")] = (200, {"path": "/docs/enter?t=abc"})
    c = TestClient(app)
    assert c.post("/web/admin/docs", headers=ORIGIN).json() == {"url": "https://srv.test/docs/enter?t=abc"}
    answers[("POST", "/docs/ticket")] = (200, {"path": "https://elsewhere.example/"})
    assert c.post("/web/admin/docs", headers=ORIGIN).status_code == 502


def test_an_invite_gives_the_role_and_sends_the_link(server, monkeypatch):
    seen, _ = server
    sent: list[str] = []
    monkeypatch.setattr(admin_proxy, "send_sign_in_link", lambda e: sent.append(e))
    c = TestClient(app)
    r = c.post("/web/admin/invite", json={"email": " New@Example.com ", "role": "beta_tester"}, headers=ORIGIN)
    assert r.json() == {"email": "new@example.com", "role": "beta_tester", "sent": True}
    assert seen[-1][3] == {"email": "new@example.com", "role": "beta_tester"}
    assert sent == ["new@example.com"]
    assert c.post("/web/admin/invite", json={"email": "nope", "role": "beta_tester"}, headers=ORIGIN).status_code == 400


def test_an_invite_whose_email_is_held_up_still_says_the_role_was_given(server, monkeypatch):
    def slow(_e):
        raise supabase.AuthError("rate_limited", "Too many attempts.", 429)
    monkeypatch.setattr(admin_proxy, "send_sign_in_link", slow)
    r = TestClient(app).post("/web/admin/invite", json={"email": "n@example.com", "role": "beta_tester"}, headers=ORIGIN)
    assert r.status_code == 503
    assert "has the role" in r.json()["detail"] and "few emails an hour" in r.json()["detail"]


def test_the_sign_in_link_is_supabases_one_time_link(monkeypatch):
    calls = []
    monkeypatch.setattr(admin_proxy.supabase, "_post", lambda path, body, **kw: calls.append((path, body)) or {})
    admin_proxy.send_sign_in_link("n@example.com")
    path, body = calls[0]
    assert path.startswith("/auth/v1/otp?redirect_to=https%3A%2F%2Ftester.primnox.tech")
    assert body == {"email": "n@example.com", "create_user": True, "data": {}}
