"""The account routes over real HTTP (TestClient against the app): the gate's
answer without a network, no token in any response, errors a person can act
on, and the CSRF check covering the new routes."""
from __future__ import annotations

import sys
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from account_fakes import FakeGitHub, FakeKeyring  # noqa: E402
from primnox2 import paths  # noqa: E402
from primnox2.account import github, signin, state, tokens  # noqa: E402
from primnox2.app import app  # noqa: E402

APPROVED = {"access_token": "ghu_secret_token", "refresh_token": "ghr_secret_refresh", "expires_in": 28800,
            "refresh_token_expires_in": 15897600}


@pytest.fixture
def client(monkeypatch):
    tokens.forget_memory()
    monkeypatch.setattr(tokens, "_keyring", lambda: FakeKeyring())
    signin.reset()
    with TestClient(app) as c:
        account_file = paths.root() / state.FILE
        # Under the module's lock: the backup scheduler thread reads this file,
        # and Windows refuses to delete a file another thread has open.
        with state._lock:
            account_file.unlink(missing_ok=True)
        responses: list[str] = []
        c.responses = responses                       # type: ignore[attr-defined]
        yield c
        with state._lock:
            account_file.unlink(missing_ok=True)
    signin.reset()
    tokens.forget_memory()


def _call(c, method: str, url: str, **kw) -> httpx.Response:
    resp = c.request(method, url, **kw)
    c.responses.append(resp.text)
    return resp


@pytest.fixture
def gh(monkeypatch):
    fake = FakeGitHub().install(monkeypatch)
    fake.on("POST", "/login/device/code", (200, {
        "device_code": "dc", "user_code": "WDJB-MJHT", "verification_uri": "https://github.com/login/device",
        "expires_in": 900, "interval": 5}))
    fake.on("POST", "/login/oauth/access_token", (200, APPROVED))
    fake.on("GET", "/user", (200, {"id": 7, "login": "octo", "name": "Octo", "avatar_url": "https://a/7"}))
    # Run the poll inline, without sleeping, so the test sees the result.
    monkeypatch.setattr(signin, "_wait", lambda _e, _s: False)
    monkeypatch.setattr(signin, "_spawn", signin.run)
    return fake


def test_fresh_install_is_signed_out(client):
    body = _call(client, "GET", "/account").json()
    assert body["state"] == "signed_out"
    assert body["user"] is None
    assert body["backup"]["state"] == "off"


def test_signed_in_offline_answers_without_touching_the_network(client, monkeypatch):
    attempts: list[httpx.Request] = []

    def offline(request):
        attempts.append(request)
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(github, "_transport", httpx.MockTransport(offline))
    state.update(lambda d: d.update(account={"github_id": 7, "login": "octo", "name": "Octo",
                                             "avatar_url": None}, last_owner_id=7))
    body = _call(client, "GET", "/account").json()
    assert body["state"] == "signed_in" and body["user"]["login"] == "octo"
    assert attempts == []


def test_sign_in_end_to_end_and_no_token_in_any_response(client, gh):
    started = _call(client, "POST", "/account/signin/start")
    assert started.status_code == 200
    body = _call(client, "GET", "/account").json()
    assert body["state"] == "signed_in"
    assert body["user"] == {"login": "octo", "name": "Octo", "avatar_url": "https://a/7"}
    assert body["device"] is None
    everything = "\n".join(client.responses)
    assert "ghu_secret_token" not in everything and "ghr_secret_refresh" not in everything
    assert "device_code" not in everything


def test_disabled_device_flow_is_a_503_with_a_code(client, gh):
    gh.on("POST", "/login/device/code", (200, {"error": "device_flow_disabled"}))
    resp = _call(client, "POST", "/account/signin/start")
    assert resp.status_code == 503
    assert resp.json()["detail"]["code"] == "device_flow_disabled"
    assert "Primnox" in resp.json()["detail"]["message"]


def test_offline_sign_in_is_a_502_that_says_so(client, monkeypatch):
    def offline(_request):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(github, "_transport", httpx.MockTransport(offline))
    resp = _call(client, "POST", "/account/signin/start")
    assert resp.status_code == 502
    assert resp.json()["detail"]["code"] == "github_unreachable"


def test_denied_flow_is_reported_as_signed_out_with_the_reason(client, gh):
    gh.on("POST", "/login/oauth/access_token", (200, {"error": "access_denied"}))
    _call(client, "POST", "/account/signin/start")
    body = _call(client, "GET", "/account").json()
    assert body["state"] == "signed_out"
    assert body["device"]["status"] == signin.DENIED


def test_open_without_a_flow_is_refused(client):
    resp = _call(client, "POST", "/account/signin/open")
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "no_signin_in_progress"


def test_sign_out_keeps_the_database(client, gh):
    _call(client, "POST", "/account/signin/start")
    db = paths.root() / "primnox.db"
    assert db.exists()
    body = _call(client, "POST", "/account/signout").json()
    assert body["state"] == "signed_out"
    assert db.exists()
    assert tokens.load() is None


def test_backup_without_encryption_is_refused_with_a_reason(client, gh, monkeypatch):
    from primnox2.storage import vault
    monkeypatch.setattr(vault, "is_enabled", lambda _p: False)
    _call(client, "POST", "/account/signin/start")
    writes_before = len(gh.requests)
    resp = _call(client, "POST", "/account/backup/enable")
    assert resp.status_code == 409
    assert resp.json()["detail"]["code"] == "vault_off"
    assert len(gh.requests) == writes_before


def test_backup_while_signed_out_is_401(client):
    resp = _call(client, "POST", "/account/backup/enable")
    assert resp.status_code == 401
    assert resp.json()["detail"]["code"] == "signed_out"


def test_open_only_opens_named_github_pages(client, monkeypatch):
    opened: list[str] = []
    monkeypatch.setattr("webbrowser.open", opened.append)
    assert _call(client, "POST", "/account/open", json={"target": "install"}).status_code == 200
    assert _call(client, "POST", "/account/open", json={"target": "revoke"}).status_code == 200
    assert opened == [github.INSTALL_URL, github.AUTHORIZATIONS_URL]
    bad = _call(client, "POST", "/account/open", json={"target": "https://evil.example"})
    assert bad.status_code == 400 and bad.json()["detail"]["code"] == "unknown_page"
    no_repo = _call(client, "POST", "/account/open", json={"target": "repo"})
    assert no_repo.status_code == 409
    assert opened == [github.INSTALL_URL, github.AUTHORIZATIONS_URL]


def test_re_sign_in_while_signed_in_shows_the_code(client, gh, monkeypatch):
    state.update(lambda d: d.update(account={"github_id": 7, "login": "octo", "reauth_needed": True},
                                    last_owner_id=7))
    monkeypatch.setattr(signin, "_spawn", lambda _flow: None)     # leave it pending
    body = _call(client, "POST", "/account/signin/start").json()
    assert body["state"] == "signed_in"
    assert body["device"]["user_code"] == "WDJB-MJHT" and body["device"]["status"] == "pending"


@pytest.mark.parametrize("path", [
    "/account/signin/start", "/account/signout", "/account/backup/enable", "/account/backup/run",
])
def test_a_foreign_origin_cannot_drive_the_account(client, path):
    resp = client.post(path, headers={"Origin": "https://attacker.example"})
    assert resp.status_code == 403
