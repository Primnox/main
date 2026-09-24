"""This computer, in the beta roster.

Supabase already knows who signed up and when they last signed in. On desktop
that second number lies: Primnox asks for a sign-in once and then runs offline
for ever, so somebody who uses it daily looks like they stopped in September.
One row per person per computer, touched while the app runs, is the whole
point of this module — it turns "signed in once" into "still using it".

What goes up: the account id (Supabase already has it), a row id derived from
this computer and that account, a label naming the build and the operating
system, and the time. No chat, no titles, no file names, no counts, no machine
name, no user name, and nothing that says what anyone did with the app.

It writes as the signed-in person, so row-level security lets it touch that
person's own row and nothing else. It is best-effort by design: no network,
an expired session, or a switched-off toggle all mean "skip it", never an
error anybody sees. Primnox must work identically on a laptop that never
speaks to Supabase again.
"""
from __future__ import annotations

import json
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
# A desktop app stays open for days. Checking in only at launch made someone
# who never quits look like they had left.
INTERVAL_S = 24 * 3600.0
_NAMESPACE = uuid.UUID("5b0c7f3e-7c56-4d6e-9d2a-0f1e8f0e6a11")

_lock = threading.Lock()
_wake = threading.Event()
_stop = threading.Event()
_thread: threading.Thread | None = None


def app_version() -> str:
    """The build's own version, handed over by the Tauri shell when it starts
    the backend (src-tauri/src/backend.rs). From a source checkout, the one in
    tauri.conf.json. Otherwise "unknown": a roster that says every build is
    2.0.0-alpha answers "who is on the broken version" wrongly, which is worse
    than not answering."""
    env = os.getenv("PRIMNOX2_APP_VERSION", "").strip()
    if env:
        return env
    if not getattr(sys, "frozen", False):
        conf = Path(__file__).resolve().parents[3] / "frontend" / "src-tauri" / "tauri.conf.json"
        try:
            version = json.loads(conf.read_text(encoding="utf-8")).get("version")
            if isinstance(version, str) and version:
                return version
        except (OSError, ValueError):
            pass
    return "unknown"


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
        elif system == "Darwin":
            # release() is the Darwin kernel ("23.4.0"), which nobody knows
            # their Mac by.
            system, release = "macOS", platform.mac_ver()[0] or release
    except Exception:                                  # pragma: no cover - platform is not this fragile
        system, release = "unknown", ""
    return f"Primnox desktop {app_version()} · {system} {release}".strip()


def device_uuid(raw: str) -> str:
    """account.json keeps the device id as bare hex; the columns are uuids."""
    try:
        return str(uuid.UUID(raw))
    except (ValueError, AttributeError, TypeError):
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"primnox-device:{raw}"))


def row_id(device: str, uid: str) -> str:
    """One row per person per computer. devices.id is the primary key and RLS
    only lets a person update their own row, so a row keyed by the computer
    alone belonged to whoever checked in first — and every later person on
    that computer was refused, for ever."""
    return str(uuid.uuid5(_NAMESPACE, f"{device_uuid(device)}:{uid}"))


def _uid(data: dict) -> str | None:
    return (data.get("account") or {}).get("user_id")


def enabled(home: Path | None = None) -> bool:
    """For whoever is signed in. One person switching it off is their choice,
    not the next person's."""
    data = state.load(home)
    uid = _uid(data)
    return uid is None or uid not in (data.get("beta") or {}).get("checkin_off", [])


def set_enabled(on: bool, home: Path | None = None) -> None:
    def apply(data: dict) -> None:
        uid = _uid(data)
        if not uid:
            return
        off = data.setdefault("beta", state.default_beta()).setdefault("checkin_off", [])
        if on and uid in off:
            off.remove(uid)
        elif not on and uid not in off:
            off.append(uid)

    state.update(apply, home)


def check_in(home: Path | None = None) -> bool:
    """One row, written now. True when it reached Supabase."""
    if not enabled(home):
        return False
    data = state.load(home)
    uid = _uid(data)
    if not uid:
        return False                                   # signed out: there is no row to own
    token = identity.access_token(home)
    if not token:
        return False                                   # offline, or the session needs a sign-in
    row = {
        "id": row_id(str(data.get("device_id") or ""), uid),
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
    _start(home)


def _start(home: Path | None = None) -> None:
    """Check in now and then once a day, off the startup path, for as long as
    the app runs. On its own thread because startup must not wait for a
    network round trip — the window is already open and the person can type."""
    global _thread
    with _lock:
        if _thread is not None and _thread.is_alive():
            _wake.set()
            return
        _stop.clear()
        _thread = threading.Thread(target=_loop, args=(home,), name="primnox2-checkin", daemon=True)
        _thread.start()


def nudge() -> None:
    """Somebody just signed in: check in now rather than tomorrow."""
    _wake.set()


def stop(timeout: float = 5.0) -> None:
    global _thread
    _stop.set()
    _wake.set()
    with _lock:
        worker, _thread = _thread, None
    if worker is not None:
        worker.join(timeout)


def _loop(home: Path | None) -> None:
    while not _stop.is_set():
        _quietly(home)
        _wake.wait(INTERVAL_S)
        _wake.clear()


def _quietly(home: Path | None) -> None:
    try:
        check_in(home)
    except Exception as exc:                           # a daemon thread must never take the process down
        log.info("beta check-in skipped (%s)", type(exc).__name__)
    try:
        # Rides along: a pending deletion, copies left by an offline sign-out,
        # and — for the few who turned escrow on — the GitHub token, which has
        # usually rotated since the last time.
        from . import escrow
        escrow.reconcile(home)
    except Exception as exc:
        log.info("beta escrow skipped (%s)", type(exc).__name__)
