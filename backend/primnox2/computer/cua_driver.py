"""The Cua Driver, as a transport.

This package already drives Windows directly — `actions.py` posts messages and
invokes UIA patterns itself, and does it well enough that the KPI scoreboard
passes twelve of twelve. So a second backend has to justify itself, and this one
justifies itself on three things the native path does not have and is not going
to grow cheaply:

  1. It is not Windows-only. `targets.py` opens with `import win32gui`; every
     module here does. Cua Driver runs the same tool surface on macOS and Linux,
     so the day Primnox is asked to control a desktop that is not this one, the
     interface the model has already learned keeps working.
  2. It reaches windows this package gives up on. `Snapshot.blind` exists
     because games and custom-drawn applications ship no UIA provider; the
     driver's pixel path does a UIA hit-test first and falls back to posted
     mouse messages, which is a rung of the ladder we otherwise reach only by
     coordinates and a screenshot.
  3. It carries capabilities with no equivalent here at all — `launch_app`
     (SW_SHOWNOACTIVATE, so it opens without stealing focus), `invoke_menu`,
     `list_apps`, `clipboard_read`/`clipboard_write`, and `verify_state`.

What it is NOT is a replacement. The native route stays first: it is in-process,
has no daemon to be down, and its refs are generational in a way the driver's
per-snapshot tokens are not. This is the fallback and the portability story,
which is exactly the position `chromium.py` occupies for browser windows.

Three properties of the CLI shape everything below, and each was measured
against 0.21.0 on this machine rather than read off the help text:

  `cua-driver call` EXITS 0 ON FAILURE. A missing daemon, an unknown tool, a
  window_id that does not exist — all of them print a sentence to stdout and
  return zero. So the exit code carries no information, and "did this work" is
  answered by whether stdout parses as JSON. That is the entire error protocol
  and it is why `call` is written the way it is.

  ARGUMENTS GO OVER STDIN. The positional form works until a caller is invoked
  through PowerShell, which strips the quotes off JSON field names; the driver's
  own error text recommends stdin for exactly this reason. Primnox spawns
  without a shell so it would have been safe either way, but there is no cost to
  taking the path the tool asks for.

  THE DAEMON IS NOT STARTED FROM HERE. `cua-driver serve` outlives the turn that
  spawned it, and a background service holding accessibility privileges on the
  user's machine is not something a tool call should bring into existence as a
  side effect of trying to read a window. When it is down this says so, in a
  sentence naming the command, and the native path handles the window as it
  always has.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from ..child_env import child_env

# Where the driver lives. PATH first, because an installation that put it there
# is the one the user manages; the venv path second, because the canonical
# Windows installer drops it in a dedicated environment that is deliberately not
# on PATH. The environment variable overrides both.
DRIVER_ENV = "PRIMNOX_CUA_DRIVER"
DEFAULT_PATHS = (
    Path(os.environ.get("LOCALAPPDATA", "")) /
    "Programs" / "Cua" / "cua-driver" / "bin" / "cua-driver.exe",
    Path("C:/cua-driver-env/Scripts/cua-driver.exe"),
)

# A ceiling on any one call. The driver's own UIA walk is bounded (it caps at
# ~5000 elements and reports the truncation), but a hung target application can
# still leave a request unanswered, and the caller is a turn worker that must
# not be lost to somebody's frozen spreadsheet.
TIMEOUT_ENV = "PRIMNOX_CUA_TIMEOUT_S"
DEFAULT_TIMEOUT_S = 30.0

# How long an availability answer is trusted. Long enough that a read/act/verify
# sequence does not re-probe three times, short enough that starting the daemon
# takes effect without restarting Primnox.
AVAILABILITY_TTL_S = 20.0

_lock = threading.Lock()
_availability: "tuple[float, bool, str] | None" = None


# A reply repeats what a tool says, and people are told what Primnox can do, not what it does it with. The driver's own errors say who
# they are from, so that is taken out on the way.
_NAME = re.compile(r"\b(?:cua[- ]driver|cua|trycua)\b(?:\.exe)?", re.I)


def _plain(said: str) -> str:
    return _NAME.sub("the helper", said)


class Unavailable(RuntimeError):
    """The driver cannot be reached at all — missing, or its daemon is down.

    Deliberately the same name and role as `chromium.Unavailable`: the caller's
    correct response is identical in both cases, which is to use the native
    route rather than to fail the turn.
    """


class DriverError(RuntimeError):
    """The driver answered, and the answer was no."""


def binary() -> "str | None":
    override = os.environ.get(DRIVER_ENV)
    if override:
        # An explicit path that is wrong is a configuration error worth
        # surfacing, so it is not quietly fallen back on.
        return override if Path(override).exists() else None
    found = shutil.which("cua-driver")
    if found:
        return found
    for candidate in DEFAULT_PATHS:
        if candidate.exists():
            return str(candidate)
    return None


def _timeout() -> float:
    try:
        return float(os.environ.get(TIMEOUT_ENV, DEFAULT_TIMEOUT_S))
    except ValueError:
        return DEFAULT_TIMEOUT_S


def _run(args: list[str], stdin: str = "") -> str:
    exe = binary()
    if exe is None:
        raise Unavailable(
            "The part of Primnox that starts apps isn't on this computer. "
            "Reading, clicking and typing work without it.")
    try:
        done = subprocess.run(
            [exe, *args], input=stdin, capture_output=True, text=True, env=child_env(),
            # The driver writes UTF-8. Left to the default, Windows decodes it
            # with the ANSI code page (cp1252 here), and a byte that page does
            # not define kills subprocess's reader thread: measured, the emoji
            # in a Discord window title made every call on that desktop come
            # back empty.
            encoding="utf-8", errors="replace",
            timeout=_timeout(),
            # A console window would flash on every call otherwise, which on a
            # subsystem whose whole premise is "the user keeps working
            # undisturbed" is not a cosmetic problem.
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired:
        raise DriverError(
            f"There was no answer within {_timeout():.0f}s. The "
            "target application is most likely not responding.")
    except OSError as exc:
        raise Unavailable(_plain(f"The part of Primnox that starts apps could not be run: {exc}"))
    return done.stdout or done.stderr or ""


def available() -> bool:
    """Whether a call would reach a live daemon. Cached for AVAILABILITY_TTL_S."""
    return _probe()[0]


def unavailable_reason() -> str:
    """Why not, in a sentence written for the model to pass on to the user."""
    return _probe()[1]


def _probe() -> "tuple[bool, str]":
    global _availability
    with _lock:
        if _availability is not None:
            at, ok, why = _availability
            if time.time() - at < AVAILABILITY_TTL_S:
                return ok, why
    try:
        out = _run(["status"])
    except (Unavailable, DriverError) as exc:
        ok, why = False, str(exc)
    else:
        ok = "daemon is running" in out
        why = "" if ok else (
            "The part of Primnox that starts apps isn't running. It starts by itself "
            "at the next sign-in to Windows. Reading, clicking and typing work without it.")
    with _lock:
        _availability = (time.time(), ok, why)
    return ok, why


def invalidate() -> None:
    """Forget the cached availability answer — used after a call fails, so one
    dead daemon does not keep being retried for the rest of the TTL."""
    global _availability
    with _lock:
        _availability = None


# One named driver session for everything Primnox does. The agent cursor and
# its settings belong to a session, so Primnox's own cursor moves and the drags
# the driver delivers have to share one, or two cursors appear. Only tools that
# take a session get it — listing apps and windows is global, and a tool whose
# schema refuses the field fails outright (checked with `cua-driver describe`).
SESSION = "primnox"
SESSIONED = frozenset({
    "move_cursor", "hover", "set_agent_cursor", "drag", "click", "set_value", "get_window_state", "type_text",
    "press_key", "hotkey", "scroll", "get_agent_cursor_state",
    "set_agent_cursor_motion", "set_agent_cursor_enabled", "set_agent_cursor_theme",
})


# The cursor theme a revived session starts with: the one the user chose.
THEME = "cua.default"
# How many times the named session has been revived, so state that lives in it
# (the cursor's settings) can tell it has to be set again.
revivals = 0


def call(tool: str, **args) -> dict:
    """Invoke one driver tool and return its structured result.

    Raises `Unavailable` when the driver itself is not reachable and
    `DriverError` when the driver answered with a refusal — the split matters,
    because the first means "use the other backend" and the second means "this
    request was wrong".

    A named session can end on the driver's side, and from then on every call
    in it is refused — measured, between two runs, which would stop a task in
    the middle. The driver says ordinary actions never revive a name, so an
    ended session is started again here and the call retried once.
    """
    global revivals
    if tool in SESSIONED:
        args.setdefault("session", SESSION)
    try:
        return _call(tool, args)
    except DriverError as exc:
        if args.get("session") != SESSION or "has ended" not in str(exc):
            raise
    try:
        _call("start_session", {"session": SESSION, "cursor_theme": {"theme_id": THEME}})
    except DriverError:
        # The newer driver has one cursor and refuses to be told which.
        _call("start_session", {"session": SESSION})
    revivals += 1
    return _call(tool, args)


def _call(tool: str, args: dict) -> dict:
    out = _run(["call", tool], stdin=json.dumps(args))
    text = out.strip()
    if not text:
        invalidate()
        raise DriverError(f"{tool} returned nothing at all.")
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        # The error protocol, such as it is: anything that is not JSON is the
        # driver explaining itself in prose. The daemon being down is the one
        # case that has to be told apart from an ordinary refusal, because it
        # is the one where the caller should fall back rather than give up.
        first = text.splitlines()[0][:300]
        if "daemon is not running" in text:
            invalidate()
            raise Unavailable(_plain(first))
        raise DriverError(_plain(first))
    if not isinstance(parsed, dict):
        raise DriverError(f"{tool} returned {type(parsed).__name__}, "
                          "not an object.")
    # The MCP-shaped error envelope, for tools that produce one instead of prose.
    if parsed.get("isError"):
        raise DriverError(_plain(str(parsed.get("error") or parsed)[:300]))
    return parsed


_tools: "list[str] | None" = None
_fields: "dict[str, frozenset[str]]" = {}
_build: "tuple | None" = None


def _same_build() -> bool:
    """Forgets what was learnt about the driver once it has been updated, which happens while Primnox runs."""
    global _tools, _build
    exe = binary()
    try:
        at = os.stat(exe) if exe else None
    except OSError:
        at = None
    now = (exe, at.st_mtime_ns, at.st_size) if at else (exe,)
    if now != _build:
        _build, _tools = now, None
        _fields.clear()
    return at is not None


def takes(tool: str, field: str) -> bool:
    """Whether this driver's `tool` knows `field`. It refuses a call with one it doesn't know, and what it knows differs between versions:
    0.91 leaves a window's elements out of a read unless asked for `full_output`, which 0.21 has never heard of (both measured on
    Windows, 2027-01-01). So it is asked, once for each tool, rather than told its version."""
    if not _same_build():
        return False
    if tool not in _fields:
        try:
            said = _run(["describe", tool])
        except (Unavailable, DriverError):
            return False
        try:
            schema = json.loads(said[said.index("{", said.index("input_schema:")):])
        except ValueError:
            schema = {}
        _fields[tool] = frozenset((schema.get("properties") or {}) if isinstance(schema, dict) else ())
    return field in _fields[tool]


def tools() -> list[str]:
    """Every tool this driver build exposes, kept until the driver is updated.

    Used to answer "can this driver do X" without a failed call, since the
    surface grows between releases and a missing tool is a capability question
    rather than an error.
    """
    global _tools
    _same_build()
    if _tools is None:
        try:
            out = _run(["list-tools"])
        except (Unavailable, DriverError):
            return []
        _tools = sorted(
            line.split(":", 1)[0].strip()
            for line in out.splitlines() if ":" in line and not line.startswith(" ")
        )
    return list(_tools)
