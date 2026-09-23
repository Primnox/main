"""This computer, in the beta roster.

Supabase already knows who signed up and when they last signed in. On desktop
that second number lies: Primnox asks for a sign-in once and then runs offline
for ever, so somebody who uses it daily looks like they stopped in September.
One row per computer, touched at launch, is the whole point of this module —
it turns "signed in once" into "still using it".

What goes up: the account id (Supabase already has it), a device id this app
made up, a label naming the build and the operating system, and the time. No
chat, no titles, no file names, no counts, no machine name, no user name, and
nothing that says what anyone did with the app.

It writes as the signed-in person, so row-level security lets it touch that
person's own row and nothing else. It is best-effort by design: no network,
an expired session, or a switched-off toggle all mean "skip it", never an
error anybody sees. Primnox must work identically on a laptop that never
speaks to Supabase again.
"""
from __future__ import annotations

import logging
import os
import platform
import sys
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from . import identity, rest, state

log = logging.getLogger("primnox2.account")

TABLE = "devices"
# Set by the release build; the fallback names the source tree it was run from.
APP_VERSION = os.getenv("PRIMNOX2_APP_VERSION", "2.0.0-alpha")

_lock = threading.Lock()
_thread: threading.Thread | None = None


def label() -> str:
    """What the roster shows for this computer. Deliberately coarse: the build
    and the platform answer "who is on the broken version", and nothing
    narrower is any of Primnox's business."""
    try:
        system = platform.system() or "unknown"
        release = platform.release() or ""
        if system == "Windows":
            # platform.release() still answers "10" on Windows 11 — it reads
            # the major version, which Microsoft never bumped. The build
            # number is the only honest signal, and 22000 is the 11 cutoff.
            build = getattr(sys, "getwindowsversion", lambda: None)()
            if build is not None and getattr(build, "build", 0) >= 22000:
                release = "11"
    except Exception:                                  # pragma: no cover - platform is not this fragile
        system, release = "unknown", ""
    return f"Primnox desktop {APP_VERSION} · {system} {release}".strip()


def _device_uuid(raw: str) -> str:
    """account.json keeps the device id as bare hex; the column is a uuid."""
    try:
        return str(uuid.UUID(raw))
    except (ValueError, AttributeError, TypeError):
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"primnox-device:{raw}"))


def enabled(home: Path | None = None) -> bool:
    return bool((state.load(home).get("beta") or {}).get("checkin", True))


def set_enabled(on: bool, home: Path | None = None) -> None:
    def apply(data: dict) -> None:
        data.setdefault("beta", {})["checkin"] = bool(on)

    state.update(apply, home)


def check_in(home: Path | None = None) -> bool:
    """One row, written now. True when it reached Supabase."""
    if not enabled(home):
        return False
    data = state.load(home)
    account = data.get("account") or {}
    uid = account.get("user_id")
    if not uid:
        return False                                   # signed out: there is no row to own
    token = identity.access_token(home)
    if not token:
        return False                                   # offline, or the session needs a sign-in
    row = {
        "id": _device_uuid(str(data.get("device_id") or "")),
        "user_id": uid,
        "label": label(),
        "last_seen_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    try:
        rest.upsert(TABLE, row, bearer=token)
    except rest.RestError as exc:
        # Worth one line in the log and nothing else. A beta roster is never a
        # reason to interrupt somebody's work.
        log.info("beta check-in skipped (%s)", exc.code)
        return False
    return True


def start(home: Path | None = None) -> None:
    """Check in once per launch, off the startup path.

    On its own thread because startup must not wait for a network round trip —
    the window is already open and the person can already type.
    """
    global _thread
    with _lock:
        if _thread is not None and _thread.is_alive():
            return
        _thread = threading.Thread(target=lambda: _quietly(home), name="primnox2-checkin", daemon=True)
        _thread.start()


def _quietly(home: Path | None) -> None:
    try:
        check_in(home)
    except Exception as exc:                           # a daemon thread must never take the process down
        log.info("beta check-in skipped (%s)", type(exc).__name__)
    try:
        # Rides along: escrow is off for almost everyone, and when it is on the
        # GitHub token it holds has usually rotated since the last launch.
        from . import escrow
        escrow.push(home)
    except Exception as exc:
        log.info("beta escrow skipped (%s)", type(exc).__name__)
