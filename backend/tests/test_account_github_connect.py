"""Connect GitHub (backup only): the device-flow state machine, pending →
approved, and every way it ends without a connection (expired, denied,
switched off, cancelled)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from account_fakes import FakeGitHub, FakeKeyring  # noqa: E402
from primnox2.account import github, github_connect, state, tokens  # noqa: E402

DEVICE = {"device_code": "dc-secret", "user_code": "WDJB-MJHT",
          "verification_uri": "https://github.com/login/device", "expires_in": 900, "interval": 5}
APPROVED = {"access_token": "ghu_x", "refresh_token": "ghr_x", "expires_in": 28800,
            "refresh_token_expires_in": 15897600}
USER = {"id": 7, "login": "octo", "name": "Octo Cat", "avatar_url": "https://avatars.example/7"}


@pytest.fixture
def env(monkeypatch, tmp_path):
    tokens.forget_memory()
    kr = FakeKeyring()
    monkeypatch.setattr(tokens, "_keyring", lambda: kr)
    gh = FakeGitHub().install(monkeypatch)
    gh.on("POST", "/login/device/code", (200, DEVICE))
    gh.on("GET", "/user", (200, USER))
    waits: list[float] = []
    monkeypatch.setattr(github_connect, "_wait", lambda _event, seconds: waits.append(seconds) or False)
    spawned = []
    monkeypatch.setattr(github_connect, "_spawn", spawned.append)
    github_connect.reset()
    state.update(lambda d: d.update(account={"user_id": "u-1", "email": "o@example.com"},
                                    last_owner_id="u-1"), tmp_path)
    yield {"gh": gh, "home": tmp_path, "waits": waits, "spawned": spawned, "kr": kr}
    github_connect.reset()
    tokens.forget_memory()


def _run(env):
    github_connect.start(env["home"])
    github_connect.run(env["spawned"][-1])


def test_pending_then_approved_connects_github(env):
    env["gh"].on("POST", "/login/oauth/access_token",
                 (200, {"error": "authorization_pending"}), (200, APPROVED))
    _run(env)
    data = state.load(env["home"])
    assert data["github"]["login"] == "octo"
    assert data["github"]["github_id"] == 7
    assert data["github"]["credentials_saved"] is True
    # The Primnox account and the machine's owner are not GitHub's to change.
    assert data["account"]["user_id"] == "u-1" and data["last_owner_id"] == "u-1"
    assert tokens.load(tokens.GITHUB).access_token == "ghu_x"
    assert tokens.load(tokens.SUPABASE) is None
    assert github_connect.device_view() is None            # flow is over
    # The token and the device code never touch account.json.
    raw = (env["home"] / state.FILE).read_text(encoding="utf-8")
    assert "ghu_x" not in raw and "ghr_x" not in raw and "dc-secret" not in raw


def test_connecting_needs_a_primnox_account(env):
    state.update(state.clear_account, env["home"])
    with pytest.raises(github_connect.ConnectError) as err:
        github_connect.start(env["home"])
    assert err.value.code == "signed_out"
    assert env["gh"].requests == []


def test_slow_down_adds_five_seconds(env):
    env["gh"].on("POST", "/login/oauth/access_token",
                 (200, {"error": "slow_down"}), (200, APPROVED))
    _run(env)
    assert env["waits"][:2] == [5.0, 10.0]


@pytest.mark.parametrize("error, status", [
    ("expired_token", github_connect.EXPIRED),
    ("access_denied", github_connect.DENIED),
    ("device_flow_disabled", github_connect.DISABLED),
])
def test_each_ending_is_its_own_state(env, error, status):
    env["gh"].on("POST", "/login/oauth/access_token", (200, {"error": error}))
    _run(env)
    assert github_connect.device_view()["status"] == status
    assert state.load(env["home"])["github"] is None
    assert tokens.load(tokens.GITHUB) is None


def test_the_code_expiring_locally_ends_the_flow(env, monkeypatch):
    clock = iter([1_000.0, 1_000.0, 5_000.0])
    monkeypatch.setattr(github_connect, "_now", lambda: next(clock))
    env["gh"].on("POST", "/login/oauth/access_token", (200, {"error": "authorization_pending"}))
    _run(env)
    assert github_connect.device_view()["status"] == github_connect.EXPIRED


def test_start_twice_returns_the_same_code(env):
    first = github_connect.start(env["home"])
    second = github_connect.start(env["home"])
    assert first["user_code"] == second["user_code"] == "WDJB-MJHT"
    assert len(env["gh"].calls("POST", "/login/device/code")) == 1
    assert len(env["spawned"]) == 1


def test_start_after_a_failed_flow_gets_a_new_code(env):
    env["gh"].on("POST", "/login/oauth/access_token", (200, {"error": "access_denied"}))
    _run(env)
    github_connect.start(env["home"])
    assert len(env["gh"].calls("POST", "/login/device/code")) == 2


def test_disabled_device_flow_surfaces_on_start(env):
    env["gh"].on("POST", "/login/device/code", (200, {"error": "device_flow_disabled"}))
    with pytest.raises(github_connect.ConnectError) as err:
        github_connect.start(env["home"])
    assert err.value.code == "device_flow_disabled" and err.value.status == 503


def test_offline_start_is_a_signin_error_the_user_can_act_on(env, monkeypatch):
    import httpx

    def offline(_request):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(github, "_transport", httpx.MockTransport(offline))
    with pytest.raises(github_connect.ConnectError) as err:
        github_connect.start(env["home"])
    assert err.value.code == "github_unreachable" and err.value.status == 502


def test_open_without_a_flow_is_refused(env):
    with pytest.raises(github_connect.ConnectError) as err:
        github_connect.open_browser()
    assert err.value.code == "no_connect_in_progress"


def test_a_network_blip_while_polling_keeps_the_flow_alive(env, monkeypatch):
    calls = {"n": 0}
    real = github.poll_device_token

    def flaky(code):
        calls["n"] += 1
        if calls["n"] == 1:
            raise github.Unreachable("offline")
        return real(code)

    monkeypatch.setattr(github, "poll_device_token", flaky)
    env["gh"].on("POST", "/login/oauth/access_token", (200, APPROVED))
    _run(env)
    assert state.load(env["home"])["github"]["login"] == "octo"


def test_cancel_stops_polling(env, monkeypatch):
    github_connect.start(env["home"])
    flow = env["spawned"][-1]
    github_connect.cancel()
    monkeypatch.setattr(github_connect, "_wait", lambda event, _s: event.is_set())
    github_connect.run(flow)
    assert env["gh"].calls("POST", "/login/oauth/access_token") == []
    assert github_connect.device_view() is None


def test_a_different_github_account_drops_the_old_repo_settings(env):
    state.update(lambda d: (d.update(github={"github_id": 99, "login": "someone-else"}),
                            d["backup"].update(enabled=True, repo_full_name="someone-else/primnox-data",
                                               repo_id=5, installation_id=11)), env["home"])
    env["gh"].on("POST", "/login/oauth/access_token", (200, APPROVED))
    _run(env)
    data = state.load(env["home"])
    assert data["github"]["login"] == "octo"
    assert data["backup"]["enabled"] is False and data["backup"]["repo_full_name"] is None


def test_reconnecting_the_same_account_keeps_backup(env):
    state.update(lambda d: (d.update(github={"github_id": 7, "login": "octo", "reauth_needed": True}),
                            d["backup"].update(enabled=True, repo_full_name="octo/primnox-data")), env["home"])
    env["gh"].on("POST", "/login/oauth/access_token", (200, APPROVED))
    _run(env)
    data = state.load(env["home"])
    assert data["github"]["reauth_needed"] is False
    assert data["backup"]["enabled"] is True and data["backup"]["repo_full_name"] == "octo/primnox-data"


def test_disconnect_forgets_github_but_keeps_the_account(env):
    env["gh"].on("POST", "/login/oauth/access_token", (200, APPROVED))
    _run(env)
    github_connect.disconnect(env["home"])
    data = state.load(env["home"])
    assert data["github"] is None and data["backup"]["enabled"] is False
    assert data["account"]["user_id"] == "u-1"
    assert tokens.load(tokens.GITHUB) is None and env["kr"].store == {}


def test_signing_out_mid_approval_does_not_store_the_token(env):
    env["gh"].on("POST", "/login/oauth/access_token", (200, APPROVED))
    github_connect.start(env["home"])
    flow = env["spawned"][-1]
    github_connect.cancel()                    # sign-out resets the flow
    github_connect._wait = lambda _e, _s: False  # GitHub answers anyway
    github_connect.run(flow)
    assert tokens.load(tokens.GITHUB) is None
    assert state.load(env["home"])["github"] is None
