"""A line of your own under the Code box, written by a command (Claude Code's `statusLine`).

In the person's own `code_settings.json`, in Claude Code's shape:

    {"statusLine": {"type": "command", "command": "python ~/status.py"}}

The command gets the session as JSON on stdin (the same fields Claude Code
sends that Primnox has) and its first line of output is shown.

Only from the person's own settings, never a project's `.claude/settings.json`
or `.primnox/settings.json`: a project's command would run, unasked, every few
seconds, for anyone who opens a repository they just cloned. Hooks from a
project wait for approval for the same reason (coding/hooks.py).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

from ..child_env import child_env
from . import hooks, sessions

TIMEOUT_S = 3
MAX_CHARS = 200
_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*(?:\x07|\x1b\\)")


def command() -> str | None:
    setting = hooks._read(hooks._user_file()).get("statusLine")
    if isinstance(setting, dict) and setting.get("type", "command") == "command":
        text = str(setting.get("command") or "").strip()
        return text or None
    if isinstance(setting, str) and setting.strip():
        return setting.strip()
    return None


def _session_json(conversation_id: str, folder: Path) -> dict:
    from ..models import gateway
    try:
        model = gateway.describe_active().get("model") or ""
    except Exception:                                          # noqa: BLE001
        model = ""
    try:
        from ..chat import usage as usage_stats
        spent = usage_stats.summary(conversation_id=conversation_id)
        cost = (spent.get("totals") or {}).get("cost_usd")
    except Exception:                                          # noqa: BLE001
        cost = None
    return {
        "hook_event_name": "Status",
        "session_id": conversation_id,
        "cwd": str(folder),
        "model": {"id": model, "display_name": model},
        "workspace": {"current_dir": str(folder), "project_dir": str(folder)},
        "version": os.environ.get("PRIMNOX_VERSION", ""),
        "cost": {"total_cost_usd": cost},
        "effort": sessions.effort_for(conversation_id) or "auto",
    }


def render(conversation_id: str) -> dict:
    """{"line": str | None, "error": str}: what to show, or why nothing is."""
    cmd = command()
    if cmd is None:
        return {"line": None, "error": ""}
    folder = sessions.folder_for(conversation_id)
    if folder is None:
        return {"line": None, "error": "That Code session no longer exists."}
    from .tools import _kill_tree
    try:
        # shell=True: Python quotes the whole line for cmd.exe; passed as /s /c it
        # lost the quotes around a path with spaces ("C:\Program Files\...").
        proc = subprocess.Popen(cmd, shell=True, cwd=str(folder), stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=child_env(),
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                                | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
                                start_new_session=os.name != "nt")
    except OSError:
        return {"line": None, "error": "Your status line command couldn't be started. Check it in code_settings.json."}
    try:
        raw, _ = proc.communicate(json.dumps(_session_json(conversation_id, folder)).encode(), timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        # The whole tree: the shell alone would leave its child holding the
        # output open, and the line would wait for it however long it ran.
        _kill_tree(proc)
        try:
            proc.communicate(timeout=2)
        except Exception:                                          # noqa: BLE001
            pass
        return {"line": None, "error": f"Your status line command took longer than {TIMEOUT_S} seconds."}
    text = raw.decode("utf-8", errors="replace")
    first = next((ln for ln in _ANSI.sub("", text).splitlines() if ln.strip()), "")
    if not first and proc.returncode != 0:
        return {"line": None, "error": f"Your status line command failed (exit {proc.returncode})."}
    return {"line": first.strip()[:MAX_CHARS] or None, "error": ""}
