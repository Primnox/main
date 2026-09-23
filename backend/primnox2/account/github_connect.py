"""Connect GitHub — the repository relationship, for backup only.

Who the user is comes from their Primnox account (identity.py). This is the
other, separate relationship Primnox Web also keeps (ARCHITECTURE_WEB.md §8):
which repository Primnox may write, through the `primnox-data` GitHub App.
Nothing but backup needs it, and disconnecting it leaves the account alone.

It uses GitHub's device flow: the user sees a short code, approves it on
github.com, and a background thread polling GitHub turns that approval into a
token pair (keyring, GITHUB slot) and a `github` section in account.json. No
client secret is involved anywhere, which is why a desktop app can do it.

One flow at a time, per process. `start()` while a flow is still pending hands
back the same code — a double click must not invalidate the code the user is
already typing into GitHub.
"""
from __future__ import annotations

import logging
import threading
import time
import webbrowser
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import github, state, tokens

log = logging.getLogger("primnox2.account")

PENDING = "pending"
EXPIRED = "expired"
DENIED = "denied"
DISABLED = "disabled"
FAILED = "failed"

# GitHub's rule, not a tuning choice: every `slow_down` answer adds five
# seconds to the polling interval, and ignoring it gets the client rate-limited.
SLOW_DOWN_STEP_S = 5.0

# Where a user takes Primnox's GitHub access away completely — disconnecting
# here can't revoke a GitHub App token without the client secret, which
# doesn't ship.
REVOKE_URL = github.AUTHORIZATIONS_URL


class ConnectError(Exception):
    """A connect step the user can act on. The router only ever sees this —
    GitHub's own exception types stay inside this module, the way backup.py
    keeps them behind BackupError."""

    def __init__(self, code: str, message: str, status: int):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


@dataclass
class Flow:
    device_code: str = field(repr=False)
    user_code: str
    verification_uri: str
    expires_at: float
    interval: float
    home: Path | None = None
    status: str = PENDING
    error: str | None = None
    cancel: threading.Event = field(default_factory=threading.Event, repr=False)


_lock = threading.Lock()
# Held across "store the token AND record the connection", so a disconnect or
# a sign-out landing between the two cannot leave a token behind that nothing
# refers to any more.
_write_lock = threading.RLock()
_flow: Flow | None = None
_now = time.time


def _wait(event: threading.Event, seconds: float) -> bool:
    """Sleep for one polling interval; True means the flow was cancelled."""
    return event.wait(seconds)


def _spawn(flow: Flow) -> None:
    threading.Thread(target=run, args=(flow,), name="primnox2-github-connect", daemon=True).start()


def reset() -> None:
    """Drop any flow. For tests, disconnect and sign-out."""
    global _flow
    with _lock:
        if _flow is not None:
            _flow.cancel.set()
        _flow = None


# ── the flow ─────────────────────────────────────────────────────────────────
def start(home: Path | None = None) -> dict:
    global _flow
    if state.load(home).get("account") is None:
        raise ConnectError("signed_out", "Sign in to Primnox first.", 401)
    with _lock:
        if _flow is not None and _flow.status == PENDING and _now() < _flow.expires_at:
            return _view(_flow)
        try:
            body = github.request_device_code()
        except github.Unreachable as exc:
            raise ConnectError("github_unreachable", "Can't reach GitHub. Check your connection and try again.",
                               502) from exc
        except github.GitHubError as exc:
            if exc.code == "device_flow_disabled":
                raise ConnectError("device_flow_disabled",
                                   "Connecting GitHub isn't switched on for this build of Primnox. This is a setup "
                                   "problem on Primnox's side, not something you did.", 503) from exc
            raise ConnectError("github_error", exc.message, 502) from exc
        flow = Flow(
            device_code=body["device_code"],
            user_code=body["user_code"],
            verification_uri=body.get("verification_uri") or f"{github.WEB}/login/device",
            expires_at=_now() + float(body.get("expires_in", 900)),
            interval=float(body.get("interval", 5)),
            home=home,
        )
        if _flow is not None:
            _flow.cancel.set()
        _flow = flow
    _spawn(flow)
    return _view(flow)


def run(flow: Flow) -> None:
    """Poll until approval, refusal, expiry or cancel. The thread body."""
    global _flow
    while True:
        if _wait(flow.cancel, flow.interval):
            return
        if _now() >= flow.expires_at:
            flow.status = EXPIRED
            return
        try:
            body = github.poll_device_token(flow.device_code)
        except github.Unreachable:
            # A blip mid-flow. The code stays valid until it expires, so keep
            # going rather than making the user start over.
            continue
        except github.GitHubError as exc:
            flow.status, flow.error = FAILED, exc.message
            return

        error = body.get("error")
        if not error and body.get("access_token"):
            try:
                _complete(flow, body)
            except github.GitHubError as exc:
                flow.status, flow.error = FAILED, exc.message
                return
            except Exception as exc:
                # A disk error here would otherwise leave the code on screen
                # for ever, with a token stored for a connection nobody recorded.
                log.warning("could not record the GitHub connection (%s)", type(exc).__name__)
                tokens.clear(tokens.GITHUB)
                flow.status, flow.error = FAILED, "Couldn't save the GitHub connection on this computer."
                return
            with _lock:
                if _flow is flow:
                    _flow = None
            return
        if error == "authorization_pending":
            continue
        if error == "slow_down":
            flow.interval = max(flow.interval + SLOW_DOWN_STEP_S, float(body.get("interval") or 0))
            continue
        flow.status = {"expired_token": EXPIRED, "access_denied": DENIED,
                       "device_flow_disabled": DISABLED}.get(error, FAILED)
        flow.error = body.get("error_description") or error
        return


def _complete(flow: Flow, body: dict) -> None:
    saved = tokens.save(github.tokens_from(body), tokens.GITHUB)
    try:
        user = github.get_user()
    except Exception:
        tokens.clear(tokens.GITHUB)
        raise

    def connect(data: dict) -> None:
        previous = data.get("github") or {}
        if previous.get("github_id") not in (None, int(user["id"])):
            # A different GitHub account: the old repository settings belong
            # to the old account, and backup must not write to them now.
            data["backup"].update(enabled=False, repo_full_name=None, repo_id=None, installation_id=None)
        data["github"] = {
            "github_id": int(user["id"]),
            "login": user.get("login"),
            "name": user.get("name"),
            "avatar_url": user.get("avatar_url"),
            "connected_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "reauth_needed": False,
            "credentials_saved": saved,
        }

    with _write_lock:
        if flow.cancel.is_set():
            # Disconnected or signed out while GitHub was answering: the token
            # belongs to nobody now.
            tokens.clear(tokens.GITHUB)
            return
        state.update(connect, flow.home)
    log.info("connected GitHub as %s", user.get("login"))
    # Beta only, and only if this person switched escrow on: the token they
    # agreed to escrow is the one that just arrived.
    from . import escrow
    escrow.push_soon(flow.home)


def cancel() -> None:
    reset()


def disconnect(home: Path | None = None) -> None:
    with _write_lock:
        reset()
        tokens.clear(tokens.GITHUB)
        state.update(state.clear_github, home)


def open_browser() -> None:
    """Open the page where the code is typed. The Tauri shell has no opener
    plugin, so the loopback backend asks the OS instead."""
    with _lock:
        flow = _flow
    if flow is None or flow.status != PENDING:
        raise ConnectError("no_connect_in_progress", "Start connecting GitHub first.", 409)
    webbrowser.open(flow.verification_uri)


# ── what the UI sees ─────────────────────────────────────────────────────────
def _view(flow: Flow) -> dict:
    return {
        "user_code": flow.user_code,
        "verification_uri": flow.verification_uri,
        "expires_at": datetime.fromtimestamp(flow.expires_at, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": flow.status,
        "error": flow.error,
    }


def device_view() -> dict | None:
    with _lock:
        flow = _flow
    return _view(flow) if flow is not None else None
