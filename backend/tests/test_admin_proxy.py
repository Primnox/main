"""The admin dashboard on the desktop: /web/admin/* asks Primnox's server as whoever is signed in here.

Primnox's server is a stand-in (httpx.MockTransport); nothing leaves the test."""
from __future__ import annotations

import json
import os
import urllib.error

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


def test_ai_credits_are_said_on_a_pc_without_amounts(server):
    _seen, answers = server
    get = lambda: TestClient(app).get("/web/beta-credit").json()                                            # noqa: E731
    answers[("GET", "/credits")] = (200, {"has": False, "request": None, "can_ask": True})
    assert get() == {"has": False, "paused_until": None, "request": None, "can_ask": True, "in_use": False}
    answers[("GET", "/credits")] = (200, {"has": True, "request": None, "can_ask": False})
    answers[("GET", "/model-key/usage")] = (200, {"week": {"used_usd": 0.4, "limit_usd": 0.5}, "paused_until": 1798700000000})
    said = get()
    assert said["has"] and said["paused_until"] == 1798700000000 and "usd" not in json.dumps(said)
    answers[("GET", "/model-key/usage")] = (404, {"error": "no_key"})                    # has them, and hasn't used them yet
    assert get()["has"] and get()["paused_until"] is None


def test_ai_credits_are_nothing_to_show_when_the_server_does_not_answer(server):
    _seen, answers = server
    answers[("GET", "/credits")] = (502, {})
    r = TestClient(app).get("/web/beta-credit")
    assert r.status_code == 200 and r.json()["has"] is False and r.json()["can_ask"] is False


def test_asking_for_ai_credits(server):
    seen, answers = server
    answers[("GET", "/credits")] = (200, {"has": False, "request": {"state": "pending", "at": "2026-12-28T10:00:00Z", "answered_at": None}, "can_ask": False})
    r = TestClient(app, headers=ORIGIN).post("/web/beta-credit/request", json={"note": "For my thesis"})
    assert r.json()["request"]["state"] == "pending"
    assert ("POST", "/credits/request", "Bearer tok", {"note": "For my thesis"}) in seen
    answers[("POST", "/credits/request")] = (409, {"error": "You’ve asked already. The answer will appear here."})
    r = TestClient(app, headers=ORIGIN).post("/web/beta-credit/request", json={})
    assert r.status_code == 409 and "asked already" in r.json()["detail"]


def test_using_ai_credits_here_keeps_the_key_in_the_keychain_and_shows_it_to_nobody(server, monkeypatch):
    from primnox2.settings import models
    seen, answers = server
    kept: dict = {}
    monkeypatch.setattr(models, "keyring_available", lambda: True)
    monkeypatch.setattr(models, "set_key", lambda name, key: kept.update({name: key}) or True)
    monkeypatch.setattr(models, "get_key", lambda name: kept.get(name, ""))
    before = models.active_name()
    answers[("GET", "/credits")] = (200, {"has": True, "request": None, "can_ask": False})
    answers[("POST", "/model-key")] = (409, {"error": "already_issued"})
    c = TestClient(app, headers=ORIGIN)
    try:
        r = c.post("/web/beta-credit/use", json={})
        assert r.status_code == 409 and "another PC" in r.json()["detail"]
        answers[("POST", "/model-key")] = (200, {"key": "sk-or-secret", "limit_usd": 1})
        r = c.post("/web/beta-credit/use", json={"replace": True})
        assert r.json()["in_use"] is True and "sk-or-secret" not in r.text
        assert any(s[:2] == ("POST", "/model-key") and s[3]["place"] == "desktop" and s[3]["replace"] is True for s in seen)
        assert kept[admin_proxy.CREDIT_PROFILE] == "sk-or-secret"
        assert "sk-or-secret" not in json.dumps(models.profiles())
    finally:
        models.delete(admin_proxy.CREDIT_PROFILE)
        if before:
            models.activate(before)


@pytest.fixture
def on_this_pc(server, monkeypatch):
    """A PC signed in as somebody with AI credits, with a keychain, and OpenRouter that knows which keys are on."""
    from primnox2.settings import models
    seen, answers = server
    kept: dict = {}
    monkeypatch.setattr(models, "keyring_available", lambda: True)
    monkeypatch.setattr(models, "set_key", lambda name, key: kept.update({name: key}) or True)
    monkeypatch.setattr(models, "get_key", lambda name: kept.get(name, ""))
    who = {"account": {"user_id": "u1", "email": "boss@example.com"}}
    monkeypatch.setattr(admin_proxy.state, "load", lambda *a, **k: who)
    before = models.active_name()
    answers[("GET", "/credits")] = (200, {"has": True, "request": None, "can_ask": False})
    answers[("GET", "/model-key/usage")] = (200, {"paused_until": None})
    answers[("POST", "/model-key")] = (200, {"key": "sk-or-first", "limit_usd": 1})
    models.save({"name": "Mine", "base_url": "https://api.example.com/v1", "api_type": "openai", "kind": "cloud", "model": "m"})
    c = TestClient(app, headers=ORIGIN)
    assert c.post("/web/beta-credit/use", json={}).json()["in_use"] is True
    answers[("POST", "/model-key")] = (409, {"error": "already_issued"})                 # there is one now
    yield c, seen, answers, who
    for name in (admin_proxy.CREDIT_PROFILE, "Mine"):
        models.delete(name)
    models._write(admin_proxy._HERE, None)
    if before:
        models.activate(before)


def test_back_to_ai_credits_after_another_model_needs_no_new_key(on_this_pc):
    from primnox2.settings import models
    c, seen, answers, _who = on_this_pc
    models.activate("Mine")
    assert c.get("/web/beta-credit").json()["in_use"] is False
    asked = len([s for s in seen if s[1] == "/model-key"])
    r = c.post("/web/beta-credit/use", json={})
    assert r.status_code == 200 and r.json()["in_use"] is True
    assert models.active_name() == admin_proxy.CREDIT_PROFILE
    assert len([s for s in seen if s[1] == "/model-key"]) == asked                       # each new one is rationed
    # On a break the key is off as well, and is still this PC's.
    models.activate("Mine")
    answers[("GET", "/api/v1/key")] = (401, {})
    answers[("GET", "/model-key/usage")] = (200, {"paused_until": 1798700000000})
    assert c.post("/web/beta-credit/use", json={}).json()["paused_until"] == 1798700000000


def test_ai_credits_taken_to_another_pc_are_said_so_and_can_be_taken_back(on_this_pc):
    from primnox2.kernel import scheduler
    c, _seen, answers, _who = on_this_pc
    answers[("GET", "/api/v1/key")] = (401, {})                                          # the other PC's key switched this one off
    code, said, again = scheduler._classify(RuntimeError("HTTP Error 401: Unauthorized"))
    assert code == "usage_limit" and "another PC" in said and "break" not in said and again is False
    assert c.get("/web/beta-credit").json()["in_use"] is False                           # so Settings offers them again
    r = c.post("/web/beta-credit/use", json={})
    assert r.status_code == 409 and "another PC" in r.json()["detail"]
    answers[("POST", "/model-key")] = (200, {"key": "sk-or-second", "limit_usd": 1})
    assert c.post("/web/beta-credit/use", json={"replace": True}).json()["in_use"] is True


def test_a_refusal_that_says_nothing_about_the_key_is_not_called_another_pc(on_this_pc):
    """OpenRouter's 402 and 403 come with a key that works; so does Primnox's server not answering."""
    c, _seen, answers, _who = on_this_pc
    assert "another PC" not in admin_proxy.credit_break()
    answers[("GET", "/api/v1/key")] = (401, {})
    answers[("GET", "/model-key/usage")] = (503, {})
    assert "another PC" not in admin_proxy.credit_break()
    assert c.get("/web/beta-credit").json()["in_use"] is True


def test_the_next_person_on_this_pc_does_not_spend_the_last_ones_credits(on_this_pc):
    from primnox2.settings import models
    c, seen, answers, who = on_this_pc
    models.activate("Mine")
    who["account"] = {"user_id": "u2", "email": "sam@example.com"}
    answers[("POST", "/model-key")] = (200, {"key": "sk-or-sams", "limit_usd": 1})
    assert c.post("/web/beta-credit/use", json={}).json()["in_use"] is True
    assert models.get_key(admin_proxy.CREDIT_PROFILE) == "sk-or-sams"


class _OnCredits:
    """OpenRouter, as the gateway sees it: only the key that is on gets a reply."""
    is_local, requires_key = False, True

    def __init__(self, key: str, live: str, base_url: str = "https://openrouter.ai/api/v1"):
        self.base_url, self.api_key, self.live, self.asked_with = base_url, key, live, []

    def stream(self, messages, model=None, usage=None, thinking=False, on_thinking=None):
        self.asked_with.append(self.api_key)
        if self.api_key != self.live:
            raise urllib.error.HTTPError(self.base_url, 401, "User not found", {}, None)
        yield "hello"


@pytest.fixture
def ask(monkeypatch):
    """One message to the model through the gateway, with what is behind it when the first one fails."""
    from primnox2.models import gateway, health, routing
    health.reset()
    monkeypatch.setattr(gateway, "_scrub_watched", lambda messages: (None, messages))

    def one(*providers) -> "tuple[str, list]":
        route: list = []
        monkeypatch.setattr(routing, "chain", lambda limit=None: iter(
            [routing.Candidate(label=f"p{i}", provider=p, model="m") for i, p in enumerate(providers)]))
        return "".join(gateway.stream_completion([{"role": "user", "content": "hi"}], route=route)), route
    yield one
    health.reset()


def test_a_fresh_key_from_an_admin_reaches_this_pc_with_the_next_message(on_this_pc, ask):
    """Admin says a fresh one arrives by itself. The app went on with the old one, said "taking a break", and Settings
    had no button, because the app was "using them" (2026-12-29)."""
    from primnox2.models import gateway
    from primnox2.settings import models
    c, seen, answers, _who = on_this_pc
    answers[("GET", "/model-key/usage")] = (404, {"error": "no_key"})                    # the admin switched the only one off
    answers[("POST", "/model-key")] = (200, {"key": "sk-or-fresh", "limit_usd": 1})
    openrouter, other = _OnCredits("sk-or-first", live="sk-or-fresh"), _OnCredits("k", live="k", base_url="https://api.example.com/v1")
    said, route = ask(openrouter, other)
    assert said == "hello" and openrouter.asked_with == ["sk-or-first", "sk-or-fresh"]
    assert other.asked_with == [] and gateway.failover_notice(route) is None             # nobody else answered for it
    assert seen[-1][:2] == ("POST", "/model-key") and seen[-1][3]["place"] == "desktop" and seen[-1][3]["replace"] is False
    assert models.get_key(admin_proxy.CREDIT_PROFILE) == "sk-or-fresh" and os.environ["PRIMNOX_API_KEY"] == "sk-or-fresh"
    assert c.get("/web/beta-credit").json()["in_use"] is True
    # A reply that was on its way with the old key takes the new one, and doesn't ask for a third.
    made = len([s for s in seen if s[:2] == ("POST", "/model-key")])
    assert ask(_OnCredits("sk-or-first", live="sk-or-fresh"))[0] == "hello"
    assert len([s for s in seen if s[:2] == ("POST", "/model-key")]) == made


def test_a_refused_key_that_another_pc_or_a_break_explains_is_left_alone(on_this_pc, ask):
    from primnox2.settings import models
    _c, _seen, _answers, _who = on_this_pc                                               # the server still has one: 409
    openrouter = _OnCredits("sk-or-first", live="sk-or-elsewhere")
    with pytest.raises(urllib.error.HTTPError):
        ask(openrouter)
    assert openrouter.asked_with == ["sk-or-first"] and models.get_key(admin_proxy.CREDIT_PROFILE) == "sk-or-first"


def test_a_fresh_credit_key_goes_to_nobody_but_openrouter(on_this_pc, ask):
    """Another provider's refusal, or somebody's own OpenRouter key: neither has anything to do with the credits."""
    _c, seen, answers, _who = on_this_pc
    answers[("POST", "/model-key")] = (200, {"key": "sk-or-fresh", "limit_usd": 1})
    made = len(seen)
    for provider in (_OnCredits("sk-or-first", live="x", base_url="https://api.example.com/v1"), _OnCredits("sk-or-my-own", live="x")):
        with pytest.raises(urllib.error.HTTPError):
            ask(provider)
        assert len(provider.asked_with) == 1
    assert len(seen) == made


def test_a_break_is_said_as_a_break_and_not_as_a_wrong_key(server, monkeypatch):
    from primnox2.kernel import scheduler
    from primnox2.settings import models
    _seen, answers = server
    refused = RuntimeError("HTTP Error 401: Unauthorized")
    assert scheduler._classify(refused)[0] == "provider_auth"
    monkeypatch.setattr(models, "active_name", lambda: admin_proxy.CREDIT_PROFILE)
    answers[("GET", "/model-key/usage")] = (200, {"paused_until": 32503680000000})           # an admin's pause: the year 3000
    code, said, again = scheduler._classify(refused)
    assert code == "usage_limit" and "are paused" in said and "3000" not in said and "$" not in said and again is False


@pytest.mark.parametrize("usage, credits, said", [
    ((404, {"error": "no_key"}), (200, {"has": False}), "no AI credits any more"),       # the role was taken away
    ((404, {"error": "no_key"}), (200, {"has": True}), "choose them again"),             # and no new key to be had just now
    ((503, {}), (200, {"has": True}), "Try again in a minute"),                          # nobody to ask
])
def test_what_is_no_break_is_not_called_one(on_this_pc, usage, credits, said):
    c, _seen, answers, _who = on_this_pc
    answers[("GET", "/model-key/usage")], answers[("GET", "/credits")] = usage, credits
    words = admin_proxy.credit_break()
    assert said in words and "paused" not in words
    if said == "choose them again":
        assert c.get("/web/beta-credit").json()["in_use"] is False                       # Settings has the button for it


# ── the connection itself ───────────────────────────────────────────────────────────────────────────
@pytest.fixture
def signed_in(monkeypatch):
    """Signed in for real, as far as this PC knows: its own token keeping, with Supabase's answers written here."""
    from primnox2.account import identity, tokens
    seen: list[str] = []
    live = {"token": "at-1", "server": 200, "renew": None, "n": 1}
    here = {"account": {"user_id": "u1", "email": "boss@example.com"}}

    def handle(req: httpx.Request) -> httpx.Response:
        bearer = req.headers["authorization"][7:]
        seen.append(bearer)
        if live["server"] != 200:
            return httpx.Response(live["server"], text="<html>Bad Gateway</html>")
        if bearer != live["token"]:
            return httpx.Response(401, json={"error": "Your sign-in has expired. Sign in again."})
        return httpx.Response(200, json={"role": "admin", "people": []})

    def refresh(_token):
        if live["renew"]:
            raise supabase.AuthError(live["renew"], "x", 502)
        live["n"] += 1
        live["token"] = f"at-{live['n']}"
        return {"access_token": live["token"], "refresh_token": "rt", "expires_in": 3600, "expires_at": 1}
    real = httpx.Client
    monkeypatch.setattr(admin_proxy.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handle), **kw))
    monkeypatch.setattr(admin_proxy, "_server", lambda: "https://srv.test")
    monkeypatch.setattr(identity.state, "load", lambda *a, **k: here)
    monkeypatch.setattr(identity.tokens, "load", lambda which: tokens.Tokens(access_token="", refresh_token="rt"))
    monkeypatch.setattr(identity.tokens, "save", lambda *a, **k: True)
    monkeypatch.setattr(identity.supabase, "refresh", refresh)
    monkeypatch.setattr(identity, "sign_out", lambda home=None: here.update(account=None))
    monkeypatch.setattr(identity, "last_session_problem", None)
    monkeypatch.setattr(identity, "_access_tokens", {"u1": "at-1"})
    monkeypatch.setattr(identity, "_access_expiry", {})
    return TestClient(app, headers=ORIGIN), live, seen


def test_a_token_the_server_turns_down_is_renewed_and_asked_with_once_more(signed_in):
    c, live, seen = signed_in
    live["token"] = "nobody has this"                                                    # the one here ran out
    assert c.get("/web/admin/people").status_code == 200
    assert seen == ["at-1", "at-2"]
    # Renewed for an hour by this PC's own clock, whatever time Supabase says it is.
    assert c.get("/web/admin/people").status_code == 200 and seen == ["at-1", "at-2", "at-2"]


def test_no_answer_is_not_the_same_as_no_role(signed_in):
    """An admin whose PC was up before its Wi-Fi was told that only admins may open Admin."""
    from primnox2.account import identity
    c, live, _seen = signed_in
    assert c.get("/web/admin/me").json()["role"] == "admin"
    live["server"] = 502
    r = c.get("/web/admin/me")
    assert r.status_code == 503 and r.json()["detail"] == "Primnox’s server is starting again. Try again in a minute."
    # Signed in, and no way to renew it: nothing to sign in for.
    identity._access_tokens.clear()
    live.update(server=200, renew="auth_unreachable")
    r = c.get("/web/admin/people")
    assert r.status_code == 503 and "renew your sign-in" in r.json()["detail"]
    # Ended from another device: that is signed out, and no staff.
    live["renew"] = "session_ended"
    assert c.get("/web/admin/people").status_code == 401
    assert c.get("/web/admin/me").json()["role"] is None


def test_a_servers_code_is_never_shown_to_a_person(server):
    _seen, answers = server
    answers[("GET", "/admin/people")] = (500, {"error": "internal server thing"})
    assert TestClient(app).get("/web/admin/people").json()["detail"] == "Primnox’s server didn’t take that. Try again."


def test_not_signed_in_is_simply_not_staff(server, monkeypatch):
    monkeypatch.setattr(admin_proxy.identity, "access_token", lambda home=None: "")
    c = TestClient(app)
    monkeypatch.setattr(admin_proxy, "_user_id", lambda: None)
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


# ── Signed-in devices ────────────────────────────────────────────────────────

def test_lists_devices_and_signs_one_out(server):
    seen, answers = server
    answers[("GET", "/account/devices")] = (200, {"devices": [{"id": "x", "name": "Chrome on Android"}]})
    c = TestClient(app)
    assert c.get("/web/devices").json() == {"devices": [{"id": "x", "name": "Chrome on Android"}]}
    sid = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
    assert c.delete(f"/web/devices/{sid}", headers=ORIGIN).json() == {"ok": True}
    assert seen[-1][:2] == ("DELETE", f"/account/devices/{sid}")
    assert c.delete("/web/devices/..%2Fadmin", headers=ORIGIN).status_code in (400, 404)
    answers[("POST", "/account/devices/sign-out-others")] = (200, {"signed_out": 2})
    assert c.post("/web/devices/sign-out-others", headers=ORIGIN).json() == {"signed_out": 2}


def test_the_servers_refusal_to_sign_out_this_device_comes_through_in_words(server):
    _, answers = server
    sid = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
    answers[("DELETE", f"/account/devices/{sid}")] = (409, {"error": "That’s the device you’re using. Use Sign out to sign it out."})
    r = TestClient(app).delete(f"/web/devices/{sid}", headers=ORIGIN)
    assert r.status_code == 409 and "Use Sign out" in r.json()["detail"]


def test_the_desktop_names_itself_to_supabase(monkeypatch):
    import platform
    monkeypatch.setattr(platform, "node", lambda: "Cyan(exani);")
    monkeypatch.setattr(platform, "system", lambda: "Windows")
    assert supabase._agent() == "Primnox desktop (Windows; Cyanexani)"


def test_a_session_ended_elsewhere_signs_this_pc_out(monkeypatch):
    from primnox2.account import identity, state, tokens
    signed_out = []
    monkeypatch.setattr(identity, "sign_out", lambda home=None: signed_out.append(True))
    monkeypatch.setattr(identity.state, "load", lambda home=None: {"account": {"user_id": "u1"}})
    monkeypatch.setattr(identity.tokens, "load", lambda which: tokens.Tokens(access_token="", refresh_token="r"))
    identity._access_tokens.pop("u1", None)

    def ended(_r):
        raise supabase.AuthError("session_ended", "Your Primnox session has ended. Sign in again.", 401)
    monkeypatch.setattr(identity.supabase, "refresh", ended)
    assert identity.access_token() == ""
    assert signed_out == [True]

    # No internet is not a sign-out.
    signed_out.clear()
    def offline(_r):
        raise supabase.AuthError("auth_unreachable", "Can't reach Primnox's sign-in service.", 502)
    monkeypatch.setattr(identity.supabase, "refresh", offline)
    assert identity.access_token() == ""
    assert signed_out == []


def test_the_days_asked_for_are_one_of_three(server):
    seen, _ = server
    c = TestClient(app)
    for asked, sent in (("7", 7), ("90", 90), ("12", 30)):
        c.get(f"/web/admin/trends?days={asked}")
        assert "/admin/trends" in seen[-1][1] and (f"days={sent}" in seen[-1][1] or seen[-1][1].endswith("/trends"))


def test_each_pc_has_a_key_of_its_own(on_this_pc):
    """Setting the credits up on a second PC switched them off on the first (until 2027-01-02)."""
    from primnox2.account import checkin
    c, seen, answers, who = on_this_pc
    asked = [s[3] for s in seen if s[:2] == ("POST", "/model-key")]
    assert asked and all(a["device"] == checkin.row_id("", "u1") and a["replace"] is False for a in asked)
    who["device_id"] = "b" * 32                                                          # another PC of the same person
    answers[("GET", "/api/v1/key")] = (401, {})
    c.post("/web/beta-credit/use", json={})
    other = [s[3] for s in seen if s[:2] == ("POST", "/model-key")][-1]
    assert other["device"] != asked[0]["device"] and "b" * 32 not in other["device"]     # which PC, and not its own number


def test_one_pc_too_many_is_asked_before_another_stops(on_this_pc):
    c, seen, answers, _who = on_this_pc
    answers[("GET", "/api/v1/key")] = (401, {})
    answers[("POST", "/model-key")] = (409, {"error": "too_many_pcs"})
    r = c.post("/web/beta-credit/use", json={})
    assert r.status_code == 409 and "as many PCs as they can be" in r.json()["detail"] and "Use them here instead" in r.json()["detail"]
    assert [s[3]["replace"] for s in seen if s[:2] == ("POST", "/model-key")][-1] is False


def test_a_key_this_pc_lost_is_changed_without_stopping_another(on_this_pc, monkeypatch):
    c, seen, answers, _who = on_this_pc
    answers[("GET", "/api/v1/key")] = (401, {})
    real, asked = admin_proxy._call, []

    def server(method, path, body=None):
        if path != "/model-key":
            return real(method, path, body)
        asked.append(body["replace"])
        if body["replace"]:
            return {"key": "sk-or-again"}
        answers[("POST", "/model-key")] = (409, {"error": "already_here"})
        return real(method, path, body)
    monkeypatch.setattr(admin_proxy, "_call", server)
    assert c.post("/web/beta-credit/use", json={}).json()["in_use"] is True
    assert asked == [False, True]
