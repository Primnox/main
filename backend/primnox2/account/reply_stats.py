"""How a reply on AI credits went, for the Primnox team's Admin, the same as Primnox Web sends it.

Primnox pays for these replies, on the web and on a PC, out of one set of limits. Only the web said how they went
(frontend/src/web/beta.ts), so for somebody on the desktop app Admin showed money spent and no replies, and left them out
of every count (2026-12-29). One row a reply goes to Primnox's server (web/server/src/admin.ts, POST /telemetry/turn).

What goes up: the model, the tokens, the time to the first word and to the last, and whether it finished, failed or was
stopped, with the kind of failure. Never what was written or answered, a title, a file, a tool or which chat it was.

What doesn't: a reply on any other model or key, and anything in an incognito chat. Nothing is sent before the person has
been told on this PC (BetaNotice.tsx), as on the web, and nothing after they switch it off (Settings > Account > Beta).
The server's own beta_notice is not touched from here: it is what lets an admin open somebody's chats on the web, and that
is asked there, in those words. Best effort, like the check-in: what can't be sent is dropped, and nobody sees an error.
"""
from __future__ import annotations

import logging
import queue
import threading

from fastapi import HTTPException

from ..kernel.events import bus
from . import state

log = logging.getLogger("primnox2.account")

_ENDED = {"turn.completed": "completed", "turn.failed": "failed", "turn.cancelled": "cancelled"}
_UNDER_WAY_AT_MOST = 200

_lock = threading.Lock()
_waiting: "queue.Queue[dict | None]" = queue.Queue(maxsize=_UNDER_WAY_AT_MOST)
_under_way: dict[str, list] = {}                # turn id -> [when the model was asked, its first word]
_sub_id: int | None = None
_thread: threading.Thread | None = None


# ── whose choice ────────────────────────────────────────────────────────────────────────────────────
def _me() -> str | None:
    return (state.load().get("account") or {}).get("user_id")


def _listed(key: str, uid: str) -> bool:
    return uid in (state.load().get("beta") or {}).get(key, [])


def _list(key: str, on: bool) -> None:
    """Person by person: one person's choice isn't the next one's at this PC."""
    def apply(data: dict) -> None:
        uid = (data.get("account") or {}).get("user_id")
        if not uid:
            return
        listed = data.setdefault("beta", state.default_beta()).setdefault(key, [])
        if on and uid not in listed:
            listed.append(uid)
        elif not on and uid in listed:
            listed.remove(uid)

    state.update(apply)


def set_enabled(on: bool) -> None:
    _list("stats_off", not on)


def told() -> None:
    _list("stats_told", True)


def _uses_credits(uid: str) -> bool:
    from ..settings import models
    from . import admin_proxy
    return admin_proxy._here().get("user_id") == uid and any(p["name"] == admin_proxy.CREDIT_PROFILE for p in models.profiles())


def to_tell() -> bool:
    """Whether the person signed in here uses AI credits and hasn't been told yet what is noted about those replies."""
    uid = _me()
    return bool(uid) and not _listed("stats_told", uid) and not _listed("stats_off", uid) and _uses_credits(uid)


def _may_send() -> bool:
    uid = _me()
    return bool(uid) and _listed("stats_told", uid) and not _listed("stats_off", uid) and _uses_credits(uid)


# ── how it went ─────────────────────────────────────────────────────────────────────────────────────
def _on_event(event: dict) -> None:
    """On the thread that writes the reply, so it only notes the time and hands over."""
    kind, turn_id = event["kind"], event.get("turn_id")
    if not turn_id or event.get("ephemeral"):
        return
    if kind == "turn.status":
        status = event["payload"].get("status")
        with _lock:
            if status == "thinking" and turn_id not in _under_way:
                while len(_under_way) >= _UNDER_WAY_AT_MOST:
                    _under_way.pop(next(iter(_under_way)))
                _under_way[turn_id] = [event["ts"], None]
            elif status == "streaming" and turn_id in _under_way and _under_way[turn_id][1] is None:
                _under_way[turn_id][1] = event["ts"]
        return
    if kind not in _ENDED:
        return
    with _lock:
        times = _under_way.pop(turn_id, None)
    if times is None:
        return                                  # it ended before any model was asked
    payload = event["payload"]
    try:
        _waiting.put_nowait({"turn_id": turn_id, "status": _ENDED[kind], "asked": times[0], "first": times[1], "ended": event["ts"],
                             "usage": payload.get("usage") or {}, "code": payload.get("code")})
    except queue.Full:
        pass


def _stat(ended: dict) -> dict | None:
    """What goes up, or None for a reply that somebody else paid for."""
    from ..chat import turns
    from ..settings import models
    from .admin_proxy import CREDIT_PROFILE
    usage = ended["usage"]
    served = usage.get("model_profile")
    if served in (None, "active"):              # the live one, or none answered: the one it was asked of
        served = turns.model_profile_of_turn(ended["turn_id"]) or models.active_name()
    if served != CREDIT_PROFILE:
        return None
    model = next((p.get("model") for p in models.profiles() if p["name"] == CREDIT_PROFILE), None)
    if not model:
        return None
    return {"model": model, "served_model": usage.get("model"),
            "input_tokens": usage.get("prompt_tokens_total") or usage.get("input_tokens"), "output_tokens": usage.get("output_tokens"),
            "first_token_ms": None if ended["first"] is None else max(0, ended["first"] - ended["asked"]),
            "total_ms": max(0, ended["ended"] - ended["asked"]),
            "status": ended["status"], "error_code": ended["code"] if ended["status"] == "failed" else None}


def _send(ended: dict) -> bool:
    from . import admin_proxy
    if not _may_send():
        return False
    stat = _stat(ended)
    if stat is None:
        return False
    try:
        admin_proxy._call("POST", "/telemetry/turn", stat)
    except HTTPException:
        return False
    return True


def _loop(waiting: "queue.Queue[dict | None]") -> None:
    while True:
        ended = waiting.get()
        if ended is None:
            return
        try:
            _send(ended)
        except Exception as exc:                # a daemon thread must never take the process down
            log.info("reply summary skipped (%s)", type(exc).__name__)


def start() -> None:
    global _sub_id, _thread, _waiting
    with _lock:
        if _thread is None or not _thread.is_alive():
            # A queue of its own: the "stop" left for the last thread ended the next one, if that started first.
            _waiting = queue.Queue(maxsize=_UNDER_WAY_AT_MOST)
            _thread = threading.Thread(target=_loop, args=(_waiting,), name="primnox2-reply-stats", daemon=True)
            _thread.start()
        if _sub_id is None:
            _sub_id = bus.subscribe(_on_event)


def stop() -> None:
    """Without waiting: one that hasn't gone up yet is not worth holding the window open for."""
    global _sub_id, _thread
    with _lock:
        sub, _sub_id = _sub_id, None
        running, _thread = _thread is not None, None
        waiting = _waiting
    if sub is not None:
        bus.unsubscribe(sub)
    if not running:
        return
    while True:
        try:
            waiting.put_nowait(None)
            return
        except queue.Full:                      # nobody writes to it any more: room for the "stop" comes from what waits
            try:
                waiting.get_nowait()
            except queue.Empty:
                pass
