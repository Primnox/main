"""The Primnox account: email and password, create an account, Continue with
GitHub (PKCE, one flow, used once), and a sign-out that works offline."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from account_fakes import FakeGitHub, FakeKeyring  # noqa: E402
from primnox2.account import identity, state, supabase, tokens  # noqa: E402

TOKEN = "/auth/v1/token"
PASSWORD = "correct horse battery"


def session(uid="u-1", email="ada@example.com", provider="email", meta=None, **extra):
    return {"access_token": f"sb-access-{uid}", "refresh_token": f"sb-refresh-{uid}", "expires_in": 3600,
            "expires_at": 9e12,
            "user": {"id": uid, "email": email, "app_metadata": {"provider": provider},
                     "user_metadata": meta or {}}, **extra}


@pytest.fixture
def env(monkeypatch, tmp_path):
    tokens.forget_memory()
    kr = FakeKeyring()
    monkeypatch.setattr(tokens, "_keyring", lambda: kr)
    sb = FakeGitHub().install(monkeypatch, module=supabase)
    opened: list[str] = []
    monkeypatch.setattr(identity, "_open", lambda url: bool(opened.append(url)) or True)
    # Sign-out revokes on a background thread; run it inline so the test can see it.
    monkeypatch.setattr(identity, "_spawn", lambda fn: fn())
    identity._access_tokens.clear()
    identity.reset()
    yield {"sb": sb, "home": tmp_path, "kr": kr, "opened": opened}
    identity.reset()
    tokens.forget_memory()


def _account(env):
    return state.load(env["home"])["account"]


# ── email and password ───────────────────────────────────────────────────────
def test_password_sign_in_keeps_the_session_in_the_keyring_only(env):
    env["sb"].on("POST", f"{TOKEN}?grant_type=password", (200, session()))
    identity.sign_in_password("  ada@example.com ", PASSWORD, env["home"])
    acct = _account(env)
    assert acct["user_id"] == "u-1" and acct["email"] == "ada@example.com" and acct["provider"] == "email"
    assert state.load(env["home"])["last_owner_id"] == "u-1"
    assert tokens.load(tokens.SUPABASE).refresh_token == "sb-refresh-u-1"
    assert json.loads(env["sb"].requests[0].content)["email"] == "ada@example.com"   # trimmed
    raw = (env["home"] / state.FILE).read_text(encoding="utf-8")
    assert PASSWORD not in raw and "sb-access" not in raw and "sb-refresh" not in raw


def test_the_password_goes_to_supabase_and_nowhere_else(env):
    env["sb"].on("POST", f"{TOKEN}?grant_type=password", (200, session()))
    identity.sign_in_password("ada@example.com", PASSWORD, env["home"])
    assert PASSWORD not in json.dumps(list(env["kr"].store.values()))
    assert all(PASSWORD not in r.content.decode() for r in env["sb"].requests
               if r.url.path != TOKEN)


@pytest.mark.parametrize("email, password", [("", PASSWORD), ("not-an-email", PASSWORD), ("a@b", PASSWORD),
                                             ("ada@example.com", "")])
def test_obvious_mistakes_are_caught_before_any_request(env, email, password):
    with pytest.raises(identity.IdentityError) as err:
        identity.sign_in_password(email, password, env["home"])
    assert err.value.code == "invalid_input" and err.value.status == 422
    assert env["sb"].requests == []


def test_wrong_password_leaves_no_trace(env):
    env["sb"].on("POST", f"{TOKEN}?grant_type=password",
                 (400, {"error_code": "invalid_credentials", "msg": "Invalid login credentials"}))
    with pytest.raises(identity.IdentityError) as err:
        identity.sign_in_password("ada@example.com", PASSWORD, env["home"])
    assert err.value.code == "invalid_credentials"
    assert PASSWORD not in str(err.value) and err.value.__cause__ is None
    assert _account(env) is None and tokens.load(tokens.SUPABASE) is None


def test_create_account_signs_in_when_email_confirms_automatically(env):
    env["sb"].on("POST", "/auth/v1/signup", (200, session(uid="u-new")))
    assert identity.sign_up_password("new@example.com", PASSWORD, env["home"]) is None
    assert _account(env)["user_id"] == "u-new"


def test_create_account_asks_to_confirm_when_the_project_requires_it(env):
    env["sb"].on("POST", "/auth/v1/signup", (200, {"id": "u-new", "email": "new@example.com"}))
    notice = identity.sign_up_password("new@example.com", PASSWORD, env["home"])
    assert "Check your email" in notice
    assert _account(env) is None and tokens.load(tokens.SUPABASE) is None


def test_create_account_with_a_taken_email(env):
    env["sb"].on("POST", "/auth/v1/signup", (422, {"error_code": "user_already_exists", "msg": "User already registered"}))
    with pytest.raises(identity.IdentityError) as err:
        identity.sign_up_password("ada@example.com", PASSWORD, env["home"])
    assert err.value.code == "already_registered"


def test_a_session_without_a_user_is_refused(env):
    env["sb"].on("POST", f"{TOKEN}?grant_type=password", (200, {"access_token": "a"}))
    with pytest.raises(identity.IdentityError) as err:
        identity.sign_in_password("ada@example.com", PASSWORD, env["home"])
    assert err.value.code == "auth_error"
    assert tokens.load(tokens.SUPABASE) is None


# ── Continue with GitHub ─────────────────────────────────────────────────────
def _start(env) -> tuple[str, str]:
    identity.start_github(env["home"])
    url = env["opened"][-1]
    q = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
    flow_id = parse_qs(urlsplit(q["redirect_to"]).query)["flow"][0]
    return flow_id, q["code_challenge"]


def test_github_opens_the_browser_with_a_bound_pkce_flow(env):
    flow_id, challenge = _start(env)
    assert env["opened"][-1].startswith(f"{supabase.URL}/auth/v1/authorize?")
    assert identity.pending_view() == {"method": "github", "status": "pending", "error": None, "url": None}
    assert len(flow_id) >= 24 and len(challenge) == 43
    assert env["sb"].requests == []                  # nothing sent until the browser comes back


def test_github_round_trip_signs_in_with_the_matching_verifier(env):
    env["sb"].on("POST", f"{TOKEN}?grant_type=pkce", (200, session(
        uid="u-gh", email="octo@example.com", provider="github",
        meta={"full_name": "Octo Cat", "avatar_url": "https://avatars.example/7"})))
    flow_id, challenge = _start(env)
    identity.finish_github(flow_id, "code-1")
    sent = json.loads(env["sb"].requests[0].content)
    assert sent["auth_code"] == "code-1"
    assert supabase.challenge_for(sent["code_verifier"]) == challenge
    acct = _account(env)
    assert acct["provider"] == "github" and acct["name"] == "Octo Cat" and acct["avatar_url"].endswith("/7")
    assert identity.pending_view() is None


def test_when_no_browser_opens_the_screen_can_still_offer_the_link(env, monkeypatch):
    monkeypatch.setattr(identity, "_open", lambda _url: False)
    identity.start_github(env["home"])
    view = identity.pending_view()
    assert view["status"] == "pending" and view["url"].startswith(f"{supabase.URL}/auth/v1/authorize?")


def test_a_callback_for_a_flow_primnox_never_started_is_refused(env):
    _start(env)
    with pytest.raises(identity.IdentityError) as err:
        identity.finish_github("attacker-flow", "attacker-code")
    assert err.value.code == "oauth_unknown"
    assert env["sb"].requests == [] and _account(env) is None


def test_a_callback_with_no_flow_at_all_is_refused(env):
    with pytest.raises(identity.IdentityError) as err:
        identity.finish_github(None, "code")
    assert err.value.code == "oauth_unknown"


def test_a_used_link_is_never_exchanged_twice(env):
    """Reloading the page that already worked is not an error — but the code
    must never be sent to Supabase a second time."""
    env["sb"].on("POST", f"{TOKEN}?grant_type=pkce", (200, session(uid="u-gh", provider="github")))
    flow_id, _ = _start(env)
    identity.finish_github(flow_id, "code-1")
    identity.finish_github(flow_id, "code-2")          # the reload
    assert len(env["sb"].requests) == 1
    assert _account(env)["user_id"] == "u-gh"


def test_a_failed_link_cannot_be_retried_by_reloading(env):
    env["sb"].on("POST", f"{TOKEN}?grant_type=pkce", (400, {"error_code": "bad_code_verifier"}))
    flow_id, _ = _start(env)
    with pytest.raises(identity.IdentityError):
        identity.finish_github(flow_id, "code-1")
    assert identity.pending_view()["status"] == "failed"
    with pytest.raises(identity.IdentityError) as err:
        identity.finish_github(flow_id, "code-1")
    assert err.value.code == "oauth_used"
    assert len(env["sb"].requests) == 1


def test_a_stale_browser_sign_in_expires(env, monkeypatch):
    clock = [1_000.0]
    monkeypatch.setattr(identity, "_now", lambda: clock[0])
    flow_id, _ = _start(env)
    clock[0] += identity.OAUTH_TTL_S + 1
    with pytest.raises(identity.IdentityError) as err:
        identity.finish_github(flow_id, "code")
    assert err.value.code == "oauth_expired"
    assert env["sb"].requests == []


def test_cancelling_on_github_is_reported_plainly(env):
    flow_id, _ = _start(env)
    with pytest.raises(identity.IdentityError) as err:
        identity.finish_github(flow_id, None, "access_denied", "The user denied the request")
    assert err.value.code == "oauth_denied"
    assert identity.pending_view() == {"method": "github", "status": "failed",
                                       "error": "You cancelled on GitHub.", "url": None}


def test_starting_again_replaces_the_old_flow(env):
    old_flow, _ = _start(env)
    new_flow, _ = _start(env)
    with pytest.raises(identity.IdentityError) as err:
        identity.finish_github(old_flow, "code")
    assert err.value.code == "oauth_unknown" and old_flow != new_flow


# ── who owns this computer ───────────────────────────────────────────────────
def test_a_different_account_blocks_backup_until_confirmed(env):
    state.update(lambda d: (d.update(last_owner_id="u-old"), d["backup"].update(enabled=True)), env["home"])
    env["sb"].on("POST", f"{TOKEN}?grant_type=password", (200, session(uid="u-1")))
    identity.sign_in_password("ada@example.com", PASSWORD, env["home"])
    data = state.load(env["home"])
    assert data["last_owner_id"] == "u-old"
    assert data["backup"]["owner_mismatch"] is True and data["backup"]["enabled"] is False


def test_the_same_account_signing_back_in_is_not_a_mismatch(env):
    state.update(lambda d: d.update(last_owner_id="u-1"), env["home"])
    env["sb"].on("POST", f"{TOKEN}?grant_type=password", (200, session(uid="u-1")))
    identity.sign_in_password("ada@example.com", PASSWORD, env["home"])
    assert state.load(env["home"])["backup"]["owner_mismatch"] is False


# ── sign out ─────────────────────────────────────────────────────────────────
def _signed_in(env, expires_at=9e12):
    env["sb"].on("POST", f"{TOKEN}?grant_type=password", (200, {**session(), "expires_at": expires_at}))
    identity.sign_in_password("ada@example.com", PASSWORD, env["home"])
    tokens.save(tokens.Tokens(access_token="ghu"), tokens.GITHUB)
    state.update(lambda d: d.update(github={"login": "octo"}), env["home"])


def test_sign_out_revokes_the_session_and_forgets_both_credentials(env):
    _signed_in(env)
    env["sb"].on("POST", "/auth/v1/logout?scope=local", (204, {}))
    device = state.load(env["home"])["device_id"]
    identity.sign_out(env["home"])
    logout = env["sb"].calls("POST", "/auth/v1/logout")[0]
    assert logout.headers["authorization"] == "Bearer sb-access-u-1"
    data = state.load(env["home"])
    assert data["account"] is None and data["github"] is None and data["device_id"] == device
    assert tokens.load(tokens.SUPABASE) is None and tokens.load(tokens.GITHUB) is None
    assert env["kr"].store == {}


def test_sign_out_offline_still_signs_out(env, monkeypatch):
    _signed_in(env)

    def offline(_request):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(supabase, "_transport", httpx.MockTransport(offline))
    identity.sign_out(env["home"])
    assert _account(env) is None and tokens.load(tokens.SUPABASE) is None


def test_sign_out_rotates_a_lapsed_session_before_revoking_it(env, monkeypatch):
    _signed_in(env, expires_at=100.0)
    identity._access_tokens.clear()          # a restart: only the refresh token survived
    monkeypatch.setattr(identity, "_now", lambda: 200.0)
    env["sb"].on("POST", f"{TOKEN}?grant_type=refresh_token", (200, {"access_token": "sb-fresh"}))
    env["sb"].on("POST", "/auth/v1/logout?scope=local", (204, {}))
    identity.sign_out(env["home"])
    assert env["sb"].calls("POST", "/auth/v1/logout")[0].headers["authorization"] == "Bearer sb-fresh"


def test_sign_out_abandons_a_browser_sign_in_in_progress(env):
    flow_id, _ = _start(env)
    identity.sign_out(env["home"])
    with pytest.raises(identity.IdentityError):
        identity.finish_github(flow_id, "code")
