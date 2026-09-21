"""The device-flow state machine: pending → approved, and every way it ends
without a sign-in (expired, denied, switched off, cancelled)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from account_fakes import FakeGitHub, FakeKeyring  # noqa: E402
from primnox2.account import github, signin, state, tokens  # noqa: E402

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
    monkeypatch.setattr(signin, "_wait", lambda _event, seconds: waits.append(seconds) or False)
    spawned = []
    monkeypatch.setattr(signin, "_spawn", spawned.append)
    signin.reset()
    yield {"gh": gh, "home": tmp_path, "waits": waits, "spawned": spawned, "kr": kr}
    signin.reset()
    tokens.forget_memory()


def _run(env):
    signin.start(env["home"])
    signin.run(env["spawned"][-1])


def test_pending_then_approved_signs_in(env):
    env["gh"].on("POST", "/login/oauth/access_token",
                 (200, {"error": "authorization_pending"}), (200, APPROVED))
    _run(env)
    data = state.load(env["home"])
    assert data["account"]["login"] == "octo"
    assert data["account"]["github_id"] == 7
    assert data["last_owner_id"] == 7
    assert data["account"]["credentials_saved"] is True
    assert tokens.load().access_token == "ghu_x"
    assert signin.device_view() is None                    # flow is over
    # The token and the device code never touch account.json.
    raw = (env["home"] / state.FILE).read_text(encoding="utf-8")
    assert "ghu_x" not in raw and "ghr_x" not in raw and "dc-secret" not in raw


def test_slow_down_adds_five_seconds(env):
    env["gh"].on("POST", "/login/oauth/access_token",
                 (200, {"error": "slow_down"}), (200, APPROVED))
    _run(env)
    assert env["waits"][:2] == [5.0, 10.0]


@pytest.mark.parametrize("error, status", [
    ("expired_token", signin.EXPIRED),
    ("access_denied", signin.DENIED),
    ("device_flow_disabled", signin.DISABLED),
])
def test_each_ending_is_its_own_state(env, error, status):
    env["gh"].on("POST", "/login/oauth/access_token", (200, {"error": error}))
    _run(env)
    assert signin.device_view()["status"] == status
    assert state.load(env["home"])["account"] is None
    assert tokens.load() is None


def test_the_code_expiring_locally_ends_the_flow(env, monkeypatch):
    clock = iter([1_000.0, 1_000.0, 5_000.0])
    monkeypatch.setattr(signin, "_now", lambda: next(clock))
    env["gh"].on("POST", "/login/oauth/access_token", (200, {"error": "authorization_pending"}))
    _run(env)
    assert signin.device_view()["status"] == signin.EXPIRED


def test_start_twice_returns_the_same_code(env):
    first = signin.start(env["home"])
    second = signin.start(env["home"])
    assert first["user_code"] == second["user_code"] == "WDJB-MJHT"
    assert len(env["gh"].calls("POST", "/login/device/code")) == 1
    assert len(env["spawned"]) == 1


def test_start_after_a_failed_flow_gets_a_new_code(env):
    env["gh"].on("POST", "/login/oauth/access_token", (200, {"error": "access_denied"}))
    _run(env)
    signin.start(env["home"])
    assert len(env["gh"].calls("POST", "/login/device/code")) == 2


def test_disabled_device_flow_surfaces_on_start(env):
    env["gh"].on("POST", "/login/device/code", (200, {"error": "device_flow_disabled"}))
    with pytest.raises(signin.SigninError) as err:
        signin.start(env["home"])
    assert err.value.code == "device_flow_disabled" and err.value.status == 503


def test_offline_start_is_a_signin_error_the_user_can_act_on(env, monkeypatch):
    import httpx

    def offline(_request):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(github, "_transport", httpx.MockTransport(offline))
    with pytest.raises(signin.SigninError) as err:
        signin.start(env["home"])
    assert err.value.code == "github_unreachable" and err.value.status == 502


def test_open_without_a_flow_is_refused(env):
    with pytest.raises(signin.SigninError) as err:
        signin.open_browser()
    assert err.value.code == "no_signin_in_progress"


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
    assert state.load(env["home"])["account"]["login"] == "octo"


def test_cancel_stops_polling(env, monkeypatch):
    signin.start(env["home"])
    flow = env["spawned"][-1]
    signin.cancel()
    monkeypatch.setattr(signin, "_wait", lambda event, _s: event.is_set())
    signin.run(flow)
    assert env["gh"].calls("POST", "/login/oauth/access_token") == []
    assert signin.device_view() is None


def test_a_different_account_blocks_backup_until_confirmed(env):
    state.update(lambda d: d.update(last_owner_id=99), env["home"])
    state.update(lambda d: d["backup"].update(enabled=True), env["home"])
    env["gh"].on("POST", "/login/oauth/access_token", (200, APPROVED))
    _run(env)
    data = state.load(env["home"])
    assert data["last_owner_id"] == 99
    assert data["backup"]["owner_mismatch"] is True
    assert data["backup"]["enabled"] is False


def test_sign_out_clears_tokens_and_account_but_keeps_the_machine(env):
    env["gh"].on("POST", "/login/oauth/access_token", (200, APPROVED))
    _run(env)
    device = state.load(env["home"])["device_id"]
    signin.sign_out(env["home"])
    data = state.load(env["home"])
    assert data["account"] is None and data["device_id"] == device and data["last_owner_id"] == 7
    assert tokens.load() is None and env["kr"].store == {}


def test_signing_in_again_clears_reauth_needed(env):
    state.update(lambda d: d.update(account={"github_id": 7, "reauth_needed": True}, last_owner_id=7),
                 env["home"])
    env["gh"].on("POST", "/login/oauth/access_token", (200, APPROVED))
    _run(env)
    assert state.load(env["home"])["account"]["reauth_needed"] is False
