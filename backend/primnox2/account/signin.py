"""Sign in with GitHub: the device-flow state machine.

The user sees a short code, approves it on github.com, and a background thread
polling GitHub turns that approval into a token pair (keyring) and an account
(account.json). Nothing about this is on the startup path — whether the app
opens straight into chats is decided from account.json alone, so a signed-in
user on a plane never waits on GitHub.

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

# Where a user takes Primnox's access away completely — signing out here can't
# revoke a GitHub App token without the client secret, which doesn't ship.
REVOKE_URL = github.AUTHORIZATIONS_URL


class SigninError(Exception):
    """A sign-in step the user can act on. The router only ever sees this —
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
_flow: Flow | None = None
_now = time.time


def _wait(event: threading.Event, seconds: float) -> bool:
    """Sleep for one polling interval; True means the flow was cancelled."""
    return event.wait(seconds)


def _spawn(flow: Flow) -> None:
    threading.Thread(target=run, args=(flow,), name="primnox2-github-signin", daemon=True).start()


def reset() -> None:
    """Drop any flow. For tests and for sign-out."""
    global _flow
    with _lock:
        if _flow is not None:
            _flow.cancel.set()
        _flow = None


# ── the flow ─────────────────────────────────────────────────────────────────
def start(home: Path | None = None) -> dict:
    global _flow
    with _lock:
        if _flow is not None and _flow.status == PENDING and _now() < _flow.expires_at:
            return _view(_flow)
        try:
            body = github.request_device_code()
        except github.Unreachable as exc:
            raise SigninError("github_unreachable",
                              "Can't reach GitHub. Primnox needs the internet once, to sign you in.", 502) from exc
        except github.GitHubError as exc:
            if exc.code == "device_flow_disabled":
                raise SigninError("device_flow_disabled",
                                  "Sign-in isn't switched on for this build of Primnox. This is a setup problem "
                                  "on Primnox's side, not something you did.", 503) from exc
            raise SigninError("github_error", exc.message, 502) from exc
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
                tokens.clear()
                flow.status, flow.error = FAILED, exc.message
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
    saved = tokens.save(github.tokens_from(body))
    user = github.get_user()
    uid = int(user["id"])

    def sign_in(data: dict) -> None:
        data["account"] = {
            "github_id": uid,
            "login": user.get("login"),
            "name": user.get("name"),
            "avatar_url": user.get("avatar_url"),
            "signed_in_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "reauth_needed": False,
            "credentials_saved": saved,
        }
        owner = data.get("last_owner_id")
        if owner is None:
            data["last_owner_id"] = uid
        elif owner != uid:
            # Someone else's data may be on this machine. Backup waits for an
            # explicit yes (backup.confirm_owner) before it pushes anything
            # into this account's repo.
            data["backup"]["owner_mismatch"] = True
            data["backup"]["enabled"] = False
        else:
            data["backup"]["owner_mismatch"] = False

    state.update(sign_in, flow.home)
    log.info("signed in to GitHub as %s", user.get("login"))


def cancel() -> None:
    reset()


def sign_out(home: Path | None = None) -> None:
    reset()
    tokens.clear()
    state.update(state.clear_account, home)


def open_browser() -> None:
    """Open the page where the code is typed. The Tauri shell has no opener
    plugin, so the loopback backend asks the OS instead."""
    with _lock:
        flow = _flow
    if flow is None or flow.status != PENDING:
        raise SigninError("no_signin_in_progress", "Start signing in first.", 409)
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
