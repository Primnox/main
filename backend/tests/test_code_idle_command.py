"""A command that prints nothing and computes nothing is waiting for ever, and is stopped before the limit."""
from __future__ import annotations

import contextvars
import sys
import time

import pytest

from primnox2.coding import sessions
from primnox2.coding import tools as code_tools
from primnox2.tools.registry import ToolContext


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setattr(code_tools, "_shell", lambda: [sys.executable, "-c"])
    monkeypatch.setattr(code_tools, "_script", lambda command: command)
    monkeypatch.setattr(code_tools, "IDLE_S", 6)
    conv = sessions.create(str(tmp_path), mode="auto")["id"]

    def go(command):
        code_tools.ACTIVE.set(tmp_path)
        return code_tools._run({"command": command}, ToolContext(conversation_id=conv))
    return lambda command: contextvars.copy_context().run(go, command)


def test_one_that_waits_is_stopped_and_says_why(run):
    started = time.monotonic()
    out = run("print('started', flush=True)\nimport threading; threading.Event().wait(60)")
    assert time.monotonic() - started < 25 and out["status"] == "error" and "waiting for something" in out["summary"]
    assert "started" in out["output"]


def test_a_silent_one_that_works_is_left_alone(run):
    out = run("import time\nt = time.time()\nwhile time.time() - t < 13: sum(range(1000))\nprint('built')")
    assert out["summary"].startswith("exit 0") and "built" in out["output"]


def test_what_it_started_is_stopped_with_it(run, tmp_path):
    import psutil
    out = run("import subprocess, sys\np = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
              "print(p.pid, flush=True)\np.wait()")
    assert out["status"] == "error"
    pid = int(out["output"].split()[0])
    time.sleep(1)
    assert not psutil.pid_exists(pid) or psutil.Process(pid).status() == psutil.STATUS_ZOMBIE
