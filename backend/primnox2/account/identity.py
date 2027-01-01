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

from . import state, supabase, tokens

log = logging.getLogger("primnox2.account")

# The loopback server's own address: 4109, or the port the shell picked when
# another program held 4109 (PRIMNOX2_PORT). A browser sign-in coming back to
# any port but 4109 is refused by the sign-in service's redirect list, which
# names 4109 only.
CALLBACK_URL = f"http://127.0.0.1:{os.getenv('PRIMNOX2_PORT') or '4109'}/account/oauth/callback"
# A browser sign-in left open longer than this is abandoned; Supabase's own
# flow state expires on its side too.
OAUTH_TTL_S = 600.0

PENDING = "pending"
FAILED = "failed"
_EXCHANGING = "exchanging"

# Windows' credential store refuses anything over 1,280 characters (measured on
# this machine: CredWrite error 1783), and a Supabase access token carries the
# whole GitHub profile — well past that. Only the refresh token is kept; an
# access token is one refresh away and lives an hour, so storing it buys
# nothing and losing the whole pair costs the sign-out revoke.
_KEEP_ACCESS_TOKEN = False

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
    url: str = ""
    opened: bool = True


_lock = threading.Lock()
# Held across "write the credential AND write the account", so a sign-out
# landing between the two can never leave one person's session beside another
# person's account.
_session_lock = threading.RLock()
_oauth: OAuthFlow | None = None
_done_flow: str | None = None
# Access tokens live for this run only — never in the keyring, where Windows
# would refuse them (see _KEEP_ACCESS_TOKEN).
_access_tokens: dict[str, str] = {}
_access_expiry: dict[str, float] = {}
# A token about to expire is no use to a caller that is about to make a
# request with it.
_EXPIRY_MARGIN_S = 60.0
# One rotation at a time. Supabase retires a refresh token when it is used;
# two threads using the same one at launch (the check-in, an escrow
# push) is a reuse, and outside Supabase's short reuse window that revokes
# the whole session.
_refresh_lock = threading.Lock()
# Why the last rotation failed (a supabase.AuthError code), so a screen can say
# "sign in again" instead of guessing "no internet". None once one succeeds.
last_session_problem: str | None = None
_now = time.time
_open = webbrowser.open


def _spawn(fn) -> None:
    threading.Thread(target=fn, name="primnox2-signout-revoke", daemon=True).start()


def reset() -> None:
    global _oauth, _done_flow
    with _lock:
        _oauth = None
        _done_flow = None


def _from(exc: supabase.AuthError) -> IdentityError:
    return IdentityError(exc.code, exc.message, exc.status)


def _check_email(email: str) -> str:
    email = (email or "").strip()
    if not _EMAIL.match(email):
        raise IdentityError("invalid_input", "Enter a valid email address.", 422)
    return email


def _check(email: str, password: str) -> str:
    email = _check_email(email)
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
    # A browser sign-in left open would otherwise land later, as someone else.
    cancel_github()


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
        cancel_github()
        return None
    return "Account created. Check your email to confirm it, then sign in here."


def forgot_password(email: str) -> str:
    """Mails a link to choose a new password, in the browser. Returns what to tell the person."""
    email = _check_email(email)
    try:
        supabase.request_reset(email)
    except supabase.AuthError as exc:
        raise _from(exc) from None
    return (f"If there’s a Primnox account for {email}, a link to choose a new password is on its way. It can take a minute, and it may be in spam. "
            "It opens in your browser. Then sign in here with the new password.")


# ── Continue with GitHub (Supabase's GitHub sign-in, in the browser) ─────────
def start_github(home: Path | None = None) -> None:
    global _oauth
    flow = OAuthFlow(id=secrets.token_urlsafe(24), verifier=supabase.new_verifier(), started_at=_now(), home=home)
    url = supabase.authorize_url("github", f"{CALLBACK_URL}?flow={flow.id}", flow.verifier)
    flow.url = url
    with _lock:
        _oauth = flow
    # False means no browser could be launched. The screen then offers the link
    # itself (pending_view carries it) rather than waiting for a tab that will
    # never open.
    flow.opened = bool(_open(url))


def finish_github(flow_id: str | None, code: str | None, error: str | None = None,
                  error_description: str | None = None) -> None:
    """The browser came back. Raises IdentityError with a sentence for the
    page the browser shows; returns normally once signed in."""
    global _oauth, _done_flow
    with _lock:
        if _done_flow and flow_id and hmac.compare_digest(_done_flow.encode(), flow_id.encode()):
            return                       # a reload of the page that already worked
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
        _done_flow = flow.id
        if _oauth is flow:
            _oauth = None


def cancel_github() -> None:
    reset()


def pending_view() -> dict | None:
    with _lock:
        flow = _oauth
        if flow is None:
            return None
        if flow.status == PENDING and _now() - flow.started_at > OAUTH_TTL_S:
            # Nothing came back. Saying "finish in your browser" forever is
            # worse than saying it expired.
            flow.status, flow.error = FAILED, "That sign-in took too long. Start again."
        status = PENDING if flow.status in (PENDING, _EXCHANGING) else flow.status
        return {"method": "github", "status": status, "error": flow.error,
                # Carried only when no browser opened, so there is still a way through.
                "url": flow.url if (status == PENDING and not flow.opened) else None}


# ── keeping the session ──────────────────────────────────────────────────────
def _adopt(session: dict, home: Path | None) -> None:
    with _session_lock:
        _adopt_locked(session, home)


def _runs_out(session: dict) -> "float | None":
    """When its access token runs out, by this PC's clock. From how long it lasts, not from the hour Supabase names: on a
    PC whose clock was an hour slow a dead token looked fresh, and on a fast one each request renewed it."""
    if session.get("expires_in"):
        return _now() + float(session["expires_in"])
    return float(session["expires_at"]) if session.get("expires_at") else None


def _hold(uid: str, token: str, runs_out: "float | None") -> None:
    _access_tokens[uid] = token
    if runs_out:
        _access_expiry[uid] = runs_out
    else:
        _access_expiry.pop(uid, None)       # the last one's end isn't this one's


def _adopt_locked(session: dict, home: Path | None) -> None:
    user = session.get("user") or {}
    uid = user.get("id")
    if not uid or not session.get("access_token"):
        raise IdentityError("auth_error", "Sign-in didn't return an account. Try again.", 502)
    expires_at = _runs_out(session)
    saved = tokens.save(tokens.Tokens(
        access_token=session["access_token"] if _KEEP_ACCESS_TOKEN else "",
        refresh_token=session.get("refresh_token"),
        access_expires_at=float(expires_at) if (expires_at and _KEEP_ACCESS_TOKEN) else None,
    ), tokens.SUPABASE)
    _hold(uid, session["access_token"], expires_at)
    meta = user.get("user_metadata") or {}

    def sign_in(data: dict) -> None:
        previous = data.get("account") or {}
        if previous.get("user_id") not in (None, uid):
            # A different person, without a sign-out in between. The escrow
            # consent was the previous person's; carrying it over would upload
            # this person's keys on someone else's yes.
            beta = data.setdefault("beta", state.default_beta())
            if beta.get("escrow") or beta.get("escrow_withdraw_pending"):
                if previous["user_id"] not in beta["escrow_orphans"]:
                    beta["escrow_orphans"].append(previous["user_id"])
            beta.update(escrow=False, escrow_pushed_at=None, escrow_error=None, escrow_withdraw_pending=False)
        if previous.get("user_id") not in (None, uid):
            data["former_backup"] = None                # where it went belongs to whoever signed in before
        data["account"] = {
            "user_id": uid,
            "email": user.get("email"),
            "name": meta.get("full_name") or meta.get("name") or meta.get("user_name"),
            "avatar_url": meta.get("avatar_url"),
            "provider": (user.get("app_metadata") or {}).get("provider") or "email",
            "signed_in_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "credentials_saved": saved,
        }

    state.update(sign_in, home)
    log.info("signed in to Primnox (%s)", (user.get("app_metadata") or {}).get("provider") or "email")
    # The launch check-in ran before anyone was signed in and skipped. The
    # first session is the one most worth counting — and a returning person's
    # left-behind escrow copies can be deleted now that they have a token.
    from . import checkin
    checkin.nudge()
    _spawn(lambda: _sync_follows(home))


def _sync_follows(home: Path | None) -> None:
    """The same chats on the web (sync/worker.py) is for one person: it goes with them, and starts when they are back."""
    from .. import paths
    from ..sync import worker
    try:
        worker.apply(Path(home) if home else paths.root())
    except Exception:                               # noqa: BLE001 - signing in or out never fails because of it
        log.exception("syncing didn't follow the account")


def access_token(home: Path | None = None) -> str:
    """A live access token for whoever is signed in, or "" when there isn't one.

    Only the refresh token survives a restart (see _KEEP_ACCESS_TOKEN), so this
    usually costs one rotation per launch. The rotated pair is saved straight
    away: Supabase retires a refresh token when it is used, and dropping the
    new one would sign the person out the next time anything needed it.

    Callers are things Primnox can do without — nothing here raises, and ""
    means "not now", not "signed out".
    """
    global last_session_problem
    with _refresh_lock:
        with _session_lock:
            uid = (state.load(home).get("account") or {}).get("user_id")
            if not uid:
                return ""
            token = _access_tokens.get(uid, "")
            expiry = _access_expiry.get(uid)
            if token and (expiry is None or _now() < expiry - _EXPIRY_MARGIN_S):
                return token          # another caller may have just rotated it
            pair = tokens.load(tokens.SUPABASE)
        if pair is None or not pair.refresh_token:
            last_session_problem = "session_ended"
            return ""
        try:
            # Outside _session_lock: this is a network call, and holding it
            # would make signing out wait on Supabase. _refresh_lock only keeps
            # two rotations from racing each other.
            session = supabase.refresh(pair.refresh_token)
        except supabase.AuthError as exc:
            log.info("couldn't refresh the Primnox session (%s)", exc.code)
            last_session_problem = exc.code
            if exc.code == "session_ended":
                # Signed out from another device (Settings › Account › Signed-in devices), or the
                # session was revoked: say so here too. Keeping the account on screen as "signed in"
                # with a session Supabase has ended left remote control failing with no reason given.
                sign_out(home)
            return ""
        return _keep_rotation(uid, pair, session, home)


def renewed_token(refused: str, home: Path | None = None) -> str:
    """Another token than the one a server has just turned down, or "" when there is none to be had. One that somebody else
    renewed meanwhile is that other one. If the session was ended elsewhere, this is where this PC learns of it."""
    with _session_lock:
        for uid in [u for u, t in _access_tokens.items() if t == refused]:
            _access_tokens.pop(uid, None)
            _access_expiry.pop(uid, None)
    return access_token(home)


def _keep_rotation(uid: str, pair: tokens.Tokens, session: dict, home: Path | None) -> str:
    global last_session_problem
    fresh = str(session.get("access_token") or "")
    if not fresh:
        last_session_problem = "auth_error"
        return ""
    expires_at = _runs_out(session)
    with _session_lock:
        if (state.load(home).get("account") or {}).get("user_id") != uid:
            # A sign-out, or somebody else, landed while we were waiting. The
            # token we just minted belongs to a session that is over.
            return ""
        tokens.save(tokens.Tokens(
            access_token=fresh if _KEEP_ACCESS_TOKEN else "",
            refresh_token=session.get("refresh_token") or pair.refresh_token,
            access_expires_at=float(expires_at) if (expires_at and _KEEP_ACCESS_TOKEN) else None,
        ), tokens.SUPABASE)
        _hold(uid, fresh, expires_at)
    last_session_problem = None
    return fresh


def sign_out(home: Path | None = None) -> None:
    """Sign out on this computer first, then tell Supabase. A network that
    swallows packets must not keep someone signed in for half a minute, and an
    offline sign-out must still sign out."""
    with _session_lock:
        reset()
        pair = tokens.load(tokens.SUPABASE)
        data = state.load(home)
        uid = (data.get("account") or {}).get("user_id")
        beta = data.get("beta") or {}
        # Escrowed keys must go before the session does: after sign-out there
        # is no token left that could delete them.
        escrowed = bool(uid) and bool(beta.get("escrow") or beta.get("escrow_withdraw_pending"))
        device = str(data.get("device_id") or "")
        access = _access_tokens.pop(uid, None) if uid else None
        if uid:
            _access_expiry.pop(uid, None)
        tokens.clear(tokens.SUPABASE)
        state.update(state.clear_account, home)
    _spawn(lambda: _sync_follows(home))
    if pair is not None or access:
        withdraw = (uid, device) if escrowed else None
        _spawn(lambda: _revoke(pair, access, withdraw, home))
    elif escrowed:
        from . import escrow
        escrow.remember_orphan(uid, home)


def _revoke(pair: tokens.Tokens | None, access: str | None,
            withdraw: tuple[str, str] | None = None, home: Path | None = None) -> None:
    """Best effort, off the caller's thread: the person is already signed out
    here whatever Supabase says. Escrowed keys are deleted first, with this
    session's token — the last one that can."""
    try:
        token = access or _fresh_access(pair)
        if withdraw:
            from . import escrow
            if not (token and escrow.withdraw_for(withdraw[0], withdraw[1], token)):
                escrow.remember_orphan(withdraw[0], home)
        if token:
            supabase.sign_out(token)
    except supabase.AuthError as exc:
        log.info("couldn't revoke the Primnox session (%s); it was signed out on this computer anyway", exc.code)
    except Exception as exc:                      # a daemon thread must never take the process down
        log.info("couldn't revoke the Primnox session (%s)", type(exc).__name__)


def _fresh_access(pair: tokens.Tokens | None) -> str:
    """Logout needs a live access token, and only the refresh token survives a
    restart. Rotate when there is nothing usable left; revocation is best
    effort, so a failure falls back to whatever is in hand."""
    if pair is None:
        return ""
    if pair.access_token and (pair.access_expires_at is None or _now() < pair.access_expires_at):
        return pair.access_token
    if not pair.refresh_token:
        return pair.access_token
    try:
        return supabase.refresh(pair.refresh_token).get("access_token") or pair.access_token
    except supabase.AuthError:
        return pair.access_token
