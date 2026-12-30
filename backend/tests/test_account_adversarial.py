"""Adversarial probes for sign-in — each test states the behaviour
that must hold, and was written to break the code, not to confirm it.

Grouped by the angle of attack. Every probe here started as a suspected bug.
"""
from __future__ import annotations

import json
import logging
import sys
import threading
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

PASSWORD = "correct horse battery"
TOKEN = "/auth/v1/token"


class WindowsKeyring(FakeKeyring):
    """The real Windows Credential Manager refuses anything over 1,280
    characters (measured on this machine: CredWrite error 1783)."""
    LIMIT = 1280

    def set_password(self, service, user, value):
        if len(value) > self.LIMIT:
            raise OSError(1783, "CredWrite", "The stub received bad data")
        super().set_password(service, user, value)


def big_session(uid="u-1"):
    """A session the size Supabase really returns after Continue with GitHub:
    the access token carries the whole GitHub profile."""
    return {"access_token": "eyJ" + "a" * 1300, "refresh_token": "v1.shortrefresh", "expires_in": 3600,
            "expires_at": 9e12,
            "user": {"id": uid, "email": "ada@example.com", "app_metadata": {"provider": "github"},
                     "user_metadata": {"full_name": "Ada"}}}


def small_session(uid="u-1"):
    return {"access_token": f"at-{uid}", "refresh_token": f"rt-{uid}", "expires_in": 3600, "expires_at": 9e12,
            "user": {"id": uid, "email": f"{uid}@example.com", "app_metadata": {"provider": "email"},
                     "user_metadata": {}}}


@pytest.fixture
def env(monkeypatch, tmp_path):
    tokens.forget_memory()
    kr = WindowsKeyring()
    monkeypatch.setattr(tokens, "_keyring", lambda: kr)
    sb = FakeGitHub().install(monkeypatch, module=supabase)
    opened: list[str] = []
    monkeypatch.setattr(identity, "_open", lambda url: bool(opened.append(url)) or True)
    monkeypatch.setattr(identity, "_spawn", lambda fn: fn())
    identity._access_tokens.clear()
    identity.reset()
    yield {"sb": sb, "home": tmp_path, "kr": kr, "opened": opened}
    identity.reset()
    tokens.forget_memory()


def _flow(opened) -> str:
    q = {k: v[0] for k, v in parse_qs(urlsplit(opened[-1]).query).items()}
    return parse_qs(urlsplit(q["redirect_to"]).query)["flow"][0]


# ── keyring ──────────────────────────────────────────────────────────────────
def test_a_github_login_session_survives_the_windows_keyring_limit(env):
    env["sb"].on("POST", f"{TOKEN}?grant_type=pkce", (200, big_session()))
    identity.start_github(env["home"])
    identity.finish_github(_flow(env["opened"]), "code")
    tokens.forget_memory()                            # a restart
    assert tokens.load(tokens.SUPABASE) is not None, "session lost: the keyring refused it"
    assert state.load(env["home"])["account"]["credentials_saved"] is True


def test_sign_out_after_a_restart_still_revokes_a_github_login_session(env):
    env["sb"].on("POST", f"{TOKEN}?grant_type=pkce", (200, big_session()))
    env["sb"].on("POST", f"{TOKEN}?grant_type=refresh_token", (200, {"access_token": "fresh"}))
    env["sb"].on("POST", "/auth/v1/logout?scope=local", (204, {}))
    identity.start_github(env["home"])
    identity.finish_github(_flow(env["opened"]), "code")
    tokens.forget_memory()                            # a restart
    identity.sign_out(env["home"])
    assert env["sb"].calls("POST", "/auth/v1/logout"), "nothing revoked: the session never reached the keyring"


# ── one person at a time ─────────────────────────────────────────────────────
def test_signing_in_with_a_password_abandons_a_github_sign_in_left_open(env):
    env["sb"].on("POST", f"{TOKEN}?grant_type=password", (200, small_session("u-a")))
    env["sb"].on("POST", f"{TOKEN}?grant_type=pkce", (200, small_session("u-b")))
    identity.start_github(env["home"])
    flow = _flow(env["opened"])
    identity.sign_in_password("a@example.com", PASSWORD, env["home"])
    # The forgotten browser tab finishes later, as someone else:
    with pytest.raises(identity.IdentityError):
        identity.finish_github(flow, "code")
    assert state.load(env["home"])["account"]["user_id"] == "u-a"
    assert identity.pending_view() is None


def test_where_a_backup_went_is_not_the_next_persons_business(env):
    was = {"repo_full_name": "ada-gh/primnox-data", "last_pushed_at": "2026-09-21T00:00:00Z"}
    state.update(lambda d: d.update(account={"user_id": "u-old"}, former_backup=was), env["home"])
    env["sb"].on("POST", f"{TOKEN}?grant_type=password", (200, small_session("u-old")))
    identity.sign_in_password("old@example.com", PASSWORD, env["home"])
    assert state.load(env["home"])["former_backup"] == was                          # the same person, once more
    env["sb"].on("POST", f"{TOKEN}?grant_type=password", (200, small_session("u-new")))
    identity.sign_in_password("new@example.com", PASSWORD, env["home"])
    assert "ada-gh" not in (env["home"] / state.FILE).read_text(encoding="utf-8")
    state.update(lambda d: d.update(former_backup=was), env["home"])
    identity.sign_out(env["home"])
    assert "ada-gh" not in (env["home"] / state.FILE).read_text(encoding="utf-8")


# ── the browser sign-in in the UI ────────────────────────────────────────────
def test_a_browser_sign_in_that_never_comes_back_stops_saying_pending(env, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(identity, "_now", lambda: clock[0])
    identity.start_github(env["home"])
    clock[0] += identity.OAUTH_TTL_S + 1
    view = identity.pending_view()
    assert view is None or view["status"] != "pending", "the screen would say 'finish in your browser' forever"


# ── account.json that is valid JSON but the wrong shape ──────────────────────
@pytest.mark.parametrize("broken", [
    {"version": 2, "device_id": "d", "backup": "not-a-dict"},
    {"version": 2, "device_id": "d", "backup": ["list"]},
    {"version": 2, "backup": {}},                                         # device_id missing
    {"version": 2, "device_id": "d", "account": "not-a-dict", "backup": {}},
    {"version": 2, "device_id": 12, "github": 5, "backup": {"enabled": "yes"}},
    {"version": 2, "device_id": "d", "backup": {"repo_full_name": "x/y\n?z", "last_pushed_at": "2026-12-01T00:00:00Z"}},
    {"version": 2, "device_id": "d", "former_backup": {"repo_full_name": ["a/b"]}},
])
def test_a_mangled_account_file_never_locks_the_user_out(env, broken):
    (env["home"] / state.FILE).write_text(json.dumps(broken), encoding="utf-8")
    data = state.load(env["home"])
    assert data["former_backup"] is None and isinstance(data["device_id"], str) and data["device_id"]
    assert data["account"] is None or isinstance(data["account"], dict)
    former_backup.view(data)                                 # and the view can be built from it


# ── what leaves the process ──────────────────────────────────────────────────
def test_the_oauth_code_never_reaches_the_access_log(monkeypatch, caplog):
    from primnox2.app import app
    tokens.forget_memory()
    monkeypatch.setattr(tokens, "_keyring", lambda: FakeKeyring())
    FakeGitHub().install(monkeypatch, module=supabase).on(
        "POST", f"{TOKEN}?grant_type=pkce", (200, small_session()))
    opened: list[str] = []
    monkeypatch.setattr(identity, "_open", opened.append)
    identity.reset()
    records: list[str] = []

    class Grab(logging.Handler):
        def emit(self, record):
            records.append(record.getMessage())

    handler = Grab()
    for name in ("uvicorn.access", "uvicorn", "primnox2", "primnox2.account", ""):
        logging.getLogger(name).addHandler(handler)
    try:
        with TestClient(app) as c:
            with state._lock:
                (paths.root() / state.FILE).unlink(missing_ok=True)
            c.post("/account/signin/github")
            c.get(f"/account/oauth/callback?flow={_flow(opened)}&code=SECRET-AUTH-CODE")
            with state._lock:
                (paths.root() / state.FILE).unlink(missing_ok=True)
    finally:
        for name in ("uvicorn.access", "uvicorn", "primnox2", "primnox2.account", ""):
            logging.getLogger(name).removeHandler(handler)
        identity.reset()
        tokens.forget_memory()
    assert not any("SECRET-AUTH-CODE" in r for r in records)


def test_a_page_on_another_host_cannot_read_who_is_signed_in(monkeypatch):
    """DNS rebinding: a site whose name resolves to 127.0.0.1 is same-origin
    with this server, so only the Host header can tell it apart."""
    from primnox2.app import app
    with TestClient(app) as c:
        with state._lock:
            (paths.root() / state.FILE).unlink(missing_ok=True)
        state.update(lambda d: d.update(account={"user_id": "u-1", "email": "private@example.com"}))
        resp = c.get("/account", headers={"Host": "attacker.example:4109"})
        with state._lock:
            (paths.root() / state.FILE).unlink(missing_ok=True)
    assert "private@example.com" not in resp.text


# ── the success page after a reload ──────────────────────────────────────────
def test_reloading_the_success_page_does_not_claim_sign_in_failed(env):
    env["sb"].on("POST", f"{TOKEN}?grant_type=pkce", (200, small_session()))
    identity.start_github(env["home"])
    flow = _flow(env["opened"])
    identity.finish_github(flow, "code")
    # A reload of the same URL after success: signed in, so it must not say otherwise.
    try:
        identity.finish_github(flow, "code")
        outcome = "ok"
    except identity.IdentityError as exc:
        outcome = exc.code
    assert outcome in ("ok", "already_signed_in"), f"reload says sign-in failed ({outcome}) though it worked"


# ── concurrency ──────────────────────────────────────────────────────────────
def test_two_password_sign_ins_at_once_leave_one_consistent_account(env):
    env["sb"].on("POST", f"{TOKEN}?grant_type=password",
                 lambda r: (200, small_session("u-" + json.loads(r.content)["email"].split("@")[0])))
    errors: list[BaseException] = []

    def go(name):
        try:
            identity.sign_in_password(f"{name}@example.com", PASSWORD, env["home"])
        except BaseException as exc:                  # noqa: BLE001 — collected for the assert
            errors.append(exc)

    threads = [threading.Thread(target=go, args=(n,)) for n in ("a", "b", "c", "d")]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors
    acct = state.load(env["home"])["account"]
    session = tokens.load(tokens.SUPABASE)
    assert session.refresh_token == f"rt-{acct['user_id']}", "keyring holds one person, account.json another"


# ── GitHub side of backup ────────────────────────────────────────────────────
# ── when the outside world doesn't cooperate ─────────────────────────────────
def test_sign_out_on_a_black_holed_network_signs_out_locally_at_once(env, monkeypatch):
    import time as _time
    state.update(lambda d: d.update(account={"user_id": "u-1"}), env["home"])
    tokens.save(tokens.Tokens(access_token="at", refresh_token="rt", access_expires_at=9e12), tokens.SUPABASE)
    release = threading.Event()

    def black_hole(_request):
        release.wait(5)                      # a network that swallows packets
        raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(supabase, "_transport", httpx.MockTransport(black_hole))
    t = threading.Thread(target=identity.sign_out, args=(env["home"],))
    t.start()
    _time.sleep(0.5)
    try:
        assert state.load(env["home"])["account"] is None, "sign-out waits on the network before signing out"
    finally:
        release.set()
        t.join()


def test_when_no_browser_opens_the_sign_in_does_not_wait_forever(env, monkeypatch):
    monkeypatch.setattr(identity, "_open", lambda _url: False)      # webbrowser.open failed
    identity.start_github(env["home"])
    view = identity.pending_view()
    assert view is None or view["status"] != "pending" or view.get("url"), \
        "no browser opened and nothing tells the person where to go"
