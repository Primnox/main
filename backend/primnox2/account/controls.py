"""What the people who run Primnox say to every copy of it: a sentence to show, and which parts rest for now.

Primnox Web stopped answering on 2026-12-31, and there was no way to tell anybody, or to stop a part that did harm, short of a
new version (web/server/src/controls.ts). This reads that. It takes two things from it and nothing else: words, shown as words,
and the names of parts it knows, "sync" and "credits". It can't open a chat, change a setting, run anything or lead to an address,
and a part that rests loses nothing: it goes on where it was.

Asked without saying who asks. Nothing waits for it: what was heard last holds, for an hour, and then nothing does.
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone

import httpx

log = logging.getLogger("primnox2.account")

PARTS = ("sync", "credits")
ASK_S = 120.0                   # how often, while somebody looks
HOLDS_S = 3600.0                # what was heard last, with the server away since
LONGEST = 300
CREDITS_REST = "AI credits are resting for a moment: Primnox’s team has switched them off while it fixes something. Choose another model under the message box, or try again later."

_lock = threading.Lock()
_kept: dict = {"notice": None, "off": []}
_heard = _asked = -1e9
_asking = False
_on = False


def start() -> None:
    """From here on it asks. Not in the tests, nor in a program that only borrows this package."""
    global _on
    _on = True
    _look()


def stop() -> None:
    global _on
    _on = False


def _clean(said: object) -> dict:
    """Only what is known, in the shape that is known."""
    said = said if isinstance(said, dict) else {}
    off = said.get("off") if isinstance(said.get("off"), list) else []
    n = said.get("notice") if isinstance(said.get("notice"), dict) else None
    notice = None
    if n and all(isinstance(n.get(k), str) for k in ("id", "text", "until")) and n["text"].strip():
        notice = {"id": n["id"][:64], "text": n["text"].strip()[:LONGEST], "kind": "warning" if n.get("kind") == "warning" else "info", "until": n["until"][:40]}
    return {"notice": notice, "off": [p for p in PARTS if p in off]}


def _over(until: str) -> bool:
    try:
        return datetime.fromisoformat(until.replace("Z", "+00:00")) <= datetime.now(timezone.utc)
    except (ValueError, TypeError):
        return True


def ask() -> bool:
    """Ask now, and wait for it."""
    global _kept, _heard
    from ..remote.connector import server_url
    try:
        r = httpx.get(f"{server_url()}/controls", timeout=httpx.Timeout(20.0, connect=10.0))
        r.raise_for_status()
        said = _clean(r.json())
    except (httpx.HTTPError, ValueError) as exc:
        log.info("nothing heard from Primnox's server (%s)", type(exc).__name__)
        return False
    with _lock:
        _kept, _heard = said, time.monotonic()
    return True


def _look() -> None:
    global _asking, _asked
    with _lock:
        now = time.monotonic()
        if not _on or _asking or now - _asked < ASK_S:
            return
        _asking, _asked = True, now

    def go() -> None:
        global _asking
        try:
            ask()
        finally:
            _asking = False
    threading.Thread(target=go, name="primnox2-controls", daemon=True).start()


def now() -> dict:
    """What holds. Asks again behind the scenes when it is time to."""
    _look()
    with _lock:
        said = _kept if time.monotonic() - _heard < HOLDS_S else {"notice": None, "off": []}
    n = said["notice"]
    return {"notice": None if n is None or _over(n["until"]) else dict(n), "off": list(said["off"])}


def rests(part: str) -> bool:
    return part in now()["off"]
