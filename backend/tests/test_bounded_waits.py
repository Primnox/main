"""Waits on other programs end: a command that outlives its kill, and git missing
or stuck under the review hook."""
import subprocess
import time

import pytest

from primnox2 import cli
from primnox2.coding import project


class _Stuck:
    """A process whose output pipe stays open after taskkill, as one started
    detached does: communicate() without a timeout never returns."""
    pid = 4321
    returncode = 1

    def __init__(self):
        self.killed = False

    def communicate(self, timeout=None):
        if timeout is None:
            raise AssertionError("waited with no limit")
        raise subprocess.TimeoutExpired("x", timeout)

    def kill(self):
        self.killed = True


def test_a_command_that_outlives_its_kill_still_returns(monkeypatch, tmp_path):
    stuck = _Stuck()
    monkeypatch.setattr(project, "powershell", lambda: "powershell")    # nothing is run, so it needn't be on this computer
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: stuck)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0))
    started = time.time()
    out = project.run_command(tmp_path, "start-detached")
    assert out["timed_out"] and stuck.killed and time.time() - started < 5


def test_git_missing_is_the_error_the_hook_handles(monkeypatch, tmp_path):
    def missing(*_a, **_k):
        raise FileNotFoundError("git")

    monkeypatch.setattr(subprocess, "run", missing)
    with pytest.raises(LookupError, match="isn't installed"):
        cli._git_out(str(tmp_path), "status")


def test_a_stuck_git_ends(monkeypatch, tmp_path):
    seen = {}

    def stuck(*_a, **k):
        seen.update(k)
        raise subprocess.TimeoutExpired("git", k.get("timeout"))

    monkeypatch.setattr(subprocess, "run", stuck)
    with pytest.raises(LookupError, match="too long"):
        cli._git_out(str(tmp_path), "diff")
    assert seen["timeout"] and seen["env"]["GIT_TERMINAL_PROMPT"] == "0"
