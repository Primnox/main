"""Supabase Auth — who the user is, the same account as Primnox Web.

HTTP only (the service layer): identity.py decides what to keep. Everything
here runs from the project's PUBLIC anon key, the same one Primnox Web ships
in its bundle; it identifies the project, it authorises nothing on its own
(row-level security does that). Nothing secret ships.

Endpoints are Supabase Auth's (GoTrue) REST API:
  POST /auth/v1/token?grant_type=password       email + password
  POST /auth/v1/signup                          create an account
  POST /auth/v1/recover                         mail a link to choose a new password
  GET  /auth/v1/authorize?provider=github …     browser, PKCE (S256)
  POST /auth/v1/token?grant_type=pkce           code + verifier → session
  POST /auth/v1/token?grant_type=refresh_token  rotate the session
  POST /auth/v1/logout                          revoke it

Errors come back in two shapes depending on the GoTrue version
(`{error_code, msg}` or `{error, error_description}`); both become one
AuthError with a code the UI can switch on and a sentence a person can act on.
"""
from __future__ import annotations

import base64
import hashlib
import os
import secrets
from urllib.parse import urlencode

import httpx

# One account base for the desktop and Primnox Web (2026-12-19). The desktop had a Supabase project of
# its own, so the same person was two users with two ids, and remote control's relay, which knows only
# Primnox Web's sign-ins, turned every PC away. Its devices and beta_key_escrow tables were already
# here (web/supabase/migrations 0001, 0003), made for the desktop. The anon key is public by design.
URL = os.getenv("PRIMNOX2_SUPABASE_URL", "https://fygjbinnsaujjwaiuiox.supabase.co").rstrip("/")
ANON_KEY = os.getenv("PRIMNOX2_SUPABASE_ANON_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImZ5Z2piaW5uc2F1amp3YWl1aW94Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTY4NDA2MTgsImV4cCI6MjExMjQxNjYxOH0.kWMCZIErp-Z-K4LtgKiDZc6c63qgYZgePdb0LOWNSqI")

_TIMEOUT = httpx.Timeout(20.0)
_transport: httpx.BaseTransport | None = None      # tests swap in a MockTransport


class AuthError(Exception):
    def __init__(self, code: str, message: str, status: int):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


# GoTrue's own codes (and the older `error` strings) → ours, with the words.
_KNOWN: dict[str, tuple[str, str, int]] = {
    "invalid_credentials": ("invalid_credentials", "That email and password don't match an account.", 401),
    "invalid_grant": ("invalid_credentials", "That email and password don't match an account.", 401),
    "user_already_exists": ("already_registered", "There's already an account with that email. Sign in instead.", 409),
    "email_exists": ("already_registered", "There's already an account with that email. Sign in instead.", 409),
    "email_not_confirmed": ("email_not_confirmed", "Confirm your email first — the link is in your inbox.", 403),
    "signup_disabled": ("signup_disabled", "New accounts are switched off right now.", 403),
    "over_email_send_rate_limit": ("rate_limited", "Too many attempts. Wait a minute, then try again.", 429),
    "over_request_rate_limit": ("rate_limited", "Too many attempts. Wait a minute, then try again.", 429),
    "flow_state_expired": ("oauth_expired", "That sign-in took too long. Start again.", 410),
    "flow_state_not_found": ("oauth_expired", "That sign-in took too long. Start again.", 410),
    "bad_code_verifier": ("oauth_failed", "GitHub sign-in didn't complete. Start again.", 400),
    "refresh_token_not_found": ("session_ended", "Your Primnox session has ended. Sign in again.", 401),
    "refresh_token_already_used": ("session_ended", "Your Primnox session has ended. Sign in again.", 401),
    "session_not_found": ("session_ended", "Your Primnox session has ended. Sign in again.", 401),
}


def _agent() -> str:
    # Settings › Account › Signed-in devices shows each sign-in by where it came from
    # (web/server/src/devices.ts reads this back): "Primnox desktop (Windows; Cyanexani)".
    import platform
    name = "".join(ch for ch in platform.node() if ch.isprintable() and ch not in "();")[:60]
    return f"Primnox desktop ({platform.system() or 'unknown'}; {name or 'this PC'})"


def _client() -> httpx.Client:
    return httpx.Client(transport=_transport, timeout=_TIMEOUT,
                        headers={"apikey": ANON_KEY, "Content-Type": "application/json", "User-Agent": _agent()})


def _post(path: str, body: dict, *, bearer: str | None = None) -> dict:
    headers = {"Authorization": f"Bearer {bearer}"} if bearer else {}
    try:
        with _client() as c:
            resp = c.post(f"{URL}{path}", json=body, headers=headers)
    except httpx.HTTPError as exc:
        raise AuthError("auth_unreachable",
                        "Can't reach Primnox's sign-in service. It needs the internet once, to sign you in.",
                        502) from exc
    try:
        data = resp.json()
    except ValueError:
        data = {}
    if resp.status_code >= 400:
        raise _error(resp.status_code, data if isinstance(data, dict) else {})
    return data if isinstance(data, dict) else {}


def _error(status: int, body: dict) -> AuthError:
    raw = str(body.get("error_code") or body.get("error") or "")
    if raw in _KNOWN:
        code, message, http = _KNOWN[raw]
        return AuthError(code, message, http)
    text = str(body.get("msg") or body.get("error_description") or body.get("message") or "").strip()
    if status == 429:
        return AuthError("rate_limited", "Too many attempts. Wait a minute, then try again.", 429)
    if raw == "weak_password" or ("password" in text.lower() and status == 422):
        return AuthError("weak_password", text or "Choose a longer password.", 422)
    if status == 422 or raw == "validation_failed":
        return AuthError("invalid_input", text or "Check the email address and password.", 422)
    if status >= 500:
        return AuthError("auth_unavailable", "Primnox's sign-in service is having trouble. Try again shortly.", 502)
    return AuthError("auth_error", text or f"Sign-in failed ({status}).", 400)


# ── password ─────────────────────────────────────────────────────────────────
def sign_in_password(email: str, password: str) -> dict:
    return _post("/auth/v1/token?grant_type=password", {"email": email, "password": password})


def sign_up(email: str, password: str) -> dict:
    """A session when the project confirms email automatically; otherwise a
    user with no session — the caller tells the person to check their inbox."""
    return _post("/auth/v1/signup", {"email": email, "password": password})


# Primnox Web's page for choosing a new password (frontend/src/web/Gate.tsx `Reset`): the account is the same, so there is one of these.
RESET_RETURN = "https://tester.primnox.tech/?reset=1"


def request_reset(email: str) -> None:
    """The answer is the same with and without an account for that address, so it tells nobody which addresses have one."""
    _post(f"/auth/v1/recover?{urlencode({'redirect_to': RESET_RETURN})}", {"email": email})


# ── GitHub, via Supabase, in the user's own browser (PKCE) ───────────────────
def new_verifier() -> str:
    # 64 random bytes → 86 URL-safe characters, inside PKCE's 43–128 range.
    return secrets.token_urlsafe(64)


def challenge_for(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def authorize_url(provider: str, redirect_to: str, verifier: str) -> str:
    return f"{URL}/auth/v1/authorize?" + urlencode({
        "provider": provider,
        "redirect_to": redirect_to,
        "code_challenge": challenge_for(verifier),
        "code_challenge_method": "s256",
    })


def exchange_code(auth_code: str, verifier: str) -> dict:
    return _post("/auth/v1/token?grant_type=pkce", {"auth_code": auth_code, "code_verifier": verifier})


# ── session lifecycle ────────────────────────────────────────────────────────
def refresh(refresh_token: str) -> dict:
    return _post("/auth/v1/token?grant_type=refresh_token", {"refresh_token": refresh_token})


def sign_out(access_token: str) -> None:
    _post("/auth/v1/logout?scope=local", {}, bearer=access_token)
