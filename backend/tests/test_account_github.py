"""The GitHub client: device flow, token refresh without a client secret, and
the one-refresh-one-retry rule on 401."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from account_fakes import FakeGitHub, FakeKeyring, signed_in_tokens  # noqa: E402
from primnox2.account import github, tokens  # noqa: E402


@pytest.fixture
def gh(monkeypatch):
    tokens.forget_memory()
    monkeypatch.setattr(tokens, "_keyring", lambda: FakeKeyring())
    fake = FakeGitHub().install(monkeypatch)
    yield fake
    tokens.forget_memory()


def test_device_code_request_sends_only_the_public_client_id(gh):
    gh.on("POST", "/login/device/code", (200, {
        "device_code": "dc", "user_code": "WDJB-MJHT", "verification_uri": "https://github.com/login/device",
        "expires_in": 899, "interval": 5}))
    got = github.request_device_code()
    assert got["user_code"] == "WDJB-MJHT"
    sent = gh.body(gh.requests[0])
    assert sent == {"client_id": github.CLIENT_ID}


def test_device_flow_disabled_is_a_typed_error(gh):
    gh.on("POST", "/login/device/code", (200, {"error": "device_flow_disabled",
                                                "error_description": "Device Flow must be explicitly enabled"}))
    with pytest.raises(github.GitHubError) as err:
        github.request_device_code()
    assert err.value.code == "device_flow_disabled"


def test_refresh_never_sends_a_client_secret(gh, monkeypatch):
    monkeypatch.setattr(github, "_now", lambda: 100.0)
    tokens.save(signed_in_tokens(expires_at=50.0))          # already expired
    gh.on("POST", "/login/oauth/access_token", (200, {
        "access_token": "ghu_new", "refresh_token": "ghr_new", "expires_in": 28800,
        "refresh_token_expires_in": 15897600}))
    gh.on("GET", "/user", (200, {"id": 7, "login": "octo"}))

    assert github.get_user()["login"] == "octo"

    refresh = gh.calls("POST", "/login/oauth/access_token")[0]
    body = gh.body(refresh)
    assert body == {"client_id": github.CLIENT_ID, "grant_type": "refresh_token", "refresh_token": "ghr_live"}
    assert "client_secret" not in refresh.content.decode()
    assert tokens.load().access_token == "ghu_new"
    assert gh.calls("GET", "/user")[0].headers["authorization"] == "Bearer ghu_new"


def test_a_401_refreshes_once_and_retries_once(gh):
    tokens.save(signed_in_tokens())
    gh.on("GET", "/user", (401, {"message": "Bad credentials"}), (200, {"id": 7, "login": "octo"}))
    gh.on("POST", "/login/oauth/access_token", (200, {"access_token": "ghu_new", "refresh_token": "ghr_new",
                                                      "expires_in": 28800}))
    assert github.get_user()["id"] == 7
    assert len(gh.calls("GET", "/user")) == 2
    assert len(gh.calls("POST", "/login/oauth/access_token")) == 1


def test_a_failed_refresh_means_reauth_needed(gh):
    tokens.save(signed_in_tokens())
    gh.on("GET", "/user", (401, {"message": "Bad credentials"}))
    gh.on("POST", "/login/oauth/access_token", (200, {"error": "bad_refresh_token"}))
    with pytest.raises(github.ReauthNeeded):
        github.get_user()


def test_no_tokens_at_all_means_reauth_needed(gh):
    with pytest.raises(github.ReauthNeeded):
        github.get_user()
    assert gh.requests == []


def test_an_expired_refresh_token_is_not_even_tried(gh, monkeypatch):
    monkeypatch.setattr(github, "_now", lambda: 100.0)
    tokens.save(tokens.Tokens(access_token="a", refresh_token="r", access_expires_at=50.0, refresh_expires_at=60.0))
    with pytest.raises(github.ReauthNeeded):
        github.get_user()
    assert gh.requests == []


def test_network_failure_is_unreachable_not_a_crash(monkeypatch):
    import httpx

    def refuse(_request):
        raise httpx.ConnectError("no route")

    monkeypatch.setattr(github, "_transport", httpx.MockTransport(refuse))
    with pytest.raises(github.Unreachable):
        github.request_device_code()


def test_tokens_from_handles_apps_without_expiry(monkeypatch):
    monkeypatch.setattr(github, "_now", lambda: 10.0)
    pair = github.tokens_from({"access_token": "ghu"})
    assert pair.access_expires_at is None and pair.refresh_token is None
    pair = github.tokens_from({"access_token": "ghu", "expires_in": 100, "refresh_token": "r",
                               "refresh_token_expires_in": 1000})
    assert pair.access_expires_at == 110.0 and pair.refresh_expires_at == 1010.0


def test_missing_repo_is_none_and_errors_carry_githubs_message(gh):
    tokens.save(signed_in_tokens())
    gh.on("GET", "/repos/octo/primnox-data", (404, {"message": "Not Found"}))
    assert github.get_repo("octo", "primnox-data") is None
    gh.on("POST", "/user/repos", (422, {"message": "name already exists on this account"}))
    with pytest.raises(github.GitHubError) as err:
        github.create_repo("primnox-data", "x")
    assert err.value.status == 422 and "already exists" in err.value.message
