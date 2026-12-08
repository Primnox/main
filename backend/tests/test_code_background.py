"""code_run background, code_output, code_stop (coding/background.py)."""
from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

from primnox2.coding import background, sessions
from primnox2.coding import tools as code_tools
from primnox2.tools.registry import ToolContext, get

SERVER = ("import sys, time; print('starting', flush=True); "
          "print('  Local:   http://localhost:5173/', flush=True); "
          "[print('tick', i, flush=True) or time.sleep(0.2) for i in range(400)]")


@pytest.fixture
def ctx(tmp_path: Path, monkeypatch) -> ToolContext:
    # The real shell is PowerShell; here the "command" is a Python one-liner.
    monkeypatch.setattr(code_tools, "_shell", lambda: [sys.executable, "-c"])
    monkeypatch.setattr(code_tools, "_script", lambda command: command)
    c = ToolContext(conversation_id=sessions.create(str(tmp_path))["id"])
    yield c
    background.stop_all(c.conversation_id)


def test_a_server_keeps_running_and_says_where(ctx):
    out = code_tools._run({"command": SERVER, "background": True, "description": "Start the dev server"}, ctx)
    assert out["status"] == "success"
    assert out["url"] == "http://localhost:5173/"
    assert "running in background at http://localhost:5173/" in out["summary"]
    assert "code_output" in out["output"] and "code_browser" in out["output"]
    jid = out["background_id"]
    [job] = background.jobs(ctx.conversation_id)
    assert job["running"] and job["description"] == "Start the dev server"

    more = code_tools._output({"id": jid, "wait": 2}, ctx)
    assert "running" in more["summary"] and "tick" in more["output"]
    assert "Local:" not in more["output"]                        # already seen

    stopped = code_tools._stop({"id": jid}, ctx)
    assert stopped["summary"] == f"stopped {jid}"
    assert background.jobs(ctx.conversation_id)[0]["stopped"]
    assert "stopped" in code_tools._output({"id": jid}, ctx)["summary"]


def test_a_quick_command_in_the_background_just_reports(ctx):
    out = code_tools._run({"command": "print('done')", "background": True}, ctx)
    assert out["summary"].startswith("exit 0") and "done" in out["output"]


def test_unknown_ids_and_the_limit(ctx):
    assert code_tools._output({"id": "bg999"}, ctx)["status"] == "error"
    for _ in range(background.MAX_JOBS):
        code_tools._run({"command": SERVER, "background": True}, ctx)
    over = code_tools._run({"command": SERVER, "background": True}, ctx)
    assert over["status"] == "error" and "already running" in over["output"] + over["summary"]


def test_the_card_says_it_will_stay_running():
    spec = get("code_run")
    assert spec.prompt({"command": "npm run dev", "background": True, "description": "Start the dev server"}) == \
        "Start this command and leave it running in the project folder: Start the dev server"


def test_dismiss_forgets(ctx):
    jid = code_tools._run({"command": SERVER, "background": True}, ctx)["background_id"]
    assert background.dismiss(ctx.conversation_id, jid)
    assert background.jobs(ctx.conversation_id) == []
