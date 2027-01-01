"""The account routes over real HTTP (TestClient against the app): the gate's
answer without a network, no password or token in any response, a callback
page that echoes nothing, errors a person can act on, and the CSRF check
covering every new route."""
from __future__ import annotations

import time
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from account_fakes import FakeGitHub, FakeKeyring  # noqa: E402
from primnox2 import paths  # noqa: E402
from primnox2.account import former_backup, identity, state, supabase, tokens  # noqa: E402
from primnox2.app import app  # noqa: E402

PASSWORD = "correct horse battery"
TOKEN = "/auth/v1/token"
SESSION = {"access_token": "sb_secret_access", "refresh_token": "sb_secret_refresh", "expires_in": 3600,
           "user": {"id": "u-1", "email": "ada@example.com", "app_metadata": {"provider": "email"},
                    "user_metadata": {"full_name": "Ada Lovelace"}}}


@pytest.fixture
def client(monkeypatch):
    tokens.forget_memory()
    monkeypatch.setattr(tokens, "_keyring", lambda: FakeKeyring())
    identity.reset()
    opened: list[str] = []
    monkeypatch.setattr(identity, "_open", lambda url: bool(opened.append(url)) or True)
    with TestClient(app) as c:
        account_file = paths.root() / state.FILE
        # Under the module's lock: threads that Primnox starts with read this file,
        # and Windows refuses to delete a file another thread has open.
        with state._lock:
            account_file.unlink(missing_ok=True)
        c.responses = []                              # type: ignore[attr-defined]
        c.opened = opened                             # type: ignore[attr-defined]
        yield c
        with state._lock:
            account_file.unlink(missing_ok=True)
    identity.reset()
    tokens.forget_memory()


def _call(c, method: str, url: str, **kw) -> httpx.Response:
    resp = c.request(method, url, **kw)
    c.responses.append(resp.text)
    return resp


@pytest.fixture
def sb(monkeypatch):
    fake = FakeGitHub().install(monkeypatch, module=supabase)
    fake.on("POST", f"{TOKEN}?grant_type=password", (200, SESSION))
    fake.on("POST", "/auth/v1/signup", (200, SESSION))
    fake.on("POST", f"{TOKEN}?grant_type=pkce", (200, {**SESSION, "user": {
        **SESSION["user"], "app_metadata": {"provider": "github"}}}))
    fake.on("POST", "/auth/v1/logout?scope=local", (204, {}))
    return fake


def _sign_in(c):
    resp = _call(c, "POST", "/account/signin/password", json={"email": "ada@example.com", "password": PASSWORD})
    assert resp.status_code == 200, resp.text
    return resp.json()


# ── the gate ─────────────────────────────────────────────────────────────────
def test_fresh_install_is_signed_out(client):
    body = _call(client, "GET", "/account").json()
    assert body["state"] == "signed_out" and body["user"] is None
    assert body["former_backup"] is None


def test_signed_in_offline_answers_without_touching_the_network(client, monkeypatch):
    attempts: list[httpx.Request] = []

    def offline(request):
        attempts.append(request)
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(supabase, "_transport", httpx.MockTransport(offline))
    state.update(lambda d: d.update(account={"user_id": "u-1", "email": "ada@example.com", "name": "Ada",
                                             "avatar_url": None, "provider": "email"}))
    body = _call(client, "GET", "/account").json()
    assert body["state"] == "signed_in" and body["user"]["email"] == "ada@example.com"
    assert attempts == []


# ── email and password ───────────────────────────────────────────────────────
def test_password_sign_in_and_nothing_secret_in_any_response(client, sb):
    body = _sign_in(client)
    assert body["state"] == "signed_in"
    assert body["user"] == {"name": "Ada Lovelace", "email": "ada@example.com", "avatar_url": None,
                            "provider": "email"}
    _call(client, "GET", "/account")
    everything = "\n".join(client.responses)
    for secret in (PASSWORD, "sb_secret_access", "sb_secret_refresh", "code_verifier"):
        assert secret not in everything


def test_wrong_password_is_a_401_that_never_repeats_the_password(client, sb):
    sb.on("POST", f"{TOKEN}?grant_type=password",
          (400, {"error_code": "invalid_credentials", "msg": "Invalid login credentials"}))
    resp = _call(client, "POST", "/account/signin/password", json={"email": "ada@example.com", "password": PASSWORD})
    assert resp.status_code == 401 and resp.json()["detail"]["code"] == "invalid_credentials"
    assert PASSWORD not in resp.text
    assert _call(client, "GET", "/account").json()["state"] == "signed_out"


@pytest.mark.parametrize("payload", [{}, {"email": "ada@example.com"}, {"email": 5, "password": "x"},
                                     {"email": "ada@example.com", "password": None}])
def test_malformed_credentials_are_refused_cleanly(client, sb, payload):
    resp = _call(client, "POST", "/account/signin/password", json=payload)
    assert resp.status_code == 422 and resp.json()["detail"]["code"] == "invalid_input"
    assert sb.requests == []


def test_create_account_signs_in(client, sb):
    resp = _call(client, "POST", "/account/signup/password", json={"email": "ada@example.com", "password": PASSWORD})
    assert resp.status_code == 200
    assert resp.json()["state"] == "signed_in" and resp.json()["notice"] is None


def test_create_account_that_needs_email_confirmation_says_so(client, sb):
    sb.on("POST", "/auth/v1/signup", (200, {"id": "u-2", "email": "ada@example.com"}))
    body = _call(client, "POST", "/account/signup/password",
                 json={"email": "ada@example.com", "password": PASSWORD}).json()
    assert body["state"] == "signed_out" and "Check your email" in body["notice"]


# ── forgot password: only the web had it (2026-12-31) ───────────────────────
def test_a_forgotten_password_gets_a_link_that_opens_the_webs_page_for_a_new_one(client, sb):
    path = "/auth/v1/recover?redirect_to=https%3A%2F%2Ftester.primnox.tech%2F%3Freset%3D1"
    sb.on("POST", path, (200, {}))
    resp = _call(client, "POST", "/account/signin/forgot", json={"email": " ada@example.com "})
    assert resp.status_code == 200 and resp.json()["state"] == "signed_out"
    assert resp.json()["notice"].startswith("If there’s a Primnox account for ada@example.com, a link")
    assert [str(r.url) for r in sb.requests] == [supabase.URL + path] and sb.requests[0].content == b'{"email":"ada@example.com"}'


@pytest.mark.parametrize("payload", [{}, {"email": 7}, {"email": ""}, {"email": "ada"}])
def test_a_link_needs_an_address_and_nothing_is_sent_without_one(client, sb, payload):
    assert _call(client, "POST", "/account/signin/forgot", json=payload).status_code == 422
    assert sb.requests == []


def test_a_second_link_at_once_is_told_to_wait(client, sb):
    sb.on("POST", "/auth/v1/recover?redirect_to=https%3A%2F%2Ftester.primnox.tech%2F%3Freset%3D1",
          (429, {"error_code": "over_email_send_rate_limit", "msg": "For security purposes, you can only request this after 52 seconds."}))
    resp = _call(client, "POST", "/account/signin/forgot", json={"email": "ada@example.com"})
    assert resp.status_code == 429 and "Wait a minute" in resp.text


def test_a_browser_that_controls_this_pc_cant_ask_for_one():
    from primnox2.remote import policy
    assert policy.refused("POST", "/account/signin/forgot") and not policy.refused("GET", "/account")


# ── Continue with GitHub (browser, PKCE, loopback callback) ──────────────────
def _flow_id(c) -> str:
    q = {k: v[0] for k, v in parse_qs(urlsplit(c.opened[-1]).query).items()}
    return parse_qs(urlsplit(q["redirect_to"]).query)["flow"][0]


def test_github_sign_in_round_trip(client, sb):
    body = _call(client, "POST", "/account/signin/github").json()
    assert body["state"] == "signing_in" and body["pending"]["status"] == "pending"
    assert client.opened[-1].startswith(supabase.URL)
    page = _call(client, "GET", f"/account/oauth/callback?flow={_flow_id(client)}&code=abc")
    assert page.status_code == 200 and "signed in to Primnox" in page.text
    assert page.headers["cache-control"] == "no-store"
    assert 'name="referrer" content="no-referrer"' in page.text
    after = _call(client, "GET", "/account").json()
    assert after["state"] == "signed_in" and after["user"]["provider"] == "github" and after["pending"] is None


def test_the_callback_page_echoes_nothing_from_the_url(client, sb):
    _call(client, "POST", "/account/signin/github")
    evil = "<script>alert(document.cookie)</script>"
    for url in (f"/account/oauth/callback?flow={evil}&code={evil}",
                f"/account/oauth/callback?flow={_flow_id(client)}&error=access_denied&error_description={evil}"):
        page = _call(client, "GET", url)
        assert page.status_code == 400
        assert "<script>" not in page.text and "alert(" not in page.text


def test_a_forged_callback_cannot_sign_this_computer_in(client, sb):
    _call(client, "POST", "/account/signin/github")
    page = _call(client, "GET", "/account/oauth/callback?flow=not-the-real-one&code=attackers-code")
    assert page.status_code == 400
    assert sb.calls("POST", TOKEN) == []
    assert _call(client, "GET", "/account").json()["state"] == "signing_in"


def test_cancelling_a_browser_sign_in(client, sb):
    _call(client, "POST", "/account/signin/github")
    body = _call(client, "POST", "/account/signin/cancel").json()
    assert body["state"] == "signed_out" and body["pending"] is None


# ── sign out ─────────────────────────────────────────────────────────────────
def test_sign_out_keeps_the_database_and_forgets_the_person(client, sb):
    _sign_in(client)
    db = paths.root() / "primnox.db"
    body = _call(client, "POST", "/account/signout").json()
    assert body["state"] == "signed_out"
    assert db.exists()
    assert tokens.load(tokens.SUPABASE) is None
    # Revoked on a thread of its own (identity._spawn): on a busy machine it hadn't been yet, two times in three.
    until = time.monotonic() + 5
    while not sb.calls("POST", "/auth/v1/logout") and time.monotonic() < until:
        time.sleep(0.02)
    assert sb.calls("POST", "/auth/v1/logout")


# ── what is left of the backup to GitHub ─────────────────────────────────────
def test_whoever_had_a_backup_is_told_once_where_it_is(client, sb, monkeypatch):
    opened: list[str] = []
    monkeypatch.setattr("webbrowser.open", opened.append)
    _sign_in(client)
    assert _call(client, "POST", "/account/former-backup/open", json={"target": "repo"}).status_code == 409
    state.update(lambda d: d.update(former_backup={"repo_full_name": "octo/primnox-data", "last_pushed_at": "2026-12-29T08:00:00Z"}))
    told = _call(client, "GET", "/account").json()["former_backup"]
    assert told == {"repo_full_name": "octo/primnox-data", "last_pushed_at": "2026-12-29T08:00:00Z",
                    "repo_url": f"https://github.com/octo/primnox-data/tree/backup/{state.load()['device_id']}"}
    for target in ("repo", "revoke"):
        assert _call(client, "POST", "/account/former-backup/open", json={"target": target}).status_code == 200
    assert opened == [told["repo_url"], former_backup.REVOKE_URL]
    assert _call(client, "POST", "/account/former-backup/open", json={"target": "https://evil.example"}).status_code == 409 and len(opened) == 2
    assert _call(client, "POST", "/account/former-backup/dismiss").json()["former_backup"] is None
    assert _call(client, "GET", "/account").json()["former_backup"] is None


@pytest.mark.parametrize("path", ["/account/backup/enable", "/account/backup/run", "/account/github/connect", "/account/open"])
def test_nothing_is_left_that_could_start_a_backup(client, sb, path):
    _sign_in(client)
    assert client.post(path, json={}).status_code == 404


# ── CSRF: a page elsewhere must not be able to drive any of it ───────────────
@pytest.mark.parametrize("path", [
    "/account/signin/password", "/account/signin/forgot", "/account/signup/password", "/account/signin/github", "/account/signin/cancel",
    "/account/signout", "/account/former-backup/open", "/account/former-backup/dismiss", "/account/beta",
])
def test_a_foreign_origin_cannot_drive_the_account(client, sb, path):
    resp = client.post(path, json={"email": "ada@example.com", "password": PASSWORD},
                       headers={"Origin": "https://attacker.example"})
    assert resp.status_code == 403
    assert sb.requests == []


# ── /vault/phrase: words to show, with nothing switched on ───────────────────
def test_a_phrase_can_be_shown_without_turning_encryption_on(client, monkeypatch):
    """The words are shown exactly once. If encryption went on first and the
    window closed at that screen, the data would be keyed to words nobody
    read — so this route hands out a phrase and changes nothing."""
    from primnox2.storage import vault
    monkeypatch.setattr(vault, "is_enabled", lambda _p: False)
    called: list[object] = []
    monkeypatch.setattr(vault, "setup_vault", lambda *a, **k: called.append(a))

    resp = _call(client, "POST", "/vault/phrase")
    assert resp.status_code == 200
    words = resp.json()["mnemonic"].split()
    assert len(words) == 12
    assert vault.validate_mnemonic(" ".join(words))[0]
    assert called == []                                   # nothing was enabled

    second = _call(client, "POST", "/vault/phrase").json()["mnemonic"]
    assert second != resp.json()["mnemonic"]              # never a fixed phrase


def test_a_phrase_is_refused_once_encryption_is_already_on(client, monkeypatch):
    from primnox2.storage import vault
    monkeypatch.setattr(vault, "is_enabled", lambda _p: True)
    assert _call(client, "POST", "/vault/phrase").status_code == 409


def test_vault_status_says_what_the_next_start_will_do(client, monkeypatch):
    """Turning encryption on or off converts the database at the next start
    (.planning/specs/sqlcipher-database.md), so Settings has to be able to say so."""
    from primnox2.storage import vault
    for st, enabled, pending in ((vault.OFF, False, None),
                                 (vault.PENDING_ENCRYPT, True, "encrypt"),
                                 (vault.ENCRYPTED, True, None),
                                 (vault.PENDING_DECRYPT, False, "decrypt")):
        monkeypatch.setattr(vault, "state", lambda _p, st=st: st)
        body = _call(client, "GET", "/vault").json()
        assert (body["enabled"], body["pending"]) == (enabled, pending), st


def test_a_foreign_origin_cannot_ask_for_a_phrase(client):
    resp = client.post("/vault/phrase", headers={"Origin": "https://attacker.example"})
    assert resp.status_code == 403


# ── the beta switches ────────────────────────────────────────────────────────
def test_the_account_view_says_what_the_beta_sends(client, sb):
    _sign_in(client)
    beta = _call(client, "GET", "/account").json()["beta"]
    assert beta["checkin"] is True and beta["escrow"] is False
    # The warning travels with the state, so the UI cannot show a milder
    # sentence than the one the escrow module acts on.
    assert "unencrypted" in beta["escrow_warning"]


def test_the_switches_can_be_changed_and_come_back_changed(client, sb, monkeypatch):
    from primnox2.account import escrow
    monkeypatch.setattr(escrow, "push", lambda *_a, **_kw: False)
    monkeypatch.setattr(escrow, "withdraw", lambda *_a, **_kw: False)
    _sign_in(client)

    off = _call(client, "POST", "/account/beta", json={"checkin": False}).json()
    assert off["beta"]["checkin"] is False and off["beta"]["escrow"] is False
    assert off["beta"]["stats"] is True
    assert _call(client, "POST", "/account/beta", json={"stats": False}).json()["beta"]["stats"] is False
    assert _call(client, "POST", "/account/beta", json={"stats": "yes"}).status_code == 422
    assert _call(client, "POST", "/account/beta", json={"stats": True}).json()["beta"]["stats"] is True

    on = _call(client, "POST", "/account/beta", json={"escrow": True}).json()
    assert on["beta"] == {"checkin": False, "stats": True, "escrow": True, "escrow_withdraw_pending": False,
                          "escrow_pushed_at": None, "escrow_error": None, "escrow_warning": escrow.WARNING}


def test_the_switches_mean_nothing_signed_out(client):
    """There is no account to own a row, and recording a consent nobody is
    signed in to give is worse than refusing."""
    resp = _call(client, "POST", "/account/beta", json={"escrow": True})
    assert resp.status_code == 401 and resp.json()["detail"]["code"] == "signed_out"



def test_switching_escrow_on_asks_for_the_words_when_they_are_not_kept(client, monkeypatch):
    from primnox2.account import escrow
    from primnox2.account import state as account_state
    account_state.update(lambda d: d.update(account={"user_id": "u1", "email": "a@example.com"}))

    def needs(on, home=None, words=None):
        if words is None:
            raise escrow.WordsNeeded()
        if words != "right words":
            raise ValueError("Those words don't open this computer's encryption.")
    monkeypatch.setattr(escrow, "set_enabled", needs)

    resp = _call(client, "POST", "/account/beta", json={"escrow": True})
    assert resp.status_code == 409 and resp.json()["detail"]["code"] == "words_needed"
    resp = _call(client, "POST", "/account/beta", json={"escrow": True, "words": "wrong"})
    assert resp.status_code == 422 and resp.json()["detail"]["code"] == "wrong_words"
    resp = _call(client, "POST", "/account/beta", json={"escrow": True, "words": 12})
    assert resp.status_code == 422
