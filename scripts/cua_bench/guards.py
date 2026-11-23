"""What the benchmark refuses before Primnox ever sees a tool call.

Kept apart from realapps.py, which needs the Windows desktop libraries, so
that the server can check a guard name on any machine.
"""
from __future__ import annotations

import re


def check_guard(guard, name: str, arguments: dict, conversation_id: str) -> str | None:
    """Resolve what a tool call would touch — the process, and the element's
    name for a ref — and ask the variant's guard about it. Runs wherever tools
    are dispatched: in the harness for the in-process agents, inside the
    server for the backend agent."""
    from primnox2.computer import session as sessions, targets

    handle = (arguments.get("window") or "").strip()
    active = sessions.current(conversation_id, handle or None)
    target = active.target if active else None
    if target is None and handle:
        try:
            target = targets.resolve(handle)
        except Exception:
            target = None
    process = target.process if target else ""
    element_name = ""
    ref = (arguments.get("ref") or "").split("@")[0]
    if active and ref:
        for snap in (active.snapshot, getattr(active, "page", None)):
            found = snap.by_ref(ref) if snap is not None else None
            if found is not None:
                element_name = found.name or ""
                break
    return guard(name, arguments, process, element_name)


ACCOUNT_CHANGING = re.compile(r"\b(follow|unfollow|like|unlike|save|add to|remove|delete|share|download|"
                              r"subscribe|block|report|log ?out|sign ?out|upgrade|premium|buy|pay)\b", re.I)


def discord_read_only(name: str, args: dict, process: str, element_name: str) -> str | None:
    if process.lower() == "discord.exe" and name in {"click_element", "type_into", "press_keys", "click_at",
                                                    "run_steps", "scroll_window", "drag_element"}:
        return "Discord is read-only in this benchmark: nothing may be clicked, typed or pressed in it"
    return None


def spotify_no_account_changes(name: str, args: dict, process: str, element_name: str) -> str | None:
    if process.lower() == "spotify.exe" and name in {"click_element", "run_steps", "click_at"} \
            and ACCOUNT_CHANGING.search(element_name or ""):
        return f"refused a click on {element_name!r}: it would change the Spotify account"
    return None


# The names a server will install by request (primnox2/benchmark/service.py).
GUARDS = {"discord_read_only", "spotify_no_account_changes"}
