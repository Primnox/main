"""The sandbox's permission card says what the sandbox can actually reach.

Seen in the app on 2026-09-25: approving a run_shell showed "shell (limited
tier) · can reach: desktop, documents, downloads". No backend grants those
folders — `ask` in the tier table is never turned into access — so the command
failed and its files landed in the sandbox. The card is the screen a person
approves from; a claim there that the OS does not deliver is worse than none
(permissions.py says the same about manifests).

The second test is the measurement behind the first: a real write into the
user's real Documents folder, from the real sandbox, at the limited tier.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from primnox2.sandbox import permissions
from primnox2.tools import builtins
from primnox2.tools.registry import ToolContext


def test_the_card_does_not_promise_folders_the_sandbox_cannot_reach():
    for runtime in ("shell", "python"):
        for tier in (permissions.LIMITED, permissions.ELEVATED):
            line = permissions.manifest_for(runtime, tier).describe()
            assert "documents" not in line and "desktop" not in line, line


def _run(runtime: str, code: str, tier: str = "limited") -> dict:
    return builtins._execute_code(runtime, code, ToolContext(conversation_id=None), tier)


def test_a_shell_run_captures_every_command_not_just_the_last():
    """Measured: `echo one & echo two` came back as 'two', and a two-line
    script as nothing at all, followed by advice to use print()."""
    then = "&" if os.name == "nt" else ";"         # in sh, & leaves the first running behind
    assert "one" in _run("shell", f"echo one {then} echo two")["output"]
    both = _run("shell", "echo one\r\necho two")["output"]
    assert "one" in both and "two" in both, both


@pytest.mark.skipif(os.name != "nt", reason="cmd.exe syntax / Windows profile")
def test_a_silent_shell_run_is_given_shell_advice():
    output = _run("shell", "rem nothing to say")["output"]
    assert "echo" in output and "print()" not in output, output


@pytest.mark.skipif(os.name != "nt", reason="cmd.exe syntax / Windows profile")
def test_the_users_home_is_not_a_folder_inside_the_sandbox():
    """Measured through the app: `~` did not expand, so '~/Desktop/PrimnoxTest'
    became a folder named `~` in the sandbox, the run succeeded, and the model
    told the user the folder was on their Desktop. Code that tries to reach
    the user's folders has to fail, and say so."""
    python = _run("python", "import os\nos.makedirs(os.path.expanduser('~/Desktop/PrimnoxTest'))\n",
                  tier="safe")
    assert python["status"] == "error", python
    shell = _run("shell", 'mkdir "%USERPROFILE%\\Desktop\\PrimnoxTest"')
    assert shell["status"] == "error", shell


@pytest.mark.skipif(os.name != "nt", reason="cmd.exe syntax / Windows profile")
def test_a_limited_shell_cannot_write_into_the_real_documents_folder():
    target = Path(os.environ["USERPROFILE"]) / "Documents" / f"primnox-reach-probe-{time.time_ns()}.txt"
    try:
        result = builtins._execute_code(
            "shell", f'echo probe > "{target}"', ToolContext(conversation_id=None), "limited")
        assert not target.exists(), "the sandbox reached Documents — the card would be right after all"
        assert result["status"] == "error", result
    finally:
        target.unlink(missing_ok=True)
