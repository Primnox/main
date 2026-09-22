"""The Primnox account — who the user is. The same account as Primnox Web.

Two ways in, the same two Primnox Web offers:
  - email and password (sign in, or create an account), and
  - "Continue with GitHub", which is Supabase's own GitHub sign-in, run in the
    user's normal browser with PKCE and returned to this loopback server.

The password passes through here exactly once, on its way to Supabase over
TLS. It is never stored, logged, or echoed back — not in an error, not in a
response.

What stays: the Supabase session in the keyring (SUPABASE slot) and who the
user is in account.json. Nothing about the gate needs the network afterwards;
the session is kept so sign-out can revoke it (and for syncing with the web
build, later).

The browser sign-in is bound to one random flow id and one PKCE verifier, and
is used once. A callback carrying any other flow id — a stale tab, or a page
somewhere trying to sign this machine into someone else's account — is refused.
"""
from __future__ import annotations

import hmac
import logging
import os
import re
import secrets
import threading
import time
import webbrowser
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import github_connect, state, supabase, tokens

log = logging.getLogger("primnox2.account")

# The loopback server's own address. run.py pins 4109; the env override exists
# for the same reason the client-id one does — a fork on another port.
CALLBACK_URL = f"http://127.0.0.1:{os.getenv('PRIMNOX2_PORT', '4109')}/account/oauth/callback"
# A browser sign-in left open longer than this is abandoned; Supabase's own
# flow state expires on its side too.
OAUTH_TTL_S = 600.0

PENDING = "pending"
FAILED = "failed"
_EXCHANGING = "exchanging"

# Deliberately loose: the only goal is to catch a typo before a round trip.
# Supabase is the judge of what an email address is.
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class IdentityError(Exception):
    def __init__(self, code: str, message: str, status: int):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


@dataclass
class OAuthFlow:
    id: str
    verifier: str = field(repr=False)
    started_at: float
    home: Path | None = None
    status: str = PENDING
    error: str | None = None


_lock = threading.Lock()
_oauth: OAuthFlow | None = None
_now = time.time
_open = webbrowser.open


def reset() -> None:
    global _oauth
    with _lock:
        _oauth = None


def _from(exc: supabase.AuthError) -> IdentityError:
    return IdentityError(exc.code, exc.message, exc.status)


def _check(email: str, password: str) -> str:
    email = (email or "").strip()
    if not _EMAIL.match(email):
        raise IdentityError("invalid_input", "Enter a valid email address.", 422)
    if not password:
        raise IdentityError("invalid_input", "Enter your password.", 422)
    return email


# ── email and password ───────────────────────────────────────────────────────
def sign_in_password(email: str, password: str, home: Path | None = None) -> None:
    email = _check(email, password)
    try:
        session = supabase.sign_in_password(email, password)
    except supabase.AuthError as exc:
        raise _from(exc) from None       # `from None`: the chained request must not carry the password on
    _adopt(session, home)


def sign_up_password(email: str, password: str, home: Path | None = None) -> str | None:
    """Signs in straight away when the project confirms email automatically
    (it does, today). Otherwise returns what to tell the person."""
    email = _check(email, password)
    try:
        body = supabase.sign_up(email, password)
    except supabase.AuthError as exc:
        raise _from(exc) from None
    if body.get("access_token"):
        _adopt(body, home)
        return None
    return "Account created. Check your email to confirm it, then sign in here."


# ── Continue with GitHub (Supabase's GitHub sign-in, in the browser) ─────────
def start_github(home: Path | None = None) -> None:
    global _oauth
    flow = OAuthFlow(id=secrets.token_urlsafe(24), verifier=supabase.new_verifier(), started_at=_now(), home=home)
    url = supabase.authorize_url("github", f"{CALLBACK_URL}?flow={flow.id}", flow.verifier)
    with _lock:
        _oauth = flow
    _open(url)


def finish_github(flow_id: str | None, code: str | None, error: str | None = None,
                  error_description: str | None = None) -> None:
    """The browser came back. Raises IdentityError with a sentence for the
    page the browser shows; returns normally once signed in."""
    global _oauth
    with _lock:
        flow = _oauth
        if flow is None or not hmac.compare_digest(flow.id.encode(), (flow_id or "").encode()):
            raise IdentityError("oauth_unknown", "This sign-in isn't one Primnox started. Go back to Primnox and "
                                                 "choose Continue with GitHub again.", 400)
        if flow.status != PENDING:
            raise IdentityError("oauth_used", "This sign-in was already used. Go back to Primnox.", 409)
        if _now() - flow.started_at > OAUTH_TTL_S:
            flow.status, flow.error = FAILED, "That sign-in took too long. Start again."
            raise IdentityError("oauth_expired", flow.error, 410)
        flow.status = _EXCHANGING          # one use, claimed before the network call

    if error or not code:
        flow.status = FAILED
        flow.error = ("You cancelled on GitHub." if error == "access_denied"
                      else "GitHub sign-in didn't complete. Start again.")
        raise IdentityError("oauth_denied" if error == "access_denied" else "oauth_failed", flow.error, 400)
    try:
        session = supabase.exchange_code(code, flow.verifier)
        _adopt(session, flow.home)
    except (supabase.AuthError, IdentityError) as exc:
        flow.status, flow.error = FAILED, exc.message
        raise (_from(exc) if isinstance(exc, supabase.AuthError) else exc) from None
    with _lock:
        if _oauth is flow:
            _oauth = None


def cancel_github() -> None:
    reset()


def pending_view() -> dict | None:
    with _lock:
        flow = _oauth
    if flow is None:
        return None
    status = PENDING if flow.status in (PENDING, _EXCHANGING) else flow.status
    return {"method": "github", "status": status, "error": flow.error}


# ── keeping the session ──────────────────────────────────────────────────────
def _adopt(session: dict, home: Path | None) -> None:
    user = session.get("user") or {}
    uid = user.get("id")
    if not uid or not session.get("access_token"):
        raise IdentityError("auth_error", "Sign-in didn't return an account. Try again.", 502)
    expires_at = session.get("expires_at") or (
        _now() + float(session["expires_in"]) if session.get("expires_in") else None)
    saved = tokens.save(tokens.Tokens(
        access_token=session["access_token"],
        refresh_token=session.get("refresh_token"),
        access_expires_at=float(expires_at) if expires_at else None,
    ), tokens.SUPABASE)
    meta = user.get("user_metadata") or {}

    def sign_in(data: dict) -> None:
        data["account"] = {
            "user_id": uid,
            "email": user.get("email"),
            "name": meta.get("full_name") or meta.get("name") or meta.get("user_name"),
            "avatar_url": meta.get("avatar_url"),
            "provider": (user.get("app_metadata") or {}).get("provider") or "email",
            "signed_in_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "credentials_saved": saved,
        }
        owner = data.get("last_owner_id")
        if owner is None:
            data["last_owner_id"] = uid
        elif owner != uid:
            # Someone else's data may be on this computer. Backup waits for an
            # explicit yes (backup.confirm_owner) before it pushes anything
            # into this account's repository.
            data["backup"]["owner_mismatch"] = True
            data["backup"]["enabled"] = False
        else:
            data["backup"]["owner_mismatch"] = False

    state.update(sign_in, home)
    log.info("signed in to Primnox (%s)", (user.get("app_metadata") or {}).get("provider") or "email")


def sign_out(home: Path | None = None) -> None:
    """Revoke the session if Supabase can be reached, then forget everything
    local either way — offline sign-out must still sign out."""
    reset()
    github_connect.reset()
    pair = tokens.load(tokens.SUPABASE)
    if pair is not None:
        try:
            supabase.sign_out(_fresh_access(pair))
        except supabase.AuthError as exc:
            log.info("couldn't revoke the Primnox session (%s); signing out on this computer anyway", exc.code)
    tokens.clear(tokens.SUPABASE)
    tokens.clear(tokens.GITHUB)
    state.update(state.clear_account, home)


def _fresh_access(pair: tokens.Tokens) -> str:
    """Logout needs a live access token, and a desktop session is usually hours
    old. Rotate it first when it has lapsed; if that fails, try the old one —
    revocation is best effort."""
    if pair.access_expires_at is None or _now() < pair.access_expires_at or not pair.refresh_token:
        return pair.access_token
    try:
        return supabase.refresh(pair.refresh_token).get("access_token") or pair.access_token
    except supabase.AuthError:
        return pair.access_token
