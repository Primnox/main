"""The key a request must carry to be Primnox's own.

This backend listens on loopback, where every program on the PC can reach it, and until
2026-12-22 a request with no Origin header was taken as the person's: a command the model ran in
Auto mode could `curl` it to read the recovery words, switch the Privacy Mirror off, trust a
project's hooks or put its own session in Auto. An Origin proves nothing either, since anything
but a browser can write one.

So the desktop shell makes a random key at each launch (src-tauri/src/backend.rs), gives it to
this process in PRIMNOX2_LOCAL_KEY and to its own window, and every request says it: in a header,
or for a WebSocket, where a browser can set no header, as a subprotocol. It is taken out of the
environment as this module loads, so nothing Primnox starts inherits it.

The terminal client is the person's too, but the shell doesn't start it, so the key is also left
in a file in Primnox's folder, for the port it belongs to. Something running as the person with
the run of their files can read that, as it can read everything else of theirs. What this stops is
the command that has only the network: the file is outside any project, which Auto asks about.

With no key given (`python run.py`, the tests) nothing is asked for, as before: a dev build's page
comes from Vite, which has no way to be told one.
"""
from __future__ import annotations

import hmac
import json
import logging
import os
import re
from pathlib import Path

HEADER = "x-primnox-key"
# A socket offers both: the key, and a plain name for the server to answer with, so the key is
# never sent back.
PROTOCOL = "primnox"
_PROTOCOL_KEY = "primnox-key."
FILE = "local-key.json"
REFUSED = "Only Primnox itself can ask for that. Open Primnox and do it there."

log = logging.getLogger("primnox2.app")
_key: str = os.environ.pop("PRIMNOX2_LOCAL_KEY", "").strip()

# What a browser opens by itself, with no way to add a header: files and pictures on the page
# (their ids are random), a report's link, and the two sign-in pages that send people back here.
_OPEN = re.compile(r"^/(?:health|assets/[^/]+/(?:download|slide-image/[^/]+)|benchmark/runs/[^/]+/report"
                   r"|account/oauth/callback|integrations/google/callback)$")

_SHARED_MEMORY = "/code/shared-memory"


def _right(given: str | None) -> bool:
    return bool(given) and hmac.compare_digest(given.encode(), _key.encode())


def allows(method: str, path: str, headers) -> bool:
    """May this HTTP request in?"""
    # OPTIONS is the browser asking whether it may send the header at all. It can't carry it, and
    # nothing here does anything on one (app.py's CORS answers it).
    if not _key or method == "OPTIONS" or _right(headers.get(HEADER)):
        return True
    # Asks for a key of its own, good for that one address and one Code session (coding/shared_memory.py). Who holds it
    # runs commands a model wrote, so this one is not for them.
    if method == "POST" and path == _SHARED_MEMORY:
        return True
    return method in ("GET", "HEAD") and bool(_OPEN.match(path))


def allows_socket(headers) -> bool:
    """May this WebSocket in?"""
    offered = [p.strip() for p in (headers.get("sec-websocket-protocol") or "").split(",")]
    return not _key or any(_right(p[len(_PROTOCOL_KEY):]) for p in offered if p.startswith(_PROTOCOL_KEY))


def chosen(headers) -> str | None:
    """The subprotocol to accept a socket with: a browser drops one that offered some and got none."""
    offered = [p.strip() for p in (headers.get("sec-websocket-protocol") or "").split(",")]
    return PROTOCOL if PROTOCOL in offered else None


def headers(key: str | None = None) -> dict[str, str]:
    """For a request of our own to this backend (remote/connector.py, the terminal client)."""
    key = _key if key is None else key
    return {HEADER: key} if key else {}


def protocols(key: str | None = None) -> list[str] | None:
    key = _key if key is None else key
    return [PROTOCOL, _PROTOCOL_KEY + key] if key else None


# ── for the terminal client ──────────────────────────────────────────────────
def leave(home: Path, port: int) -> None:
    """Write the key where `read` finds it, or take away one an earlier launch left."""
    path = Path(home) / FILE
    try:
        if not _key:
            path.unlink(missing_ok=True)
            return
        path.unlink(missing_ok=True)                # so the mode below is the file's from the start
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"port": port, "key": _key}, fh)
    except OSError as exc:
        log.warning("the terminal client's key could not be saved (%s); it won't connect this time", type(exc).__name__)


def forget(home: Path) -> None:
    if _key:
        try:
            (Path(home) / FILE).unlink(missing_ok=True)
        except OSError:
            pass


def read(home: Path, port: int) -> str:
    """The key of the backend on `port`, or ""."""
    try:
        saved = json.loads((Path(home) / FILE).read_text(encoding="utf-8"))
        return str(saved["key"]) if saved["port"] == port else ""
    except (OSError, ValueError, KeyError, TypeError):
        return ""
