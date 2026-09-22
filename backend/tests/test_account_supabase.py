"""Supabase Auth over HTTP: what is sent, and every error shape GoTrue has
used turned into one code and a sentence a person can act on."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from account_fakes import FakeGitHub  # noqa: E402
from primnox2.account import supabase  # noqa: E402

TOKEN = "/auth/v1/token"


@pytest.fixture
def sb(monkeypatch):
    return FakeGitHub().install(monkeypatch, module=supabase)


def test_password_sign_in_sends_the_public_key_and_nothing_else(sb):
    sb.on("POST", f"{TOKEN}?grant_type=password", (200, {"access_token": "a", "user": {"id": "u"}}))
    supabase.sign_in_password("ada@example.com", "correct horse")
    req = sb.requests[0]
    assert req.headers["apikey"] == supabase.ANON_KEY
    assert "authorization" not in req.headers
    assert json.loads(req.content) == {"email": "ada@example.com", "password": "correct horse"}
    assert str(req.url).startswith("https://")


def test_the_shipped_key_is_the_public_anon_key():
    import base64
    payload = json.loads(base64.urlsafe_b64decode(supabase.ANON_KEY.split(".")[1] + "=="))
    assert payload["role"] == "anon"                  # never a service_role key in the installer
    assert payload["ref"] in supabase.URL


@pytest.mark.parametrize("status, body, code, http", [
    (400, {"code": 400, "error_code": "invalid_credentials", "msg": "Invalid login credentials"},
     "invalid_credentials", 401),
    (400, {"error": "invalid_grant", "error_description": "Invalid login credentials"}, "invalid_credentials", 401),
    (422, {"code": 422, "error_code": "user_already_exists", "msg": "User already registered"},
     "already_registered", 409),
    (400, {"error_code": "email_not_confirmed", "msg": "Email not confirmed"}, "email_not_confirmed", 403),
    (422, {"error_code": "weak_password", "msg": "Password should be at least 6 characters."}, "weak_password", 422),
    (422, {"msg": "Password should be at least 6 characters"}, "weak_password", 422),
    (422, {"error_code": "validation_failed", "msg": "Unable to validate email address: invalid format"},
     "invalid_input", 422),
    (429, {"msg": "Request rate limit reached"}, "rate_limited", 429),
    (500, {"msg": "boom"}, "auth_unavailable", 502),
    (403, {"error_code": "signup_disabled", "msg": "Signups not allowed"}, "signup_disabled", 403),
    (400, {"error_code": "flow_state_expired"}, "oauth_expired", 410),
    (418, {"msg": "I'm a teapot"}, "auth_error", 400),
])
def test_every_error_shape_becomes_a_code_and_a_sentence(sb, status, body, code, http):
    sb.on("POST", f"{TOKEN}?grant_type=password", (status, body))
    with pytest.raises(supabase.AuthError) as err:
        supabase.sign_in_password("ada@example.com", "pw")
    assert err.value.code == code and err.value.status == http
    assert err.value.message and "pw" not in err.value.message.split()


def test_a_non_json_error_page_is_still_a_clean_error(monkeypatch):
    monkeypatch.setattr(supabase, "_transport", httpx.MockTransport(
        lambda _r: httpx.Response(502, text="<html>Bad gateway</html>")))
    with pytest.raises(supabase.AuthError) as err:
        supabase.sign_in_password("ada@example.com", "pw")
    assert err.value.code == "auth_unavailable"


def test_offline_is_unreachable_not_a_crash(monkeypatch):
    def refuse(_request):
        raise httpx.ConnectError("no route")

    monkeypatch.setattr(supabase, "_transport", httpx.MockTransport(refuse))
    with pytest.raises(supabase.AuthError) as err:
        supabase.sign_up("ada@example.com", "pw")
    assert err.value.code == "auth_unreachable" and err.value.status == 502


def test_pkce_challenge_matches_the_rfc_7636_example():
    # RFC 7636 Appendix B: this verifier must hash to this challenge.
    assert (supabase.challenge_for("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk")
            == "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM")


def test_verifiers_are_long_random_and_url_safe():
    import re
    seen = {supabase.new_verifier() for _ in range(50)}
    assert len(seen) == 50
    assert all(43 <= len(v) <= 128 and re.fullmatch(r"[A-Za-z0-9_\-]+", v) for v in seen)


def test_authorize_url_asks_for_github_with_s256():
    url = supabase.authorize_url("github", "http://127.0.0.1:4109/account/oauth/callback?flow=abc", "v" * 50)
    parts = urlsplit(url)
    q = {k: v[0] for k, v in parse_qs(parts.query).items()}
    assert parts.scheme == "https" and parts.path == "/auth/v1/authorize"
    assert q["provider"] == "github" and q["code_challenge_method"] == "s256"
    assert q["code_challenge"] == supabase.challenge_for("v" * 50)
    assert q["redirect_to"] == "http://127.0.0.1:4109/account/oauth/callback?flow=abc"
    assert "v" * 50 not in url                        # the verifier never leaves this process


def test_code_exchange_sends_the_verifier(sb):
    sb.on("POST", f"{TOKEN}?grant_type=pkce", (200, {"access_token": "a", "user": {"id": "u"}}))
    supabase.exchange_code("the-code", "the-verifier")
    assert json.loads(sb.requests[0].content) == {"auth_code": "the-code", "code_verifier": "the-verifier"}


def test_sign_out_revokes_with_the_access_token(sb):
    sb.on("POST", "/auth/v1/logout?scope=local", (204, {}))
    supabase.sign_out("access-123")
    assert sb.requests[0].headers["authorization"] == "Bearer access-123"
