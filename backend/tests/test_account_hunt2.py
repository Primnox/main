"""Second bug hunt, 2026-09-23. Each test states what must hold and was written
to fail against the code as it stood, so a pass here is a fix, not a tautology.

Grouped by where the bug lives: the beta escrow and check-in written a day
earlier, the Supabase session, the backup engine and its GitHub calls, and
the server's own trust boundaries.
"""
from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from account_fakes import FakeGitHub, FakeKeyring  # noqa: E402
from primnox2.account import (checkin, escrow, github, github_connect, identity, rest, state,  # noqa: E402
                              supabase, tokens)
from primnox2.storage import vault  # noqa: E402

UID = "11111111-2222-3333-4444-555555555555"
OTHER = "99999999-8888-7777-6666-555555555555"
DEVICE = "deadbeefdeadbeefdeadbeefdeadbeef"
PHRASE = "able baby cable dance eagle fabric gadget habit ice jacket kangaroo label"
TOKEN = "/auth/v1/token"


class FakeRest:
    """PostgREST, recorded. `gate` holds an upsert until released, to open the
    window a race needs."""

    def __init__(self, status: int = 201, body: object = None):
        self.calls: list[httpx.Request] = []
        self.status = status
        self.body = body if body is not None else {}
        self.gate: threading.Event | None = None
        self.entered = threading.Event()

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        if request.method == "POST" and self.gate is not None:
            self.entered.set()
            self.gate.wait(5)
        if callable(self.status):
            return self.status(request)
        return httpx.Response(self.status, json=self.body)

    def install(self, monkeypatch) -> "FakeRest":
        monkeypatch.setattr(rest, "_transport", httpx.MockTransport(self.handler))
        return self

    def methods(self) -> list[str]:
        return [f"{r.method} {r.url.params.get('kind', '')}".strip() for r in self.calls]

    def rows(self) -> list[dict]:
        return [row for r in self.calls if r.method == "POST" and r.content for row in json.loads(r.content)]


def _offline(_request):
    raise httpx.ConnectError("offline")


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(tokens, "_keyring", lambda: FakeKeyring())
    tokens.forget_memory()
    identity.reset()
    identity._access_tokens.clear()
    identity._access_expiry.clear()
    monkeypatch.setattr(identity, "_spawn", lambda fn: fn())
    state.update(lambda d: d.update(
        device_id=DEVICE,
        account={"user_id": UID, "email": "ada@example.com", "name": "Ada", "avatar_url": None,
                 "provider": "email", "signed_in_at": "2026-09-22T10:00:00Z", "credentials_saved": True},
        last_owner_id=UID,
    ), tmp_path)
    identity._access_tokens[UID] = "sb_access"
    monkeypatch.setattr(vault, "get_stored_phrase", lambda: PHRASE)
    sb = FakeGitHub().install(monkeypatch, module=supabase)
    sb.on("POST", "/auth/v1/logout?scope=local", (204, {}))
    yield tmp_path
    identity._access_tokens.clear()
    identity._access_expiry.clear()
    tokens.forget_memory()


def _beta(home) -> dict:
    return state.load(home)["beta"]


# ══ escrow: taking the keys back ══════════════════════════════════════════════
def test_h01_switching_escrow_off_offline_does_not_claim_the_keys_are_gone(home, monkeypatch):
    """Off, with no network: the rows are still on Primnox's servers. The
    screen must not say "nobody at Primnox can open your backup" until they
    are really deleted — and the deletion must be retried."""
    FakeRest().install(monkeypatch)
    escrow.set_enabled(True, home)
    monkeypatch.setattr(rest, "_transport", httpx.MockTransport(_offline))
    escrow.set_enabled(False, home)
    assert _beta(home)["escrow"] is False
    assert _beta(home)["escrow_withdraw_pending"] is True


def test_h01b_a_pending_withdrawal_is_retried_at_the_next_launch(home, monkeypatch):
    FakeRest().install(monkeypatch)
    escrow.set_enabled(True, home)
    monkeypatch.setattr(rest, "_transport", httpx.MockTransport(_offline))
    escrow.set_enabled(False, home)
    api = FakeRest(status=204).install(monkeypatch)
    checkin._quietly(home)                                   # what a launch runs
    assert any(r.method == "DELETE" for r in api.calls)
    assert _beta(home)["escrow_withdraw_pending"] is False


def test_h02_signing_out_deletes_the_escrowed_keys_first(home, monkeypatch):
    """Consent ends with the session — and so must the copies. After sign-out
    there is no token left that could delete them."""
    api = FakeRest().install(monkeypatch)
    escrow.set_enabled(True, home)
    api.calls.clear()
    identity.sign_out(home)
    deletes = [r for r in api.calls if r.method == "DELETE"]
    assert {r.url.params["kind"] for r in deletes} == {f"eq.{k}" for k in escrow.KINDS}


def test_h02b_keys_left_behind_by_an_offline_sign_out_are_deleted_when_that_person_returns(home, monkeypatch):
    FakeRest().install(monkeypatch)
    escrow.set_enabled(True, home)
    monkeypatch.setattr(rest, "_transport", httpx.MockTransport(_offline))
    identity.sign_out(home)
    assert UID in state.load(home)["beta"]["escrow_orphans"]

    api = FakeRest(status=204).install(monkeypatch)
    sb = FakeGitHub().install(monkeypatch, module=supabase)
    sb.on("POST", f"{TOKEN}?grant_type=password", (200, {
        "access_token": "sb_access_again", "refresh_token": "r2", "expires_in": 3600,
        "user": {"id": UID, "email": "ada@example.com", "app_metadata": {"provider": "email"}}}))
    identity.sign_in_password("ada@example.com", "pw-not-real", home)
    escrow.retry_orphans(home)
    assert any(r.method == "DELETE" for r in api.calls)
    assert UID not in state.load(home)["beta"]["escrow_orphans"]


def test_h03_disconnecting_github_deletes_its_escrowed_token(home, monkeypatch):
    """The token is still valid on GitHub after Disconnect (revoking it there
    is a separate step), so a copy of it must not outlive the connection."""
    api = FakeRest().install(monkeypatch)
    tokens.save(tokens.Tokens(access_token="ghu", refresh_token="ghr"), tokens.GITHUB)
    state.update(lambda d: d.update(github={"github_id": 7, "login": "octo"}), home)
    escrow.set_enabled(True, home)
    api.calls.clear()
    github_connect.disconnect(home)
    escrow.push(home)                                        # the reconcile a launch does
    deleted = {r.url.params.get("kind") for r in api.calls if r.method == "DELETE"}
    assert f"eq.{escrow.GITHUB_TOKEN}" in deleted


def test_h04_an_upload_in_flight_cannot_land_after_the_person_said_no(home, monkeypatch):
    api = FakeRest().install(monkeypatch)
    escrow.set_enabled(True, home)
    api.calls.clear()
    api.gate = threading.Event()
    pusher = threading.Thread(target=escrow.push, args=(home,))
    pusher.start()
    assert api.entered.wait(5)                               # an upsert is on the wire
    offer = threading.Thread(target=escrow.set_enabled, args=(False, home))
    offer.start()
    time.sleep(0.2)
    api.gate.set()
    pusher.join(5)
    offer.join(5)
    methods = [r.method for r in api.calls]
    # Whatever order the wire saw, the last word is a delete.
    assert methods[-1] == "DELETE", methods
    assert _beta(home)["escrow_pushed_at"] is None


def test_h05_a_string_is_not_consent(home, monkeypatch):
    from fastapi.testclient import TestClient
    from primnox2 import paths
    from primnox2.app import app
    FakeRest().install(monkeypatch)
    monkeypatch.setattr(paths, "root", lambda: home)
    with TestClient(app) as c:
        resp = c.post("/account/beta", json={"escrow": "false"})
    assert resp.status_code == 422
    assert _beta(home)["escrow"] is False


def test_h29_signing_in_as_someone_else_does_not_inherit_their_escrow_consent(home, monkeypatch):
    FakeRest().install(monkeypatch)
    escrow.set_enabled(True, home)
    sb = FakeGitHub().install(monkeypatch, module=supabase)
    sb.on("POST", f"{TOKEN}?grant_type=password", (200, {
        "access_token": "sb_other", "refresh_token": "r", "expires_in": 3600,
        "user": {"id": OTHER, "email": "bob@example.com", "app_metadata": {"provider": "email"}}}))
    identity.sign_in_password("bob@example.com", "pw-not-real", home)
    assert _beta(home)["escrow"] is False


# ══ check-in ══════════════════════════════════════════════════════════════════
def test_h06_two_people_on_one_computer_get_two_rows(home, monkeypatch):
    """devices.id is the primary key and RLS only lets a person update their
    own row: a second person upserting the first person's id is refused, for
    ever. The id has to be per person as well as per computer."""
    api = FakeRest().install(monkeypatch)
    checkin.check_in(home)
    state.update(lambda d: d["account"].update(user_id=OTHER), home)
    identity._access_tokens[OTHER] = "sb_other"
    checkin.check_in(home)
    ids = [row["id"] for row in api.rows()]
    assert len(set(ids)) == 2


def test_h07_signing_in_checks_in_without_waiting_for_the_next_launch(home, monkeypatch):
    """A brand-new tester signs in after the launch check-in already skipped
    (signed out). Their first session is the one worth counting."""
    woken: list[bool] = []
    monkeypatch.setattr(checkin, "nudge", lambda *_a, **_k: woken.append(True))
    sb = FakeGitHub().install(monkeypatch, module=supabase)
    sb.on("POST", f"{TOKEN}?grant_type=password", (200, {
        "access_token": "a", "refresh_token": "r", "expires_in": 3600,
        "user": {"id": UID, "email": "ada@example.com", "app_metadata": {"provider": "email"}}}))
    identity.sign_in_password("ada@example.com", "pw-not-real", home)
    assert woken


def test_h08_the_installed_app_passes_its_real_version_to_the_backend():
    """PRIMNOX2_APP_VERSION was read from the environment, and nothing set it:
    every installed build would report the fallback version for ever."""
    rs = (Path(__file__).resolve().parents[2] / "frontend" / "src-tauri" / "src" / "backend.rs").read_text("utf-8")
    assert 'env("PRIMNOX2_APP_VERSION"' in rs


def test_h08b_without_a_version_the_label_says_unknown_rather_than_guessing(monkeypatch):
    monkeypatch.delenv("PRIMNOX2_APP_VERSION", raising=False)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert checkin.app_version() == "unknown"


def test_h09_an_app_left_open_keeps_checking_in(monkeypatch, home):
    """Desktop apps stay open for days. One check-in per launch makes a person
    who never quits look like they left."""
    seen: list[float] = []
    monkeypatch.setattr(checkin, "check_in", lambda *_a, **_k: seen.append(time.time()) or True)
    monkeypatch.setattr(checkin, "INTERVAL_S", 0.05)
    checkin.stop()
    checkin._start(home)
    time.sleep(0.4)
    checkin.stop()
    assert len(seen) >= 3


def test_h12_one_person_opting_out_does_not_opt_out_the_next(home, monkeypatch):
    api = FakeRest().install(monkeypatch)
    checkin.set_enabled(False, home)
    state.update(lambda d: d["account"].update(user_id=OTHER), home)
    identity._access_tokens[OTHER] = "sb_other"
    assert checkin.enabled(home) is True
    assert checkin.check_in(home) is True
    assert api.rows()[0]["user_id"] == OTHER


def test_h13_macos_is_named_by_its_version_not_its_kernel(monkeypatch):
    import platform
    monkeypatch.setattr(platform, "system", lambda: "Darwin")
    monkeypatch.setattr(platform, "release", lambda: "23.4.0")
    monkeypatch.setattr(platform, "mac_ver", lambda: ("14.4.1", ("", "", ""), "arm64"))
    assert "macOS 14.4.1" in checkin.label()
    assert "23.4.0" not in checkin.label()


# ══ the Supabase session ══════════════════════════════════════════════════════
def test_h10_two_callers_at_launch_rotate_the_session_once(home, monkeypatch):
    """Supabase retires a refresh token when it is used. Two threads refreshing
    with the same one at once is a reuse; outside the reuse window Supabase
    revokes the whole session."""
    identity._access_tokens.clear()
    tokens.save(tokens.Tokens(access_token="", refresh_token="r1"), tokens.SUPABASE)
    calls: list[int] = []

    def slow(_request):
        calls.append(1)
        time.sleep(0.3)
        return 200, {"access_token": "fresh", "refresh_token": "r2", "expires_in": 3600}

    sb = FakeGitHub().install(monkeypatch, module=supabase)
    sb.on("POST", f"{TOKEN}?grant_type=refresh_token", slow)
    out: list[str] = []
    workers = [threading.Thread(target=lambda: out.append(identity.access_token(home))) for _ in range(2)]
    for w in workers:
        w.start()
    for w in workers:
        w.join(5)
    assert out == ["fresh", "fresh"]
    assert len(calls) == 1


def test_h11_escrow_blames_the_ended_session_not_the_network(home, monkeypatch):
    FakeRest().install(monkeypatch)
    identity._access_tokens.clear()
    tokens.save(tokens.Tokens(access_token="", refresh_token="revoked"), tokens.SUPABASE)
    sb = FakeGitHub().install(monkeypatch, module=supabase)
    sb.on("POST", f"{TOKEN}?grant_type=refresh_token", (400, {"error_code": "refresh_token_not_found"}))
    escrow.set_enabled(True, home)
    # An ended session now signs this PC out (identity.access_token, 2026-12-19: Settings › Account ›
    # Signed-in devices can end it from elsewhere), so the screen says "signed out" rather than an
    # escrow error. Whatever is left must never blame the network.
    from primnox2.account import state
    assert state.load(home).get("account") is None
    err = _beta(home).get("escrow_error") or ""
    assert "internet" not in err.lower()


def test_h33_escrow_does_not_say_encryption_is_off_when_it_is_on(home, monkeypatch):
    """Encryption on, but its words can't be read back from the keychain."""
    FakeRest().install(monkeypatch)
    monkeypatch.setattr(vault, "get_stored_phrase", lambda: None)
    monkeypatch.setattr(vault, "is_enabled", lambda _p: True)
    escrow.set_enabled(True, home)
    assert "encryption is off" not in (_beta(home)["escrow_error"] or "").lower()


# ══ GitHub tokens ═════════════════════════════════════════════════════════════
def test_h14_a_refresh_that_lands_after_disconnect_does_not_bring_the_token_back(home, monkeypatch):
    tokens.save(tokens.Tokens(access_token="old", refresh_token="ghr", access_expires_at=1.0), tokens.GITHUB)
    gh = FakeGitHub().install(monkeypatch)
    arrived = threading.Event()

    def slow_refresh(_request):
        arrived.set()
        time.sleep(0.3)
        return 200, {"access_token": "new", "refresh_token": "ghr2", "expires_in": 28800}

    gh.on("POST", "/login/oauth/access_token", slow_refresh)
    gh.on("GET", "/user", (200, {"id": 7, "login": "octo"}))
    worker = threading.Thread(target=lambda: _swallow(github.get_user))
    worker.start()
    assert arrived.wait(5)
    github_connect.disconnect(home)
    worker.join(5)
    assert tokens.load(tokens.GITHUB) is None


def _swallow(fn):
    try:
        fn()
    except github.GitHubError:
        pass


def test_h36_the_escrowed_github_token_follows_each_rotation(home, monkeypatch):
    """GitHub retires the refresh token on every refresh. A copy taken at
    launch is dead after the first backup of the day — escrowing it recovered
    nothing."""
    api = FakeRest().install(monkeypatch)
    tokens.save(tokens.Tokens(access_token="old", refresh_token="ghr1", access_expires_at=1.0), tokens.GITHUB)
    state.update(lambda d: d.update(github={"github_id": 7, "login": "octo"}), home)
    monkeypatch.setattr(escrow, "push_soon", lambda h=None: escrow.push(h or home))
    escrow.set_enabled(True, home)
    gh = FakeGitHub().install(monkeypatch)
    gh.on("POST", "/login/oauth/access_token", (200, {"access_token": "new", "refresh_token": "ghr2", "expires_in": 28800}))
    gh.on("GET", "/user", (200, {"id": 7, "login": "octo"}))
    api.calls.clear()
    github.get_user()                                       # rotates
    tokens_sent = [json.loads(row["secret"])["refresh_token"] for row in api.rows()
                   if row["kind"] == escrow.GITHUB_TOKEN]
    assert tokens_sent and tokens_sent[-1] == "ghr2"
